from typing import Any

import neo4j

from cartography.client.core.tx import load_matchlinks
from cartography.graph.job import GraphJob
from cartography.intel.container_image import parse_image_uri
from cartography.intel.dockerhub.tags import image_node_id
from cartography.models.dockerhub.workload_image import (
    ContainerToDockerHubImageMatchLink,
)
from cartography.models.dockerhub.workload_image import (
    FunctionToDockerHubImageMatchLink,
)
from cartography.util import timeit

DOCKER_HUB_HOSTS = {
    "docker.io",
    "index.docker.io",
    "registry-1.docker.io",
    "registry.hub.docker.com",
}

_SUB_RESOURCE_LABEL = "DockerHubOrganization"


@timeit
def sync(
    neo4j_session: neo4j.Session,
    org_id: str,
    org_name: str,
    update_tag: int,
    repo_digests: dict[str, set[str]],
) -> None:
    workloads = get_workloads(neo4j_session, repo_digests)
    container_links, function_links = transform(workloads, repo_digests, org_name)
    for schema, links in (
        (ContainerToDockerHubImageMatchLink(), container_links),
        (FunctionToDockerHubImageMatchLink(), function_links),
    ):
        load_matchlinks(
            neo4j_session,
            schema,
            links,
            lastupdated=update_tag,
            _sub_resource_label=_SUB_RESOURCE_LABEL,
            _sub_resource_id=org_id,
        )
        GraphJob.from_matchlink(
            schema,
            _SUB_RESOURCE_LABEL,
            org_id,
            update_tag,
        ).run(neo4j_session)


@timeit
def get_workloads(
    neo4j_session: neo4j.Session,
    repo_digests: dict[str, set[str]],
) -> list[dict[str, Any]]:
    """Read the containers and functions whose image digest one of the repositories holds."""
    digests = sorted(set().union(*repo_digests.values())) if repo_digests else []
    if not digests:
        return []
    return neo4j_session.run(
        """
        MATCH (w)
        WHERE (w:Container OR w:Function) AND w._ont_image_digest IN $digests
        RETURN w.id AS id, w._ont_image AS image, w._ont_image_digest AS digest,
               w:Container AS is_container
        """,
        digests=digests,
    ).data()


def docker_hub_repository(image: str | None) -> str | None:
    """Return `<namespace>/<name>` when an image reference points at Docker Hub, else None."""
    uri, _ = parse_image_uri(image)
    if not uri:
        return None
    parts = uri.split("@", 1)[0].split("/")
    if len(parts) > 1 and (
        "." in parts[0] or ":" in parts[0] or parts[0] == "localhost"
    ):
        if parts[0].lower() not in DOCKER_HUB_HOSTS:
            return None
        parts = parts[1:]
    if parts:
        parts[-1] = parts[-1].split(":", 1)[0]
    if not parts or not all(parts):
        return None
    if len(parts) == 1:
        parts = ["library", parts[0]]
    return "/".join(parts).lower()


def transform(
    workloads: list[dict[str, Any]],
    repo_digests: dict[str, set[str]],
    org_name: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    container_links: list[dict[str, Any]] = []
    function_links: list[dict[str, Any]] = []
    for workload in workloads:
        repo_id = docker_hub_repository(workload["image"])
        if repo_id is None or workload["digest"] not in repo_digests.get(
            repo_id, set()
        ):
            continue
        link = {
            "workload_id": workload["id"],
            "digest": workload["digest"],
            "image_id": image_node_id(org_name, workload["digest"]),
        }
        if workload["is_container"]:
            container_links.append(link)
        else:
            function_links.append(link)
    return container_links, function_links
