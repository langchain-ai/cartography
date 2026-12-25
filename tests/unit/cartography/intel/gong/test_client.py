import json
from unittest.mock import call
from unittest.mock import Mock
from urllib.parse import parse_qs
from urllib.parse import urlsplit

import pytest
import requests

from cartography.intel.gong import client as gong
from cartography.intel.gong.client import GongClient
from cartography.intel.gong.client import GongReadError

_BASE = "https://us-12345.api.gong.io"
_TOKEN = "test-token"


def _response(payload, status=200, **headers):
    response = requests.Response()
    response.status_code = status
    response.headers.update(headers)
    response._content = json.dumps(payload).encode()
    response._content_consumed = True
    return response


def _users_page(page, total, cursor=None, *, start=None, size=100):
    start = page * 100 if start is None else start
    rows = [
        {"id": str(i), "active": False} for i in range(start, min(start + size, total))
    ]
    records = {
        "totalRecords": total,
        "currentPageSize": len(rows),
        "currentPageNumber": page,
    }
    if cursor is not None:
        records["cursor"] = cursor
    return {"users": rows, "records": records}


@pytest.fixture
def transport(monkeypatch):
    monkeypatch.setattr(gong, "_MIN_REQUEST_INTERVAL", 0)
    send = Mock()

    def mock_send(_adapter, request, **kwargs):
        response = send(request, **kwargs)
        response.request = request
        response.url = request.url
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", mock_send)
    return send


@pytest.fixture
def client():
    gong_client = GongClient(_BASE, _TOKEN)
    yield gong_client
    gong_client.close()


def _calls(transport):
    return [
        (
            request.method,
            urlsplit(request.url).path,
            parse_qs(urlsplit(request.url).query),
        )
        for (request,), _ in transport.call_args_list
    ]


@pytest.mark.parametrize(
    "base_url", [_BASE, "company-17.api.gong.io", "https://eu-12345.api.gong.io/"]
)
def test_bearer_reads_on_company_https_only(monkeypatch, tmp_path, transport, base_url):
    # Arrange
    netrc = tmp_path / "netrc"
    hostname = urlsplit(f"https://{base_url.removeprefix('https://')}").hostname
    netrc.write_text(f"machine {hostname} login other-user password other-secret\n")
    monkeypatch.setenv("NETRC", str(netrc))
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example.test")
    monkeypatch.setenv("NO_PROXY", "")
    transport.return_value = _response({"workspaces": []})
    client = GongClient(base_url, _TOKEN)

    # Act
    result = client.workspaces()

    # Assert
    client.close()
    assert result == []
    (request,), options = transport.call_args
    assert request.url == f"https://{hostname}/v2/workspaces"
    assert request.headers["Authorization"] == f"Bearer {_TOKEN}"
    assert options["timeout"] == (5, 30)
    assert options["verify"] is True
    assert not options["proxies"]
    assert transport.call_count == 1


@pytest.mark.parametrize(
    "base_url",
    [
        "http://company-17.api.gong.io",
        "https://api.gong.io",
        "https://company-17.api.gong.io.example.test",
        "https://api.gong.io.example.test",
        "https://sub.company-17.api.gong.io",
        "https://company-17.api.gong.io@evil.example.test",
        "https://evil.example.test@company-17.api.gong.io",
        "https://company-17.api.gong.io:443",
        "https://company-17.api.gong.io/v2",
        "https://company-17.api.gong.io?",
        "https://company-17.api.gong.io#",
        "https://company-17.api.gong.io\\@evil.example.test",
        "https://company-17.api.gong.io\n",
    ],
)
def test_reject_invalid_endpoint(base_url, transport):
    # Act and assert
    with pytest.raises(GongReadError, match="company-specific HTTPS"):
        GongClient(base_url, _TOKEN)
    transport.assert_not_called()


def test_reject_invalid_token(transport):
    # Act and assert
    with pytest.raises(GongReadError, match=r"^Invalid Gong OAuth access token$"):
        GongClient(_BASE, "invalid\r\nInjected: header")
    transport.assert_not_called()


