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
from cartography.models.ontology.labels import API_KEY


@dataclass(frozen=True)
class DockerHubOrgAccessTokenNodeProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef("id", description="Organization access token ID.")
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)
    name: PropertyRef = PropertyRef(
        "label",
        extra_index=True,
        description="Label of the token.",
    )
    description: PropertyRef = PropertyRef(
        "description",
        description="Description of the token.",
    )
    created_by: PropertyRef = PropertyRef(
        "created_by",
        description="Docker ID of the member who created the token. The token belongs to the organization, not to this member.",
    )
    is_active: PropertyRef = PropertyRef(
        "is_active",
        description="Whether the token can authenticate.",
    )
    created_at: PropertyRef = PropertyRef(
        "created_at",
        description="Timestamp when the token was created.",
    )
    expires_at: PropertyRef = PropertyRef(
        "expires_at",
        description="Timestamp when the token expires. Null for a token that never expires.",
    )
    last_used_at: PropertyRef = PropertyRef(
        "last_used_at",
        description="Timestamp when the token was last used.",
    )
    scopes: PropertyRef = PropertyRef(
        "scopes",
        description="Distinct scopes the token holds across all of its resources, such as `scope-image-push`.",
    )
    resources: PropertyRef = PropertyRef(
        "resources",
        description="Each resource grant as `<type>:<path>:<scope>,<scope>`. A repository path may be a glob such as `<org>/*`, or `*/*/public` for every public repository on Docker Hub.",
    )


@dataclass(frozen=True)
class DockerHubOrgAccessTokenRelProperties(CartographyRelProperties):
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class DockerHubOrganizationToOrgAccessTokenRel(CartographyRelSchema):
    """The organization owns the access token."""

    target_node_label: str = "DockerHubOrganization"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("ORG_ID", set_in_kwargs=True)},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "RESOURCE"
    properties: DockerHubOrgAccessTokenRelProperties = (
        DockerHubOrgAccessTokenRelProperties()
    )


@dataclass(frozen=True)
class DockerHubOrgAccessTokenToRepositoryRel(CartographyRelSchema):
    """The token holds at least one scope on the repository, directly or through a glob in the organization's namespace."""

    target_node_label: str = "DockerHubRepository"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("repository_ids", one_to_many=True)},
    )
    direction: LinkDirection = LinkDirection.OUTWARD
    rel_label: str = "CAN_ACCESS"
    properties: DockerHubOrgAccessTokenRelProperties = (
        DockerHubOrgAccessTokenRelProperties()
    )


@dataclass(frozen=True)
class DockerHubOrgAccessTokenSchema(CartographyNodeSchema):
    """An organization access token (OAT).

    Docker Hub offers OATs on Docker Team and Docker Business plans and lists
    them only to organization owners.
    """

    label: str = "DockerHubOrgAccessToken"
    properties: DockerHubOrgAccessTokenNodeProperties = (
        DockerHubOrgAccessTokenNodeProperties()
    )
    extra_node_labels: ExtraNodeLabels = ExtraNodeLabels([API_KEY])
    sub_resource_relationship: DockerHubOrganizationToOrgAccessTokenRel = (
        DockerHubOrganizationToOrgAccessTokenRel()
    )
    other_relationships: OtherRelationships = OtherRelationships(
        [DockerHubOrgAccessTokenToRepositoryRel()],
    )
