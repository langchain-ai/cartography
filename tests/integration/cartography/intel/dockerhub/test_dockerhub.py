import json
from typing import Any
from unittest.mock import patch

import pytest
import requests

import cartography.intel.dockerhub
from cartography.config import Config
from cartography.intel.dockerhub.util import DockerHubPaginationError
from tests.data.dockerhub import api
from tests.integration.util import check_nodes
from tests.integration.util import check_rels

TEST_UPDATE_TAG = 123456789
BASE_URL = "https://hub.docker.com"
BACKEND = f"{api.ORG_NAME}/plant-backend"
SECRETS = f"{api.ORG_NAME}/plant-secrets"
OTHER_BACKEND = f"{api.SECOND_ORG_NAME}/plant-backend"
OTHER_SECRETS = f"{api.SECOND_ORG_NAME}/plant-secrets"
MBURNS_ID = "0ab70deb065a43fcacd55d48caa945d8"


def _response(url: str, status_code: int, payload: Any) -> requests.Response:
    response = requests.Response()
    response.status_code = status_code
    response.url = url
    response._content = json.dumps(payload).encode()
    return response


class FakeDockerHubSession:
    """Serves canned Docker Hub API responses, raises the given errors, and answers a JSON 404 for any other path."""

    def __init__(
        self,
        paths: dict[str, Any],
        errors: dict[str, Exception] | None = None,
    ) -> None:
        self.headers: dict[str, str] = {}
        self.paths = paths
        self.errors = errors or {}

    def post(self, url: str, json: dict[str, str], timeout: Any) -> requests.Response:
        return _response(url, 200, {"access_token": "bearer-token"})

    def get(
        self,
        url: str,
        params: dict[str, Any] | None,
        timeout: Any,
    ) -> requests.Response:
        path = url.removeprefix(BASE_URL)
        error = self.errors.get(url, self.errors.get(path))
        if error is not None:
            raise error
        payload = self.paths.get(url, self.paths.get(path))
        if payload is None:
            return _response(url, 404, {"message": "not found"})
        return _response(url, 200, payload)


def _sync(
    neo4j_session,
    paths: dict[str, Any],
    update_tag: int,
    org_name: str = api.ORG_NAME,
    errors: dict[str, Exception] | None = None,
) -> None:
    config = Config(
        neo4j_uri="bolt://localhost:7687",
        update_tag=update_tag,
        dockerhub_org=org_name,
        dockerhub_token="dckr_oat_fake",
    )
    with patch(
        "cartography.intel.dockerhub.util.requests.Session",
        return_value=FakeDockerHubSession(paths, errors),
    ):
        cartography.intel.dockerhub.start_dockerhub_ingestion(neo4j_session, config)


def _second_org_responses() -> dict[str, Any]:
    return api.responses(api.SECOND_ORG_NAME, api.SECOND_ORG_ID, 100, "b-")


def _sync_both_orgs(neo4j_session, update_tag: int) -> None:
    _sync(neo4j_session, api.responses(), update_tag)
    _sync(neo4j_session, _second_org_responses(), update_tag, api.SECOND_ORG_NAME)


ORG_IDS = {api.ORG_NAME: api.ORG_ID, api.SECOND_ORG_NAME: api.SECOND_ORG_ID}


def _image_id(org_name: str, digest: str) -> str:
    return f"{ORG_IDS[org_name]}/{digest}"


def _user_id(org_name: str, user_id: str) -> str:
    return f"{ORG_IDS[org_name]}/{user_id}"


