from dataclasses import dataclass

from cartography.models.core.common import PropertyRef
from cartography.models.core.nodes import CartographyNodeProperties
from cartography.models.core.nodes import CartographyNodeSchema
from cartography.models.core.nodes import ExtraNodeLabels
from cartography.models.core.relationships import CartographyRelProperties
from cartography.models.core.relationships import CartographyRelSchema
from cartography.models.core.relationships import LinkDirection
from cartography.models.core.relationships import make_target_node_matcher
from cartography.models.core.relationships import OtherRelationships
from cartography.models.core.relationships import TargetNodeMatcher
from cartography.models.ontology.labels import CONTAINER_REGISTRY


@dataclass(frozen=True)
class DockerHubRepositoryNodeProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef(
        "id",
        description="Repository path in the form `<namespace>/<name>`.",
    )
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)
    name: PropertyRef = PropertyRef(
        "name",
        extra_index=True,
        description="Repository name.",
    )
    namespace: PropertyRef = PropertyRef(
        "namespace",
        description="Namespace (organization name) that owns the repository.",
    )
    uri: PropertyRef = PropertyRef(
        "uri",
        extra_index=True,
        description="Pull reference without a tag, such as `docker.io/<namespace>/<name>`.",
    )
    description: PropertyRef = PropertyRef(
        "description",
        description="Short repository description.",
    )
    is_private: PropertyRef = PropertyRef(
        "is_private",
        extra_index=True,
        description="Whether the repository is private.",
    )
    repository_type: PropertyRef = PropertyRef(
        "repository_type",
        description="Repository content type, such as `image`.",
    )
    status_description: PropertyRef = PropertyRef(
        "status_description",
        description="Repository status, such as `active`.",
    )
    star_count: PropertyRef = PropertyRef(
        "star_count",
        description="Number of stars.",
    )
    pull_count: PropertyRef = PropertyRef(
        "pull_count",
        description="Total number of pulls.",
    )
    storage_size: PropertyRef = PropertyRef(
        "storage_size",
        description="Storage the repository uses, in bytes.",
    )
    date_registered: PropertyRef = PropertyRef(
        "date_registered",
        description="Timestamp when the repository was created.",
    )
    last_updated: PropertyRef = PropertyRef(
        "last_updated",
        description="Timestamp of the last push to the repository.",
    )
    last_modified: PropertyRef = PropertyRef(
        "last_modified",
        description="Timestamp when the repository's metadata last changed.",
    )


@dataclass(frozen=True)
class DockerHubRepositoryRelProperties(CartographyRelProperties):
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class DockerHubOrganizationToRepositoryRel(CartographyRelSchema):
    """The organization owns the repository."""

    target_node_label: str = "DockerHubOrganization"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("ORG_ID", set_in_kwargs=True)},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "RESOURCE"
    properties: DockerHubRepositoryRelProperties = DockerHubRepositoryRelProperties()


@dataclass(frozen=True)
class DockerHubTeamReadRepositoryRel(CartographyRelSchema):
    """The team has read permission on the repository: it can view and pull."""

    target_node_label: str = "DockerHubTeam"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("read_team_ids", one_to_many=True)},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "READ"
    properties: DockerHubRepositoryRelProperties = DockerHubRepositoryRelProperties()


@dataclass(frozen=True)
class DockerHubTeamWriteRepositoryRel(CartographyRelSchema):
    """The team has read and write permission on the repository: it can also push."""

    target_node_label: str = "DockerHubTeam"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("write_team_ids", one_to_many=True)},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "WRITE"
    properties: DockerHubRepositoryRelProperties = DockerHubRepositoryRelProperties()


@dataclass(frozen=True)
class DockerHubTeamAdminRepositoryRel(CartographyRelSchema):
    """The team has admin permission on the repository: it can also change its settings and delete it."""

    target_node_label: str = "DockerHubTeam"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("admin_team_ids", one_to_many=True)},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "ADMIN"
    properties: DockerHubRepositoryRelProperties = DockerHubRepositoryRelProperties()


@dataclass(frozen=True)
class DockerHubRepositorySchema(CartographyNodeSchema):
    """An image repository in a Docker Hub organization's namespace."""

    label: str = "DockerHubRepository"
    properties: DockerHubRepositoryNodeProperties = DockerHubRepositoryNodeProperties()
    extra_node_labels: ExtraNodeLabels = ExtraNodeLabels([CONTAINER_REGISTRY])
    sub_resource_relationship: DockerHubOrganizationToRepositoryRel = (
        DockerHubOrganizationToRepositoryRel()
    )
    other_relationships: OtherRelationships = OtherRelationships(
        [
            DockerHubTeamReadRepositoryRel(),
            DockerHubTeamWriteRepositoryRel(),
            DockerHubTeamAdminRepositoryRel(),
        ],
    )
