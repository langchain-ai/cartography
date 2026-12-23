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
class DatadogGovernanceOrgRelProperties(CartographyRelProperties):
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class DatadogGovernanceOrgRel(CartographyRelSchema):
    """The organization contains this configuration."""

    target_node_label: str = "DatadogOrganization"
    target_node_matcher: TargetNodeMatcher = make_target_node_matcher(
        {"id": PropertyRef("ORG_ID", set_in_kwargs=True)},
    )
    direction: LinkDirection = LinkDirection.INWARD
    rel_label: str = "RESOURCE"
    properties: DatadogGovernanceOrgRelProperties = DatadogGovernanceOrgRelProperties()


@dataclass(frozen=True)
class DatadogGovernanceNodeProperties(CartographyNodeProperties):
    id: PropertyRef = PropertyRef(
        "id", description="Organization- and source-scoped ID."
    )
    provider_id: PropertyRef = PropertyRef(
        "provider_id",
        extra_index=True,
        description="Opaque Datadog ID or index name digest.",
    )
    lastupdated: PropertyRef = PropertyRef("lastupdated", set_in_kwargs=True)


@dataclass(frozen=True)
class DatadogLogDestinationProperties(DatadogGovernanceNodeProperties):
    enabled: PropertyRef = PropertyRef(
        "enabled", description="Whether log forwarding is enabled."
    )
    destination_type: PropertyRef = PropertyRef(
        "destination_type", description="Datadog forwarder type."
    )


@dataclass(frozen=True)
class DatadogLogDestinationSchema(CartographyNodeSchema):
    """A custom log destination, without forwarding URLs or credentials."""

    label: str = "DatadogLogDestination"
    properties: DatadogLogDestinationProperties = DatadogLogDestinationProperties()
    sub_resource_relationship: DatadogGovernanceOrgRel = DatadogGovernanceOrgRel()


@dataclass(frozen=True)
class DatadogLogArchiveProperties(DatadogGovernanceNodeProperties):
    destination_type: PropertyRef = PropertyRef(
        "destination_type", description="Archive storage provider type, when reported."
    )
    order: PropertyRef = PropertyRef(
        "order", description="Zero-based position in Datadog's archive order."
    )


@dataclass(frozen=True)
class DatadogLogArchiveSchema(CartographyNodeSchema):
    """A configured log archive, without bucket, path, or integration details."""

    label: str = "DatadogLogArchive"
    properties: DatadogLogArchiveProperties = DatadogLogArchiveProperties()
    sub_resource_relationship: DatadogGovernanceOrgRel = DatadogGovernanceOrgRel()


@dataclass(frozen=True)
class DatadogLogIndexProperties(DatadogGovernanceNodeProperties):
    retention_days: PropertyRef = PropertyRef(
        "retention_days", description="Days in Standard Tier."
    )
    total_retention_days: PropertyRef = PropertyRef(
        "total_retention_days",
        description="Total days in Standard and Flex Tier when reported.",
    )
    order: PropertyRef = PropertyRef(
        "order", description="Zero-based position in Datadog's index order."
    )


@dataclass(frozen=True)
class DatadogLogIndexSchema(CartographyNodeSchema):
    """A log index's retention and routing position, without filter details."""

    label: str = "DatadogLogIndex"
    properties: DatadogLogIndexProperties = DatadogLogIndexProperties()
    sub_resource_relationship: DatadogGovernanceOrgRel = DatadogGovernanceOrgRel()


@dataclass(frozen=True)
class DatadogScanningGroupProperties(DatadogGovernanceNodeProperties):
    enabled: PropertyRef = PropertyRef(
        "enabled", description="Whether the scanning group is enabled."
    )
    products: PropertyRef = PropertyRef(
        "products", description="Products configured for scanning by this group."
    )
    rule_count: PropertyRef = PropertyRef(
        "rule_count", description="Number of configured rules in this group."
    )
    enabled_rule_count: PropertyRef = PropertyRef(
        "enabled_rule_count",
        description="Number of individually enabled rules, regardless of group state.",
    )
    redaction_modes: PropertyRef = PropertyRef(
        "redaction_modes",
        description="Distinct replacement modes configured on the individually enabled rules.",
    )


@dataclass(frozen=True)
class DatadogScanningGroupSchema(CartographyNodeSchema):
    """A Sensitive Data Scanner group with aggregate rule coverage metadata."""

    label: str = "DatadogScanningGroup"
    properties: DatadogScanningGroupProperties = DatadogScanningGroupProperties()
    sub_resource_relationship: DatadogGovernanceOrgRel = DatadogGovernanceOrgRel()