def _can_access(neo4j_session) -> set[tuple[str, str]]:
    return check_rels(
        neo4j_session,
        "DockerHubOrgAccessToken",
        "id",
        "DockerHubRepository",
        "id",
        "CAN_ACCESS",
    )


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
        ["id", "username", "email", "role", "is_guest"],
    ) == {
        (
            _user_id(api.ORG_NAME, MBURNS_ID),
            "mburns",
            "mburns@springfield.example",
            "Owner",
            False,
        ),
        (
            _user_id(api.ORG_NAME, "1bc81efc176b54adbde66e59dbb056e9"),
            "hsimpson",
            "hsimpson@springfield.example",
            "Member",
            False,
        ),
        (
            _user_id(api.ORG_NAME, "2cd92f0d287c65bece77f6fa0cc167fa"),
            "lsimpson",
            "lisa@contractor.example",
            "Member",
            True,
        ),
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
        "id",
        "IMAGE",
    ) == {
        (f"{BACKEND}:1.2.0", _image_id(api.ORG_NAME, api.INDEX_DIGEST)),
        (f"{BACKEND}:latest", _image_id(api.ORG_NAME, api.INDEX_DIGEST)),
        (f"{SECRETS}:v1", _image_id(api.ORG_NAME, api.SINGLE_DIGEST)),
    }

    assert check_nodes(
        neo4j_session,
        "DockerHubImage",
        ["id", "type", "architecture"],
    ) == {
        (_image_id(api.ORG_NAME, api.INDEX_DIGEST), "manifest_list", None),
        (_image_id(api.ORG_NAME, api.AMD64_DIGEST), "image", "amd64"),
        (_image_id(api.ORG_NAME, api.ARM64_DIGEST), "image", "arm64"),
        (_image_id(api.ORG_NAME, api.SINGLE_DIGEST), "image", "amd64"),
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


def test_sync_dockerhub_removes_stale_data_and_keeps_tokens_and_edges_when_denied(
    neo4j_session,
):
    # Arrange
    neo4j_session.run("MATCH (n) DETACH DELETE n")
    _sync(neo4j_session, api.responses(), TEST_UPDATE_TAG)
    edges_before = _can_access(neo4j_session)
    paths = api.responses()
    paths[f"/v2/orgs/{api.ORG_NAME}/members"] = {
        **api.MEMBERS_PAGE_1,
        "count": 2,
        "next": None,
    }
    del paths[f"/v2/orgs/{api.ORG_NAME}/access-tokens"]

    # Act
    _sync(neo4j_session, paths, TEST_UPDATE_TAG + 1)

    # Assert
    assert check_nodes(neo4j_session, "DockerHubUser", ["username"]) == {
        ("mburns",),
        ("hsimpson",),
    }
    assert check_nodes(neo4j_session, "DockerHubOrgAccessToken", ["name"]) == {
        ("ci-push",),
        ("pull-everything",),
    }
    assert edges_before
    assert _can_access(neo4j_session) == edges_before


def test_denied_token_listing_keeps_edges_to_kept_repositories_and_drops_edges_to_removed_ones(
    neo4j_session,
):
    # Arrange
    neo4j_session.run("MATCH (n) DETACH DELETE n")
    ci_push = "a7a5ef25-8889-43a0-8cc7-f2a94268e861"
    pull_everything = "b8b6f036-9990-54b1-9dd8-03ba5379f972"
    _sync(neo4j_session, api.responses(), TEST_UPDATE_TAG)
    assert _can_access(neo4j_session) == {
        (ci_push, BACKEND),
        (pull_everything, BACKEND),
        (pull_everything, SECRETS),
    }
    without_secrets = api.responses()
    without_secrets[f"/v2/namespaces/{api.ORG_NAME}/repositories"] = {
        **api.REPOSITORIES,
        "count": 1,
        "results": api.REPOSITORIES["results"][:1],
    }
    denied = dict(without_secrets)
    del denied[f"/v2/orgs/{api.ORG_NAME}/access-tokens"]

    # Act
    _sync(neo4j_session, denied, TEST_UPDATE_TAG + 1)

    # Assert
    assert check_nodes(neo4j_session, "DockerHubRepository", ["id"]) == {(BACKEND,)}
    assert check_nodes(
        neo4j_session,
        "DockerHubOrgAccessToken",
        ["id", "lastupdated"],
    ) == {(ci_push, TEST_UPDATE_TAG), (pull_everything, TEST_UPDATE_TAG)}
    edges = neo4j_session.run(
        "MATCH (t:DockerHubOrgAccessToken)-[r:CAN_ACCESS]->(repo:DockerHubRepository) "
        "RETURN t.id AS token, repo.id AS repo, r.lastupdated AS lastupdated",
    ).data()
    assert {(e["token"], e["repo"], e["lastupdated"]) for e in edges} == {
        (ci_push, BACKEND, TEST_UPDATE_TAG),
        (pull_everything, BACKEND, TEST_UPDATE_TAG),
    }

    # Act
    _sync(neo4j_session, without_secrets, TEST_UPDATE_TAG + 2)

    # Assert
    edges = neo4j_session.run(
        "MATCH (t:DockerHubOrgAccessToken)-[r:CAN_ACCESS]->(repo:DockerHubRepository) "
        "RETURN t.id AS token, repo.id AS repo, r.lastupdated AS lastupdated",
    ).data()
    assert {(e["token"], e["repo"], e["lastupdated"]) for e in edges} == {
        (ci_push, BACKEND, TEST_UPDATE_TAG + 2),
        (pull_everything, BACKEND, TEST_UPDATE_TAG + 2),
    }


def test_resyncing_one_org_never_removes_the_other_orgs_shared_users_or_images(
    neo4j_session,
):
    # Arrange
    neo4j_session.run("MATCH (n) DETACH DELETE n")
    _sync_both_orgs(neo4j_session, TEST_UPDATE_TAG)
    paths = api.responses()
    paths[f"/v2/namespaces/{api.ORG_NAME}/repositories"] = {
        **api.REPOSITORIES,
        "count": 1,
        "results": api.REPOSITORIES["results"][:1],
    }
    paths[f"/v2/orgs/{api.ORG_NAME}/members"] = {
        **api.MEMBERS_PAGE_1,
        "count": 1,
        "next": None,
        "results": api.MEMBERS_PAGE_1["results"][1:],
    }

    # Act
    _sync(neo4j_session, paths, TEST_UPDATE_TAG + 1)

    # Assert
    users = check_nodes(
        neo4j_session,
        "DockerHubUser",
        ["id", "user_id", "email", "role", "lastupdated"],
    )
    assert {u for u in users if u[1] == MBURNS_ID} == {
        (
            _user_id(api.SECOND_ORG_NAME, MBURNS_ID),
            MBURNS_ID,
            "mburns@shelbyville.example",
            "Owner",
            TEST_UPDATE_TAG,
        ),
    }
    assert (
        _user_id(api.ORG_NAME, "1bc81efc176b54adbde66e59dbb056e9"),
        "1bc81efc176b54adbde66e59dbb056e9",
        "hsimpson@springfield.example",
        "Member",
        TEST_UPDATE_TAG + 1,
    ) in users
    assert check_rels(
        neo4j_session,
        "DockerHubUser",
        "id",
        "DockerHubTeam",
        "id",
        "MEMBER_OF",
    ) >= {
        (_user_id(api.SECOND_ORG_NAME, MBURNS_ID), "110"),
        (_user_id(api.SECOND_ORG_NAME, MBURNS_ID), "111"),
    }
    images = check_nodes(neo4j_session, "DockerHubImage", ["id"])
    assert (_image_id(api.ORG_NAME, api.SINGLE_DIGEST),) not in images
    assert (_image_id(api.SECOND_ORG_NAME, api.SINGLE_DIGEST),) in images
    assert check_nodes(neo4j_session, "DockerHubRepository", ["id"]) == {
        (BACKEND,),
        (OTHER_BACKEND,),
        (OTHER_SECRETS,),
    }
    assert ("b-b8b6f036-9990-54b1-9dd8-03ba5379f972", OTHER_SECRETS) in _can_access(
        neo4j_session,
    )


@pytest.mark.parametrize(
    "errors, paths_override, expected_error",
    [
        (
            {
                f"/v2/namespaces/{api.ORG_NAME}/repositories/plant-secrets/tags": requests.exceptions.ReadTimeout(
                    "read timed out",
                ),
            },
            {},
            requests.exceptions.ReadTimeout,
        ),
        (
            {},
            {
                f"/v2/namespaces/{api.ORG_NAME}/repositories": {
                    **api.REPOSITORIES,
                    "results": api.REPOSITORIES["results"][:1],
                    "next": f"https://evil.example/v2/namespaces/{api.ORG_NAME}/repositories?page=2",
                },
            },
            DockerHubPaginationError,
        ),
        (
            {},
            {
                f"/v2/namespaces/{api.ORG_NAME}/repositories/plant-backend/tags": {
                    **api.BACKEND_TAGS,
                    "results": api.BACKEND_TAGS["results"][:1],
                },
            },
            DockerHubPaginationError,
        ),
    ],
    ids=["tags-timeout", "repositories-foreign-next-link", "tags-short-count"],
)
def test_failed_resync_keeps_previous_data_and_edges_for_both_orgs(
    neo4j_session,
    errors,
    paths_override,
    expected_error,
):
    # Arrange
    neo4j_session.run("MATCH (n) DETACH DELETE n")
    _sync_both_orgs(neo4j_session, TEST_UPDATE_TAG)
    snapshot_labels = (
        "DockerHubRepository",
        "DockerHubRepositoryTag",
        "DockerHubImage",
        "DockerHubOrgAccessToken",
    )
    before = {
        label: check_nodes(neo4j_session, label, ["id"]) for label in snapshot_labels
    }
    edges_before = _can_access(neo4j_session)
    grants_before = check_rels(
        neo4j_session,
        "DockerHubTeam",
        "id",
        "DockerHubRepository",
        "id",
        "ADMIN",
    )
    paths = api.responses()
    paths.update(paths_override)

    # Act and assert
    with pytest.raises(expected_error):
        _sync(neo4j_session, paths, TEST_UPDATE_TAG + 1, errors=errors)

    # Assert
    for label in snapshot_labels:
        assert check_nodes(neo4j_session, label, ["id"]) == before[label], label
    assert len(edges_before) == 6
    assert _can_access(neo4j_session) == edges_before
    assert (
        check_rels(
            neo4j_session,
            "DockerHubTeam",
            "id",
            "DockerHubRepository",
            "id",
            "ADMIN",
        )
        == grants_before
    )


def test_workloads_link_only_to_the_docker_hub_repository_their_image_names(
    neo4j_session,
):
    # Arrange
    neo4j_session.run("MATCH (n) DETACH DELETE n")
    workloads = [
        ("k8s-hub", "Container", f"{api.ORG_NAME}/plant-backend:1.2.0"),
        ("k8s-hub-qualified", "Container", f"docker.io/{BACKEND}@{api.INDEX_DIGEST}"),
        ("k8s-other-org", "Container", f"{api.SECOND_ORG_NAME}/plant-backend:latest"),
        (
            "ecs-ecr-decoy",
            "Container",
            f"123456789012.dkr.ecr.us-east-1.amazonaws.com/{BACKEND}:1.2.0",
        ),
        ("cloudrun-ghcr-decoy", "Container", f"ghcr.io/{BACKEND}:1.2.0"),
        ("k8s-unrelated-repo", "Container", f"{api.ORG_NAME}/other:1.2.0"),
        ("aci-function-hub", "Function", f"DOCKER|{BACKEND}:latest"),
    ]
    for workload_id, label, image in workloads:
        neo4j_session.run(
            f"CREATE (:{label} {{id: $id, _ont_image: $image, _ont_image_digest: $digest}})",
            id=workload_id,
            image=image,
            digest=api.INDEX_DIGEST,
        )

    # Act
    _sync_both_orgs(neo4j_session, TEST_UPDATE_TAG)

    # Assert
    links = {
        (row["workload"], row["image"])
        for row in neo4j_session.run(
            "MATCH (w)-[:HAS_IMAGE]->(i:DockerHubImage) RETURN w.id AS workload, i.id AS image",
        )
    }
    assert links == {
        ("k8s-hub", _image_id(api.ORG_NAME, api.INDEX_DIGEST)),
        ("k8s-hub-qualified", _image_id(api.ORG_NAME, api.INDEX_DIGEST)),
        ("aci-function-hub", _image_id(api.ORG_NAME, api.INDEX_DIGEST)),
        ("k8s-other-org", _image_id(api.SECOND_ORG_NAME, api.INDEX_DIGEST)),
    }

    # Arrange
    neo4j_session.run(
        "MATCH (w:Container {id: 'k8s-hub'}) SET w._ont_image = $image",
        image=f"ghcr.io/{BACKEND}:1.2.0",
    )

    # Act
    _sync(neo4j_session, api.responses(), TEST_UPDATE_TAG + 1)

    # Assert
    workloads_linked = {
        row["workload"]
        for row in neo4j_session.run(
            "MATCH (w)-[:HAS_IMAGE]->(:DockerHubImage) RETURN w.id AS workload",
        )
    }
    assert workloads_linked == {
        "k8s-hub-qualified",
        "aci-function-hub",
        "k8s-other-org",
    }