def test_read_only_routes_and_projected_shapes(client, transport):
    # Arrange
    transport.side_effect = [
        _response(
            {"workspaces": [{"id": "1", "name": "Workspace", "description": "Discard"}]}
        ),
        _response(
            {
                "profiles": [
                    {
                        "id": "2",
                        "name": "Profile",
                        "callsAccess": {"permissionLevel": "all"},
                    }
                ]
            }
        ),
        _response(
            {
                "users": [
                    {
                        "id": "3",
                        "fullName": "Discard",
                        "emailAddress": "discard@example.test",
                    }
                ]
            }
        ),
    ]

    # Act
    workspaces = client.workspaces()
    profiles = client.profiles("1")
    members = client.profile_users("2")

    # Assert
    assert workspaces == [{"id": "1", "name": "Workspace"}]
    assert profiles == [{"id": "2", "name": "Profile"}]
    assert members == [{"id": "3"}]
    assert _calls(transport) == [
        ("GET", "/v2/workspaces", {}),
        ("GET", "/v2/all-permission-profiles", {"workspaceId": ["1"]}),
        ("GET", "/v2/permission-profile/users", {"profileId": ["2"]}),
    ]


def test_users_streams_fixed_pages(client, transport):
    # Arrange
    cursor = "opaque+/=="
    transport.side_effect = [
        _response(_users_page(0, 101, cursor)),
        _response(_users_page(1, 101)),
    ]

    # Act
    pages = client.users()
    first = next(pages)
    # Assert
    assert len(first) == 100
    assert first[0] == {"id": "0", "active": False}
    assert _calls(transport) == [("GET", "/v2/users", {"includeAvatars": ["false"]})]

    # Act
    rest = list(pages)
    # Assert
    assert rest == [[{"id": "100", "active": False}]]
    assert _calls(transport)[1:] == [
        ("GET", "/v2/users", {"includeAvatars": ["false"], "cursor": [cursor]}),
    ]


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("\u00a0Login@Example.TEST\t", "login@example.test"),
        ("", None),
        (None, None),
        (123, None),
        ("not-an-address", None),
        ("two words@example.test", None),
        ("name@@example.test", None),
    ],
)
def test_users_project_only_valid_login_email(client, transport, address, expected):
    # Arrange
    body = _users_page(0, 1)
    body["users"][0].update(emailAddress=address, firstName="Discard")
    transport.return_value = _response(body)

    # Act
    (users,) = client.users()

    # Assert
    assert users == [
        {"id": "0", "active": False, **({"email": expected} if expected else {})}
    ]


def test_users_accepts_short_nonfinal_page(client, transport):
    # Arrange
    transport.side_effect = [
        _response(_users_page(0, 3, "next", size=1)),
        _response(_users_page(1, 3, start=1)),
    ]

    # Act
    pages = list(client.users())

    # Assert
    assert [[user["id"] for user in page] for page in pages] == [["0"], ["1", "2"]]
    assert transport.call_count == 2


@pytest.mark.parametrize("keep_cursor", [False, True])
def test_empty_continuation_page_is_incomplete(client, transport, keep_cursor):
    # Arrange
    first = _users_page(0, 2, "next", size=1)
    second = _users_page(1, 2, "later" if keep_cursor else None)
    transport.side_effect = [_response(first), _response(second)]

    # Act and assert
    with pytest.raises(GongReadError, match="inconsistent pagination"):
        list(client.users())
    assert transport.call_count == 2


def test_explicit_empty_users_page(client, transport):
    # Arrange
    transport.return_value = _response(_users_page(0, 0))

    # Act
    pages = list(client.users())

    # Assert
    assert pages == [[]]
    assert transport.call_count == 1


