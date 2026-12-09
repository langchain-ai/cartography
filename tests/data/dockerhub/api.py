import copy
import json
from typing import Any

ORG_NAME = "springfield"
ORG_ID = "a8341105e992478daa942298e3f0600c"

ORGANIZATION = {
    "id": ORG_ID,
    "uuid": "a8341105-e992-478d-aa94-2298e3f0600c",
    "orgname": ORG_NAME,
    "full_name": "",
    "location": "",
    "company": "Springfield Nuclear",
    "profile_url": "",
    "date_joined": "2023-05-02T06:18:29.746984Z",
    "gravatar_url": "",
    "gravatar_email": "",
    "type": "Organization",
    "badge": "open_source",
    "is_active": True,
}

IMAGE_ACCESS_SETTINGS = {
    "restricted_images": {
        "enabled": True,
        "allow_official_images": True,
        "allow_verified_publishers": False,
    },
}

REGISTRY_SETTINGS = {"default_repo_visibility": "private"}

TEAMS = {
    "count": 2,
    "next": None,
    "previous": None,
    "results": [
        {
            "id": 10,
            "uuid": "e36eca69-4cc8-4f17-9845-ae8c2b832691",
            "name": "owners",
            "description": "",
            "member_count": 1,
            "role": "owner",
        },
        {
            "id": 11,
            "uuid": "f47eca69-4cc8-4f17-9845-ae8c2b832692",
            "name": "developers",
            "description": "Developers who push images",
            "member_count": 2,
            "role": "member",
        },
    ],
}

OWNERS_TEAM_MEMBERS = {
    "count": 1,
    "next": None,
    "previous": None,
    "results": [
        {
            "id": "0ab70deb065a43fcacd55d48caa945d8",
            "username": "mburns",
            "full_name": "Montgomery Burns",
            "type": "User",
            "date_joined": "2021-01-05T21:06:53.506400Z",
        },
    ],
}

DEVELOPERS_TEAM_MEMBERS = {
    "count": 2,
    "next": None,
    "previous": None,
    "results": [
        {
            "id": "0ab70deb065a43fcacd55d48caa945d8",
            "username": "mburns",
            "full_name": "Montgomery Burns",
            "type": "User",
            "date_joined": "2021-01-05T21:06:53.506400Z",
        },
        {
            "id": "1bc81efc176b54adbde66e59dbb056e9",
            "username": "hsimpson",
            "full_name": "Homer Simpson",
            "type": "User",
            "date_joined": "2022-03-10T09:00:00.000000Z",
        },
    ],
}

MEMBERS_PAGE_1: dict[str, Any] = {
    "count": 3,
    "next": f"https://hub.docker.com/v2/orgs/{ORG_NAME}/members?page=2&page_size=100",
    "previous": None,
    "results": [
        {
            "id": "0ab70deb065a43fcacd55d48caa945d8",
            "username": "mburns",
            "full_name": "Montgomery Burns",
            "email": "mburns@springfield.example",
            "role": "Owner",
            "groups": ["owners", "developers"],
            "is_guest": False,
            "type": "User",
            "date_joined": "2021-01-05T21:06:53.506400Z",
            "last_logged_in_at": "2026-11-29T10:00:00Z",
            "last_seen_at": "2026-11-30T10:00:00Z",
            "company": "",
        },
        {
            "id": "1bc81efc176b54adbde66e59dbb056e9",
            "username": "hsimpson",
            "full_name": "Homer Simpson",
            "email": "hsimpson@springfield.example",
            "role": "Member",
            "groups": ["developers"],
            "is_guest": False,
            "type": "User",
            "date_joined": "2022-03-10T09:00:00.000000Z",
            "last_logged_in_at": None,
            "last_seen_at": None,
            "company": "",
        },
    ],
}

MEMBERS_PAGE_2 = {
    "count": 3,
    "next": None,
    "previous": f"https://hub.docker.com/v2/orgs/{ORG_NAME}/members?page=1&page_size=100",
    "results": [
        {
            "id": "2cd92f0d287c65bece77f6fa0cc167fa",
            "username": "lsimpson",
            "full_name": "Lisa Simpson",
            "email": "lisa@contractor.example",
            "role": "Member",
            "groups": [],
            "is_guest": True,
            "type": "User",
            "date_joined": "2024-06-01T09:00:00.000000Z",
        },
    ],
}

