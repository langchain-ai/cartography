from dataclasses import dataclass

from cartography.models.core.common import PropertyRef
from cartography.models.core.nodes import CartographyNodeProperties
from cartography.models.core.nodes import CartographyNodeSchema
from cartography.models.core.relationships import CartographyRelProperties
from cartography.models.core.relationships import CartographyRelSchema
from cartography.models.core.relationships import LinkDirection
from cartography.models.core.relationships import make_target_node_matcher
from cartography.models.core.relationships import TargetNodeMatcher


@dataclass(frozen=True)
class GoogleWorkspaceOrgUnitNodeProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef(
        "id", description="Tenant-scoped organizational unit ID."
    )
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)
    org_unit_id: PropertyRef = PropertyRef(
        "orgUnitId", extra_index=True, description="Organizational unit ID from Google."
    )
    name: PropertyRef = PropertyRef("name", description="Name of the unit.")
    description: PropertyRef = PropertyRef(
        "description", description="Description of the unit."
    )
    org_unit_path: PropertyRef = PropertyRef(
        "orgUnitPath", extra_index=True, description="Full path of the unit."
    )
    parent_org_unit_path: PropertyRef = PropertyRef(
        "parentOrgUnitPath", description="Full path of the parent unit, if any."
    )
    customer_id: PropertyRef = PropertyRef(
        "CUSTOMER_ID", set_in_kwargs=True, description="ID of the owning tenant."
    )


@dataclass(frozen=True)
class GoogleWorkspaceOrgUnitRelProperties(CartographyRelProperties):
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class GoogleWorkspaceOrgUnitToTenantRel(CartographyRelSchema):
    """A Google Workspace tenant contains an organizational unit."""

    target_node_label: str = "GoogleWorkspaceTenant"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("CUSTOMER_ID", set_in_kwargs=True)}
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "RESOURCE"
    properties: GoogleWorkspaceOrgUnitRelProperties = (
        GoogleWorkspaceOrgUnitRelProperties()
    )


@dataclass(frozen=True)
class GoogleWorkspaceOrgUnitSchema(CartographyNodeSchema):
    """A Directory organizational unit, including the root and units without users."""

    label: str = "GoogleWorkspaceOrgUnit"
    properties: GoogleWorkspaceOrgUnitNodeProperties = (
        GoogleWorkspaceOrgUnitNodeProperties()
    )
    sub_resource_relationship: GoogleWorkspaceOrgUnitToTenantRel = (
        GoogleWorkspaceOrgUnitToTenantRel()
    )
