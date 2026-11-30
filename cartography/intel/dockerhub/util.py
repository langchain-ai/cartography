import logging
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)

DOCKERHUB_API_URL = "https://hub.docker.com"
_TIMEOUT = (60, 60)
_PAGE_SIZE = 100
_MAX_RETRIES = 5
_MAX_WAIT_SECONDS = 60
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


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

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = path if path.startswith("https://") else f"{self.base_url}{path}"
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

    def get_paginated(
        self,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        next_url: str | None = path
        next_params: dict[str, Any] | None = {"page_size": _PAGE_SIZE, **(params or {})}
        while next_url:
            page = self.get(next_url, next_params)
            results.extend(page["results"])
            next_url = page.get("next")
            next_params = None
        return results


def _wait_seconds(response: requests.Response, attempt: int) -> int:
    retry_after = response.headers.get("Retry-After")
    if retry_after and retry_after.isdigit():
        return min(int(retry_after), _MAX_WAIT_SECONDS)
    reset = response.headers.get("X-RateLimit-Reset")
    if reset and reset.isdigit():
        return max(1, min(int(reset) - int(time.time()), _MAX_WAIT_SECONDS))
    return min(2**attempt, _MAX_WAIT_SECONDS)


def is_access_denied(error: requests.exceptions.HTTPError) -> bool:
    """Whether Docker Hub refused the request because the plan or the credential lacks access."""
    return error.response is not None and error.response.status_code in (403, 404)
