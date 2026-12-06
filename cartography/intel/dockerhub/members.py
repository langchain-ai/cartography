from collections.abc import Iterable
from collections.abc import Iterator
from typing import Any

import neo4j

from cartography.client.core.tx import load
from cartography.graph.job import GraphJob
from cartography.intel.dockerhub.util import DockerHubClient
from cartography.models.dockerhub.user import DockerHubUserSchema
from cartography.util import timeit


@timeit
def sync(
    neo4j_session: neo4j.Session,
    client: DockerHubClient,
    org_id: str,
    org_name: str,
    update_tag: int,
    common_job_parameters: dict[str, Any],
    teams: list[dict[str, Any]],
) -> None:
    team_memberships = get_team_memberships(client, org_name, teams)
    load_members(
        neo4j_session,
        (
            member
            for page in get(client, org_name)
            for member in transform(page, team_memberships, org_id)
        ),
        org_id,
        update_tag,
    )
    cleanup(neo4j_session, common_job_parameters)


def get(client: DockerHubClient, org_name: str) -> Iterator[list[dict[str, Any]]]:
    return client.iter_pages(f"/v2/orgs/{org_name}/members")


def member_node_id(org_id: str, user_id: str) -> str:
    return f"{org_id}/{user_id}"


@timeit
def get_team_memberships(
    client: DockerHubClient,
    org_name: str,
    teams: list[dict[str, Any]],
) -> dict[str, list[str]]:
    """Map each member's username to the IDs of the teams they belong to."""
    memberships: dict[str, list[str]] = {}
    for team in teams:
        for page in client.iter_pages(
            f"/v2/orgs/{org_name}/groups/{team['name']}/members",
        ):
            for member in page:
                memberships.setdefault(member["username"], []).append(team["id"])
    return memberships


def transform(
    raw_members: list[dict[str, Any]],
    team_memberships: dict[str, list[str]],
    org_id: str,
) -> list[dict[str, Any]]:
    return [
        {
            "id": member_node_id(org_id, member["id"]),
            "user_id": member["id"],
            "username": member["username"],
            "email": member.get("email") or member.get("primary_email") or None,
            "full_name": member.get("full_name") or None,
            "role": member.get("role"),
            "is_guest": member.get("is_guest"),
            "type": member.get("type"),
            "date_joined": member.get("date_joined"),
            "last_logged_in_at": member.get("last_logged_in_at"),
            "last_seen_at": member.get("last_seen_at"),
            "company": member.get("company") or None,
            "team_ids": team_memberships.get(member["username"], []),
        }
        for member in raw_members
    ]


@timeit
def load_members(
    neo4j_session: neo4j.Session,
    members: Iterable[dict[str, Any]],
    org_id: str,
    update_tag: int,
) -> None:
    load(
        neo4j_session,
        DockerHubUserSchema(),
        members,
        lastupdated=update_tag,
        ORG_ID=org_id,
    )


def cleanup(
    neo4j_session: neo4j.Session,
    common_job_parameters: dict[str, Any],
) -> None:
    GraphJob.from_node_schema(DockerHubUserSchema(), common_job_parameters).run(
        neo4j_session,
    )
