import re
import time
from collections.abc import Iterator
from typing import Any

import requests

from cartography.helpers import normalize_email_for_matching

_GONG_ORIGIN = re.compile(
    r"(?:https://)?([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.api\.gong\.io)/?",
    re.IGNORECASE | re.ASCII,
)
_BEARER_TOKEN = re.compile(r"[A-Za-z0-9._~+/\-]+=*")
_PROVIDER_ID = re.compile(r"[0-9]{1,20}")
_LOGIN_EMAIL = re.compile(r"[^@\s\x00-\x1f\x7f]+@[^@\s\x00-\x1f\x7f]+")
_USERS_PATH = "/v2/users"
_USERS_PAGE_SIZE = 100
_MAX_USER_PAGES = 1000
_TIMEOUT = (5, 30)
_MIN_REQUEST_INTERVAL = 0.35
_MAX_ATTEMPTS = 4
_RETRY_STATUSES = {429, 500, 502, 503, 504}
_MAX_RETRY_DELAY = 8
_PAGINATION_FIELDS = {
    "records",
    "cursor",
    "pagination",
    "totalRecords",
    "currentPageNumber",
    "currentPageSize",
}


class GongReadError(RuntimeError):
    """A Gong governance read failed or returned an invalid response."""


def _retry_delay(attempt: int, retry_after: str) -> float:
    seconds = retry_after.strip()
    requested = float(seconds) if seconds.isascii() and seconds.isdecimal() else 0
    return max(float(2**attempt), requested)


def _valid_id(value: Any) -> bool:
    return isinstance(value, str) and _PROVIDER_ID.fullmatch(value) is not None


def _project_rows(
    rows: list[Any],
    path: str,
    seen_ids: set[str],
    field: tuple[str, type] | None,
) -> list[dict[str, Any]]:
    projected: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict) or not _valid_id(row.get("id")):
            raise GongReadError(f"Gong GET {path} returned an invalid record ID")
        record_id = row["id"]
        if record_id in seen_ids:
            raise GongReadError(f"Gong GET {path} returned a duplicate record ID")
        seen_ids.add(record_id)
        item = {"id": record_id}
        if field is not None:
            name, expected_type = field
            if name in row:
                if not isinstance(row[name], expected_type):
                    raise GongReadError(f"Gong GET {path} returned an invalid {name}")
                item[name] = row[name]
        projected.append(item)
    return projected


