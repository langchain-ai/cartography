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
from cartography.models.ontology.labels import IMAGE_TAG


@dataclass(frozen=True)
class DockerHubRepositoryTagNodeProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef(
        "id",
        description="Tagged reference in the form `<namespace>/<repository>:<tag>`.",
    )
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)
    name: PropertyRef = PropertyRef(
        "name",
        extra_index=True,
        description="Tag name.",
    )
    repository_id: PropertyRef = PropertyRef(
        "repository_id",
        description="Path of the repository that holds the tag.",
    )
    digest: PropertyRef = PropertyRef(
        "digest",
        extra_index=True,
        description="Digest of the image or manifest list that the tag points to.",
    )
    media_type: PropertyRef = PropertyRef(
        "media_type",
        description="Media type of the manifest that the tag points to.",
    )
    tag_status: PropertyRef = PropertyRef(
        "tag_status",
        description="Docker Hub tag status: `active`, or `inactive` when the tag wasn't pushed or pulled in the past month.",
    )
    full_size: PropertyRef = PropertyRef(
        "full_size",
        description="Compressed size of the tagged image, in bytes.",
    )
    last_updated: PropertyRef = PropertyRef(
        "last_updated",
        description="Timestamp when the tag last changed.",
    )
    last_updater_username: PropertyRef = PropertyRef(
        "last_updater_username",
        description="Docker ID of the account that last pushed the tag.",
    )
    tag_last_pushed: PropertyRef = PropertyRef(
        "tag_last_pushed",
        description="Timestamp of the tag's last push.",
    )
    tag_last_pulled: PropertyRef = PropertyRef(
        "tag_last_pulled",
        description="Timestamp of the tag's last pull.",
    )


@dataclass(frozen=True)
class DockerHubRepositoryTagRelProperties(CartographyRelProperties):
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class DockerHubOrganizationToRepositoryTagRel(CartographyRelSchema):
    """The organization owns the tag."""

    target_node_label: str = "DockerHubOrganization"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("ORG_ID", set_in_kwargs=True)},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "RESOURCE"
    properties: DockerHubRepositoryTagRelProperties = (
        DockerHubRepositoryTagRelProperties()
    )


@dataclass(frozen=True)
class DockerHubRepositoryToTagRel(CartographyRelSchema):
    """The repository holds the tag."""

    target_node_label: str = "DockerHubRepository"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("repository_id")},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "REPO_IMAGE"
    properties: DockerHubRepositoryTagRelProperties = (
        DockerHubRepositoryTagRelProperties()
    )


@dataclass(frozen=True)
class DockerHubRepositoryTagToImageRel(CartographyRelSchema):
    """The tag points to the image or manifest list."""

    target_node_label: str = "DockerHubImage"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("image_id")},
    )
    direction: LinkDirection = LinkDirection.OUTWARD
    rel_label: str = "IMAGE"
    properties: DockerHubRepositoryTagRelProperties = (
        DockerHubRepositoryTagRelProperties()
    )


@dataclass(frozen=True)
class DockerHubRepositoryTagSchema(CartographyNodeSchema):
    """A named tag in a Docker Hub repository."""

    label: str = "DockerHubRepositoryTag"
    properties: DockerHubRepositoryTagNodeProperties = (
        DockerHubRepositoryTagNodeProperties()
    )
    extra_node_labels: ExtraNodeLabels = ExtraNodeLabels([IMAGE_TAG])
    sub_resource_relationship: DockerHubOrganizationToRepositoryTagRel = (
        DockerHubOrganizationToRepositoryTagRel()
    )
    other_relationships: OtherRelationships = OtherRelationships(
        [
            DockerHubRepositoryToTagRel(),
            DockerHubRepositoryTagToImageRel(),
        ],
    )
