from typing import Any

import neo4j

from cartography.client.core.tx import load
from cartography.graph.job import GraphJob
from cartography.intel.dockerhub.util import DockerHubClient
from cartography.models.dockerhub.team import DockerHubTeamSchema
from cartography.util import timeit


@timeit
def sync(
    neo4j_session: neo4j.Session,
    client: DockerHubClient,
    org_id: str,
    org_name: str,
    update_tag: int,
    common_job_parameters: dict[str, Any],
) -> list[dict[str, Any]]:
    raw_teams = get(client, org_name)
    teams = transform(raw_teams)
    load_teams(neo4j_session, teams, org_id, update_tag)
    cleanup(neo4j_session, common_job_parameters)
    return teams


@timeit
def get(client: DockerHubClient, org_name: str) -> list[dict[str, Any]]:
    return client.get_paginated(f"/v2/orgs/{org_name}/groups")


def transform(raw_teams: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "id": str(team["id"]),
            "uuid": team.get("uuid"),
            "name": team["name"],
            "description": team.get("description") or None,
            "member_count": team.get("member_count"),
            "role": team.get("role"),
        }
        for team in raw_teams
    ]


def load_teams(
    neo4j_session: neo4j.Session,
    teams: list[dict[str, Any]],
    org_id: str,
    update_tag: int,
) -> None:
    load(
        neo4j_session,
        DockerHubTeamSchema(),
        teams,
        lastupdated=update_tag,
        ORG_ID=org_id,
    )


def cleanup(
    neo4j_session: neo4j.Session,
    common_job_parameters: dict[str, Any],
) -> None:
    GraphJob.from_node_schema(DockerHubTeamSchema(), common_job_parameters).run(
        neo4j_session,
    )
