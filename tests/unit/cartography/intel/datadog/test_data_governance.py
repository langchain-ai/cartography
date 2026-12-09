import pytest
import requests
import responses

from cartography.intel.datadog import data_governance
from cartography.intel.datadog.util import DatadogIncompleteListError
from tests.data.datadog import data_governance as fixtures

BASE = "https://datadog.example.test"


@responses.activate
def test_fixed_gets_and_allowlisted_projection():
    # Arrange
    payloads = fixtures.config_responses()
    for path, payload in payloads.items():
        responses.get(BASE + path, json=payload)

    # Act
    with requests.Session() as session:
        snapshot = data_governance.read(session, BASE)

    # Assert
    assert {call.request.url for call in responses.calls} == {
        BASE + path for path in payloads
    }
    assert len(responses.calls) == 6
    assert all(call.request.method == "GET" for call in responses.calls)
    actual = {schema.label: rows[0] for schema, rows in snapshot}
    assert fixtures.SECRET not in repr(actual)
    assert actual == {
        "DatadogLogDestination": {
            "provider_id": "shared",
            "enabled": True,
            "destination_type": "http",
        },
        "DatadogLogArchive": {
            "provider_id": "shared",
            "destination_type": "s3",
            "order": 0,
        },
        "DatadogLogIndex": {
            "provider_id": data_governance._index_key(fixtures.SECRET),
            "retention_days": 7,
            "total_retention_days": 30,
            "order": 0,
        },
        "DatadogScanningGroup": {
            "provider_id": "shared",
            "enabled": True,
            "products": ["apm", "logs"],
            "rule_count": 1,
            "enabled_rule_count": 1,
            "redaction_modes": ["replacement_string"],
        },
    }


@pytest.mark.parametrize(
    "case",
    [
        "redirect",
        "bytes",
        "items",
        "malformed",
        "pagination",
        "duplicate",
        "non-string-type",
        "overlong-type",
    ],
)
@responses.activate(assert_all_requests_are_fired=False)
def test_rejects_unbounded_or_incomplete_destination_reads(case, monkeypatch, caplog):
    # Arrange
    path = BASE + fixtures.DESTINATIONS
    body = fixtures.config_responses()[fixtures.DESTINATIONS]
    if case == "redirect":
        responses.get(
            path,
            status=302,
            headers={"Location": f"https://other.example.test/{fixtures.SECRET}"},
        )
    elif case == "malformed":
        responses.get(path, body=fixtures.SECRET)
    else:
        if case == "bytes":
            monkeypatch.setattr(data_governance, "MAX_RESPONSE_BYTES", 8)
        elif case == "items":
            monkeypatch.setattr(data_governance, "MAX_ITEMS", 0)
        elif case == "pagination":
            body["meta"] = {"page": {"total_count": 2}}
        elif case == "duplicate":
            body["data"] *= 2
        else:
            body["data"][0]["attributes"]["forwarder_destination"]["type"] = (
                123 if case == "non-string-type" else fixtures.SECRET * 128
            )
        responses.get(path, json=body)

    for endpoint, payload in fixtures.config_responses().items():
        if endpoint != fixtures.DESTINATIONS:
            responses.get(BASE + endpoint, json=payload)

    # Act
    with requests.Session() as session:
        snapshot = data_governance.read(session, BASE)

    # Assert
    assert "DatadogLogDestination" not in {schema.label for schema, _ in snapshot}
    assert sum(call.request.url == path for call in responses.calls) == 1
    assert "Skipping Datadog custom log destinations" in caplog.text
    assert fixtures.SECRET not in caplog.text


@pytest.mark.parametrize(
    "envelope",
    [
        {"meta": {"page": {"total_count": 2}}},
        {"meta": {"pagination": {"next_cursor": fixtures.SECRET}}},
        {"links": {"next": fixtures.SECRET}},
        {"errors": [fixtures.SECRET]},
        {"links": None},
        {"meta": []},
    ],
)
@responses.activate
def test_scanner_rejects_incomplete_or_invalid_envelopes(envelope):
    # Arrange
    body = fixtures.config_responses()[fixtures.SCANNER]
    responses.get(BASE + fixtures.SCANNER, json={**body, **envelope})

    # Act and assert
    with requests.Session() as session, pytest.raises(DatadogIncompleteListError):
        data_governance._get(session, BASE, fixtures.SCANNER)


@pytest.mark.parametrize("missing", [False, True])
def test_archive_destination_is_nullable(missing):
    # Arrange
    payloads = fixtures.config_responses()
    attrs = payloads[fixtures.ARCHIVES]["data"][0]["attributes"]
    if missing:
        del attrs["destination"]
    else:
        attrs["destination"] = None

    # Act
    rows = data_governance._archives(payloads.__getitem__)

    # Assert
    assert rows == [{"provider_id": "shared", "destination_type": None, "order": 0}]


@pytest.mark.parametrize("empty", [None, [], "missing"])
def test_unconfigured_scanner(empty):
    # Arrange
    body = fixtures.config_responses()[fixtures.SCANNER]
    groups = body["data"]["relationships"]["groups"]
    if empty == "missing":
        del groups["data"]
        del body["included"]
    else:
        groups["data"] = body["included"] = empty

    # Act
    rows = data_governance._scanning_groups(lambda _: body)

    # Assert
    assert rows == []


def test_unrecognized_enum_values_are_not_projected_or_logged(caplog):
    # Arrange
    payloads = fixtures.config_responses()
    payloads[fixtures.DESTINATIONS]["data"][0]["attributes"]["forwarder_destination"][
        "type"
    ] = fixtures.SECRET
    payloads[fixtures.ARCHIVES]["data"][0]["attributes"]["destination"][
        "type"
    ] = fixtures.SECRET
    group, rule = payloads[fixtures.SCANNER]["included"]
    group["attributes"]["product_list"] = ["logs", fixtures.SECRET]
    rule["attributes"]["text_replacement"]["type"] = fixtures.SECRET

    # Act
    destination = data_governance._destinations(payloads.__getitem__)[0]
    archive = data_governance._archives(payloads.__getitem__)[0]
    scanner = data_governance._scanning_groups(payloads.__getitem__)[0]

    # Assert
    assert destination["destination_type"] == archive["destination_type"] == "unknown"
    assert scanner["products"] == ["logs", "unknown"]
    assert scanner["redaction_modes"] == ["unknown"]
    assert fixtures.SECRET not in repr((destination, archive, scanner)) + caplog.text
