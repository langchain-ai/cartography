import json
from datetime import date
from unittest.mock import Mock

import pytest
import requests

from cartography.config import Config
from cartography.intel.parallel import client
from cartography.intel.parallel import start_parallel_ingestion
from cartography.intel.parallel.resources import scoped_id
from cartography.intel.parallel.resources import transform_apps
from cartography.intel.parallel.resources import transform_usage


def test_unconfigured_module_does_not_sync(monkeypatch):
    # Arrange
    session = Mock()
    sync = Mock()
    monkeypatch.setattr("cartography.intel.parallel.sync", sync)

    # Act
    start_parallel_ingestion(session, Config("bolt://unused"))

    # Assert
    sync.assert_not_called()


def test_usage_pages_split_into_contiguous_daily_windows():
    # Arrange
    session = Mock(spec=requests.Session)
    response = requests.Response()
    response.status_code = 200
    response._content = b'{"usage": []}'
    session.get.return_value = response

    # Act
    pages = list(client.usage_pages(session, date(2026, 1, 26), date(2026, 2, 10)))

    # Assert
    bounds = [
        ("2026-01-26", "2026-02-02"),
        ("2026-02-02", "2026-02-09"),
        ("2026-02-09", "2026-02-10"),
    ]
    assert [(start.isoformat(), end.isoformat()) for start, end, _ in pages] == bounds
    assert [call.kwargs["params"] for call in session.get.call_args_list] == [
        {"start_date": start, "end_date": end, "interval": "daily"}
        for start, end in bounds
    ]


@pytest.mark.parametrize(
    "status, payload",
    [(206, {"usage": []}), (200, {"usage": [], "next_cursor": "more"}), (200, {})],
)
def test_partial_page_is_not_a_successful_empty_read(status, payload):
    # Arrange
    session = Mock(spec=requests.Session)
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(payload).encode()
    session.get.return_value = response

    # Act and assert
    with pytest.raises(client.ParallelAPIError):
        list(client.usage_pages(session, date(2026, 1, 1), date(2026, 1, 2)))


def test_usage_preserves_nullable_dimensions_and_only_joins_unique_current_apps():
    # Arrange
    applications = [
        {"org_id": "org", "org_name": "Org", "app_id": str(idx), "app_name": name}
        for idx, name in enumerate(("unique", "duplicate", "duplicate"))
    ]
    _, by_name, _ = transform_apps(applications, "org")
    base = {
        "product": "Search",
        "quantity": 2,
        "total_cost_cents": 0.25,
        "currency": "USD",
    }
    spans = [
        {
            "start_time": "2026-02-01T00:00:00Z",
            "end_time": "2026-02-02T00:00:00Z",
            "line_items": [
                dict(base, app_name="unique", api_key_id="used", api_key_name=None),
                dict(
                    base, app_name="unique", api_key_id="used", api_key_name="renamed"
                ),
                dict(base, app_name="duplicate", api_key_id=None),
                dict(base, app_name="removed", api_key_id="used"),
                base,
            ],
        }
    ]

    # Act
    rows = list(
        transform_usage(spans, date(2026, 2, 1), date(2026, 2, 2), "org", by_name)
    )

    # Assert
    assert {
        (row["app_name"], row["matched_app_id"], row["api_key_id"]) for row in rows
    } == {
        ("unique", scoped_id("org", "0"), "used"),
        ("duplicate", None, None),
        ("removed", None, "used"),
        (None, None, None),
    }
    unique = next(row for row in rows if row["app_name"] == "unique")
    assert (unique["quantity"], unique["total_cost_cents"]) == (4, 0.5)
    assert all("api_key_name" not in row for row in rows)
    assert scoped_id("a/b", "c") != scoped_id("a", "b/c")


def test_app_listing_cannot_cross_organization_scope():
    # Arrange
    rows = [
        {"org_id": "other", "org_name": "Other", "app_id": "id", "app_name": "name"}
    ]

    # Act and assert
    with pytest.raises(client.ParallelAPIError, match="configured organization"):
        transform_apps(rows, "expected")
