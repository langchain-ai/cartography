import json
from typing import Any
from unittest.mock import patch

import requests

import cartography.intel.dockerhub
from cartography.config import Config
from tests.data.dockerhub import api
from tests.integration.util import check_nodes
from tests.integration.util import check_rels

TEST_UPDATE_TAG = 123456789
BASE_URL = "https://hub.docker.com"
BACKEND = f"{api.ORG_NAME}/plant-backend"
SECRETS = f"{api.ORG_NAME}/plant-secrets"


def _response(url: str, status_code: int, payload: Any) -> requests.Response:
    response = requests.Response()
    response.status_code = status_code
    response.url = url
    response._content = json.dumps(payload).encode()
    return response


class FakeDockerHubSession:
    """Serves canned Docker Hub API responses and answers HTTP 404 for any other path."""

    def __init__(self, paths: dict[str, Any]) -> None:
        self.headers: dict[str, str] = {}
        self.paths = paths

    def post(self, url: str, json: dict[str, str], timeout: Any) -> requests.Response:
        return _response(url, 200, {"access_token": "bearer-token"})

    def get(
        self,
        url: str,
        params: dict[str, Any] | None,
        timeout: Any,
    ) -> requests.Response:
        payload = self.paths.get(url, self.paths.get(url.removeprefix(BASE_URL)))
        if payload is None:
            return _response(url, 404, {"message": "not found"})
        return _response(url, 200, payload)


def _sync(neo4j_session, paths: dict[str, Any], update_tag: int) -> None:
    config = Config(
        neo4j_uri="bolt://localhost:7687",
        update_tag=update_tag,
        dockerhub_org=api.ORG_NAME,
        dockerhub_token="dckr_oat_fake",
    )
    with patch(
        "cartography.intel.dockerhub.util.requests.Session",
        return_value=FakeDockerHubSession(paths),
    ):
        cartography.intel.dockerhub.start_dockerhub_ingestion(neo4j_session, config)


