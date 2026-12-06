from dataclasses import dataclass

from cartography.models.core.common import PropertyRef
from cartography.models.core.nodes import CartographyNodeProperties
from cartography.models.core.nodes import CartographyNodeSchema
from cartography.models.core.nodes import ExtraNodeLabels
from cartography.models.gong.tenant import GongResourceToTenantRel
from cartography.models.ontology.labels import USER_ACCOUNT


@dataclass(frozen=True)
class GongUserNodeProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef(
        "id", description="Tenant ID and Gong user ID, joined by a slash."
    )
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)
    provider_id: PropertyRef = PropertyRef(
        "provider_id", extra_index=True, description="Gong user ID."
    )
    active: PropertyRef = PropertyRef(
        "active", description="Whether the Gong user is active."
    )


@dataclass(frozen=True)
class GongUserSchema(CartographyNodeSchema):
    """A Gong account; without email, the generic `HAS_ACCOUNT` analysis does not link it to a canonical `User`."""

    label: str = "GongUser"
    properties: GongUserNodeProperties = GongUserNodeProperties()
    extra_node_labels: ExtraNodeLabels = ExtraNodeLabels([USER_ACCOUNT])
    sub_resource_relationship: GongResourceToTenantRel = GongResourceToTenantRel()
