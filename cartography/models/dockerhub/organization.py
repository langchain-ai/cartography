from dataclasses import dataclass

from cartography.models.core.common import PropertyRef
from cartography.models.core.nodes import CartographyNodeProperties
from cartography.models.core.nodes import CartographyNodeSchema
from cartography.models.core.nodes import ExtraNodeLabels
from cartography.models.ontology.labels import TENANT


@dataclass(frozen=True)
class DockerHubOrganizationNodeProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef("id", description="Docker Hub organization ID.")
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)
    name: PropertyRef = PropertyRef(
        "name",
        extra_index=True,
        description="Organization name, which is also its namespace on Docker Hub.",
    )
    full_name: PropertyRef = PropertyRef(
        "full_name",
        description="Display name of the organization.",
    )
    company: PropertyRef = PropertyRef(
        "company",
        description="Company name set on the organization profile.",
    )
    badge: PropertyRef = PropertyRef(
        "badge",
        description="Docker Hub program badge, such as `open_source` for the Docker-Sponsored Open Source program or `verified_publisher`.",
    )
    is_active: PropertyRef = PropertyRef(
        "is_active",
        description="Whether the organization is active.",
    )
    date_joined: PropertyRef = PropertyRef(
        "date_joined",
        description="Timestamp when the organization was created.",
    )
    restricted_images_enabled: PropertyRef = PropertyRef(
        "restricted_images_enabled",
        description="Whether Image Access Management restricts which Docker Hub images members can pull. Null when the plan or the credential can't read the setting.",
    )
    restricted_images_allow_official_images: PropertyRef = PropertyRef(
        "restricted_images_allow_official_images",
        description="Whether Image Access Management allows Docker Official Images. Null when unavailable.",
    )
    restricted_images_allow_verified_publishers: PropertyRef = PropertyRef(
        "restricted_images_allow_verified_publishers",
        description="Whether Image Access Management allows Docker Verified Publisher images. Null when unavailable.",
    )
    registry_access_management_enabled: PropertyRef = PropertyRef(
        "registry_access_management_enabled",
        description="Whether Registry Access Management restricts which registries members can reach from Docker Desktop. Null when unavailable.",
    )
    registry_access_management_allowed_registries: PropertyRef = PropertyRef(
        "registry_access_management_allowed_registries",
        description="Registries that Registry Access Management allows, by standard registry ID or custom registry address. Null when unavailable.",
    )
    disable_public_repositories: PropertyRef = PropertyRef(
        "disable_public_repositories",
        description="Whether members are prevented from creating public repositories in the namespace. Null when unavailable.",
    )
    disable_push_member_namespaces: PropertyRef = PropertyRef(
        "disable_push_member_namespaces",
        description="Whether members are prevented from pushing to their personal namespaces. Null when unavailable.",
    )
    repository_allowlist_enabled: PropertyRef = PropertyRef(
        "repository_allowlist_enabled",
        description="Whether the namespace limits public repositories to an allowlist. Null when unavailable.",
    )
    default_repo_visibility: PropertyRef = PropertyRef(
        "default_repo_visibility",
        description="Default visibility of new repositories, such as `public` or `private`. Null when unavailable.",
    )


@dataclass(frozen=True)
class DockerHubOrganizationSchema(CartographyNodeSchema):
    """A Docker Hub organization and its organization-wide access settings.

    Docker Hub doesn't expose single sign-on configuration through its API, so
    SSO connections and enforcement aren't ingested.
    """

    label: str = "DockerHubOrganization"
    properties: DockerHubOrganizationNodeProperties = (
        DockerHubOrganizationNodeProperties()
    )
    extra_node_labels: ExtraNodeLabels = ExtraNodeLabels([TENANT])
