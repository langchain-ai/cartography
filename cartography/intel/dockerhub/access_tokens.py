import fnmatch
import logging
from typing import Any

import neo4j
import requests

from cartography.client.core.tx import load
from cartography.graph.job import GraphJob
from cartography.intel.dockerhub.util import DockerHubClient
from cartography.intel.dockerhub.util import is_access_denied
from cartography.models.dockerhub.access_token import DockerHubOrgAccessTokenSchema
from cartography.util import timeit

logger = logging.getLogger(__name__)

_ALL_PUBLIC_REPOSITORIES = "*/*/public"


@timeit
def sync(
    neo4j_session: neo4j.Session,
    client: DockerHubClient,
    org_id: str,
    org_name: str,
    update_tag: int,
    common_job_parameters: dict[str, Any],
    repos: list[dict[str, Any]],
) -> None:
    raw_tokens = get(client, org_name)
    if raw_tokens is None:
        return
    tokens = transform(raw_tokens, repos)
    load_access_tokens(neo4j_session, tokens, org_id, update_tag)
    cleanup(neo4j_session, common_job_parameters)


@timeit
def get(client: DockerHubClient, org_name: str) -> list[dict[str, Any]] | None:
    """Fetch every organization access token with its resources, or None when Docker Hub denies the listing."""
    try:
        summaries = client.get_paginated(f"/v2/orgs/{org_name}/access-tokens")
    except requests.exceptions.HTTPError as e:
        if not is_access_denied(e):
            raise
        logger.warning(
            "Skipping Docker Hub organization access tokens for %s: HTTP %s. Listing them needs a Docker Team or Business plan and an owner credential. Previously ingested tokens are kept.",
            org_name,
            e.response.status_code,
        )
        return None
    return [
        client.get(f"/v2/orgs/{org_name}/access-tokens/{summary['id']}")
        for summary in summaries
    ]


def transform(
    raw_tokens: list[dict[str, Any]],
    repos: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    repo_ids = [repo["id"] for repo in repos]
    tokens: list[dict[str, Any]] = []
    for token in raw_tokens:
        resources = token.get("resources") or []
        scopes: set[str] = set()
        accessible_repo_ids: set[str] = set()
        for resource in resources:
            scopes.update(resource.get("scopes") or [])
            path = resource["path"]
            if resource["type"] == "TYPE_REPO" and path != _ALL_PUBLIC_REPOSITORIES:
                accessible_repo_ids.update(fnmatch.filter(repo_ids, path))
        tokens.append(
            {
                "id": token["id"],
                "label": token["label"],
                "description": token.get("description") or None,
                "created_by": token.get("created_by"),
                "is_active": token.get("is_active"),
                "created_at": token.get("created_at"),
                "expires_at": token.get("expires_at"),
                "last_used_at": token.get("last_used_at"),
                "scopes": sorted(scopes),
                "resources": sorted(
                    f"{r['type']}:{r['path']}:{','.join(sorted(r.get('scopes') or []))}"
                    for r in resources
                ),
                "repository_ids": sorted(accessible_repo_ids),
            },
        )
    return tokens


def load_access_tokens(
    neo4j_session: neo4j.Session,
    tokens: list[dict[str, Any]],
    org_id: str,
    update_tag: int,
) -> None:
    load(
        neo4j_session,
        DockerHubOrgAccessTokenSchema(),
        tokens,
        lastupdated=update_tag,
        ORG_ID=org_id,
    )


def cleanup(
    neo4j_session: neo4j.Session,
    common_job_parameters: dict[str, Any],
) -> None:
    GraphJob.from_node_schema(
        DockerHubOrgAccessTokenSchema(),
        common_job_parameters,
    ).run(neo4j_session)
