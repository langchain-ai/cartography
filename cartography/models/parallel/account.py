from dataclasses import dataclass

from cartography.models.core.common import PropertyRef
from cartography.models.core.nodes import CartographyNodeProperties
from cartography.models.core.nodes import CartographyNodeSchema
from cartography.models.core.relationships import CartographyRelProperties
from cartography.models.core.relationships import CartographyRelSchema
from cartography.models.core.relationships import LinkDirection
from cartography.models.core.relationships import make_target_node_matcher
from cartography.models.core.relationships import OtherRelationships
from cartography.models.core.relationships import TargetNodeMatcher


@dataclass(frozen=True)
class ParallelOrganizationProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef("id", description="Parallel organization ID.")
    name: PropertyRef = PropertyRef(
        "name", description="Organization name, when reported by the apps endpoint."
    )
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class ParallelOrganizationSchema(CartographyNodeSchema):
    """The organization verified by the Account API for this sync."""

    label: str = "ParallelOrganization"
    properties: ParallelOrganizationProperties = ParallelOrganizationProperties()


@dataclass(frozen=True)
class ParallelResourceRelProperties(CartographyRelProperties):
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class ParallelResourceRel(CartographyRelSchema):
    """The organization owns this Account API resource or billing snapshot."""

    target_node_label: str = "ParallelOrganization"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("ORG_ID", set_in_kwargs=True)},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "RESOURCE"
    properties: ParallelResourceRelProperties = ParallelResourceRelProperties()


@dataclass(frozen=True)
class ParallelResourceProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef("id", description="Organization-scoped graph ID.")
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class ParallelAppProperties(ParallelResourceProperties):
    app_id: PropertyRef = PropertyRef(
        "app_id", extra_index=True, description="App ID reported by Parallel."
    )
    name: PropertyRef = PropertyRef("name", description="Current app name.")


@dataclass(frozen=True)
class ParallelAppSchema(CartographyNodeSchema):
    """An app in the organization’s verified Account API app listing."""

    label: str = "ParallelApp"
    properties: ParallelAppProperties = ParallelAppProperties()
    sub_resource_relationship: ParallelResourceRel = ParallelResourceRel()


@dataclass(frozen=True)
class ParallelBilledUsageProperties(ParallelResourceProperties):
    date: PropertyRef = PropertyRef(
        "date", description="UTC day of the billed aggregate."
    )
    app_name: PropertyRef = PropertyRef(
        "app_name",
        description="Reported billing app name, even if it cannot be joined to a current app.",
    )
    api_key_id: PropertyRef = PropertyRef(
        "api_key_id",
        extra_index=True,
        description="Observed billing key ID, if reported. Not evidence that the key is active.",
    )
    product: PropertyRef = PropertyRef("product", description="Billed product name.")
    processor: PropertyRef = PropertyRef(
        "processor", description="Billed processor, if reported."
    )
    quantity: PropertyRef = PropertyRef(
        "quantity", description="Billed quantity for this set of dimensions."
    )
    total_cost_cents: PropertyRef = PropertyRef(
        "total_cost_cents",
        description="Billed cost in cents before credits or commit drawdowns.",
    )
    currency: PropertyRef = PropertyRef(
        "currency", description="Billing currency code."
    )


@dataclass(frozen=True)
class ParallelBilledAppRel(CartographyRelSchema):
    """The reported billing name matches exactly one current app in the same organization."""

    target_node_label: str = "ParallelApp"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("matched_app_id")},
    )
    direction: LinkDirection = LinkDirection.OUTWARD
    rel_label: str = "BILLED_TO"
    properties: ParallelResourceRelProperties = ParallelResourceRelProperties()


@dataclass(frozen=True)
class ParallelBilledUsageSchema(CartographyNodeSchema):
    """Daily billed usage in the latest complete configured lookback; not a key inventory."""

    label: str = "ParallelBilledUsage"
    properties: ParallelBilledUsageProperties = ParallelBilledUsageProperties()
    sub_resource_relationship: ParallelResourceRel = ParallelResourceRel()
    other_relationships: OtherRelationships = OtherRelationships(
        [ParallelBilledAppRel()]
    )


@dataclass(frozen=True)
class ParallelBalanceProperties(ParallelResourceProperties):
    credit_balance_cents: PropertyRef = PropertyRef(
        "credit_balance_cents",
        description="Prepaid credit and commit balance in cents.",
    )
    pending_debit_balance_cents: PropertyRef = PropertyRef(
        "pending_debit_balance_cents", description="Pending debit balance in cents."
    )
    will_invoice: PropertyRef = PropertyRef(
        "will_invoice",
        description="Whether Parallel bills by invoice rather than prepaid credits.",
    )


@dataclass(frozen=True)
class ParallelBalanceSchema(CartographyNodeSchema):
    """The latest opt-in prepayment and invoicing snapshot for the organization."""

    label: str = "ParallelBalance"
    properties: ParallelBalanceProperties = ParallelBalanceProperties()
    sub_resource_relationship: ParallelResourceRel = ParallelResourceRel()
