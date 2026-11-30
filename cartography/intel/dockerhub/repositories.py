from typing import Any

import neo4j
import requests

from cartography.client.core.tx import load
from cartography.graph.job import GraphJob
from cartography.intel.dockerhub.util import DockerHubClient
from cartography.models.dockerhub.repository import DockerHubRepositorySchema
from cartography.util import timeit

_PERMISSION_FIELDS = {
    "read": "read_team_ids",
    "write": "write_team_ids",
    "admin": "admin_team_ids",
}


@timeit
def sync(
    neo4j_session: neo4j.Session,
    client: DockerHubClient,
    org_id: str,
    org_name: str,
    update_tag: int,
    common_job_parameters: dict[str, Any],
    teams: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    raw_repos = get(client, org_name)
    permissions = get_team_permissions(client, raw_repos, teams)
    repos = transform(raw_repos, permissions)
    load_repositories(neo4j_session, repos, org_id, update_tag)
    cleanup(neo4j_session, common_job_parameters)
    return repos


@timeit
def get(client: DockerHubClient, org_name: str) -> list[dict[str, Any]]:
    return client.get_paginated(f"/v2/namespaces/{org_name}/repositories")


@timeit
def get_team_permissions(
    client: DockerHubClient,
    raw_repos: list[dict[str, Any]],
    teams: list[dict[str, Any]],
) -> dict[str, dict[str, str]]:
    """Map each repository path to the permission each team holds on it.

    Docker Hub has no documented endpoint that lists a repository's team
    grants, so this reads the grant of every team on every repository, the
    same way Docker's Terraform provider does. A 404 means no grant.
    """
    permissions: dict[str, dict[str, str]] = {}
    for repo in raw_repos:
        repo_id = _repo_id(repo)
        grants: dict[str, str] = {}
        for team in teams:
            try:
                grant = client.get(f"/v2/repositories/{repo_id}/groups/{team['id']}/")
            except requests.exceptions.HTTPError as e:
                if e.response is not None and e.response.status_code == 404:
                    continue
                raise
            grants[team["id"]] = grant["permission"]
        permissions[repo_id] = grants
    return permissions


def transform(
    raw_repos: list[dict[str, Any]],
    permissions: dict[str, dict[str, str]],
) -> list[dict[str, Any]]:
    repos: list[dict[str, Any]] = []
    for repo in raw_repos:
        repo_id = _repo_id(repo)
        grants = permissions.get(repo_id, {})
        transformed = {
            "id": repo_id,
            "name": repo["name"],
            "namespace": repo["namespace"],
            "uri": f"docker.io/{repo_id}",
            "description": repo.get("description") or None,
            "is_private": repo.get("is_private"),
            "repository_type": repo.get("repository_type"),
            "status_description": repo.get("status_description"),
            "star_count": repo.get("star_count"),
            "pull_count": repo.get("pull_count"),
            "storage_size": repo.get("storage_size"),
            "date_registered": repo.get("date_registered"),
            "last_updated": repo.get("last_updated"),
            "last_modified": repo.get("last_modified"),
        }
        for permission, field in _PERMISSION_FIELDS.items():
            transformed[field] = sorted(
                team_id for team_id, granted in grants.items() if granted == permission
            )
        repos.append(transformed)
    return repos


def _repo_id(repo: dict[str, Any]) -> str:
    return f"{repo['namespace']}/{repo['name']}"


def load_repositories(
    neo4j_session: neo4j.Session,
    repos: list[dict[str, Any]],
    org_id: str,
    update_tag: int,
) -> None:
    load(
        neo4j_session,
        DockerHubRepositorySchema(),
        repos,
        lastupdated=update_tag,
        ORG_ID=org_id,
    )


def cleanup(
    neo4j_session: neo4j.Session,
    common_job_parameters: dict[str, Any],
) -> None:
    GraphJob.from_node_schema(DockerHubRepositorySchema(), common_job_parameters).run(
        neo4j_session,
    )
