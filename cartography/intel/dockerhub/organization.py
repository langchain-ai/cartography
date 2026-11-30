import logging
from typing import Any

import neo4j
import requests

from cartography.client.core.tx import load
from cartography.intel.dockerhub.util import DockerHubClient
from cartography.intel.dockerhub.util import is_access_denied
from cartography.models.dockerhub.organization import DockerHubOrganizationSchema
from cartography.util import timeit

logger = logging.getLogger(__name__)

_SETTINGS_PATHS = {
    "image_access_management": "/v2/orgs/{org}/settings",
    "registry_access_management": "/v2/orgs/{org}/settings/registry-access-management",
    "namespace": "/v2/namespaces/{org}/settings",
    "registry": "/v2/namespaces/{org}/registry-settings",
}


@timeit
def sync(
    neo4j_session: neo4j.Session,
    client: DockerHubClient,
    org_name: str,
    update_tag: int,
) -> dict[str, Any]:
    raw_org = get(client, org_name)
    settings = get_settings(client, org_name)
    org = transform(raw_org, settings)
    load_organization(neo4j_session, org, update_tag)
    return org


@timeit
def get(client: DockerHubClient, org_name: str) -> dict[str, Any]:
    return client.get(f"/v2/orgs/{org_name}")


@timeit
def get_settings(
    client: DockerHubClient,
    org_name: str,
) -> dict[str, dict[str, Any] | None]:
    """Fetch the organization's access settings, leaving out any that the plan or the credential can't read."""
    settings: dict[str, dict[str, Any] | None] = {}
    for name, path in _SETTINGS_PATHS.items():
        try:
            settings[name] = client.get(path.format(org=org_name))
        except requests.exceptions.HTTPError as e:
            if not is_access_denied(e):
                raise
            logger.warning(
                "Skipping Docker Hub %s settings for %s: HTTP %s. These settings need a Docker Business plan and an owner credential.",
                name,
                org_name,
                e.response.status_code,
            )
            settings[name] = None
    return settings


def transform(
    raw_org: dict[str, Any],
    settings: dict[str, dict[str, Any] | None],
) -> dict[str, Any]:
    image_access = (settings["image_access_management"] or {}).get(
        "restricted_images"
    ) or {}
    registry_access = settings["registry_access_management"] or {}
    namespace = settings["namespace"] or {}
    registry = settings["registry"] or {}
    allowed_registries = None
    if settings["registry_access_management"] is not None:
        allowed_registries = sorted(
            [
                r["id"]
                for r in registry_access.get("standard_registries") or []
                if r.get("allowed")
            ]
            + [
                r["address"]
                for r in registry_access.get("custom_registries") or []
                if r.get("allowed")
            ]
        )
    return {
        "id": raw_org["id"],
        "name": raw_org["orgname"],
        "full_name": raw_org.get("full_name") or None,
        "company": raw_org.get("company") or None,
        "badge": raw_org.get("badge") or None,
        "is_active": raw_org.get("is_active"),
        "date_joined": raw_org.get("date_joined"),
        "restricted_images_enabled": image_access.get("enabled"),
        "restricted_images_allow_official_images": image_access.get(
            "allow_official_images"
        ),
        "restricted_images_allow_verified_publishers": image_access.get(
            "allow_verified_publishers"
        ),
        "registry_access_management_enabled": registry_access.get("enabled"),
        "registry_access_management_allowed_registries": allowed_registries,
        "disable_public_repositories": namespace.get("disable_public_repositories"),
        "disable_push_member_namespaces": namespace.get(
            "disable_push_member_namespaces"
        ),
        "repository_allowlist_enabled": namespace.get("repository_allowlist_enabled"),
        "default_repo_visibility": registry.get("default_repo_visibility"),
    }


def load_organization(
    neo4j_session: neo4j.Session,
    org: dict[str, Any],
    update_tag: int,
) -> None:
    load(
        neo4j_session,
        DockerHubOrganizationSchema(),
        [org],
        lastupdated=update_tag,
    )
