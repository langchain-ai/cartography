import json
from collections import Counter
from io import BytesIO
from typing import Any
from urllib.parse import parse_qs
from urllib.parse import urlsplit

import neo4j
import pytest
import requests

from cartography.intel.gong import sync
from cartography.intel.gong.client import GongClient
from cartography.intel.gong.client import GongReadError
from cartography.intel.ontology.users import sync as sync_ontology_users
from tests.integration.util import check_nodes
from tests.integration.util import check_rels

_BASE_URL = "https://synthetic-company.api.gong.io"
_TOKEN = "synthetic-oauth-token"
_TENANT = "tenant-a"
_USERS = "/v2/users"
_WORKSPACES = "/v2/workspaces"
_PROFILES = "/v2/all-permission-profiles"
_MEMBERS = "/v2/permission-profile/users"

Route = tuple[str, str]
Reply = dict[str, Any] | int | requests.Timeout


class GongHTTP:
    def __init__(self):
        self.replies: dict[Route, Reply] = {}
        self.calls: Counter[Route] = Counter()

    def send(self, request: requests.PreparedRequest) -> requests.Response:
        assert request.method == "GET"
        assert request.url is not None
        url = urlsplit(request.url)
        assert f"{url.scheme}://{url.netloc}" == _BASE_URL
        assert request.headers["Authorization"] == f"Bearer {_TOKEN}"
        query = parse_qs(url.query)
        if url.path == _USERS:
            assert query.pop("includeAvatars") == ["false"]
            (scope,) = query.pop("cursor", [""])
        elif url.path == _PROFILES:
            (scope,) = query.pop("workspaceId")
        elif url.path == _MEMBERS:
            (scope,) = query.pop("profileId")
        else:
            scope = ""
        assert not query
        route = url.path, scope
        self.calls[route] += 1
        reply = self.replies[route]
        if isinstance(reply, requests.Timeout):
            raise reply
        response = requests.Response()
        response.request = request
        response.url = request.url
        response.status_code = reply if isinstance(reply, int) else 200
        response.raw = BytesIO(json.dumps(reply).encode())
        return response


@pytest.fixture
def gong_http(monkeypatch):
    http = GongHTTP()

    def send(adapter, request, **kwargs):
        return http.send(request)

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
    return http


@pytest.fixture
def gong_graph(neo4j_session):
    reset_query = """
        MATCH (n)
        WHERE n:GongTenant OR n:GongUser OR n:GongWorkspace OR n:GongPermissionProfile
        DETACH DELETE n
    """
    neo4j_session.run(reset_query).consume()
    yield neo4j_session
    neo4j_session.run(reset_query).consume()


def _users_page(rows, *, total=None, page=0, cursor=None):
    records = {
        "totalRecords": len(rows) if total is None else total,
        "currentPageSize": len(rows),
        "currentPageNumber": page,
    }
    if cursor is not None:
        records["cursor"] = cursor
    return {"users": rows, "records": records}


def _members(*ids):
    return {"users": [{"id": raw_id} for raw_id in ids]}


def _run_sync(graph, tenant, update_tag):
    client = GongClient(_BASE_URL, _TOKEN)
    try:
        sync(graph, client, tenant, update_tag)
    finally:
        client.close()


def _inventory():
    return {
        (_USERS, ""): _users_page(
            [{"id": "101", "active": True}, {"id": "102", "active": False}]
        ),
        (_WORKSPACES, ""): {
            "workspaces": [{"id": "201", "name": "One"}, {"id": "202", "name": "Two"}]
        },
        (_PROFILES, "201"): {"profiles": [{"id": "301", "name": "Read"}]},
        (_PROFILES, "202"): {
            "profiles": [{"id": "302", "name": "Write"}, {"id": "303", "name": "Audit"}]
        },
        (_MEMBERS, "301"): _members("101"),
        (_MEMBERS, "302"): _members("101", "102"),
        (_MEMBERS, "303"): _members("102"),
    }


