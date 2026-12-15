from collections.abc import Iterator
from datetime import date
from datetime import timedelta
from typing import Any

import requests

BASE_URL = "https://api.parallel.ai/account/service/v1"
USAGE_PAGE_DAYS = 7
MAX_USAGE_DAYS = 30


class ParallelAPIError(ValueError):
    """An Account API response cannot be used for a complete sync."""


def get_object(
    session: requests.Session,
    endpoint: str,
    params: dict[str, str] | None = None,
) -> dict[str, Any]:
    response = session.get(
        f"{BASE_URL}/{endpoint}",
        params=params,
        timeout=(5, 30),
        allow_redirects=False,
    )
    response.raise_for_status()
    if (
        response.status_code != 200
        or "Content-Range" in response.headers
        or "next" in response.links
    ):
        raise ParallelAPIError(f"Parallel {endpoint} did not return a complete result")
    body = response.json()
    if not isinstance(body, dict) or any(
        body.get(field)
        for field in (
            "next_cursor",
            "next_page_token",
            "has_more",
            "truncated",
            "partial",
        )
    ):
        raise ParallelAPIError(f"Parallel {endpoint} did not return a complete object")
    return body


def records(body: dict[str, Any], field: str) -> list[dict[str, Any]]:
    value = body.get(field)
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise ParallelAPIError(f"Parallel response is missing a valid {field} list")
    return value


def usage_pages(
    session: requests.Session,
    start: date,
    end: date,
) -> Iterator[tuple[date, date, list[dict[str, Any]]]]:
    while start < end:
        page_end = min(start + timedelta(days=USAGE_PAGE_DAYS), end)
        body = get_object(
            session,
            "usage",
            {
                "start_date": start.isoformat(),
                "end_date": page_end.isoformat(),
                "interval": "daily",
            },
        )
        yield start, page_end, records(body, "usage")
        start = page_end
