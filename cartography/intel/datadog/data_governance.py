import hashlib
import json
import logging
import re
from collections.abc import Callable
from functools import partial
from typing import Any

import neo4j
import requests

from cartography.client.core.tx import load
from cartography.graph.job import GraphJob
from cartography.intel.datadog.util import DatadogIncompleteListError
from cartography.intel.datadog.util import optional_read
from cartography.intel.datadog.util import TIMEOUT
from cartography.models.core.nodes import CartographyNodeSchema
from cartography.models.datadog.data_governance import DatadogLogArchiveSchema
from cartography.models.datadog.data_governance import DatadogLogDestinationSchema
from cartography.models.datadog.data_governance import DatadogLogIndexSchema
from cartography.models.datadog.data_governance import DatadogScanningGroupSchema

logger = logging.getLogger(__name__)

MAX_RESPONSE_BYTES = 8 * 1024 * 1024
MAX_ITEMS = 10_000
OPAQUE_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
CONFIG = "/api/v2/sensitive-data-scanner/config"
GROUP = "sensitive_data_scanner_group"
RULE = "sensitive_data_scanner_rule"
PRODUCTS = {"logs", "rum", "events", "apm"}
MODES = {
    "none",
    "hash",
    "replacement_string",
    "partial_replacement_from_beginning",
    "partial_replacement_from_end",
}

Rows = list[dict[str, Any]]
Snapshot = list[tuple[CartographyNodeSchema, Rows]]
Getter = Callable[[str], dict[str, Any]]


def _get(session: requests.Session, base_url: str, path: str) -> dict[str, Any]:
    try:
        with session.get(
            f"{base_url}{path}",
            timeout=TIMEOUT,
            allow_redirects=False,
            stream=True,
        ) as response:
            status = response.status_code
            if status in (403, 404):
                raise requests.HTTPError(response=response)
            if status != 200:
                raise DatadogIncompleteListError(
                    f"Datadog {path} returned HTTP {status}."
                )
            data = bytearray()
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if len(data) + len(chunk) > MAX_RESPONSE_BYTES:
                    raise DatadogIncompleteListError(
                        f"Datadog {path} exceeded the response limit."
                    )
                data.extend(chunk)
            body = json.loads(data)
    except requests.HTTPError as error:
        if error.response is not None and error.response.status_code in (403, 404):
            raise
        raise DatadogIncompleteListError(f"Datadog {path} request failed.") from None
    except (requests.RequestException, ValueError, RecursionError):
        raise DatadogIncompleteListError(
            f"Datadog {path} request or decoding failed."
        ) from None
    if (
        not isinstance(body, dict)
        or body.get("errors")
        or any(
            not isinstance(body[key], dict)
            or any(body[key].get(field) for field in fields)
            for key, fields in (("links", ("next",)), ("meta", ("page", "pagination")))
            if key in body
        )
    ):
        raise DatadogIncompleteListError(
            f"Datadog {path} returned an unexpected response envelope."
        )
    return body


def _require(condition: bool) -> None:
    if not condition:
        raise DatadogIncompleteListError(
            "Unexpected or incomplete configuration listing."
        )


def _items(value: Any) -> list[Any]:
    if not isinstance(value, list) or len(value) > MAX_ITEMS:
        raise DatadogIncompleteListError("Expected a bounded configuration list.")
    return value


def _id(value: Any) -> str:
    _require(isinstance(value, str) and OPAQUE_ID.fullmatch(value) is not None)
    return value


def _enum(value: Any, allowed: set[str]) -> str:
    _require(isinstance(value, str) and 0 < len(value) <= 128)
    return value if value in allowed else "unknown"


def _bool(value: Any) -> bool:
    _require(type(value) is bool)
    return value


def _days(value: Any) -> int | None:
    _require(value is None or (type(value) is int and 0 <= value <= 2**31 - 1))
    return value


def _index_key(value: Any) -> str:
    _require(isinstance(value, str) and 0 < len(value) <= 256)
    return hashlib.sha256(value.encode()).hexdigest()


def _unique(values: list[str]) -> set[str]:
    unique = set(values)
    _require(len(unique) == len(values))
    return unique


def _ids(value: Any, resource_type: str) -> list[str]:
    ids = []
    for item in _items(value):
        _require(item["type"] == resource_type)
        ids.append(_id(item["id"]))
    _unique(ids)
    return ids


def _destinations(get: Getter) -> Rows:
    rows = []
    for item in _items(get("/api/v2/logs/config/custom-destinations")["data"]):
        _require(item["type"] == "custom_destination")
        attrs = item["attributes"]
        rows.append(
            {
                "provider_id": _id(item["id"]),
                "enabled": _bool(attrs["enabled"]),
                "destination_type": _enum(
                    attrs["forwarder_destination"]["type"],
                    {
                        "http",
                        "splunk_hec",
                        "elasticsearch",
                        "microsoft_sentinel",
                    },
                ),
            }
        )
    return rows


