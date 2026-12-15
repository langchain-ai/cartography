import logging
from datetime import datetime
from datetime import timedelta
from datetime import timezone

import neo4j
import requests

from cartography.client.core.tx import load
from cartography.config import Config
from cartography.graph.job import GraphJob
from cartography.intel.parallel import client
from cartography.intel.parallel.resources import text
from cartography.intel.parallel.resources import transform_apps
from cartography.intel.parallel.resources import transform_balance
from cartography.intel.parallel.resources import transform_usage
from cartography.models.parallel.account import ParallelAppSchema
from cartography.models.parallel.account import ParallelBalanceSchema
from cartography.models.parallel.account import ParallelBilledUsageSchema
from cartography.models.parallel.account import ParallelOrganizationSchema
from cartography.util import timeit

logger = logging.getLogger(__name__)


@timeit
def start_parallel_ingestion(neo4j_session: neo4j.Session, config: Config) -> None:
    if not config.parallel_access_token:
        logger.info("Parallel import is not configured - skipping this module.")
        return
    sync(
        neo4j_session,
        config.parallel_access_token,
        config.parallel_org_id,
        config.update_tag,
        config.parallel_usage_days,
        config.parallel_balance,
    )


def sync(
    neo4j_session: neo4j.Session,
    access_token: str,
    org_id: str | None,
    update_tag: int,
    usage_days: int = 0,
    include_balance: bool = False,
) -> None:
    org_id = text(org_id, "configured organization ID")
    if not 0 <= usage_days <= client.MAX_USAGE_DAYS:
        raise ValueError(
            f"Parallel usage days must be between 0 and {client.MAX_USAGE_DAYS}"
        )
    end = datetime.now(timezone.utc).date()
    app_schema = ParallelAppSchema()
    usage_schema = ParallelBilledUsageSchema()
    with requests.Session() as session:
        session.trust_env = False
        session.headers.update(
            {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}
        )
        apps_body = client.get_object(session, "apps")
        org_name, apps_by_name, apps = transform_apps(
            client.records(apps_body, "apps"), org_id
        )
        balance = None
        if include_balance:
            balance = transform_balance(client.get_object(session, "balance"), org_id)
        if not apps and balance is None:
            logger.warning(
                "Parallel returned no apps and no verifiable organization ID; skipping writes and cleanup."
            )
            return
        load(
            neo4j_session,
            ParallelOrganizationSchema(),
            [{"id": org_id, "name": org_name}],
            lastupdated=update_tag,
        )
        load(neo4j_session, app_schema, apps, lastupdated=update_tag, ORG_ID=org_id)
        if usage_days:
            pages = client.usage_pages(session, end - timedelta(days=usage_days), end)
            load(
                neo4j_session,
                usage_schema,
                (
                    row
                    for start, stop, spans in pages
                    for row in transform_usage(spans, start, stop, org_id, apps_by_name)
                ),
                lastupdated=update_tag,
                ORG_ID=org_id,
            )
        if balance is not None:
            load(
                neo4j_session,
                ParallelBalanceSchema(),
                [balance],
                lastupdated=update_tag,
                ORG_ID=org_id,
            )

    cleanup_params = {"UPDATE_TAG": update_tag, "ORG_ID": org_id}
    GraphJob.from_node_schema(app_schema, cleanup_params).run(neo4j_session)
    if usage_days:
        GraphJob.from_node_schema(usage_schema, cleanup_params).run(neo4j_session)