class GongClient:
    """Read governance metadata using a company-scoped Gong OAuth token."""

    def __init__(self, base_url: str, access_token: str) -> None:
        origin = _GONG_ORIGIN.fullmatch(base_url) if isinstance(base_url, str) else None
        if origin is None:
            raise GongReadError("Gong requires a company-specific HTTPS API base URL")
        if not isinstance(access_token, str) or not _BEARER_TOKEN.fullmatch(
            access_token
        ):
            raise GongReadError("Invalid Gong OAuth access token")

        self._base_url = f"https://{origin[1].lower()}"
        self._access_token = access_token
        self._session = requests.Session()
        self._session.trust_env = False
        self._next_request = 0.0

    def close(self) -> None:
        self._session.close()

    def _pace(self) -> None:
        delay = self._next_request - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        self._next_request = time.monotonic() + _MIN_REQUEST_INTERVAL

    def _get(self, path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        for attempt in range(_MAX_ATTEMPTS):
            self._pace()
            try:
                with self._session.get(
                    f"{self._base_url}{path}",
                    params=params,
                    headers={"Authorization": f"Bearer {self._access_token}"},
                    timeout=_TIMEOUT,
                    allow_redirects=False,
                ) as response:
                    status = response.status_code
                    if status == 200:
                        try:
                            body = response.json()
                        except (ValueError, RecursionError):
                            raise GongReadError(
                                f"Gong GET {path} returned invalid JSON"
                            ) from None
                        if not isinstance(body, dict) or body.get("errors"):
                            raise GongReadError(
                                f"Gong GET {path} returned an invalid response"
                            )
                        return body
                    if status not in _RETRY_STATUSES or attempt == _MAX_ATTEMPTS - 1:
                        raise GongReadError(
                            f"Gong GET {path} failed with HTTP {status}"
                        )
                    delay = _retry_delay(
                        attempt, response.headers.get("Retry-After", "")
                    )
                    if delay > _MAX_RETRY_DELAY:
                        raise GongReadError(
                            f"Gong GET {path} failed with HTTP {status}: retry wait exceeds limit"
                        )
            except requests.exceptions.SSLError:
                raise GongReadError(
                    f"Gong GET {path} failed TLS verification"
                ) from None
            except (requests.Timeout, requests.ConnectionError):
                if attempt == _MAX_ATTEMPTS - 1:
                    raise GongReadError(
                        f"Gong GET {path} failed after retrying"
                    ) from None
                delay = _retry_delay(attempt, "")
            except (requests.RequestException, ValueError):
                raise GongReadError(f"Gong GET {path} could not be completed") from None
            time.sleep(delay)
        raise GongReadError(f"Gong GET {path} exhausted its retry attempts")

    def users(self) -> Iterator[list[dict[str, Any]]]:
        params = {"includeAvatars": "false"}
        seen_ids: set[str] = set()
        seen_cursors: set[str] = set()
        total: int | None = None
        for page in range(_MAX_USER_PAGES):
            body = self._get(_USERS_PATH, params)
            rows = body.get("users")
            records = body.get("records")
            if not isinstance(rows, list) or not isinstance(records, dict):
                raise GongReadError(
                    "Gong users response is missing its list or records metadata"
                )
            count = records.get("totalRecords")
            page_size = records.get("currentPageSize")
            page_num = records.get("currentPageNumber")
            if (
                type(count) is not int
                or count < len(seen_ids)
                or (total is not None and count != total)
                or type(page_size) is not int
                or page_size != len(rows)
                or page_size > min(_USERS_PAGE_SIZE, count - len(seen_ids))
                or (page_size == 0 and count != 0)
                or type(page_num) is not int
                or page_num != page
            ):
                raise GongReadError(
                    "Gong users response has inconsistent pagination metadata"
                )
            total = count
            if total > _MAX_USER_PAGES * _USERS_PAGE_SIZE:
                raise GongReadError("Gong users response exceeds the page limit")
            more = len(seen_ids) + page_size < total
            if more:
                cursor = records.get("cursor")
                if (
                    not isinstance(cursor, str)
                    or not cursor.strip()
                    or cursor in seen_cursors
                ):
                    raise GongReadError(
                        "Gong users response has an invalid or repeated cursor"
                    )
                seen_cursors.add(cursor)
                params = {**params, "cursor": cursor}
            elif "cursor" in records:
                raise GongReadError(
                    "Gong users response has a cursor after its final page"
                )

            users = _project_rows(rows, _USERS_PATH, seen_ids, ("active", bool))
            for row, user in zip(rows, users, strict=True):
                address = row.get("emailAddress")
                email = (
                    normalize_email_for_matching(address)
                    if isinstance(address, str)
                    else None
                )
                if email and _LOGIN_EMAIL.fullmatch(email):
                    user["email"] = email
            yield users
            if not more:
                return
        raise GongReadError("Gong users response exceeds the page limit")

    def _unpaginated(
        self,
        path: str,
        key: str,
        params: dict[str, str] | None = None,
        field: tuple[str, type] | None = None,
    ) -> list[dict[str, Any]]:
        body = self._get(path, params)
        rows = body.get(key)
        if not isinstance(rows, list) or _PAGINATION_FIELDS.intersection(body):
            raise GongReadError(f"Gong GET {path} did not return a complete {key} list")
        return _project_rows(rows, path, set(), field)

    def workspaces(self) -> list[dict[str, Any]]:
        return self._unpaginated("/v2/workspaces", "workspaces", field=("name", str))

    def profiles(self, workspace_id: str) -> list[dict[str, Any]]:
        if not _valid_id(workspace_id):
            raise GongReadError("Invalid Gong workspace ID")
        return self._unpaginated(
            "/v2/all-permission-profiles",
            "profiles",
            {"workspaceId": workspace_id},
            ("name", str),
        )

    def profile_users(self, profile_id: str) -> list[dict[str, Any]]:
        if not _valid_id(profile_id):
            raise GongReadError("Invalid Gong permission profile ID")
        return self._unpaginated(
            "/v2/permission-profile/users", "users", {"profileId": profile_id}
        )
