import json
from datetime import date
from datetime import timedelta
from urllib.parse import parse_qs
from urllib.parse import urlsplit

import pytest
import requests

from cartography.intel.parallel import sync
from cartography.intel.parallel.client import ParallelAPIError
from cartography.intel.parallel.resources import scoped_id
from tests.integration.util import check_nodes
from tests.integration.util import check_rels


@pytest.fixture(autouse=True)
def empty_graph(neo4j_session):
    neo4j_session.run("MATCH (n) DETACH DELETE n").consume()


def _sync_snapshot(
    neo4j_session,
    monkeypatch,
    org_id,
    tag,
    *,
    apps=True,
    usage=True,
    balance=True,
    fail=None,
):
    pages = 0

    def send(_session, request, **kwargs):
        nonlocal pages
        url = urlsplit(request.url)
        assert (
            request.method == "GET"
            and url.scheme == "https"
            and url.netloc == "api.parallel.ai"
        )
        assert request.headers["Authorization"] == "Bearer synthetic-token"
        assert kwargs["allow_redirects"] is False
        assert kwargs["timeout"] == (5, 30)
        response = requests.Response()
        response.url = request.url
        response.status_code = 200
        if url.path == "/account/service/v1/apps":
            body = {
                "apps": (
                    [
                        {
                            "org_id": org_id,
                            "org_name": org_id,
                            "app_id": "shared-id",
                            "app_name": "shared-name",
                        }
                    ]
                    if apps
                    else []
                )
            }
        elif url.path == "/account/service/v1/balance" and balance:
            body = {
                "org_id": org_id,
                "credit_balance_cents": 100,
                "pending_debit_balance_cents": 25,
                "will_invoice": False,
            }
        elif url.path == "/account/service/v1/usage":
            pages += 1
            params = parse_qs(url.query)
            start = date.fromisoformat(params["start_date"][0])
            item = {
                "app_name": "shared-name",
                "product": "Search",
                "quantity": 1,
                "total_cost_cents": 0.5,
                "currency": "USD",
            }
            body = {
                "usage": (
                    [
                        {
                            "start_time": f"{start}T00:00:00Z",
                            "end_time": f"{start + timedelta(days=1)}T00:00:00Z",
                            "line_items": [
                                dict(item, api_key_id="shared-key"),
                                dict(item, app_name=None, api_key_id=None),
                            ],
                        }
                    ]
                    if usage and pages == 1
                    else []
                )
            }
            if pages == 2:
                if fail == "denied":
                    response.status_code = 403
                elif fail == "timeout":
                    raise requests.ReadTimeout("Synthetic second-page read timeout")
                elif fail == "partial":
                    body["has_more"] = True
        else:
            raise AssertionError(f"Unexpected endpoint: {url.path}")
        response._content = json.dumps(body).encode()
        return response

    monkeypatch.setattr(requests.Session, "send", send)
    sync(
        neo4j_session,
        "synthetic-token",
        org_id,
        tag,
        usage_days=8,
        include_balance=balance,
    )


def test_scoped_joins_and_verified_empty_cleanup(neo4j_session, monkeypatch):
    # Arrange
    app_a = scoped_id("org-a", "shared-id")
    app_b = scoped_id("org-b", "shared-id")
    _sync_snapshot(neo4j_session, monkeypatch, "org-a", 1)

    # Act
    _sync_snapshot(neo4j_session, monkeypatch, "org-b", 2)

    # Assert
    assert check_rels(
        neo4j_session, "ParallelOrganization", "id", "ParallelApp", "id", "RESOURCE"
    ) == {("org-a", app_a), ("org-b", app_b)}
    assert check_nodes(
        neo4j_session, "ParallelBalance", ["id", "credit_balance_cents"]
    ) == {("org-a", 100), ("org-b", 100)}
    assert _billed_rows(neo4j_session) == {
        ("org-a", app_a, "shared-key", 1, 1),
        ("org-b", app_b, "shared-key", 2, 2),
        ("org-a", None, None, 1, None),
        ("org-b", None, None, 2, None),
    }
    assert {
        row["label"]
        for row in neo4j_session.run(
            "MATCH (n) UNWIND labels(n) AS label RETURN DISTINCT label"
        )
    } == {
        "ParallelOrganization",
        "ParallelApp",
        "ParallelBalance",
        "ParallelBilledUsage",
    }
    assert (
        neo4j_session.run(
            """
        MATCH (n)
        WHERE n.api_key_id IS NOT NULL
        RETURN collect(DISTINCT labels(n)) AS observed_on,
               count(CASE WHEN n.active IS NOT NULL OR n.status IS NOT NULL THEN 1 END) AS with_status
        """
        )
        .single(strict=True)
        .data()
        == {"observed_on": [["ParallelBilledUsage"]], "with_status": 0}
    )

    # Act
    _sync_snapshot(neo4j_session, monkeypatch, "org-a", 3, apps=False, usage=False)

    # Assert
    assert check_nodes(neo4j_session, "ParallelApp", ["id", "lastupdated"]) == {
        (app_b, 2)
    }
    assert check_nodes(
        neo4j_session, "ParallelBilledUsage", ["lastupdated", "api_key_id"]
    ) == {(2, "shared-key"), (2, None)}
    assert _billed_rows(neo4j_session) == {
        ("org-b", app_b, "shared-key", 2, 2),
        ("org-b", None, None, 2, None),
    }


def _billed_rows(neo4j_session):
    return {
        tuple(row.values())
        for row in neo4j_session.run(
            """
            MATCH (org:ParallelOrganization)-[:RESOURCE]->(usage:ParallelBilledUsage)
            OPTIONAL MATCH (usage)-[billed:BILLED_TO]->(app:ParallelApp)
            RETURN org.id, app.id, usage.api_key_id, usage.lastupdated, billed.lastupdated
            """,
        )
    }


@pytest.mark.parametrize(
    "fail, error",
    [
        ("denied", requests.HTTPError),
        ("timeout", requests.ReadTimeout),
        ("partial", ParallelAPIError),
        ("unverified", None),
    ],
)
def test_incomplete_read_never_prunes_previous_graph(
    neo4j_session, monkeypatch, fail, error
):
    # Arrange
    app_a = scoped_id("org-a", "shared-id")
    app_b = scoped_id("org-b", "shared-id")
    _sync_snapshot(neo4j_session, monkeypatch, "org-a", 1)
    _sync_snapshot(neo4j_session, monkeypatch, "org-b", 2)

    # Act
    if error is None:
        _sync_snapshot(
            neo4j_session, monkeypatch, "org-a", 3, apps=False, balance=False
        )
    else:
        with pytest.raises(error):
            _sync_snapshot(
                neo4j_session, monkeypatch, "org-a", 3, apps=False, fail=fail
            )

    # Assert
    assert check_nodes(neo4j_session, "ParallelApp", ["id", "lastupdated"]) == {
        (app_a, 1),
        (app_b, 2),
    }
    assert check_rels(
        neo4j_session, "ParallelOrganization", "id", "ParallelApp", "id", "RESOURCE"
    ) == {("org-a", app_a), ("org-b", app_b)}
    assert check_nodes(
        neo4j_session, "ParallelBilledUsage", ["lastupdated", "api_key_id"]
    ) == {
        (1, "shared-key"),
        (1, None),
        (2, "shared-key"),
        (2, None),
    }
    assert _billed_rows(neo4j_session) == {
        ("org-a", app_a, "shared-key", 1, 1),
        ("org-b", app_b, "shared-key", 2, 2),
        ("org-a", None, None, 1, None),
        ("org-b", None, None, 2, None),
    }
