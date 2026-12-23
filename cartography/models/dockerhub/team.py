from dataclasses import dataclass

from cartography.models.core.common import PropertyRef
from cartography.models.core.nodes import CartographyNodeProperties
from cartography.models.core.nodes import CartographyNodeSchema
from cartography.models.core.nodes import ExtraNodeLabels
from cartography.models.core.relationships import CartographyRelProperties
from cartography.models.core.relationships import CartographyRelSchema
from cartography.models.core.relationships import LinkDirection
from cartography.models.core.relationships import make_target_node_matcher
from cartography.models.core.relationships import TargetNodeMatcher
from cartography.models.ontology.labels import USER_GROUP


@dataclass(frozen=True)
class DockerHubTeamNodeProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef("id", description="Docker Hub team ID.")
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)
    uuid: PropertyRef = PropertyRef("uuid", description="Docker Hub team UUID.")
    name: PropertyRef = PropertyRef(
        "name",
        extra_index=True,
        description="Team name.",
    )
    description: PropertyRef = PropertyRef(
        "description",
        description="Team description.",
    )
    member_count: PropertyRef = PropertyRef(
        "member_count",
        description="Number of members in the team.",
    )
    role: PropertyRef = PropertyRef(
        "role",
        description="Organization role that Docker Hub reports for the team.",
    )


@dataclass(frozen=True)
class DockerHubOrganizationToTeamRelProperties(CartographyRelProperties):
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class DockerHubOrganizationToTeamRel(CartographyRelSchema):
    """The organization contains the team."""

    target_node_label: str = "DockerHubOrganization"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("ORG_ID", set_in_kwargs=True)},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "RESOURCE"
    properties: DockerHubOrganizationToTeamRelProperties = (
        DockerHubOrganizationToTeamRelProperties()
    )


@dataclass(frozen=True)
class DockerHubTeamSchema(CartographyNodeSchema):
    """A team (group) in a Docker Hub organization."""

    label: str = "DockerHubTeam"
    properties: DockerHubTeamNodeProperties = DockerHubTeamNodeProperties()
    extra_node_labels: ExtraNodeLabels = ExtraNodeLabels([USER_GROUP])
    sub_resource_relationship: DockerHubOrganizationToTeamRel = (
        DockerHubOrganizationToTeamRel()
    )
