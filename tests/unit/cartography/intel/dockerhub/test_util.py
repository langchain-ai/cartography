import json
from typing import Any
from unittest.mock import patch

import pytest
import requests

from cartography.intel.dockerhub.util import DockerHubClient


def _response(
    status_code: int,
    payload: Any,
    headers: dict[str, str] | None = None,
) -> requests.Response:
    response = requests.Response()
    response.status_code = status_code
    response._content = json.dumps(payload).encode()
    response.headers.update(headers or {})
    return response


class ScriptedSession:
    def __init__(self, get_responses: list[requests.Response]) -> None:
        self.headers: dict[str, str] = {}
        self.get_responses = get_responses
        self.tokens_issued = 0
        self.requested_urls: list[str] = []

    def post(self, url: str, json: dict[str, str], timeout: Any) -> requests.Response:
        self.tokens_issued += 1
        return _response(200, {"access_token": f"token-{self.tokens_issued}"})

    def get(self, url: str, params: Any, timeout: Any) -> requests.Response:
        self.requested_urls.append(url)
        return self.get_responses.pop(0)


def _client(session: ScriptedSession) -> DockerHubClient:
    with patch(
        "cartography.intel.dockerhub.util.requests.Session",
        return_value=session,
    ):
        return DockerHubClient("springfield", "dckr_oat_fake")


def test_get_reauthenticates_once_when_the_bearer_token_expires():
    # Arrange
    session = ScriptedSession(
        [_response(401, {"message": "unauthorized"}), _response(200, {"ok": True})],
    )
    client = _client(session)

    # Act
    result = client.get("/v2/orgs/springfield")

    # Assert
    assert result == {"ok": True}
    assert session.headers["Authorization"] == "Bearer token-2"


def test_get_raises_when_reauthentication_does_not_help():
    # Arrange
    session = ScriptedSession(
        [
            _response(401, {"message": "unauthorized"}),
            _response(401, {"message": "unauthorized"}),
        ],
    )
    client = _client(session)

    # Act and assert
    with pytest.raises(requests.exceptions.HTTPError):
        client.get("/v2/orgs/springfield")


@patch("cartography.intel.dockerhub.util.time.sleep")
def test_get_waits_for_the_rate_limit_reset(mock_sleep):
    # Arrange
    session = ScriptedSession(
        [
            _response(429, {"message": "too many requests"}, {"Retry-After": "7"}),
            _response(200, {"ok": True}),
        ],
    )
    client = _client(session)

    # Act
    result = client.get("/v2/orgs/springfield")

    # Assert
    assert result == {"ok": True}
    mock_sleep.assert_called_once_with(7)


def test_get_paginated_follows_next_links():
    # Arrange
    next_url = "https://hub.docker.com/v2/orgs/springfield/members?page=2&page_size=100"
    session = ScriptedSession(
        [
            _response(200, {"results": [{"id": 1}], "next": next_url}),
            _response(200, {"results": [{"id": 2}], "next": None}),
        ],
    )
    client = _client(session)

    # Act
    results = client.get_paginated("/v2/orgs/springfield/members")

    # Assert
    assert results == [{"id": 1}, {"id": 2}]
    assert session.requested_urls == [
        "https://hub.docker.com/v2/orgs/springfield/members",
        next_url,
    ]
