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
from cartography.models.ontology.labels import USER_ACCOUNT


@dataclass(frozen=True)
class DockerHubUserNodeProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef(
        "id",
        description="Membership ID in the form `<organization ID>/<user ID>`. Each organization gets its own node, so syncing one organization never removes another's members.",
    )
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)
    user_id: PropertyRef = PropertyRef(
        "user_id",
        extra_index=True,
        description="Docker Hub user ID, shared by the member's nodes in every organization.",
    )
    username: PropertyRef = PropertyRef(
        "username",
        extra_index=True,
        description="Docker ID of the member.",
    )
    email: PropertyRef = PropertyRef(
        "email",
        extra_index=True,
        description="Email address of the member. Docker Hub returns it only to organization owners and to tokens with the Member Read scope.",
    )
    full_name: PropertyRef = PropertyRef(
        "full_name",
        description="Full name of the member.",
    )
    role: PropertyRef = PropertyRef(
        "role",
        description="Organization role: `Owner`, `Editor`, `Member`, or `Invitee`.",
    )
    is_guest: PropertyRef = PropertyRef(
        "is_guest",
        description="Whether the member is a guest whose email is outside the organization's verified domains.",
    )
    type: PropertyRef = PropertyRef(
        "type",
        description="Account type, such as `User`.",
    )
    date_joined: PropertyRef = PropertyRef(
        "date_joined",
        description="Timestamp when the account was created.",
    )
    last_logged_in_at: PropertyRef = PropertyRef(
        "last_logged_in_at",
        description="Timestamp of the member's last sign-in. Docker Hub returns it only when the organization has insights enabled.",
    )
    last_seen_at: PropertyRef = PropertyRef(
        "last_seen_at",
        description="Timestamp when Docker last saw the member's activity. Docker Hub returns it only when the organization has insights enabled.",
    )
    company: PropertyRef = PropertyRef(
        "company",
        description="Company set on the member's profile.",
    )


@dataclass(frozen=True)
class DockerHubOrganizationToUserRelProperties(CartographyRelProperties):
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class DockerHubOrganizationToUserRel(CartographyRelSchema):
    """The organization contains the member."""

    target_node_label: str = "DockerHubOrganization"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("ORG_ID", set_in_kwargs=True)},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "RESOURCE"
    properties: DockerHubOrganizationToUserRelProperties = (
        DockerHubOrganizationToUserRelProperties()
    )


@dataclass(frozen=True)
class DockerHubUserToTeamRelProperties(CartographyRelProperties):
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class DockerHubUserToTeamRel(CartographyRelSchema):
    """The member belongs to the team."""

    target_node_label: str = "DockerHubTeam"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("team_ids", one_to_many=True)},
    )
    direction: LinkDirection = LinkDirection.OUTWARD
    rel_label: str = "MEMBER_OF"
    properties: DockerHubUserToTeamRelProperties = DockerHubUserToTeamRelProperties()


@dataclass(frozen=True)
class DockerHubUserSchema(CartographyNodeSchema):
    """A member of a Docker Hub organization, one node per organization the user belongs to."""

    label: str = "DockerHubUser"
    properties: DockerHubUserNodeProperties = DockerHubUserNodeProperties()
    extra_node_labels: ExtraNodeLabels = ExtraNodeLabels([USER_ACCOUNT])
    sub_resource_relationship: DockerHubOrganizationToUserRel = (
        DockerHubOrganizationToUserRel()
    )
    other_relationships: OtherRelationships = OtherRelationships(
        [DockerHubUserToTeamRel()],
    )
