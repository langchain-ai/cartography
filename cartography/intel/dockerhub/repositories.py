import logging
from typing import Any

import neo4j
import requests

from cartography.client.core.tx import load
from cartography.graph.job import GraphJob
from cartography.intel.dockerhub.util import DockerHubClient
from cartography.intel.dockerhub.util import is_api_not_found
from cartography.models.dockerhub.repository import DockerHubRepositorySchema
from cartography.util import timeit

logger = logging.getLogger(__name__)

MAX_GRANT_LOOKUPS = 10000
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
    """Collect every repository, because grant lookups, tags, and token links all need the full list.

    `MAX_GRANT_LOOKUPS` bounds how many repositories a sync with teams accepts.
    """
    return client.get_paginated(f"/v2/namespaces/{org_name}/repositories")


class DockerHubGrantError(RuntimeError):
    """Raised when team grants can't be read reliably, so repositories aren't loaded or cleaned up."""


@timeit
def get_team_permissions(
    client: DockerHubClient,
    raw_repos: list[dict[str, Any]],
    teams: list[dict[str, Any]],
) -> dict[str, dict[str, str]]:
    """Map each repository path to the permission each team holds on it.

    Docker Hub has no documented endpoint that lists a repository's team
    grants, so this reads the grant of every team on every repository, the
    same way Docker's Terraform provider does. Only a JSON 404 from the API
    means no grant: any other error, an unexpected grant body, or more than
    `MAX_GRANT_LOOKUPS` lookups raises before repositories are loaded.
    """
    lookups = len(raw_repos) * len(teams)
    if lookups > MAX_GRANT_LOOKUPS:
        raise DockerHubGrantError(
            f"Reading team grants needs {lookups} lookups ({len(raw_repos)} repositories x {len(teams)} teams), over the limit of {MAX_GRANT_LOOKUPS}.",
        )
    permissions: dict[str, dict[str, str]] = {}
    for repo in raw_repos:
        repo_id = _repo_id(repo)
        grants: dict[str, str] = {}
        for team in teams:
            try:
                grant = client.get(f"/v2/repositories/{repo_id}/groups/{team['id']}/")
            except requests.exceptions.HTTPError as e:
                if is_api_not_found(e):
                    continue
                raise
            grants[team["id"]] = _validate_grant(grant, repo_id, team["id"])
        permissions[repo_id] = grants
    if lookups and not any(permissions.values()):
        logger.warning(
            "Docker Hub reported no team grants on any of %s repositories for %s teams. Check that the credential can read repository groups.",
            len(raw_repos),
            len(teams),
        )
    return permissions


def _validate_grant(grant: Any, repo_id: str, team_id: str) -> str:
    if (
        not isinstance(grant, dict)
        or str(grant.get("group_id")) != team_id
        or grant.get("permission") not in _PERMISSION_FIELDS
    ):
        raise DockerHubGrantError(
            f"Unexpected grant for team {team_id} on {repo_id}: {grant!r}.",
        )
    return grant["permission"]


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