def _assert_inventory(
    graph: neo4j.Session,
    *,
    tenant=_TENANT,
    users,
    workspaces,
    profiles,
    members,
    allow_extra_users=False,
):
    user_nodes = check_nodes(graph, "GongUser", ["id"])
    user_rels = check_rels(graph, "GongTenant", "id", "GongUser", "id", "RESOURCE")
    expected_nodes = {(f"{tenant}/{u}",) for u in users}
    expected_rels = {(tenant, f"{tenant}/{u}") for u in users}
    if allow_extra_users:
        assert user_nodes is not None and expected_nodes <= user_nodes
        assert expected_rels <= user_rels
    else:
        assert user_nodes == expected_nodes
        assert user_rels == expected_rels
    assert check_nodes(graph, "GongWorkspace", ["id"]) == {
        (f"{tenant}/{w}",) for w in workspaces
    }
    assert check_nodes(graph, "GongPermissionProfile", ["id"]) == {
        (f"{tenant}/{p}",) for p in profiles
    }
    assert check_rels(graph, "GongTenant", "id", "GongWorkspace", "id", "RESOURCE") == {
        (tenant, f"{tenant}/{w}") for w in workspaces
    }
    assert check_rels(
        graph, "GongWorkspace", "id", "GongPermissionProfile", "id", "RESOURCE"
    ) == {(f"{tenant}/{p.split('/')[0]}", f"{tenant}/{p}") for p in profiles}
    assert check_rels(
        graph, "GongPermissionProfile", "id", "GongUser", "id", "HAS_MEMBER"
    ) == {(f"{tenant}/{p}", f"{tenant}/{u}") for p, u in members}


def test_sync_paginated_users_and_workspace_memberships(gong_graph, gong_http):
    # Arrange
    gong_http.replies = _inventory()
    users = [{"id": str(i), "active": True} for i in range(1, 100)]
    gong_http.replies[(_USERS, "")] = _users_page(users, total=101, cursor="page-2")
    gong_http.replies[(_USERS, "page-2")] = _users_page(
        [
            {
                "id": "101",
                "active": True,
                "emailAddress": "\u00a0Synthetic@Example.INVALID\t",
                "firstName": "Synthetic",
                "lastName": "User",
            },
            {"id": "102", "active": False},
        ],
        total=101,
        page=1,
    )

    # Act
    _run_sync(gong_graph, _TENANT, 1)

    # Assert
    assert gong_http.calls == Counter({route: 1 for route in gong_http.replies})
    _assert_inventory(
        gong_graph,
        users=[str(i) for i in (*range(1, 100), 101, 102)],
        workspaces=["201", "202"],
        profiles=["201/301", "202/302", "202/303"],
        members=[
            ("201/301", "101"),
            ("202/302", "101"),
            ("202/302", "102"),
            ("202/303", "102"),
        ],
    )
    assert check_nodes(gong_graph, "GongWorkspace", ["id", "provider_id", "name"]) == {
        ("tenant-a/201", "201", "One"),
        ("tenant-a/202", "202", "Two"),
    }
    assert check_nodes(
        gong_graph, "GongPermissionProfile", ["id", "provider_id", "name"]
    ) == {
        ("tenant-a/201/301", "301", "Read"),
        ("tenant-a/202/302", "302", "Write"),
        ("tenant-a/202/303", "303", "Audit"),
    }
    assert check_nodes(gong_graph, "GongUser", ["id", "provider_id", "active"]) == {
        (f"tenant-a/{i}", str(i), i != 102) for i in (*range(1, 100), 101, 102)
    }
    assert check_nodes(gong_graph, "GongUser", ["email", "_ont_email"]) == {
        ("synthetic@example.invalid", "synthetic@example.invalid"),
        (None, None),
    }
    assert (
        gong_graph.run(
            """
        MATCH (u:GongUser)
        WHERE any(key IN keys(u) WHERE NOT key IN [
            'id', 'provider_id', 'active', 'firstseen', 'lastupdated',
            '_module_name', '_module_version', '_ont_source', '_ont_active', 'email', '_ont_email'
        ])
        RETURN u.id
        """
        ).values()
        == []
    )
    assert (
        gong_graph.run(
            """
        MATCH (w:GongWorkspace)-[:RESOURCE]->(:GongPermissionProfile)-[:HAS_MEMBER]->(u:GongUser)
        RETURN DISTINCT w.provider_id, u.provider_id, u.active ORDER BY w.provider_id, u.provider_id
        """
        ).values()
        == [["201", "101", True], ["202", "101", True], ["202", "102", False]]
    )
    assert (
        gong_graph.run(
            """
        SHOW INDEXES YIELD labelsOrTypes, properties, entityType
        WHERE entityType = 'NODE'
            AND labelsOrTypes[0] IN ['GongUser', 'GongWorkspace', 'GongPermissionProfile']
            AND properties = ['provider_id']
        RETURN labelsOrTypes[0] ORDER BY labelsOrTypes[0]
        """
        ).value()
        == ["GongPermissionProfile", "GongUser", "GongWorkspace"]
    )


