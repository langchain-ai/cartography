import logging
from typing import Any

import neo4j
from googleapiclient.discovery import Resource

from cartography.client.core.tx import load
from cartography.graph.job import GraphJob
from cartography.models.googleworkspace.org_unit import GoogleWorkspaceOrgUnitSchema
from cartography.util import timeit

logger = logging.getLogger(__name__)


@timeit
def sync_googleworkspace_org_units(
    neo4j_session: neo4j.Session,
    admin: Resource,
    update_tag: int,
    common_job_parameters: dict[str, Any],
) -> None:
    """Sync organizational units from the Google Workspace Directory API."""
    customer_id = common_job_parameters["CUSTOMER_ID"]
    response = (
        admin.orgunits()
        .list(customerId=customer_id, type="allIncludingParent")
        .execute(num_retries=5)
    )
    units = response.get("organizationUnits", [])
    logger.info("Loading %d Google Workspace organizational units", len(units))
    schema = GoogleWorkspaceOrgUnitSchema()
    load(
        neo4j_session,
        schema,
        ({**unit, "id": f"{customer_id}/{unit['orgUnitId']}"} for unit in units),
        lastupdated=update_tag,
        CUSTOMER_ID=customer_id,
    )
    GraphJob.from_node_schema(schema, common_job_parameters).run(neo4j_session)
