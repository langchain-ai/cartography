import pytest

from cartography.intel.fivetran import governance
from cartography.intel.fivetran.client import FivetranClient
from cartography.intel.fivetran.client import FivetranError
from tests.data.fivetran.governance import account_payloads
from tests.data.fivetran.governance import mock_api
from tests.data.fivetran.governance import optional_payloads

OPTIONAL_STATUS = (
    "team_access_collected",
    "direct_connection_roles_collected",
    "group_log_forwarding_collected",
    "account_log_forwarding_collected",
)


def test_snapshot_allowlists_and_scopes_metadata(mocker):
    # Arrange
    api = mock_api(mocker, account_payloads("tenant"))

    # Act
    with FivetranClient("key", "secret") as client:
        snapshot = governance.read_snapshot(client, "tenant")

    # Assert
    assert api.call_count == 7
    assert "fixture-" not in repr(snapshot)
    assert snapshot.account == {
        "id": "tenant",
        "name": "TENANT",
        **dict.fromkeys(OPTIONAL_STATUS, False),
    }
    assert snapshot.optional == {}
    assert snapshot.memberships == [
        {
            "user_id": "tenant/user",
            "group_id": "tenant/group",
            "role": "Destination Reviewer",
        }
    ]
    (user,) = snapshot.resources["FivetranUser"]
    assert user["scoped_role_id"] == "tenant/Account Reviewer"
    (connection,) = snapshot.resources["FivetranConnection"]
    assert connection["scoped_connected_by"] == "tenant/user"
    assert connection["setup_state"] == "connected"
    assert user["has_api_key"] is None
    assert connection["networking_method"] is None


@pytest.mark.parametrize(
    ("account", "group_id", "limit", "error", "calls"),
    [
        ("wrong", "group", 1, "do not match", 1),
        ("tenant", "group", 0, "fan-out limit", 4),
        ("tenant", "group/other", 1, "Invalid Fivetran identifier", 4),
    ],
)
def test_preflight_stops_before_fanout(
    mocker, monkeypatch, account, group_id, limit, error, calls
):
    # Arrange
    monkeypatch.setattr(governance, "MAX_GROUPS", limit)
    payloads = account_payloads("tenant")
    payloads["/v1/groups"]["items"][0]["id"] = group_id
    api = mock_api(mocker, payloads)
    neo4j = mocker.Mock()

    # Act
    with pytest.raises(FivetranError, match=error):
        governance.sync(neo4j, account, "key", "secret", 1)

    # Assert
    assert api.call_count == calls
    assert not neo4j.mock_calls


@pytest.mark.parametrize("fields", [{}, {"role": None}, {"role": ""}, {"role": "  "}])
def test_membership_without_reported_role(mocker, fields):
    payloads = account_payloads("tenant")
    payloads["/v1/groups/group/users"]["items"] = [{"id": "user", **fields}]
    mock_api(mocker, payloads)

    with FivetranClient("key", "secret") as client:
        snapshot = governance.read_snapshot(client, "tenant")

    assert snapshot.memberships == [
        {"user_id": "tenant/user", "group_id": "tenant/group", "role": None}
    ]


def test_invalid_membership_role_fails_before_writes(mocker):
    payloads = account_payloads("tenant")
    payloads["/v1/groups/group/users"]["items"][0]["role"] = {"unexpected": True}
    mock_api(mocker, payloads)
    neo4j = mocker.Mock()

    with pytest.raises(FivetranError, match="group member role"):
        governance.sync(neo4j, "tenant", "key", "secret", 1)

    assert not neo4j.mock_calls


@pytest.mark.parametrize("principal", ["unlisted", "non-admin", "legacy-system-key"])
def test_optional_inventory_requires_verified_admin(mocker, principal):
    # Arrange
    payloads = optional_payloads("tenant")
    if principal == "unlisted":
        payloads["/v1/account/info"]["user_id"] = "other"
    elif principal == "non-admin":
        payloads["/v1/users"]["items"][0]["role"] = "Account Reviewer"
    else:
        payloads["/v1/account/info"]["system_key_id"] = "system-key"
    api = mock_api(mocker, payloads)

    # Act
    with FivetranClient("key", "secret") as client:
        snapshot = governance.read_snapshot(client, "tenant")

    # Assert
    assert api.call_count == 7
    assert snapshot.optional == {}
    assert all(snapshot.account[key] is False for key in OPTIONAL_STATUS)


@pytest.mark.parametrize(
    "path,value,status,missing",
    [
        (
            "/v1/teams/team/connections?cursor=next",
            403,
            "team_access_collected",
            "FivetranTeam",
        ),
        (
            "/v1/users/user/connections",
            {"items": [{"id": "unknown", "role": "Viewer"}]},
            "direct_connection_roles_collected",
            "HAS_DIRECT_CONNECTION_ROLE",
        ),
        (
            "/v1/external-logging",
            {"items": [{"id": "group", "service": "datadog_log"}]},
            "group_log_forwarding_collected",
            "FivetranGroupLogService",
        ),
        (
            "/v1/external-logging/account",
            404,
            "account_log_forwarding_collected",
            "FivetranAccountLogService",
        ),
    ],
)
def test_incomplete_optional_snapshot_is_not_empty(
    mocker, path, value, status, missing
):
    # Arrange
    payloads = optional_payloads("tenant")
    payloads[path] = value
    if "cursor" in path:
        payloads["/v1/teams/team/connections"]["next_cursor"] = "next"
    mock_api(mocker, payloads)

    # Act
    with FivetranClient("key", "secret") as client:
        snapshot = governance.read_snapshot(client, "tenant")

    # Assert
    assert missing not in snapshot.optional
    assert snapshot.resources["FivetranConnection"]
    assert {key for key in OPTIONAL_STATUS if snapshot.account[key] is False} == {
        status
    }
    assert "fixture-" not in repr(snapshot)