def test_ontology_links_gong_account_to_canonical_directory_user(gong_graph, gong_http):
    # Arrange
    gong_http.replies = _inventory()
    gong_http.replies[(_USERS, "")] = _users_page(
        [{"id": "101", "emailAddress": " GONG-LOGIN@example.invalid "}, {"id": "102"}]
    )
    _run_sync(gong_graph, _TENANT, 1)
    directory_email = "Gong-Login@Example.invalid"
    gong_graph.run(
        "CREATE (:UserAccount {id: 'gong-test-directory-user', "
        "_ont_source: 'gong-test-directory', _ont_email: $email})",
        email=directory_email,
    ).consume()
    try:
        # Act
        sync_ontology_users(gong_graph, ["gong-test-directory"], 2, {"UPDATE_TAG": 2})

        # Assert
        assert check_rels(
            gong_graph,
            "User",
            "id",
            "GongUser",
            "id",
            "HAS_ACCOUNT",
            rel_direction_right=True,
        ) == {(directory_email, "tenant-a/101")}
    finally:
        gong_graph.run(
            "MATCH (n) WHERE (n:UserAccount AND n.id = 'gong-test-directory-user') "
            "OR (n:User AND n.id = $email) DETACH DELETE n",
            email=directory_email,
        ).consume()


def test_empty_inventory_removes_only_the_resynced_tenant_resources(
    gong_graph, gong_http
):
    # Arrange
    gong_http.replies = _inventory()
    _run_sync(gong_graph, _TENANT, 1)
    gong_http.replies[(_USERS, "")] = _users_page(
        [{"id": "101", "active": False}, {"id": "102", "active": True}]
    )

    # Act
    _run_sync(gong_graph, "tenant-b", 2)

    # Assert
    assert check_nodes(gong_graph, "GongUser", ["id", "provider_id", "active"]) == {
        ("tenant-a/101", "101", True),
        ("tenant-a/102", "102", False),
        ("tenant-b/101", "101", False),
        ("tenant-b/102", "102", True),
    }
    assert check_rels(
        gong_graph, "GongPermissionProfile", "id", "GongUser", "id", "HAS_MEMBER"
    ) == {
        (f"{tenant}/{profile}", f"{tenant}/{user}")
        for tenant in (_TENANT, "tenant-b")
        for profile, user in (
            ("201/301", "101"),
            ("202/302", "101"),
            ("202/302", "102"),
            ("202/303", "102"),
        )
    }

    # Arrange
    gong_http.replies = {
        (_USERS, ""): _users_page([]),
        (_WORKSPACES, ""): {"workspaces": []},
    }
    gong_http.calls.clear()

    # Act
    _run_sync(gong_graph, _TENANT, 3)

    # Assert
    assert gong_http.calls == Counter({(_USERS, ""): 1, (_WORKSPACES, ""): 1})
    assert check_nodes(gong_graph, "GongTenant", ["id"]) == {
        ("tenant-a",),
        ("tenant-b",),
    }
    _assert_inventory(
        gong_graph,
        tenant="tenant-b",
        users=["101", "102"],
        workspaces=["201", "202"],
        profiles=["201/301", "202/302", "202/303"],
        members=[
            ("201/301", "101"),
            ("202/302", "101"),
            ("202/302", "102"),
            ("202/303", "102"),
        ],
    )
    assert check_nodes(gong_graph, "GongUser", ["id", "active", "lastupdated"]) == {
        ("tenant-b/101", False, 2),
        ("tenant-b/102", True, 2),
    }


