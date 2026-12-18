import logging
import re
from typing import Any

import neo4j

from cartography.client.core.tx import load
from cartography.client.core.tx import load_matchlinks
from cartography.config import Config
from cartography.graph.job import GraphJob
from cartography.graph.statement import GraphStatement
from cartography.intel.gong.client import GongClient
from cartography.intel.gong.client import GongReadError
from cartography.models.gong.permission_profile import (
    GongPermissionProfileHasMemberMatchLink,
)
from cartography.models.gong.permission_profile import GongPermissionProfileSchema
from cartography.models.gong.tenant import GongTenantSchema
from cartography.models.gong.user import GongUserSchema
from cartography.models.gong.workspace import GongWorkspaceSchema
from cartography.util import timeit

logger = logging.getLogger(__name__)
MAX_WORKSPACES = 50
MAX_PROFILES_PER_WORKSPACE = 100


def _scoped_id(scope_id: str, provider_id: str) -> str:
    return f"{scope_id}/{provider_id}"


def _transform(scope_id: str, row: dict[str, Any], field: str) -> dict[str, Any]:
    provider_id = row["id"]
    return {
        "id": _scoped_id(scope_id, provider_id),
        "provider_id": provider_id,
        field: row.get(field),
    }


def _cleanup_users(session: neo4j.Session, tenant_id: str, update_tag: int) -> None:
    """Delete stale users only after removing confirmed revocations from their profiles."""
    statement = GraphStatement(
        """
        MATCH (tenant:GongTenant {id: $GONG_TENANT_ID})-[:RESOURCE]->(user:GongUser)
        WHERE user.lastupdated <> $UPDATE_TAG AND NOT EXISTS {
            MATCH (tenant)-[:RESOURCE]->(:GongWorkspace)-[:RESOURCE]->
                (:GongPermissionProfile)-[:HAS_MEMBER]->(user)
        }
        WITH user LIMIT $SCAN_LIMIT_SIZE
        CALL (user) {
            DETACH DELETE user
        } IN TRANSACTIONS OF $LIMIT_SIZE ROWS
        """,
        parameters={"GONG_TENANT_ID": tenant_id, "UPDATE_TAG": update_tag},
        iterationsize=10_000,
        parent_job_name="GongUser",
        batched_transactions=True,
    )
    GraphJob("Cleanup unassigned Gong users", [statement]).run(session)


def _sync_profiles(
    session: neo4j.Session,
    client: GongClient,
    tenant_id: str,
    workspace: dict[str, Any],
    update_tag: int,
) -> int:
    workspace_id = workspace["id"]
    try:
        profiles = client.profiles(workspace["provider_id"])
        if len(profiles) > MAX_PROFILES_PER_WORKSPACE:
            raise GongReadError("permission profile fan-out limit exceeded")
    except GongReadError as exc:
        logger.warning(
            "Gong profile listing failed for workspace %s: %s", workspace_id, exc
        )
        return 1

    rows = [_transform(workspace_id, profile, "name") for profile in profiles]
    schema = GongPermissionProfileSchema()
    load(session, schema, rows, lastupdated=update_tag, GONG_WORKSPACE_ID=workspace_id)
    GraphJob.from_node_schema(
        schema, {"GONG_WORKSPACE_ID": workspace_id, "UPDATE_TAG": update_tag}
    ).run(session)

    failures = 0
    membership = GongPermissionProfileHasMemberMatchLink()
    for profile in rows:
        profile_id = profile["id"]
        try:
            members = client.profile_users(profile["provider_id"])
        except GongReadError as exc:
            logger.warning(
                "Gong membership listing failed for profile %s: %s", profile_id, exc
            )
            failures += 1
            continue

        load_matchlinks(
            session,
            membership,
            (
                {"profile_id": profile_id, "user_id": _scoped_id(tenant_id, user["id"])}
                for user in members
            ),
            lastupdated=update_tag,
            _sub_resource_label=schema.label,
            _sub_resource_id=profile_id,
        )
        GraphJob.from_matchlink(membership, schema.label, profile_id, update_tag).run(
            session
        )
    return failures


def sync(
    session: neo4j.Session, client: GongClient, tenant_id: str, update_tag: int
) -> None:
    """Sync a Gong company and reconcile only inventories with complete reads."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", tenant_id):
        raise ValueError(
            "Gong tenant ID must be a slug of 1–64 ASCII letters, digits, underscores, "
            "or hyphens starting with a letter or digit"
        )

    load(session, GongTenantSchema(), [{"id": tenant_id}], lastupdated=update_tag)
    failures = 0
    users_complete = False
    try:
        load(
            session,
            GongUserSchema(),
            (
                {**_transform(tenant_id, user, "active"), "email": user.get("email")}
                for page in client.users()
                for user in page
            ),
            lastupdated=update_tag,
            GONG_TENANT_ID=tenant_id,
        )
        users_complete = True
    except GongReadError as exc:
        logger.warning("Gong user listing failed: %s", exc)
        failures += 1

    try:
        workspaces = client.workspaces()
        if len(workspaces) > MAX_WORKSPACES:
            raise GongReadError("workspace fan-out limit exceeded")
    except GongReadError as exc:
        logger.warning("Gong workspace listing failed: %s", exc)
        failures += 1
    else:
        rows = [_transform(tenant_id, workspace, "name") for workspace in workspaces]
        schema = GongWorkspaceSchema()
        load(session, schema, rows, lastupdated=update_tag, GONG_TENANT_ID=tenant_id)
        GraphJob.from_node_schema(
            schema,
            {"GONG_TENANT_ID": tenant_id, "UPDATE_TAG": update_tag},
            cascade_delete=True,
        ).run(session)
        for workspace in rows:
            failures += _sync_profiles(
                session, client, tenant_id, workspace, update_tag
            )

    if users_complete:
        _cleanup_users(session, tenant_id, update_tag)
    if failures:
        raise GongReadError(
            f"Gong sync incomplete: {failures} failed inventories; see warnings"
        )


@timeit
def start_gong_ingestion(neo4j_session: neo4j.Session, config: Config) -> None:
    """Sync Gong with a pre-issued scoped OAuth access token."""
    if not (config.gong_token and config.gong_tenant_id and config.gong_base_url):
        logger.info("Gong import is not configured - skipping this module.")
        return

    client = GongClient(config.gong_base_url, config.gong_token)
    try:
        sync(neo4j_session, client, config.gong_tenant_id, config.update_tag)
    finally:
        client.close()