def test_sync_dockerhub(neo4j_session):
    # Arrange
    neo4j_session.run("MATCH (n) DETACH DELETE n")

    # Act
    _sync(neo4j_session, api.responses(), TEST_UPDATE_TAG)

    # Assert
    assert check_nodes(
        neo4j_session,
        "DockerHubOrganization",
        [
            "id",
            "name",
            "badge",
            "restricted_images_enabled",
            "registry_access_management_enabled",
            "default_repo_visibility",
        ],
    ) == {(api.ORG_ID, api.ORG_NAME, "open_source", True, None, "private")}

    assert check_nodes(neo4j_session, "DockerHubTeam", ["id", "name"]) == {
        ("10", "owners"),
        ("11", "developers"),
    }

    assert check_nodes(
        neo4j_session,
        "DockerHubUser",
        ["username", "email", "role", "is_guest"],
    ) == {
        ("mburns", "mburns@springfield.example", "Owner", False),
        ("hsimpson", "hsimpson@springfield.example", "Member", False),
        ("lsimpson", "lisa@contractor.example", "Member", True),
    }
    assert check_nodes(neo4j_session, "UserAccount", ["username"]) >= {
        ("mburns",),
        ("hsimpson",),
        ("lsimpson",),
    }

    assert check_rels(
        neo4j_session,
        "DockerHubUser",
        "username",
        "DockerHubTeam",
        "name",
        "MEMBER_OF",
    ) == {
        ("mburns", "owners"),
        ("mburns", "developers"),
        ("hsimpson", "developers"),
    }

    assert check_nodes(
        neo4j_session,
        "DockerHubRepository",
        ["id", "is_private", "uri"],
    ) == {
        (BACKEND, False, f"docker.io/{BACKEND}"),
        (SECRETS, True, f"docker.io/{SECRETS}"),
    }
    assert check_nodes(neo4j_session, "ContainerRegistry", ["id"]) >= {
        (BACKEND,),
        (SECRETS,),
    }

    for rel_label, expected in (
        ("ADMIN", {("owners", BACKEND)}),
        ("WRITE", {("developers", BACKEND)}),
        ("READ", {("owners", SECRETS)}),
    ):
        assert (
            check_rels(
                neo4j_session,
                "DockerHubTeam",
                "name",
                "DockerHubRepository",
                "id",
                rel_label,
            )
            == expected
        )

    assert check_nodes(
        neo4j_session,
        "DockerHubRepositoryTag",
        ["id", "digest"],
    ) == {
        (f"{BACKEND}:1.2.0", api.INDEX_DIGEST),
        (f"{BACKEND}:latest", api.INDEX_DIGEST),
        (f"{SECRETS}:v1", api.SINGLE_DIGEST),
    }
    assert check_rels(
        neo4j_session,
        "DockerHubRepository",
        "id",
        "DockerHubRepositoryTag",
        "name",
        "REPO_IMAGE",
    ) == {(BACKEND, "1.2.0"), (BACKEND, "latest"), (SECRETS, "v1")}
    assert check_rels(
        neo4j_session,
        "DockerHubRepositoryTag",
        "id",
        "DockerHubImage",
        "digest",
        "IMAGE",
    ) == {
        (f"{BACKEND}:1.2.0", api.INDEX_DIGEST),
        (f"{BACKEND}:latest", api.INDEX_DIGEST),
        (f"{SECRETS}:v1", api.SINGLE_DIGEST),
    }

    assert check_nodes(
        neo4j_session,
        "DockerHubImage",
        ["digest", "type", "architecture"],
    ) == {
        (api.INDEX_DIGEST, "manifest_list", None),
        (api.AMD64_DIGEST, "image", "amd64"),
        (api.ARM64_DIGEST, "image", "arm64"),
        (api.SINGLE_DIGEST, "image", "amd64"),
    }
    assert check_nodes(neo4j_session, "ImageManifestList", ["digest"]) == {
        (api.INDEX_DIGEST,),
    }
    assert check_rels(
        neo4j_session,
        "DockerHubImage",
        "digest",
        "DockerHubImage",
        "digest",
        "CONTAINS_IMAGE",
    ) == {
        (api.INDEX_DIGEST, api.AMD64_DIGEST),
        (api.INDEX_DIGEST, api.ARM64_DIGEST),
    }

    tokens = neo4j_session.run(
        "MATCH (t:DockerHubOrgAccessToken) RETURN t.name AS name, t.is_active AS active, t.scopes AS scopes",
    ).data()
    assert sorted(tokens, key=lambda t: t["name"]) == [
        {
            "name": "ci-push",
            "active": True,
            "scopes": ["scope-image-push", "scope-member-read"],
        },
        {"name": "pull-everything", "active": False, "scopes": ["scope-image-pull"]},
    ]
    assert check_rels(
        neo4j_session,
        "DockerHubOrgAccessToken",
        "name",
        "DockerHubRepository",
        "id",
        "CAN_ACCESS",
    ) == {
        ("ci-push", BACKEND),
        ("pull-everything", BACKEND),
        ("pull-everything", SECRETS),
    }

    for label in (
        "DockerHubTeam",
        "DockerHubUser",
        "DockerHubRepository",
        "DockerHubRepositoryTag",
        "DockerHubImage",
        "DockerHubOrgAccessToken",
    ):
        count = neo4j_session.run(
            f"MATCH (n:{label}) WHERE NOT (:DockerHubOrganization {{id: $org_id}})-[:RESOURCE]->(n) RETURN count(n) AS c",
            org_id=api.ORG_ID,
        ).single()["c"]
        assert count == 0, label


def test_sync_dockerhub_removes_stale_data_and_keeps_tokens_when_denied(
    neo4j_session,
):
    # Arrange
    neo4j_session.run("MATCH (n) DETACH DELETE n")
    _sync(neo4j_session, api.responses(), TEST_UPDATE_TAG)
    paths = api.responses()
    paths[f"/v2/namespaces/{api.ORG_NAME}/repositories"] = {
        **api.REPOSITORIES,
        "count": 1,
        "results": api.REPOSITORIES["results"][:1],
    }
    paths[f"/v2/orgs/{api.ORG_NAME}/members"] = {
        **api.MEMBERS_PAGE_1,
        "next": None,
    }
    del paths[f"/v2/orgs/{api.ORG_NAME}/access-tokens"]

    # Act
    _sync(neo4j_session, paths, TEST_UPDATE_TAG + 1)

    # Assert
    assert check_nodes(neo4j_session, "DockerHubRepository", ["id"]) == {(BACKEND,)}
    assert check_nodes(neo4j_session, "DockerHubRepositoryTag", ["id"]) == {
        (f"{BACKEND}:1.2.0",),
        (f"{BACKEND}:latest",),
    }
    assert (api.SINGLE_DIGEST,) not in check_nodes(
        neo4j_session,
        "DockerHubImage",
        ["digest"],
    )
    assert check_nodes(neo4j_session, "DockerHubUser", ["username"]) == {
        ("mburns",),
        ("hsimpson",),
    }
    assert check_nodes(neo4j_session, "DockerHubOrgAccessToken", ["name"]) == {
        ("ci-push",),
        ("pull-everything",),
    }