REPOSITORIES: dict[str, Any] = {
    "count": 2,
    "next": None,
    "previous": None,
    "results": [
        {
            "name": "plant-backend",
            "namespace": ORG_NAME,
            "repository_type": "image",
            "status": 1,
            "status_description": "active",
            "description": "Reactor control backend",
            "is_private": False,
            "star_count": 3,
            "pull_count": 41912,
            "last_updated": "2026-11-27T21:08:28.622406Z",
            "last_modified": "2026-11-27T21:08:28.622406Z",
            "date_registered": "2023-05-03T19:20:55.419758Z",
            "affiliation": "",
            "media_types": ["application/vnd.oci.image.index.v1+json"],
            "content_types": ["image"],
            "categories": [],
            "storage_size": 1592799156,
        },
        {
            "name": "plant-secrets",
            "namespace": ORG_NAME,
            "repository_type": "image",
            "status": 1,
            "status_description": "active",
            "description": "",
            "is_private": True,
            "star_count": 0,
            "pull_count": 12,
            "last_updated": "2026-10-01T00:00:00.000000Z",
            "last_modified": "2026-10-01T00:00:00.000000Z",
            "date_registered": "2024-01-01T00:00:00.000000Z",
            "affiliation": "",
            "media_types": ["application/vnd.docker.container.image.v1+json"],
            "content_types": ["image"],
            "categories": [],
            "storage_size": 270831619,
        },
    ],
}

REPOSITORY_TEAM_PERMISSIONS = {
    f"{ORG_NAME}/plant-backend": {
        "10": {"group_id": 10, "group_name": "owners", "permission": "admin"},
        "11": {"group_id": 11, "group_name": "developers", "permission": "write"},
    },
    f"{ORG_NAME}/plant-secrets": {
        "10": {"group_id": 10, "group_name": "owners", "permission": "read"},
    },
}

AMD64_DIGEST = "sha256:e9e6dd6374fb9cbd0606b1dede55276d949fd7ab9c713445f4624679a4bf3a5e"
ARM64_DIGEST = "sha256:d981c1156ff56055bc6f65663a06c0660b249b567cc635fc70e8ca25ec74f5fc"
ATTESTATION_DIGEST = (
    "sha256:cb010ce9b1bf1388b67878646b1c8ec4a685b4bea25b5f45298b724d15bcf684"
)
INDEX_DIGEST = "sha256:f280049f3715fed17e29174774e43abc57c4c5535f26b3dc35bf909332430be7"
SINGLE_DIGEST = (
    "sha256:3a4f0d4a1c0b4f8f9e7d6c5b4a39281706f5e4d3c2b1a09f8e7d6c5b4a392817"
)


def _platform_image(digest: str, architecture: str) -> dict:
    return {
        "architecture": architecture,
        "features": "",
        "variant": None,
        "digest": digest,
        "os": "linux",
        "os_features": "",
        "os_version": None,
        "size": 1130674664,
        "status": "active",
        "last_pulled": "2026-11-30T18:36:29.285621852Z",
        "last_pushed": "2026-11-27T21:08:25.375417143Z",
    }


_MULTI_ARCH_IMAGES = [
    _platform_image(AMD64_DIGEST, "amd64"),
    _platform_image(ARM64_DIGEST, "arm64"),
    {
        "architecture": "unknown",
        "features": "",
        "variant": None,
        "digest": ATTESTATION_DIGEST,
        "os": "unknown",
        "os_features": "",
        "os_version": None,
        "size": 1690,
        "status": "active",
        "last_pulled": "2026-11-30T18:00:42.857540966Z",
        "last_pushed": "2026-11-27T21:08:26.945309758Z",
    },
]


def _tag(name: str, digest: str, media_type: str, images: list) -> dict:
    return {
        "creator": 34897540,
        "id": 1425812498,
        "images": images,
        "last_updated": "2026-11-27T21:08:28.622406Z",
        "last_updater": 34897540,
        "last_updater_username": "hsimpson",
        "name": name,
        "repository": 23411657,
        "full_size": 1130674664,
        "v2": True,
        "tag_status": "active",
        "tag_last_pulled": "2026-11-30T18:36:29.285621852Z",
        "tag_last_pushed": "2026-11-27T21:08:28.622406Z",
        "media_type": media_type,
        "content_type": "image",
        "digest": digest,
    }


BACKEND_TAGS: dict[str, Any] = {
    "count": 2,
    "next": None,
    "previous": None,
    "results": [
        _tag(
            "1.2.0",
            INDEX_DIGEST,
            "application/vnd.oci.image.index.v1+json",
            _MULTI_ARCH_IMAGES,
        ),
        _tag(
            "latest",
            INDEX_DIGEST,
            "application/vnd.oci.image.index.v1+json",
            _MULTI_ARCH_IMAGES,
        ),
    ],
}

SECRETS_TAGS = {
    "count": 1,
    "next": None,
    "previous": None,
    "results": [
        _tag(
            "v1",
            SINGLE_DIGEST,
            "application/vnd.docker.distribution.manifest.v2+json",
            [_platform_image(SINGLE_DIGEST, "amd64")],
        ),
    ],
}

