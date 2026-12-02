import base64
import json
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from cartography.intel.googleworkspace import ORG_UNITS_SCOPE
from cartography.intel.googleworkspace import start_googleworkspace_ingestion


def _build_oauth_config(scopes: list[str]) -> MagicMock:
    payload = {
        "client_id": "client-id.apps.googleusercontent.com",
        "client_secret": "client-secret",
        "refresh_token": "refresh-token",
        "token_uri": "https://oauth2.googleapis.com/token",
        "scopes": scopes,
    }
    config = MagicMock()
    config.googleworkspace_auth_method = "oauth"
    config.googleworkspace_sync_org_units = False
    config.googleworkspace_config = base64.b64encode(
        json.dumps(payload).encode()
    ).decode()
    config.update_tag = 1234567890
    return config


@pytest.mark.parametrize(
    ("scopes", "expect_oauth_app_sync", "expect_org_unit_sync"),
    [
        (
            [
                "https://www.googleapis.com/auth/admin.directory.customer.readonly",
                "https://www.googleapis.com/auth/admin.directory.user.readonly",
                "https://www.googleapis.com/auth/admin.directory.user.security",
                "https://www.googleapis.com/auth/cloud-identity.groups.readonly",
                ORG_UNITS_SCOPE,
            ],
            True,
            True,
        ),
        (
            [
                "https://www.googleapis.com/auth/admin.directory.customer.readonly",
                "https://www.googleapis.com/auth/admin.directory.user.readonly",
                "https://www.googleapis.com/auth/cloud-identity.groups.readonly",
            ],
            False,
            False,
        ),
    ],
    ids=["optional-scopes-granted", "optional-scopes-withheld"],
)
@patch("cartography.intel.googleworkspace.org_units.sync_googleworkspace_org_units")
@patch("cartography.intel.googleworkspace.oauth_apps.sync_googleworkspace_oauth_apps")
@patch("cartography.intel.googleworkspace.groups.sync_googleworkspace_groups")
@patch(
    "cartography.intel.googleworkspace.users.sync_googleworkspace_users",
    return_value=["user-1"],
)
@patch(
    "cartography.intel.googleworkspace.tenant.sync_googleworkspace_tenant",
    return_value="ABC123CD",
)
@patch("cartography.intel.googleworkspace._initialize_resources")
@patch("google.oauth2.credentials.Credentials.refresh")
def test_optional_syncs_require_their_scopes(
    mock_refresh,
    mock_initialize_resources,
    mock_sync_tenant,
    mock_sync_users,
    mock_sync_groups,
    mock_sync_oauth_apps,
    mock_sync_org_units,
    scopes,
    expect_oauth_app_sync,
    expect_org_unit_sync,
):
    start_googleworkspace_ingestion(MagicMock(), _build_oauth_config(scopes))

    assert mock_sync_oauth_apps.called is expect_oauth_app_sync
    assert mock_sync_org_units.called is expect_org_unit_sync
    mock_sync_groups.assert_called_once()