@pytest.mark.parametrize("fault", ["forbidden", "malformed", "truncated-page"])
def test_failed_user_listing_preserves_users_but_reconciles_memberships(
    gong_graph, gong_http, fault
):
    # Arrange
    gong_http.replies = _inventory()
    _run_sync(gong_graph, _TENANT, 1)
    if fault == "forbidden":
        gong_http.replies[(_USERS, "")] = 403
    elif fault == "malformed":
        gong_http.replies[(_USERS, "")] = {"users": []}
    else:
        gong_http.replies[(_USERS, "")] = _users_page(
            [{"id": str(i), "active": True} for i in range(1, 101)],
            total=101,
            cursor="page-2",
        )
        gong_http.replies[(_USERS, "page-2")] = _users_page([], total=101, page=1)
    gong_http.replies[(_MEMBERS, "301")] = _members()
    gong_http.replies[(_WORKSPACES, "")] = {
        "workspaces": [{"id": "201", "name": "One"}]
    }
    gong_http.calls.clear()

    # Act and assert
    with pytest.raises(GongReadError):
        _run_sync(gong_graph, _TENANT, 2)

    # Assert
    expected_requests = {
        (_USERS, ""): 1,
        (_WORKSPACES, ""): 1,
        (_PROFILES, "201"): 1,
        (_MEMBERS, "301"): 1,
    }
    if fault == "truncated-page":
        expected_requests[(_USERS, "page-2")] = 1
    assert gong_http.calls == Counter(expected_requests)
    _assert_inventory(
        gong_graph,
        users=["101", "102"],
        workspaces=["201"],
        profiles=["201/301"],
        members=[],
        allow_extra_users=fault == "truncated-page",
    )


@pytest.mark.parametrize(
    "fault", ["profiles-forbidden", "profiles-oversized", "members-not-found"]
)
def test_failed_workspace_or_profile_preserved_while_sibling_revocations_apply(
    gong_graph, gong_http, fault
):
    # Arrange
    gong_http.replies = _inventory()
    _run_sync(gong_graph, _TENANT, 1)
    gong_http.replies[(_USERS, "")] = _users_page([])
    if fault != "members-not-found":
        gong_http.replies[(_PROFILES, "201")] = (
            403
            if fault == "profiles-forbidden"
            else {"profiles": [{"id": str(i)} for i in range(401, 502)]}
        )
        gong_http.replies[(_PROFILES, "202")] = {
            "profiles": [{"id": "302", "name": "Write"}]
        }
        gong_http.replies[(_MEMBERS, "302")] = _members()
        workspaces = ["201", "202"]
        profiles = ["201/301", "202/302"]
        members = [("201/301", "101")]
        expected_calls = [(_PROFILES, "201"), (_PROFILES, "202"), (_MEMBERS, "302")]
    else:
        gong_http.replies[(_MEMBERS, "303")] = 404
        gong_http.replies[(_WORKSPACES, "")] = {
            "workspaces": [{"id": "202", "name": "Two"}]
        }
        gong_http.replies[(_MEMBERS, "302")] = _members()
        workspaces = ["202"]
        profiles = ["202/302", "202/303"]
        members = [("202/303", "102")]
        expected_calls = [(_PROFILES, "202"), (_MEMBERS, "302"), (_MEMBERS, "303")]
    gong_http.calls.clear()

    # Act and assert
    with pytest.raises(GongReadError):
        _run_sync(gong_graph, _TENANT, 2)

    # Assert
    _assert_inventory(
        gong_graph,
        users=[user for _, user in members],
        workspaces=workspaces,
        profiles=profiles,
        members=members,
    )
    assert gong_http.calls == Counter(
        [(_USERS, ""), (_WORKSPACES, ""), *expected_calls]
    )


@pytest.mark.parametrize("fault", ["timeout", "oversized"])
def test_failed_workspace_listing_preserves_subtrees_but_reconciles_users(
    gong_graph, gong_http, fault
):
    # Arrange
    gong_http.replies = _inventory()
    gong_http.replies[(_USERS, "")] = _users_page(
        [{"id": "101"}, {"id": "102"}, {"id": "103"}]
    )
    _run_sync(gong_graph, _TENANT, 1)
    gong_http.replies[(_USERS, "")] = _users_page([])
    gong_http.replies[(_WORKSPACES, "")] = (
        requests.Timeout()
        if fault == "timeout"
        else {"workspaces": [{"id": str(i)} for i in range(501, 552)]}
    )
    gong_http.calls.clear()

    # Act and assert
    with pytest.raises(GongReadError):
        _run_sync(gong_graph, _TENANT, 2)

    # Assert
    assert gong_http.calls == Counter(
        {(_USERS, ""): 1, (_WORKSPACES, ""): 4 if fault == "timeout" else 1}
    )
    _assert_inventory(
        gong_graph,
        users=["101", "102"],
        workspaces=["201", "202"],
        profiles=["201/301", "202/302", "202/303"],
        members=[
            ("201/301", "101"),
            ("202/302", "101"),
            ("202/302", "102"),
            ("202/303", "102"),
        ],
    )