@pytest.mark.parametrize(
    "records",
    [
        None,
        {},
        {"totalRecords": True, "currentPageSize": 1, "currentPageNumber": 0},
        {"totalRecords": 1, "currentPageSize": True, "currentPageNumber": 0},
        {"totalRecords": 1, "currentPageSize": 1, "currentPageNumber": False},
        {"totalRecords": 1, "currentPageSize": 0, "currentPageNumber": 0},
        {"totalRecords": 1, "currentPageSize": 1, "currentPageNumber": 1},
        {
            "totalRecords": 1,
            "currentPageSize": 1,
            "currentPageNumber": 0,
            "cursor": None,
        },
        {"totalRecords": 0, "currentPageSize": 1, "currentPageNumber": 0},
    ],
)
def test_users_rejects_bad_initial_pagination(client, transport, records):
    # Arrange
    transport.return_value = _response({"users": [{"id": "1"}], "records": records})

    # Act and assert
    with pytest.raises(GongReadError):
        list(client.users())
    assert transport.call_count == 1


@pytest.mark.parametrize("bad_cursor", [None, "", " ", True])
def test_users_rejects_missing_or_invalid_continuation(client, transport, bad_cursor):
    # Arrange
    transport.return_value = _response(_users_page(0, 101, bad_cursor))

    # Act and assert
    with pytest.raises(GongReadError, match="cursor"):
        next(client.users())
    assert transport.call_count == 1


def test_users_detects_non_adjacent_cursor_cycle(client, transport):
    # Arrange
    transport.side_effect = [
        _response(_users_page(0, 301, "first")),
        _response(_users_page(1, 301, "second")),
        _response(_users_page(2, 301, "first")),
    ]

    # Act and assert
    with pytest.raises(GongReadError, match="repeated cursor"):
        list(client.users())
    assert transport.call_count == 3


def test_users_detects_changed_total_after_first_page(client, transport):
    # Arrange
    transport.side_effect = [
        _response(_users_page(0, 101, "next")),
        _response(_users_page(1, 102)),
    ]

    # Act and assert
    with pytest.raises(GongReadError, match="inconsistent pagination"):
        list(client.users())
    assert transport.call_count == 2


def test_users_rejects_cross_page_duplicates(client, transport):
    # Arrange
    transport.side_effect = [
        _response(_users_page(0, 101, "next")),
        _response({**_users_page(1, 101), "users": [{"id": "99"}]}),
    ]

    # Act and assert
    with pytest.raises(GongReadError, match="duplicate record ID"):
        list(client.users())
    assert transport.call_count == 2


def test_users_rejects_total_beyond_page_limit(client, transport, monkeypatch):
    # Arrange
    monkeypatch.setattr(gong, "_MAX_USER_PAGES", 2)
    transport.return_value = _response(_users_page(0, 201, "next"))

    # Act and assert
    with pytest.raises(GongReadError, match="page limit"):
        list(client.users())
    assert transport.call_count == 1


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {"requestId": "request"},
        {"workspaces": None},
        {"workspaces": [], "records": None},
        {"workspaces": [], "cursor": "next"},
        {"workspaces": [], "errors": ["not really complete"]},
        {"workspaces": ["1"]},
        {"workspaces": [{}]},
        {"workspaces": [{"id": " "}]},
        {"workspaces": [{"id": 1}]},
        {"workspaces": [{"id": "1/2"}]},
        {"workspaces": [{"id": "١"}]},
        {"workspaces": [{"id": "1" * 21}]},
        {"workspaces": [{"id": "1", "name": []}]},
        {"workspaces": [{"id": "1"}, {"id": "1"}]},
    ],
)
def test_rejects_malformed_incomplete_or_duplicate_list(client, transport, payload):
    # Arrange
    transport.return_value = _response(payload)

    # Act and assert
    with pytest.raises(GongReadError):
        client.workspaces()
    assert transport.call_count == 1


@pytest.mark.parametrize("active", [None, 1, "true"])
def test_rejects_malformed_user_activity(client, transport, active):
    # Arrange
    transport.return_value = _response(
        {**_users_page(0, 1), "users": [{"id": "1", "active": active}]}
    )

    # Act and assert
    with pytest.raises(GongReadError, match="invalid active"):
        list(client.users())


