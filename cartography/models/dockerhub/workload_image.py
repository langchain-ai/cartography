from dataclasses import dataclass

from cartography.models.core.common import PropertyRef
from cartography.models.core.relationships import CartographyRelProperties
from cartography.models.core.relationships import CartographyRelSchema
from cartography.models.core.relationships import LinkDirection
from cartography.models.core.relationships import make_source_node_matcher
from cartography.models.core.relationships import make_target_node_matcher
from cartography.models.core.relationships import SourceNodeMatcher
from cartography.models.core.relationships import TargetNodeMatcher


@dataclass(frozen=True)
class DockerHubWorkloadImageRelProperties(CartographyRelProperties):
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)
    _sub_resource_label: PropertyRef = PropertyRef(
        "_sub_resource_label",
        set_in_kwargs=True,
    )
    _sub_resource_id: PropertyRef = PropertyRef("_sub_resource_id", set_in_kwargs=True)


@dataclass(frozen=True)
class ContainerToDockerHubImageMatchLink(CartographyRelSchema):
    """A container runs a Docker Hub image.

    Created only when the container's image reference names this Docker Hub
    repository and its digest is one the repository's tags point to, so an
    image with the same digest in another registry never links here.
    """

    source_node_label: str = "Container"
    source_node_matcher: SourceNodeMatcher = make_source_node_matcher(
        {
            "id": PropertyRef("workload_id"),
            "_ont_image_digest": PropertyRef("digest"),
        },
    )
    target_node_label: str = "DockerHubImage"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("image_id")},
    )
    direction: LinkDirection = LinkDirection.OUTWARD
    rel_label: str = "HAS_IMAGE"
    properties: DockerHubWorkloadImageRelProperties = (
        DockerHubWorkloadImageRelProperties()
    )


@dataclass(frozen=True)
class FunctionToDockerHubImageMatchLink(CartographyRelSchema):
    """A serverless function runs a Docker Hub image, matched by repository reference and digest."""

    source_node_label: str = "Function"
    source_node_matcher: SourceNodeMatcher = make_source_node_matcher(
        {
            "id": PropertyRef("workload_id"),
            "_ont_image_digest": PropertyRef("digest"),
        },
    )
    target_node_label: str = "DockerHubImage"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("image_id")},
    )
    direction: LinkDirection = LinkDirection.OUTWARD
    rel_label: str = "HAS_IMAGE"
    properties: DockerHubWorkloadImageRelProperties = (
        DockerHubWorkloadImageRelProperties()
    )
