from cartography.intel.dockerhub import access_tokens
from cartography.intel.dockerhub import organization
from cartography.intel.dockerhub import tags
from tests.data.dockerhub import api

BACKEND = f"{api.ORG_NAME}/plant-backend"
SECRETS = f"{api.ORG_NAME}/plant-secrets"


def test_transform_images_excludes_attestations_and_orders_children_first():
    # Arrange
    raw_tags = {
        BACKEND: api.BACKEND_TAGS["results"],
        SECRETS: api.SECRETS_TAGS["results"],
    }

    # Act
    images = tags.transform_images(raw_tags)

    # Assert
    by_digest = {image["digest"]: image for image in images}
    assert api.ATTESTATION_DIGEST not in by_digest
    assert by_digest[api.INDEX_DIGEST]["child_image_digests"] == sorted(
        [api.AMD64_DIGEST, api.ARM64_DIGEST],
    )
    assert by_digest[api.SINGLE_DIGEST]["type"] == "image"
    assert (
        by_digest[api.SINGLE_DIGEST]["media_type"]
        == "application/vnd.docker.distribution.manifest.v2+json"
    )
    assert images[-1]["digest"] == api.INDEX_DIGEST


def test_transform_access_tokens_expands_namespace_globs_but_not_all_public():
    # Arrange
    repos = [{"id": BACKEND}, {"id": SECRETS}, {"id": "otherorg/tool"}]
    raw_tokens = [api.ACCESS_TOKEN_DETAILS["b8b6f036-9990-54b1-9dd8-03ba5379f972"]]

    # Act
    tokens = access_tokens.transform(raw_tokens, repos)

    # Assert
    assert tokens[0]["repository_ids"] == [BACKEND, SECRETS]
    assert tokens[0]["resources"] == [
        "TYPE_REPO:*/*/public:scope-image-pull",
        f"TYPE_REPO:{api.ORG_NAME}/*:scope-image-pull",
    ]


def test_transform_organization_leaves_unreadable_settings_null():
    # Arrange
    settings = {
        "image_access_management": None,
        "registry_access_management": {
            "enabled": True,
            "standard_registries": [{"id": "DockerHub", "allowed": True}],
            "custom_registries": [
                {"address": "ghcr.io", "friendly_name": "GHCR", "allowed": True},
                {"address": "quay.io", "friendly_name": "Quay", "allowed": False},
            ],
        },
        "namespace": None,
        "registry": None,
    }

    # Act
    org = organization.transform(api.ORGANIZATION, settings)

    # Assert
    assert org["restricted_images_enabled"] is None
    assert org["disable_public_repositories"] is None
    assert org["registry_access_management_enabled"] is True
    assert org["registry_access_management_allowed_registries"] == [
        "DockerHub",
        "ghcr.io",
    ]
