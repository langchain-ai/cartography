from unittest.mock import Mock
from unittest.mock import patch

import pytest

from cartography.cli import CLI
from cartography.intel.gong import _transform
from cartography.intel.gong import sync


@pytest.mark.parametrize(
    ("scope", "row", "field", "expected"),
    [
        (
            "tenant-a",
            {"id": "123", "active": False, "emailAddress": "ignored@example.com"},
            "active",
            False,
        ),
        ("tenant-b", {"id": "123", "description": "ignored"}, "name", None),
        ("tenant-a/123", {"id": "456", "name": "Limited"}, "name", "Limited"),
    ],
)
def test_transform_keeps_only_scoped_id_provider_id_and_selected_field(
    scope, row, field, expected
):
    # Act and assert
    assert _transform(scope, row, field) == {
        "id": f"{scope}/{row['id']}",
        "provider_id": row["id"],
        field: expected,
    }


@pytest.mark.parametrize("tenant_id", ["", "a/b", "a b", "_a", "a" * 65])
def test_invalid_tenant_id_fails_before_writes(tenant_id):
    # Arrange
    session = Mock()
    client = Mock()

    # Act
    with pytest.raises(ValueError, match="tenant ID must be a slug"):
        sync(session, client, tenant_id, 1)

    # Assert
    assert not session.mock_calls
    assert not client.mock_calls


def test_cli_resolves_oauth_token_from_environment(monkeypatch):
    # Arrange
    cli = CLI(Mock(), "test")
    monkeypatch.setenv("TEST_GONG_TOKEN", "synthetic-access-token")

    # Act
    with patch("cartography.sync.run_with_config", return_value=0) as run:
        exit_code = cli.main(
            [
                "--neo4j-uri",
                "bolt://localhost:7687",
                "--selected-modules",
                "gong",
                "--gong-token-env-var",
                "TEST_GONG_TOKEN",
                "--gong-base-url",
                "https://company-test.api.gong.io",
                "--gong-tenant-id",
                "test-tenant",
            ],
        )

    # Assert
    assert exit_code == 0
    config = run.call_args.args[1]
    assert config.gong_token == "synthetic-access-token"
    assert config.gong_base_url == "https://company-test.api.gong.io"
    assert config.gong_tenant_id == "test-tenant"
