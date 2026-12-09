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
from cartography.models.ontology.labels import IMAGE
from cartography.models.ontology.labels import IMAGE_MANIFEST_LIST


@dataclass(frozen=True)
class DockerHubImageNodeProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef(
        "id",
        description="`<organization ID>/<digest>`. Each organization gets its own node for a digest, so syncing one organization never removes another's images.",
    )
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)
    digest: PropertyRef = PropertyRef(
        "digest",
        extra_index=True,
        description="Content-addressable digest of the image manifest or manifest list.",
    )
    type: PropertyRef = PropertyRef(
        "type",
        extra_index=True,
        description="`image` for a single-platform image or `manifest_list` for a multi-platform index.",
    )
    media_type: PropertyRef = PropertyRef(
        "media_type",
        description="Media type of a manifest list, as reported on the tag that points to it.",
    )
    architecture: PropertyRef = PropertyRef(
        "architecture",
        description="CPU architecture of a single-platform image.",
    )
    os: PropertyRef = PropertyRef(
        "os",
        description="Operating system of a single-platform image.",
    )
    variant: PropertyRef = PropertyRef(
        "variant",
        description="CPU architecture variant of a single-platform image.",
    )
    size: PropertyRef = PropertyRef(
        "size",
        description="Compressed size of a single-platform image, in bytes.",
    )
    status: PropertyRef = PropertyRef(
        "status",
        description="Docker Hub image status: `active`, or `inactive` when the image wasn't pushed or pulled in the past month.",
    )
    last_pushed: PropertyRef = PropertyRef(
        "last_pushed",
        description="Timestamp of the image's last push.",
    )
    last_pulled: PropertyRef = PropertyRef(
        "last_pulled",
        description="Timestamp of the image's last pull.",
    )
    child_image_digests: PropertyRef = PropertyRef(
        "child_image_digests",
        description="Digests of the platform images that a manifest list contains. Attestation manifests are excluded.",
    )
    child_image_ids: PropertyRef = PropertyRef(
        "child_image_ids",
        description="Node IDs of the platform images that a manifest list contains, in the same organization.",
    )


@dataclass(frozen=True)
class DockerHubImageRelProperties(CartographyRelProperties):
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class DockerHubOrganizationToImageRel(CartographyRelSchema):
    """The organization hosts the image in one or more of its repositories."""

    target_node_label: str = "DockerHubOrganization"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("ORG_ID", set_in_kwargs=True)},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "RESOURCE"
    properties: DockerHubImageRelProperties = DockerHubImageRelProperties()


@dataclass(frozen=True)
class DockerHubImageContainsImageRel(CartographyRelSchema):
    """The manifest list contains the platform image."""

    target_node_label: str = "DockerHubImage"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("child_image_ids", one_to_many=True)},
    )
    direction: LinkDirection = LinkDirection.OUTWARD
    rel_label: str = "CONTAINS_IMAGE"
    properties: DockerHubImageRelProperties = DockerHubImageRelProperties()


@dataclass(frozen=True)
class DockerHubImageSchema(CartographyNodeSchema):
    """A digest-addressed image or multi-platform manifest list that a Docker Hub tag points to.

    Built from the tag listing of the Docker Hub API, without registry manifest
    or layer fetches.
    """

    label: str = "DockerHubImage"
    properties: DockerHubImageNodeProperties = DockerHubImageNodeProperties()
    extra_node_labels: ExtraNodeLabels = ExtraNodeLabels(
        [
            IMAGE.when(type="image"),
            IMAGE_MANIFEST_LIST.when(type="manifest_list"),
        ],
    )
    sub_resource_relationship: DockerHubOrganizationToImageRel = (
        DockerHubOrganizationToImageRel()
    )
    other_relationships: OtherRelationships = OtherRelationships(
        [DockerHubImageContainsImageRel()],
    )