@pytest.mark.parametrize("status", [206, 301, 302, 401, 403, 404])
def test_rejects_non_complete_status_without_redirect_or_retry(
    client, transport, status
):
    # Arrange
    transport.return_value = _response(
        {"workspaces": [], "private": "body-secret"},
        status,
        Location="https://other.example.test/redirect",
    )

    # Act and assert
    with pytest.raises(GongReadError, match=f"HTTP {status}") as error:
        client.workspaces()
    assert "body-secret" not in str(error.value)
    assert _TOKEN not in str(error.value)
    assert _calls(transport) == [("GET", "/v2/workspaces", {})]


def test_invalid_json_is_not_disclosed(client, transport):
    # Arrange
    response = _response(None)
    response._content = b"not JSON: someone@example.test"
    transport.return_value = response

    # Act and assert
    with pytest.raises(
        GongReadError, match=r"^Gong GET /v2/workspaces returned invalid JSON$"
    ) as error:
        client.workspaces()
    assert error.value.__suppress_context__
    assert transport.call_count == 1


def test_retry_after_and_backoff_apply_to_transient_failures(
    client, transport, monkeypatch
):
    # Arrange
    sleep = Mock()
    monkeypatch.setattr(gong.time, "sleep", sleep)
    transport.side_effect = [
        _response({}, 429, **{"Retry-After": "8"}),
        requests.Timeout("private details"),
        _response({}, 503, **{"Retry-After": "bad header"}),
        _response({"workspaces": []}),
    ]

    # Act
    result = client.workspaces()

    # Assert
    assert result == []
    assert sleep.call_args_list == [call(8), call(2), call(4)]
    assert _calls(transport) == [("GET", "/v2/workspaces", {})] * 4


def test_retry_after_above_cap_fails_without_retry(client, transport, monkeypatch):
    # Arrange
    clock = Mock()
    clock.monotonic.return_value = 1.0
    monkeypatch.setattr(gong, "time", clock)
    transport.return_value = _response({}, 429, **{"Retry-After": "9"})

    # Act and assert
    with pytest.raises(GongReadError, match="HTTP 429: retry wait exceeds limit"):
        client.workspaces()
    clock.sleep.assert_not_called()
    assert transport.call_count == 1


def test_sequential_requests_are_paced(client, transport, monkeypatch):
    # Arrange
    clock = Mock()
    clock.monotonic.side_effect = [10.0, 10.0, 10.1, 10.35, 10.8, 10.8]
    monkeypatch.setattr(gong, "time", clock)
    monkeypatch.setattr(gong, "_MIN_REQUEST_INTERVAL", 0.35)
    transport.return_value = _response({"workspaces": []})

    # Act
    for _ in range(3):
        client.workspaces()

    # Assert
    assert clock.sleep.call_count == 1
    assert clock.sleep.call_args.args[0] == pytest.approx(0.25)
    assert transport.call_count == 3


@pytest.mark.parametrize("method", ["profiles", "profile_users"])
def test_rejects_invalid_filter_id_before_request(client, transport, method):
    # Act and assert
    with pytest.raises(GongReadError, match="Invalid Gong .*ID"):
        getattr(client, method)("1/2")
    transport.assert_not_called()


def test_exhausted_retries_raise_without_disclosing_request_details(
    client, transport, monkeypatch
):
    # Arrange
    sleep = Mock()
    monkeypatch.setattr(gong.time, "sleep", sleep)
    transport.side_effect = requests.ConnectionError("private details")

    # Act and assert
    with pytest.raises(
        GongReadError, match=r"^Gong GET /v2/workspaces failed after retrying$"
    ) as error:
        client.workspaces()
    assert error.value.__suppress_context__
    assert sleep.call_args_list == [call(1), call(2), call(4)]
    assert transport.call_count == 4