def _with_order(rows: Rows, order: list[str]) -> Rows:
    _require(_unique(order) == _unique([row["provider_id"] for row in rows]))
    positions = {key: i for i, key in enumerate(order)}
    return [dict(row, order=positions[row["provider_id"]]) for row in rows]


def _archives(get: Getter) -> Rows:
    rows = []
    for item in _items(get("/api/v2/logs/config/archives")["data"]):
        _require(item["type"] == "archives")
        destination = item["attributes"].get("destination")
        rows.append(
            {
                "provider_id": _id(item["id"]),
                "destination_type": (
                    None
                    if destination is None
                    else _enum(destination["type"], {"s3", "gcs", "azure"})
                ),
            }
        )
    order = get("/api/v2/logs/config/archive-order")["data"]
    _require(order["type"] == "archive_order")
    return _with_order(
        rows, [_id(key) for key in _items(order["attributes"]["archive_ids"])]
    )


def _indexes(get: Getter) -> Rows:
    rows = [
        {
            "provider_id": _index_key(item["name"]),
            "retention_days": _days(item.get("num_retention_days")),
            "total_retention_days": _days(item.get("num_flex_logs_retention_days")),
        }
        for item in _items(get("/api/v1/logs/config/indexes")["indexes"])
    ]
    order = get("/api/v1/logs/config/index-order")["index_names"]
    return _with_order(rows, [_index_key(key) for key in _items(order)])


def _empty_if_null(value: Any, empty: Any) -> Any:
    return empty if value is None else value


def _scanning_groups(get: Getter) -> Rows:
    body = get(CONFIG)
    config = body["data"]
    _require(config["type"] == "sensitive_data_scanner_configuration")
    relationships = _empty_if_null(config.get("relationships"), {})
    groups = _empty_if_null(relationships.get("groups"), {})
    group_ids = _ids(_empty_if_null(groups.get("data"), []), GROUP)
    included: dict[str, dict[str, Any]] = {GROUP: {}, RULE: {}}
    for item in _items(_empty_if_null(body.get("included"), [])):
        key = _id(item["id"])
        bucket = included[item["type"]]
        _require(key not in bucket)
        bucket[key] = item
    _require(set(group_ids) == included[GROUP].keys())
    seen_rules: set[str] = set()
    rows = []
    for key in group_ids:
        group = included[GROUP][key]
        attrs = group["attributes"]
        rule_ids = _ids(group["relationships"]["rules"]["data"], RULE)
        _require(not seen_rules.intersection(rule_ids))
        seen_rules.update(rule_ids)
        modes = []
        for rule_id in rule_ids:
            rule = included[RULE][rule_id]
            parent = rule["relationships"]["group"]["data"]
            _require(parent["type"] == GROUP and parent["id"] == key)
            rule_attrs = rule["attributes"]
            if _bool(rule_attrs["is_enabled"]):
                modes.append(_enum(rule_attrs["text_replacement"]["type"], MODES))
        rows.append(
            {
                "provider_id": key,
                "enabled": _bool(attrs["is_enabled"]),
                "products": sorted(
                    {
                        _enum(product, PRODUCTS)
                        for product in _items(attrs["product_list"])
                    }
                ),
                "rule_count": len(rule_ids),
                "enabled_rule_count": len(modes),
                "redaction_modes": sorted(set(modes)),
            }
        )
    _require(seen_rules == included[RULE].keys())
    return rows


SOURCES = (
    (
        "custom log destinations",
        "logs_read_config",
        _destinations,
        DatadogLogDestinationSchema(),
    ),
    (
        "log archives and order",
        "logs_read_archives` and `logs_read_config",
        _archives,
        DatadogLogArchiveSchema(),
    ),
    ("log indexes and order", "logs_read_config", _indexes, DatadogLogIndexSchema()),
    (
        "Sensitive Data Scanner",
        "data_scanner_read",
        _scanning_groups,
        DatadogScanningGroupSchema(),
    ),
)


def read(session: requests.Session, base_url: str) -> Snapshot:
    snapshot: Snapshot = []
    get = partial(_get, session, base_url)
    for source, permission, project, schema in SOURCES:
        try:
            rows = optional_read(source, permission, partial(project, get))
            if rows is not None:
                _unique([row["provider_id"] for row in rows])
                snapshot.append((schema, rows))
        except (
            DatadogIncompleteListError,
            KeyError,
            TypeError,
            AttributeError,
            ValueError,
            requests.RequestException,
        ):
            logger.warning(
                "Skipping Datadog %s: configuration read failed or was incomplete. "
                "Existing data for this source is unchanged.",
                source,
            )
    return snapshot


def load_and_cleanup(
    session: neo4j.Session,
    snapshot: Snapshot,
    org_id: str,
    update_tag: int,
) -> None:
    for schema, rows in snapshot:
        load(
            session,
            schema,
            [
                dict(row, id=f"{org_id}/{schema.label}/{row['provider_id']}")
                for row in rows
            ],
            lastupdated=update_tag,
            ORG_ID=org_id,
        )
        GraphJob.from_node_schema(
            schema,
            {"ORG_ID": org_id, "UPDATE_TAG": update_tag},
        ).run(session)
