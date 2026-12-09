import pytest
import requests
import responses

import cartography.intel.datadog
from cartography.config import Config
from tests.data.datadog import api
from tests.data.datadog import data_governance as fixtures

BASE = api.FakeDatadogAPI.base_url
LABELS = {
    "DatadogLogDestination",
    "DatadogLogArchive",
    "DatadogLogIndex",
    "DatadogScanningGroup",
}


def _sync(graph, monkeypatch, provider, update_tag, payloads):
    with (
        responses.RequestsMock(assert_all_requests_are_fired=False) as mock,
        requests.Session() as transport,
    ):
        original_get = provider.get

        def get(url, **kwargs):
            path = url.removeprefix(BASE)
            if path in payloads:
                return transport.get(url, **kwargs)
            return original_get(url, **kwargs)

        for path, body in payloads.items():
            if isinstance(body, int):
                mock.get(BASE + path, status=body, json={"errors": [fixtures.SECRET]})
            else:
                mock.get(BASE + path, json=body)
        with monkeypatch.context() as patch:
            patch.setattr(provider, "get", get)
            patch.setattr(
                cartography.intel.datadog, "build_session", lambda *_: provider
            )
            cartography.intel.datadog.start_datadog_ingestion(
                graph,
                Config(
                    neo4j_uri="bolt://localhost:7687",
                    update_tag=update_tag,
                    datadog_app_key="synthetic",
                    datadog_data_governance=True,
                ),
            )


def _snapshot(graph, org_id):
    return {
        row["kind"]: (row["props"], row["tag"])
        for row in graph.run(
            """
            MATCH (:DatadogOrganization {id: $org})-[r:RESOURCE]->(n)
            UNWIND labels(n) AS label
            WITH n, r, label WHERE label IN $labels
            RETURN label AS kind, properties(n) AS props, r.lastupdated AS tag
            """,
            org=org_id,
            labels=sorted(LABELS),
        )
    }


def test_successful_cleanup_is_scoped_by_org_and_source(neo4j_session, monkeypatch):
    # Arrange
    primary = api.FakeDatadogAPI()
    other = api.other_org_api()
    neo4j_session.run(
        "MATCH (o:DatadogOrganization)-[:RESOURCE]->(n) DETACH DELETE o, n"
    ).consume()
    _sync(neo4j_session, monkeypatch, primary, 1, fixtures.config_responses())
    other_payloads = fixtures.config_responses(enabled=False)
    other_payloads[fixtures.ARCHIVES]["data"][0]["attributes"]["destination"] = None
    _sync(neo4j_session, monkeypatch, other, 2, other_payloads)
    a = _snapshot(neo4j_session, api.ORG_ID)
    b = _snapshot(neo4j_session, api.OTHER_ORG_ID)
    refresh = fixtures.config_responses()
    refresh[fixtures.DESTINATIONS] = {"data": []}
    refresh[fixtures.ARCHIVES] = {"data": []}
    refresh[fixtures.ARCHIVE_ORDER] = 403
    refresh[fixtures.SCANNER] = 404

    # Act
    _sync(neo4j_session, monkeypatch, primary, 3, refresh)

    # Assert
    assert a.keys() == b.keys() == LABELS
    assert {props["id"] for props, _ in a.values()}.isdisjoint(
        props["id"] for props, _ in b.values()
    )
    assert fixtures.SECRET not in repr((a, b))
    assert "destination_type" not in b["DatadogLogArchive"][0]
    assert a["DatadogScanningGroup"][0]["enabled"] is True
    assert b["DatadogScanningGroup"][0]["enabled"] is False
    current = _snapshot(neo4j_session, api.ORG_ID)
    assert current.keys() == LABELS - {"DatadogLogDestination"}
    assert current["DatadogLogArchive"] == a["DatadogLogArchive"]
    assert current["DatadogScanningGroup"] == a["DatadogScanningGroup"]
    assert (
        current["DatadogLogIndex"][0]["lastupdated"]
        == current["DatadogLogIndex"][1]
        == 3
    )
    assert _snapshot(neo4j_session, api.OTHER_ORG_ID) == b


@pytest.mark.parametrize(
    ("case", "failed_label"),
    [
        ("order-mismatch", "DatadogLogIndex"),
        ("missing-rule", "DatadogScanningGroup"),
        ("schema-drift", "DatadogScanningGroup"),
        ("http-failure", "DatadogScanningGroup"),
    ],
)
def test_failed_source_preserves_prior_graph_and_other_sources_sync(
    neo4j_session,
    monkeypatch,
    caplog,
    case,
    failed_label,
):
    # Arrange
    neo4j_session.run(
        "MATCH (o:DatadogOrganization)-[:RESOURCE]->(n) DETACH DELETE o, n"
    ).consume()
    provider = api.FakeDatadogAPI()
    _sync(neo4j_session, monkeypatch, provider, 1, fixtures.config_responses())
    before = _snapshot(neo4j_session, api.ORG_ID)
    refresh = fixtures.config_responses(enabled=False)
    refresh[fixtures.DESTINATIONS] = {"data": []}
    if case == "order-mismatch":
        refresh[fixtures.INDEX_ORDER] = {"index_names": []}
    elif case == "missing-rule":
        refresh[fixtures.SCANNER]["included"].pop()
    elif case == "schema-drift":
        refresh[fixtures.SCANNER]["included"][0]["attributes"] = fixtures.SECRET
    else:
        refresh[fixtures.SCANNER] = 503

    # Act
    _sync(neo4j_session, monkeypatch, provider, 2, refresh)

    # Assert
    assert before.keys() == LABELS
    after = _snapshot(neo4j_session, api.ORG_ID)
    assert after.keys() == LABELS - {"DatadogLogDestination"}
    assert after[failed_label] == before[failed_label]
    assert all(tag == 2 for label, (_, tag) in after.items() if label != failed_label)
    assert "configuration read failed or was incomplete" in caplog.text
    assert fixtures.SECRET not in caplog.text
    updated = {
        row["label"]
        for row in neo4j_session.run(
            """
            MATCH (o:DatadogOrganization {id: $org})
            WHERE o.lastupdated = 2
            OPTIONAL MATCH (o)-[:RESOURCE]->(n) WHERE n.lastupdated = 2
            UNWIND labels(o) + labels(n) AS label
            RETURN DISTINCT label
            """,
            org=api.ORG_ID,
        )
    }
    assert updated >= {
        "DatadogOrganization",
        "DatadogUser",
        "DatadogRole",
        "DatadogTeam",
        "DatadogAPIKey",
        "DatadogAWSIntegration",
        "DatadogAuthNMapping",
    }
