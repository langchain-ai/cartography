import json
import math
from collections.abc import Iterator
from datetime import date
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from typing import Any

from cartography.intel.parallel.client import ParallelAPIError
from cartography.intel.parallel.client import records


def scoped_id(*parts: str | None) -> str:
    return json.dumps(parts, separators=(",", ":"))


def text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ParallelAPIError(f"Parallel returned an invalid {field}")
    return value


def optional_text(value: Any, field: str) -> str | None:
    return None if value is None else text(value, field)


def number(value: Any, field: str) -> float:
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ParallelAPIError(f"Parallel returned an invalid {field}")
    return float(value)


def transform_apps(
    rows: list[dict[str, Any]],
    org_id: str,
) -> tuple[str | None, dict[str, str | None], list[dict[str, Any]]]:
    org_name = None
    by_name: dict[str, str | None] = {}
    app_ids: set[str] = set()
    apps = []
    for row in rows:
        if row["org_id"] != org_id:
            raise ParallelAPIError(
                "Parallel app listing does not match the configured organization"
            )
        name = text(row["app_name"], "app_name")
        app_id = text(row["app_id"], "app_id")
        current_org_name = text(row["org_name"], "org_name")
        if app_id in app_ids or (org_name is not None and org_name != current_org_name):
            raise ParallelAPIError("Parallel returned an inconsistent app listing")
        org_name = current_org_name
        app_ids.add(app_id)
        identifier = scoped_id(org_id, app_id)
        by_name[name] = identifier if name not in by_name else None
        apps.append({"id": identifier, "app_id": app_id, "name": name})
    return org_name, by_name, apps


def transform_balance(body: dict[str, Any], org_id: str) -> dict[str, Any]:
    if body["org_id"] != org_id:
        raise ParallelAPIError(
            "Parallel balance does not match the configured organization"
        )
    will_invoice = body["will_invoice"]
    if not isinstance(will_invoice, bool):
        raise ParallelAPIError("Parallel returned an invalid will_invoice")
    return {
        "id": org_id,
        "credit_balance_cents": number(
            body["credit_balance_cents"], "credit_balance_cents"
        ),
        "pending_debit_balance_cents": number(
            body["pending_debit_balance_cents"], "pending_debit_balance_cents"
        ),
        "will_invoice": will_invoice,
    }


def _utc_midnight(value: Any) -> datetime:
    timestamp = datetime.fromisoformat(text(value, "usage timestamp"))
    if timestamp.utcoffset() != timedelta(0) or timestamp != datetime.combine(
        timestamp.date(),
        datetime.min.time(),
        timezone.utc,
    ):
        raise ParallelAPIError(
            "Parallel returned a usage span that is not at UTC midnight"
        )
    return timestamp


def transform_usage(
    spans: list[dict[str, Any]],
    start: date,
    end: date,
    org_id: str,
    apps_by_name: dict[str, str | None],
) -> Iterator[dict[str, Any]]:
    seen_days: set[date] = set()
    for span in spans:
        first = _utc_midnight(span["start_time"])
        last = _utc_midnight(span["end_time"])
        day = first.date()
        if (
            not start <= day < end
            or last - first != timedelta(days=1)
            or day in seen_days
        ):
            raise ParallelAPIError(
                "Parallel returned a duplicate or out-of-window daily usage span"
            )
        seen_days.add(day)
        aggregates: dict[str, dict[str, Any]] = {}
        for item in records(span, "line_items"):
            app_name = optional_text(item.get("app_name"), "app_name")
            key_id = optional_text(item.get("api_key_id"), "api_key_id")
            product = text(item["product"], "product")
            processor = optional_text(item.get("processor"), "processor")
            currency = text(item["currency"], "currency")
            identifier = scoped_id(
                org_id, day.isoformat(), app_name, key_id, product, processor, currency
            )
            row = aggregates.setdefault(
                identifier,
                {
                    "id": identifier,
                    "date": day.isoformat(),
                    "app_name": app_name,
                    "matched_app_id": (
                        apps_by_name.get(app_name) if app_name is not None else None
                    ),
                    "api_key_id": key_id,
                    "product": product,
                    "processor": processor,
                    "currency": currency,
                    "quantity": 0.0,
                    "total_cost_cents": 0.0,
                },
            )
            for field in ("quantity", "total_cost_cents"):
                row[field] = number(row[field] + number(item[field], field), field)
        yield from aggregates.values()
