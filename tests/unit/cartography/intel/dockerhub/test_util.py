import json
from typing import Any
from unittest.mock import patch

import pytest
import requests

from cartography.intel.dockerhub.util import DockerHubClient
from cartography.intel.dockerhub.util import DockerHubPaginationError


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


MEMBERS_PATH = "/v2/orgs/springfield/members"
MEMBERS_URL = f"https://hub.docker.com{MEMBERS_PATH}"


def _page(results: list[dict], next_url: str | None, count: int | None = 2) -> dict:
    page: dict[str, Any] = {"results": results, "next": next_url}
    if count is not None:
        page["count"] = count
    return page


@pytest.mark.parametrize(
    "next_url",
    [
        "https://evil.example/v2/orgs/springfield/members?page=2",
        "http://hub.docker.com/v2/orgs/springfield/members?page=2",
        "https://hub.docker.com:8443/v2/orgs/springfield/members?page=2",
        "https://hub.docker.com/v2/orgs/shelbyville/members?page=2",
        "/v2/orgs/springfield/members?page=2",
        42,
    ],
    ids=[
        "other-host",
        "plain-http",
        "other-port",
        "other-path",
        "relative-link",
        "not-a-string",
    ],
)
def test_get_paginated_rejects_next_links_off_the_listing(next_url):
    # Arrange
    session = ScriptedSession([_response(200, _page([{"id": 1}], next_url))])
    client = _client(session)

    # Act and assert
    with pytest.raises(DockerHubPaginationError):
        client.get_paginated(MEMBERS_PATH)
    assert session.requested_urls == [MEMBERS_URL]


def test_get_paginated_accepts_a_trailing_slash_on_the_next_link():
    # Arrange
    next_url = f"{MEMBERS_URL}/?page=2&page_size=100"
    session = ScriptedSession(
        [
            _response(200, _page([{"id": 1}], next_url)),
            _response(200, _page([{"id": 2}], None)),
        ],
    )
    client = _client(session)

    # Act
    results = client.get_paginated(MEMBERS_PATH)

    # Assert
    assert results == [{"id": 1}, {"id": 2}]


def test_get_paginated_rejects_a_repeated_next_link():
    # Arrange
    page_2 = f"{MEMBERS_URL}?page=2&page_size=100"
    session = ScriptedSession(
        [
            _response(200, _page([{"id": 1}], page_2, count=3)),
            _response(200, _page([{"id": 2}], page_2, count=3)),
        ],
    )
    client = _client(session)

    # Act and assert
    with pytest.raises(DockerHubPaginationError, match="already returned"):
        client.get_paginated(MEMBERS_PATH)


def test_get_paginated_stops_at_the_page_cap():
    # Arrange
    pages = [
        _response(
            200,
            _page([{"id": n}], f"{MEMBERS_URL}?page={n + 1}", count=None),
        )
        for n in range(1, 4)
    ]
    session = ScriptedSession(pages)
    client = _client(session)

    # Act and assert
    with patch("cartography.intel.dockerhub.util.MAX_PAGES", 2):
        with pytest.raises(DockerHubPaginationError, match="more than 2 pages"):
            client.get_paginated(MEMBERS_PATH)
    assert len(session.requested_urls) == 2


def test_get_paginated_allows_exactly_the_page_cap():
    # Arrange
    session = ScriptedSession(
        [
            _response(200, _page([{"id": 1}], f"{MEMBERS_URL}?page=2")),
            _response(200, _page([{"id": 2}], None)),
        ],
    )
    client = _client(session)

    # Act
    with patch("cartography.intel.dockerhub.util.MAX_PAGES", 2):
        results = client.get_paginated(MEMBERS_PATH)

    # Assert
    assert results == [{"id": 1}, {"id": 2}]


@pytest.mark.parametrize(
    "pages, message",
    [
        ([_page([{"id": 1}], None, count=2)], "reported 2 results but returned 1"),
        ([_page([{"id": 1}, {"id": 2}], None, count=1)], "reported 1 results"),
        (
            [
                _page([{"id": 1}], f"{MEMBERS_URL}?page=2", count=2),
                _page([{"id": 2}], None, count=3),
            ],
            "changed its count",
        ),
        ([_page([], f"{MEMBERS_URL}?page=2", count=1)], "empty page"),
        ([{"next": None, "count": 0}], "without a results list"),
        ([{"results": {"id": 1}, "next": None}], "without a results list"),
        ([["not", "a", "page"]], "without a results list"),
        ([_page([{"id": 1}], None, count=-1)], "invalid count"),
        ([{"results": [{"id": 1}], "next": None, "count": "1"}], "invalid count"),
    ],
    ids=[
        "short",
        "long",
        "count-changed",
        "empty-page-with-next",
        "missing-results",
        "results-not-a-list",
        "not-an-object",
        "negative-count",
        "string-count",
    ],
)
def test_get_paginated_rejects_incomplete_listings(pages, message):
    # Arrange
    session = ScriptedSession([_response(200, page) for page in pages])
    client = _client(session)

    # Act and assert
    with pytest.raises(DockerHubPaginationError, match=message):
        client.get_paginated(MEMBERS_PATH)


def test_get_paginated_checks_the_total_field_of_token_listings():
    # Arrange
    session = ScriptedSession(
        [_response(200, {"results": [{"id": "a"}], "next": None, "total": 2})],
    )
    client = _client(session)

    # Act and assert
    with pytest.raises(DockerHubPaginationError, match="reported 2 results"):
        client.get_paginated("/v2/orgs/springfield/access-tokens")


def test_get_refuses_absolute_urls_on_another_origin():
    # Arrange
    session = ScriptedSession([])
    client = _client(session)

    # Act and assert
    with pytest.raises(DockerHubPaginationError):
        client.get("https://evil.example/v2/orgs/springfield")
    assert session.requested_urls == []


def test_iter_pages_yields_each_page_before_fetching_the_next_and_checks_count_last():
    # Arrange
    session = ScriptedSession(
        [
            _response(200, _page([{"id": 1}], f"{MEMBERS_URL}?page=2", count=3)),
            _response(200, _page([{"id": 2}], None, count=3)),
        ],
    )
    client = _client(session)
    pages = client.iter_pages(MEMBERS_PATH)

    # Act
    first = next(pages)

    # Assert
    assert first == [{"id": 1}]
    assert session.requested_urls == [MEMBERS_URL]

    # Act
    second = next(pages)

    # Assert
    assert second == [{"id": 2}]
    with pytest.raises(DockerHubPaginationError, match="reported 3 results"):
        next(pages)
