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
from cartography.models.ontology.labels import TENANT


@dataclass(frozen=True)
class GongTenantNodeProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef(
        "id", description="Configured ID for the Gong company."
    )
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class GongTenantSchema(CartographyNodeSchema):
    """A Gong company that scopes the sync of its users and workspaces."""

    label: str = "GongTenant"
    properties: GongTenantNodeProperties = GongTenantNodeProperties()
    extra_node_labels: ExtraNodeLabels = ExtraNodeLabels([TENANT])


@dataclass(frozen=True)
class GongResourceRelProperties(CartographyRelProperties):
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class GongResourceToTenantRel(CartographyRelSchema):
    """A Gong company contains the user or workspace and scopes its cleanup."""

    target_node_label: str = "GongTenant"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("GONG_TENANT_ID", set_in_kwargs=True)},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "RESOURCE"
    properties: GongResourceRelProperties = GongResourceRelProperties()
