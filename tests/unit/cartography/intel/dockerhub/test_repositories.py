from typing import Any

import pytest
import requests

from cartography.intel.dockerhub import repositories
from cartography.intel.dockerhub.repositories import DockerHubGrantError


def _http_error(status_code: int, body: bytes) -> requests.exceptions.HTTPError:
    response = requests.Response()
    response.status_code = status_code
    response._content = body
    return requests.exceptions.HTTPError(response=response)


class GrantClient:
    """Answers grant lookups from a dict and raises the given error for every other lookup."""

    def __init__(
        self,
        grants: dict[str, dict[str, Any]],
        missing: requests.exceptions.HTTPError,
    ) -> None:
        self.grants = grants
        self.missing = missing
        self.calls = 0

    def get(self, path: str, params: Any = None) -> Any:
        self.calls += 1
        if path in self.grants:
            return self.grants[path]
        raise self.missing


def _repos(count: int) -> list[dict[str, str]]:
    return [{"namespace": "springfield", "name": f"repo-{n}"} for n in range(count)]


def _teams(count: int) -> list[dict[str, str]]:
    return [{"id": str(100 + n), "name": f"team-{n}"} for n in range(count)]


API_NOT_FOUND = _http_error(404, b'{"message": "not found", "errinfo": {}}')


def test_grants_at_realistic_cardinality_treat_api_404_as_no_grant():
    # Arrange
    repos = _repos(70)
    teams = _teams(8)
    grants = {
        f"/v2/repositories/springfield/repo-{n}/groups/100/": {
            "group_id": 100,
            "group_name": "team-0",
            "permission": "admin",
        }
        for n in range(70)
    }
    grants["/v2/repositories/springfield/repo-3/groups/105/"] = {
        "group_id": 105,
        "group_name": "team-5",
        "permission": "write",
    }
    client = GrantClient(grants, API_NOT_FOUND)

    # Act
    permissions = repositories.get_team_permissions(client, repos, teams)

    # Assert
    assert client.calls == 560
    assert permissions["springfield/repo-3"] == {"100": "admin", "105": "write"}
    assert permissions["springfield/repo-69"] == {"100": "admin"}


def test_grants_refuse_to_expand_past_the_lookup_cap():
    # Arrange
    client = GrantClient({}, API_NOT_FOUND)

    # Act and assert
    with pytest.raises(DockerHubGrantError, match="12000 lookups"):
        repositories.get_team_permissions(client, _repos(200), _teams(60))
    assert client.calls == 0


@pytest.mark.parametrize(
    "error",
    [
        _http_error(404, b"404 page not found\n"),
        _http_error(403, b'{"message": "forbidden"}'),
        _http_error(500, b'{"message": "internal error"}'),
    ],
    ids=["router-404", "forbidden", "server-error"],
)
def test_grants_raise_on_ambiguous_errors_instead_of_dropping_grants(error):
    # Arrange
    client = GrantClient({}, error)

    # Act and assert
    with pytest.raises(requests.exceptions.HTTPError):
        repositories.get_team_permissions(client, _repos(2), _teams(2))


@pytest.mark.parametrize(
    "grant",
    [
        {"group_id": 999, "group_name": "team-0", "permission": "admin"},
        {"group_id": 100, "group_name": "team-0", "permission": "owner"},
        ["not", "a", "grant"],
    ],
    ids=["other-team", "unknown-permission", "not-an-object"],
)
def test_grants_raise_on_unexpected_grant_bodies(grant):
    # Arrange
    client = GrantClient(
        {"/v2/repositories/springfield/repo-0/groups/100/": grant},
        API_NOT_FOUND,
    )

    # Act and assert
    with pytest.raises(DockerHubGrantError):
        repositories.get_team_permissions(client, _repos(1), _teams(1))
