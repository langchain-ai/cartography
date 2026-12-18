from dataclasses import dataclass

from cartography.models.core.common import PropertyRef
from cartography.models.core.nodes import CartographyNodeProperties
from cartography.models.core.nodes import CartographyNodeSchema
from cartography.models.core.nodes import ExtraNodeLabels
from cartography.models.gong.tenant import GongResourceToTenantRel
from cartography.models.ontology.labels import TENANT


@dataclass(frozen=True)
class GongWorkspaceNodeProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef(
        "id", description="Tenant ID and Gong workspace ID, joined by a slash."
    )
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)
    provider_id: PropertyRef = PropertyRef(
        "provider_id", extra_index=True, description="Gong workspace ID."
    )
    name: PropertyRef = PropertyRef(
        "name", description="Display name of the workspace."
    )


@dataclass(frozen=True)
class GongWorkspaceSchema(CartographyNodeSchema):
    """A workspace in one Gong company; traverse `RESOURCE` then `HAS_MEMBER` to find its users."""

    label: str = "GongWorkspace"
    properties: GongWorkspaceNodeProperties = GongWorkspaceNodeProperties()
    extra_node_labels: ExtraNodeLabels = ExtraNodeLabels([TENANT])
    sub_resource_relationship: GongResourceToTenantRel = GongResourceToTenantRel()
