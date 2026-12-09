import logging
import time
from collections.abc import Iterator
from typing import Any
from urllib.parse import urlsplit

import requests

logger = logging.getLogger(__name__)

DOCKERHUB_API_URL = "https://hub.docker.com"
_TIMEOUT = (60, 60)
_PAGE_SIZE = 100
_MAX_RETRIES = 5
_MAX_WAIT_SECONDS = 60
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
MAX_PAGES = 1000


class DockerHubPaginationError(RuntimeError):
    """Raised when a paginated listing can't be proven complete, so callers stop before cleanup."""


class DockerHubClient:
    """Calls the Docker Hub API with a bearer token exchanged from a PAT or an OAT."""

    def __init__(
        self,
        identifier: str,
        secret: str,
        base_url: str = DOCKERHUB_API_URL,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._identifier = identifier
        self._secret = secret
        self._session = requests.Session()
        self._authenticate()

    def _authenticate(self) -> None:
        response = self._session.post(
            f"{self.base_url}/v2/auth/token",
            json={"identifier": self._identifier, "secret": self._secret},
            timeout=_TIMEOUT,
        )
        response.raise_for_status()
        self._session.headers["Authorization"] = (
            f"Bearer {response.json()['access_token']}"
        )

    def _url(self, path: str) -> str:
        if "://" not in path:
            return f"{self.base_url}{path}"
        base = urlsplit(self.base_url)
        target = urlsplit(path)
        if (target.scheme, target.netloc) != (base.scheme, base.netloc):
            raise DockerHubPaginationError(
                f"Refusing to call {target.scheme}://{target.netloc}: only {self.base_url} is allowed.",
            )
        return path

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = self._url(path)
        reauthenticated = False
        retries = 0
        while True:
            response = self._session.get(url, params=params, timeout=_TIMEOUT)
            if response.status_code == 401 and not reauthenticated:
                self._authenticate()
                reauthenticated = True
                continue
            if (
                response.status_code in _RETRYABLE_STATUS_CODES
                and retries < _MAX_RETRIES
            ):
                retries += 1
                wait = _wait_seconds(response, retries)
                logger.warning(
                    "Docker Hub returned HTTP %s for %s; retrying in %s seconds.",
                    response.status_code,
                    url,
                    wait,
                )
                time.sleep(wait)
                continue
            response.raise_for_status()
            return response.json()

    def iter_pages(
        self,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> Iterator[list[dict[str, Any]]]:
        """Yield each page of a listing, raising unless the pages are provably complete.

        Each `next` link must stay on the same origin and path as the first
        request and must not repeat. The listing is capped at `MAX_PAGES`
        pages, and the number of results must match the `count` (or `total`)
        that Docker Hub reports. The count check runs after the last page, so a
        consumer that loads pages as they arrive raises before its cleanup.
        """
        first_url = self._url(path)
        expected = urlsplit(first_url)
        seen_urls: set[str] = set()
        expected_count: int | None = None
        returned = 0
        next_url: str | None = first_url
        next_params: dict[str, Any] | None = {"page_size": _PAGE_SIZE, **(params or {})}
        pages = 0
        while next_url:
            pages += 1
            if pages > MAX_PAGES:
                raise DockerHubPaginationError(
                    f"{expected.path} returned more than {MAX_PAGES} pages.",
                )
            seen_urls.add(next_url)
            page = self.get(next_url, next_params)
            if not isinstance(page, dict) or not isinstance(page.get("results"), list):
                raise DockerHubPaginationError(
                    f"{expected.path} returned a page without a results list.",
                )
            count = _page_count(page, expected.path)
            if expected_count is None:
                expected_count = count
            elif count is not None and count != expected_count:
                raise DockerHubPaginationError(
                    f"{expected.path} changed its count from {expected_count} to {count} while paging.",
                )
            results = page["results"]
            raw_next = page.get("next")
            if raw_next and not results:
                raise DockerHubPaginationError(
                    f"{expected.path} returned an empty page with a next link.",
                )
            next_url = (
                _validate_next_url(raw_next, expected, seen_urls) if raw_next else None
            )
            next_params = None
            returned += len(results)
            if expected_count is not None and returned > expected_count:
                raise DockerHubPaginationError(
                    f"{expected.path} reported {expected_count} results but returned more.",
                )
            yield results
        if expected_count is not None and returned != expected_count:
            raise DockerHubPaginationError(
                f"{expected.path} reported {expected_count} results but returned {returned}.",
            )

    def get_paginated(
        self,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Collect a listing whose size is bounded, such as teams or access tokens."""
        return [item for page in self.iter_pages(path, params) for item in page]


def _page_count(page: dict[str, Any], path: str) -> int | None:
    count = page.get("count", page.get("total"))
    if count is None:
        return None
    if isinstance(count, bool) or not isinstance(count, (int, float)) or count < 0:
        raise DockerHubPaginationError(f"{path} returned an invalid count {count!r}.")
    return int(count)


def _validate_next_url(raw_next: Any, expected: Any, seen_urls: set[str]) -> str:
    if not isinstance(raw_next, str):
        raise DockerHubPaginationError(
            f"{expected.path} returned a non-string next link {raw_next!r}.",
        )
    target = urlsplit(raw_next)
    if (target.scheme, target.netloc) != (expected.scheme, expected.netloc):
        raise DockerHubPaginationError(
            f"{expected.path} returned a next link to another origin: {target.scheme}://{target.netloc}.",
        )
    if target.path.rstrip("/") != expected.path.rstrip("/"):
        raise DockerHubPaginationError(
            f"{expected.path} returned a next link to another path: {target.path}.",
        )
    if raw_next in seen_urls:
        raise DockerHubPaginationError(
            f"{expected.path} returned a next link it already returned: {raw_next}.",
        )
    return raw_next


def _wait_seconds(response: requests.Response, attempt: int) -> int:
    retry_after = response.headers.get("Retry-After")
    if retry_after and retry_after.isdigit():
        return min(int(retry_after), _MAX_WAIT_SECONDS)
    reset = response.headers.get("X-RateLimit-Reset")
    if reset and reset.isdigit():
        return max(1, min(int(reset) - int(time.time()), _MAX_WAIT_SECONDS))
    return min(2**attempt, _MAX_WAIT_SECONDS)


def is_api_not_found(error: requests.exceptions.HTTPError) -> bool:
    """Whether the Docker Hub API itself answered 404 with a JSON error, rather than its router answering a plain-text 404 for an unknown route."""
    response = error.response
    if response is None or response.status_code != 404:
        return False
    try:
        return isinstance(response.json(), dict)
    except ValueError:
        return False


def is_access_denied(error: requests.exceptions.HTTPError) -> bool:
    """Whether Docker Hub refused the request because the plan or the credential lacks access."""
    return error.response is not None and error.response.status_code in (403, 404)