ACCESS_TOKENS: dict[str, Any] = {
    "total": 2,
    "next": None,
    "previous": None,
    "results": [
        {
            "id": "a7a5ef25-8889-43a0-8cc7-f2a94268e861",
            "label": "ci-push",
            "created_by": "mburns",
            "is_active": True,
            "created_at": "2026-01-01T00:00:00Z",
            "expires_at": None,
            "last_used_at": "2026-11-30T00:00:00Z",
        },
        {
            "id": "b8b6f036-9990-54b1-9dd8-03ba5379f972",
            "label": "pull-everything",
            "created_by": "mburns",
            "is_active": False,
            "created_at": "2025-01-01T00:00:00Z",
            "expires_at": "2026-01-01T00:00:00Z",
            "last_used_at": None,
        },
    ],
}

ACCESS_TOKEN_DETAILS = {
    "a7a5ef25-8889-43a0-8cc7-f2a94268e861": {
        **ACCESS_TOKENS["results"][0],
        "resources": [
            {
                "type": "TYPE_REPO",
                "path": f"{ORG_NAME}/plant-backend",
                "scopes": ["scope-image-push"],
            },
            {
                "type": "TYPE_ORG",
                "path": ORG_NAME,
                "scopes": ["scope-member-read"],
            },
        ],
    },
    "b8b6f036-9990-54b1-9dd8-03ba5379f972": {
        **ACCESS_TOKENS["results"][1],
        "resources": [
            {
                "type": "TYPE_REPO",
                "path": f"{ORG_NAME}/*",
                "scopes": ["scope-image-pull"],
            },
            {
                "type": "TYPE_REPO",
                "path": "*/*/public",
                "scopes": ["scope-image-pull"],
            },
        ],
    },
}


SECOND_ORG_NAME = "shelbyville"
SECOND_ORG_ID = "b9452216f0a3589ebb053309f4f1711d"


def responses(
    org_name: str = ORG_NAME,
    org_id: str = ORG_ID,
    team_id_offset: int = 0,
    token_id_prefix: str = "",
) -> dict[str, Any]:
    """Return the Docker Hub API payload for every path the module reads. Unlisted paths answer HTTP 404.

    Another organization keeps the same members and image digests, so tests can
    prove that one organization's sync never removes the other's nodes. Team
    and token IDs are global on Docker Hub, so they get an offset or prefix.
    """
    paths: dict[str, Any] = {
        f"/v2/orgs/{ORG_NAME}": ORGANIZATION,
        f"/v2/orgs/{ORG_NAME}/settings": IMAGE_ACCESS_SETTINGS,
        f"/v2/namespaces/{ORG_NAME}/registry-settings": REGISTRY_SETTINGS,
        f"/v2/orgs/{ORG_NAME}/groups": copy.deepcopy(TEAMS),
        f"/v2/orgs/{ORG_NAME}/groups/owners/members": OWNERS_TEAM_MEMBERS,
        f"/v2/orgs/{ORG_NAME}/groups/developers/members": DEVELOPERS_TEAM_MEMBERS,
        f"/v2/orgs/{ORG_NAME}/members": MEMBERS_PAGE_1,
        f"https://hub.docker.com/v2/orgs/{ORG_NAME}/members?page=2&page_size=100": MEMBERS_PAGE_2,
        f"/v2/namespaces/{ORG_NAME}/repositories": REPOSITORIES,
        f"/v2/namespaces/{ORG_NAME}/repositories/plant-backend/tags": BACKEND_TAGS,
        f"/v2/namespaces/{ORG_NAME}/repositories/plant-secrets/tags": SECRETS_TAGS,
        f"/v2/orgs/{ORG_NAME}/access-tokens": copy.deepcopy(ACCESS_TOKENS),
    }
    for team in paths[f"/v2/orgs/{ORG_NAME}/groups"]["results"]:
        team["id"] += team_id_offset
    for token in paths[f"/v2/orgs/{ORG_NAME}/access-tokens"]["results"]:
        token["id"] = f"{token_id_prefix}{token['id']}"
    for repo_id, grants in REPOSITORY_TEAM_PERMISSIONS.items():
        for team_id, grant in grants.items():
            new_team_id = int(team_id) + team_id_offset
            paths[f"/v2/repositories/{repo_id}/groups/{new_team_id}/"] = {
                **grant,
                "group_id": new_team_id,
            }
    for token_id, detail in ACCESS_TOKEN_DETAILS.items():
        new_token_id = f"{token_id_prefix}{token_id}"
        paths[f"/v2/orgs/{ORG_NAME}/access-tokens/{new_token_id}"] = {
            **detail,
            "id": new_token_id,
        }
    serialized = json.dumps(paths).replace(ORG_NAME, org_name).replace(ORG_ID, org_id)
    return json.loads(serialized)
