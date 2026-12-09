from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

import cartography.cli


@pytest.mark.parametrize("enabled", [False, True])
def test_datadog_data_governance_cli_config(enabled):
    # Arrange
    cli = cartography.cli.CLI(MagicMock(), "test")
    args = ["--neo4j-uri", "bolt://localhost:7687", "--selected-modules", "datadog"]
    if enabled:
        args.append("--datadog-data-governance")

    # Act
    with patch("cartography.sync.run_with_config", return_value=0) as run:
        exit_code = cli.main(args)

    # Assert
    assert exit_code == 0
    assert run.call_args.args[1].datadog_data_governance is enabled
