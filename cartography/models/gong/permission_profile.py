from dataclasses import dataclass

from cartography.models.core.common import PropertyRef
from cartography.models.core.nodes import CartographyNodeProperties
from cartography.models.core.nodes import CartographyNodeSchema
from cartography.models.core.relationships import CartographyRelProperties
from cartography.models.core.relationships import CartographyRelSchema
from cartography.models.core.relationships import LinkDirection
from cartography.models.core.relationships import make_source_node_matcher
from cartography.models.core.relationships import make_target_node_matcher
from cartography.models.core.relationships import SourceNodeMatcher
from cartography.models.core.relationships import TargetNodeMatcher
from cartography.models.gong.tenant import GongResourceRelProperties


@dataclass(frozen=True)
class GongPermissionProfileNodeProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef(
        "id",
        description="Tenant ID, Gong workspace ID, and Gong profile ID, joined by slashes.",
    )
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)
    provider_id: PropertyRef = PropertyRef(
        "provider_id", extra_index=True, description="Gong permission profile ID."
    )
    name: PropertyRef = PropertyRef("name", description="Display name of the profile.")


@dataclass(frozen=True)
class GongPermissionProfileToWorkspaceRel(CartographyRelSchema):
    """The workspace contains the profile and scopes its cleanup."""

    target_node_label: str = "GongWorkspace"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("GONG_WORKSPACE_ID", set_in_kwargs=True)},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "RESOURCE"
    properties: GongResourceRelProperties = GongResourceRelProperties()


@dataclass(frozen=True)
class GongPermissionProfileSchema(CartographyNodeSchema):
    """A permission profile in one Gong workspace, without its individual permission settings."""

    label: str = "GongPermissionProfile"
    properties: GongPermissionProfileNodeProperties = (
        GongPermissionProfileNodeProperties()
    )
    sub_resource_relationship: GongPermissionProfileToWorkspaceRel = (
        GongPermissionProfileToWorkspaceRel()
    )


@dataclass(frozen=True)
class GongPermissionProfileHasMemberRelProperties(CartographyRelProperties):
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)
    _sub_resource_label: PropertyRef = PropertyRef(
        "_sub_resource_label", set_in_kwargs=True
    )
    _sub_resource_id: PropertyRef = PropertyRef("_sub_resource_id", set_in_kwargs=True)


@dataclass(frozen=True)
class GongPermissionProfileHasMemberMatchLink(CartographyRelSchema):
    """Gong reports the user under this profile; cleanup requires a complete membership list for the profile."""

    source_node_label: str = "GongPermissionProfile"
    source_node_matcher: SourceNodeMatcher = make_source_node_matcher(
        {"id": PropertyRef("profile_id")},
    )
    target_node_label: str = "GongUser"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("user_id")},
    )
    direction: LinkDirection = LinkDirection.OUTWARD
    rel_label: str = "HAS_MEMBER"
    properties: GongPermissionProfileHasMemberRelProperties = (
        GongPermissionProfileHasMemberRelProperties()
    )
