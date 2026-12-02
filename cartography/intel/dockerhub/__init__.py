import logging

import neo4j

import cartography.intel.dockerhub.access_tokens
import cartography.intel.dockerhub.members
import cartography.intel.dockerhub.organization
import cartography.intel.dockerhub.repositories
import cartography.intel.dockerhub.tags
import cartography.intel.dockerhub.teams
import cartography.intel.dockerhub.workload_images
from cartography.config import Config
from cartography.intel.dockerhub.util import DockerHubClient
from cartography.util import timeit

logger = logging.getLogger(__name__)


@timeit
def start_dockerhub_ingestion(neo4j_session: neo4j.Session, config: Config) -> None:
    """Ingest a Docker Hub organization's members, teams, repositories, tags, images, and access tokens."""
    if not config.dockerhub_token or not config.dockerhub_org:
        logger.info(
            "Docker Hub import is not configured - skipping this module. See docs to configure.",
        )
        return

    org_name = config.dockerhub_org
    client = DockerHubClient(
        config.dockerhub_username or org_name,
        config.dockerhub_token,
    )
    update_tag = config.update_tag

    org = cartography.intel.dockerhub.organization.sync(
        neo4j_session,
        client,
        org_name,
        update_tag,
    )
    common_job_parameters = {"UPDATE_TAG": update_tag, "ORG_ID": org["id"]}

    teams = cartography.intel.dockerhub.teams.sync(
        neo4j_session,
        client,
        org["id"],
        org_name,
        update_tag,
        common_job_parameters,
    )
    cartography.intel.dockerhub.members.sync(
        neo4j_session,
        client,
        org["id"],
        org_name,
        update_tag,
        common_job_parameters,
        teams,
    )
    repos = cartography.intel.dockerhub.repositories.sync(
        neo4j_session,
        client,
        org["id"],
        org_name,
        update_tag,
        common_job_parameters,
        teams,
    )
    repo_digests = cartography.intel.dockerhub.tags.sync(
        neo4j_session,
        client,
        org["id"],
        update_tag,
        common_job_parameters,
        repos,
        org_name,
    )
    cartography.intel.dockerhub.workload_images.sync(
        neo4j_session,
        org["id"],
        org_name,
        update_tag,
        repo_digests,
    )
    cartography.intel.dockerhub.access_tokens.sync(
        neo4j_session,
        client,
        org["id"],
        org_name,
        update_tag,
        common_job_parameters,
        repos,
    )
