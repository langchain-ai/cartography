from collections.abc import Iterator
from typing import Any

import neo4j

from cartography.client.core.tx import load
from cartography.graph.job import GraphJob
from cartography.intel.dockerhub.util import DockerHubClient
from cartography.models.dockerhub.image import DockerHubImageSchema
from cartography.models.dockerhub.tag import DockerHubRepositoryTagSchema
from cartography.util import timeit

MANIFEST_LIST_MEDIA_TYPES = {
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.oci.image.index.v1+json",
}


@timeit
def sync(
    neo4j_session: neo4j.Session,
    client: DockerHubClient,
    org_id: str,
    update_tag: int,
    common_job_parameters: dict[str, Any],
    repos: list[dict[str, Any]],
) -> dict[str, set[str]]:
    """Load tags and images one page at a time, and return the digests that each repository holds.

    Cleanup runs only after every page of every repository has loaded.
    """
    repo_digests: dict[str, set[str]] = {}
    for repo in repos:
        digests = repo_digests.setdefault(repo["id"], set())
        for page in get(client, repo):
            raw_tags = {repo["id"]: page}
            load_images(
                neo4j_session,
                transform_images(raw_tags, org_id),
                org_id,
                update_tag,
            )
            load_tags(
                neo4j_session,
                transform_tags(raw_tags, org_id),
                org_id,
                update_tag,
            )
            digests.update(repository_digests(raw_tags)[repo["id"]])
    cleanup(neo4j_session, common_job_parameters)
    return repo_digests


def image_node_id(org_id: str, digest: str) -> str:
    return f"{org_id}/{digest}"


def repository_digests(
    raw_tags: dict[str, list[dict[str, Any]]],
) -> dict[str, set[str]]:
    """Map each repository path to the manifest and platform image digests its tags point to."""
    digests: dict[str, set[str]] = {}
    for repo_id, tags in raw_tags.items():
        repo_digests = digests.setdefault(repo_id, set())
        for tag in tags:
            if tag.get("digest"):
                repo_digests.add(tag["digest"])
            repo_digests.update(image["digest"] for image in _platform_images(tag))
    return digests


def get(
    client: DockerHubClient,
    repo: dict[str, Any],
) -> Iterator[list[dict[str, Any]]]:
    return client.iter_pages(
        f"/v2/namespaces/{repo['namespace']}/repositories/{repo['name']}/tags",
    )


def _is_manifest_list(tag: dict[str, Any]) -> bool:
    return tag.get("media_type") in MANIFEST_LIST_MEDIA_TYPES


def _platform_images(tag: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the tag's platform images, without BuildKit attestation manifests or entries lacking a digest."""
    return [
        image
        for image in tag.get("images") or []
        if image.get("digest")
        and not (
            image.get("architecture") == "unknown" and image.get("os") == "unknown"
        )
    ]


def transform_images(
    raw_tags: dict[str, list[dict[str, Any]]],
    org_id: str,
) -> list[dict[str, Any]]:
    images: dict[str, dict[str, Any]] = {}
    for tags in raw_tags.values():
        for tag in tags:
            platform_images = _platform_images(tag)
            for image in platform_images:
                images[image["digest"]] = {
                    "digest": image["digest"],
                    "type": "image",
                    "media_type": None,
                    "architecture": image.get("architecture"),
                    "os": image.get("os"),
                    "variant": image.get("variant") or None,
                    "size": image.get("size"),
                    "status": image.get("status"),
                    "last_pushed": image.get("last_pushed"),
                    "last_pulled": image.get("last_pulled"),
                    "child_image_digests": None,
                }
            digest = tag.get("digest")
            if not digest:
                continue
            if _is_manifest_list(tag):
                manifest_list = images.setdefault(
                    digest,
                    {
                        "digest": digest,
                        "type": "manifest_list",
                        "media_type": tag["media_type"],
                        "architecture": None,
                        "os": None,
                        "variant": None,
                        "size": None,
                        "status": None,
                        "last_pushed": None,
                        "last_pulled": None,
                        "child_image_digests": [],
                    },
                )
                manifest_list["child_image_digests"] = sorted(
                    set(manifest_list["child_image_digests"] or [])
                    | {image["digest"] for image in platform_images},
                )
            elif digest in images:
                images[digest]["media_type"] = tag.get("media_type")
            else:
                images[digest] = {
                    "digest": digest,
                    "type": "image",
                    "media_type": tag.get("media_type"),
                    "architecture": None,
                    "os": None,
                    "variant": None,
                    "size": tag.get("full_size"),
                    "status": tag.get("tag_status"),
                    "last_pushed": tag.get("tag_last_pushed"),
                    "last_pulled": tag.get("tag_last_pulled"),
                    "child_image_digests": None,
                }
    for image in images.values():
        image["id"] = image_node_id(org_id, image["digest"])
        image["child_image_ids"] = (
            None
            if image["child_image_digests"] is None
            else [
                image_node_id(org_id, digest) for digest in image["child_image_digests"]
            ]
        )
    return sorted(
        images.values(),
        key=lambda image: image["type"] == "manifest_list",
    )


def transform_tags(
    raw_tags: dict[str, list[dict[str, Any]]],
    org_id: str,
) -> list[dict[str, Any]]:
    return [
        {
            "id": f"{repo_id}:{tag['name']}",
            "name": tag["name"],
            "repository_id": repo_id,
            "digest": tag.get("digest"),
            "image_id": (
                image_node_id(org_id, tag["digest"]) if tag.get("digest") else None
            ),
            "media_type": tag.get("media_type"),
            "tag_status": tag.get("tag_status"),
            "full_size": tag.get("full_size"),
            "last_updated": tag.get("last_updated"),
            "last_updater_username": tag.get("last_updater_username"),
            "tag_last_pushed": tag.get("tag_last_pushed"),
            "tag_last_pulled": tag.get("tag_last_pulled"),
        }
        for repo_id, tags in raw_tags.items()
        for tag in tags
    ]


@timeit
def load_images(
    neo4j_session: neo4j.Session,
    images: list[dict[str, Any]],
    org_id: str,
    update_tag: int,
) -> None:
    load(
        neo4j_session,
        DockerHubImageSchema(),
        images,
        lastupdated=update_tag,
        ORG_ID=org_id,
    )


@timeit
def load_tags(
    neo4j_session: neo4j.Session,
    tags: list[dict[str, Any]],
    org_id: str,
    update_tag: int,
) -> None:
    load(
        neo4j_session,
        DockerHubRepositoryTagSchema(),
        tags,
        lastupdated=update_tag,
        ORG_ID=org_id,
    )


def cleanup(
    neo4j_session: neo4j.Session,
    common_job_parameters: dict[str, Any],
) -> None:
    GraphJob.from_node_schema(
        DockerHubRepositoryTagSchema(),
        common_job_parameters,
    ).run(neo4j_session)
    GraphJob.from_node_schema(DockerHubImageSchema(), common_job_parameters).run(
        neo4j_session,
    )
