import json
from unittest.mock import MagicMock

from googleapiclient.discovery import build
from httplib2 import Http
from httplib2 import Response

from cartography.intel.googleworkspace.org_units import sync_googleworkspace_org_units
from cartography.intel.googleworkspace.tenant import load_googleworkspace_tenant
from cartography.intel.googleworkspace.users import sync_googleworkspace_users
from tests.data.googleworkspace.tenant import GOOGLEWORKSPACE_TENANT_DATA
from tests.integration.util import check_nodes
from tests.integration.util import check_rels


def test_org_unit_memberships_follow_user_moves_and_are_tenant_scoped(neo4j_session):
    # Arrange
    neo4j_session.run("MATCH (n) DETACH DELETE n").consume()
    admin = MagicMock()
    http = MagicMock(spec=Http)
    admin.orgunits.side_effect = build("admin", "directory_v1", http=http).orgunits
    users_api = admin.users.return_value
    users_api.list_next.return_value = None
    root = {"orgUnitId": "id:root", "orgUnitPath": "/", "name": "Root"}
    engineering = {
        "orgUnitId": "id:eng",
        "orgUnitPath": "/Engineering",
        "parentOrgUnitPath": "/",
        "name": "Engineering",
    }
    empty = {"orgUnitId": "id:empty", "orgUnitPath": "/Empty", "name": "Empty"}

    def sync_tenant(customer_id, update_tag, units, user_id, org_unit_path):
        load_googleworkspace_tenant(
            neo4j_session,
            {**GOOGLEWORKSPACE_TENANT_DATA, "id": customer_id},
            update_tag,
        )
        http.request.return_value = (
            Response({"status": "200"}),
            json.dumps({"organizationUnits": units}).encode(),
        )
        users_api.list.return_value.execute.return_value = {
            "users": [{"id": user_id, "orgUnitPath": org_unit_path}]
        }
        params = {"CUSTOMER_ID": customer_id, "UPDATE_TAG": update_tag}
        sync_googleworkspace_org_units(neo4j_session, admin, update_tag, params)
        sync_googleworkspace_users(neo4j_session, admin, update_tag, params)

    def memberships():
        return check_rels(
            neo4j_session,
            "GoogleWorkspaceUser",
            "id",
            "GoogleWorkspaceOrgUnit",
            "id",
            "IN_ORG_UNIT",
        )

    # Act
    sync_tenant("customer-a", 1, [root, engineering, empty], "user-a", "/Engineering")
    sync_tenant("customer-b", 1, [root, engineering, empty], "user-b", "/Engineering")

    # Assert
    uri = http.request.call_args.args[0]
    assert "/customer/customer-b/orgunits?type=allIncludingParent" in uri
    assert memberships() == {
        ("user-a", "customer-a/id:eng"),
        ("user-b", "customer-b/id:eng"),
    }

    # Act
    sync_tenant("customer-a", 3, [root, engineering], "user-a", "/")

    # Assert
    assert memberships() == {
        ("user-a", "customer-a/id:root"),
        ("user-b", "customer-b/id:eng"),
    }
    assert check_nodes(
        neo4j_session, "GoogleWorkspaceOrgUnit", ["id", "org_unit_path"]
    ) == {
        ("customer-a/id:root", "/"),
        ("customer-a/id:eng", "/Engineering"),
        ("customer-b/id:root", "/"),
        ("customer-b/id:eng", "/Engineering"),
        ("customer-b/id:empty", "/Empty"),
    }
