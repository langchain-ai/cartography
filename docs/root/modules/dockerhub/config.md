# Docker Hub configuration

Configure a Docker Hub organization and an access token to ingest the
organization's members, teams, repositories, tags, images, organization
access tokens, and access settings.

## Authentication

Cartography exchanges an access token for a short-lived bearer token through
the Docker Hub [Create access token](https://docs.docker.com/reference/api/hub/latest/#tag/authentication-api/operation/AuthCreateAccessToken)
API, and requests a new one when it expires.

### Organization access token

An organization access token (OAT) is the preferred credential, because it
belongs to the organization rather than to a person. OATs need a Docker Team
or Docker Business plan.

1. Sign in to [Docker Home](https://app.docker.com/) and select your organization.
1. Select **Identity & auth**, then **Access tokens**, then **Generate access token**.
1. Under **Repository**, add **All `<organization>` repositories** with the
   repository scopes in [Required permissions](#required-permissions).
1. Under **Organization**, select the organization scopes in
   [Required permissions](#required-permissions).
1. Generate the token and store it in an environment variable.

Don't set `--dockerhub-username` with an OAT. Cartography uses the
organization name as the identifier.

### Personal access token

On plans without OATs, use a [personal access token](https://docs.docker.com/security/access-tokens/personal-access-tokens/)
(PAT) of an organization owner, with the **Repo Read-only** permission. Set
`--dockerhub-username` to the owner's Docker ID. Docker Hub returns member
email addresses and organization access tokens only to owners.

## Required permissions

| OAT scope | Grants |
| --- | --- |
| Repository List (`scope-repository-list`) | Lists private repositories as well as public ones. |
| Repository Read (`scope-repository-read`) | Reads repository metadata. |
| Tag Read (`scope-tag-read`) | Lists tags and the images they point to. |
| Repository Group Read (`scope-repo-group-read`) | Reads each team's permission on each repository. |
| Member Read (`scope-member-read`) | Lists members and their email addresses. |
| Group Read (`scope-group-read`) | Lists teams and their members. |

## Optional permissions

Cartography skips a resource with a warning when Docker Hub answers with
HTTP 403 or 404, and keeps going.

| Resource | Needs | Without it |
| --- | --- | --- |
| Organization access tokens | Docker Team or Business plan and an owner credential | No `DockerHubOrgAccessToken` nodes. Tokens from earlier runs are kept. |
| Image Access Management, Registry Access Management, and namespace settings | Docker Business plan and an owner credential, or the Registry Access Management Read scope (`scope-ram-read`) for Registry Access Management | The matching `DockerHubOrganization` properties are null. |

Docker Hub doesn't expose single sign-on (SSO) or SCIM configuration through
its API, so Cartography doesn't ingest them. SSO needs a Docker Business plan.

## Configure Cartography

| Option | Description |
| --- | --- |
| `--dockerhub-org` | Name of the Docker Hub organization to ingest. Required. |
| `--dockerhub-token-env-var` | Name of the environment variable that holds the OAT or PAT. Required. |
| `--dockerhub-username` | Docker ID that owns the PAT. Omit it for an OAT. |

## Run Cartography

```bash
export DOCKERHUB_TOKEN='<organization-access-token>'
cartography \
  --selected-modules dockerhub \
  --dockerhub-org '<organization-name>' \
  --dockerhub-token-env-var DOCKERHUB_TOKEN
```

At the end of its sync, `dockerhub` links containers and functions already in
the graph to the Docker Hub images they run. A link needs both the
workload's image reference to name a repository in the organization, such as
`<org>/<repo>:<tag>` or `docker.io/<org>/<repo>`, and its digest to be one that
repository's tags point to. An image with the same digest in another registry
never links. Workloads that modules such as `kubernetes` ingest after
`dockerhub` link on the next run.

## Troubleshooting

- **HTTP 401 from `/v2/auth/token`:** The token is wrong, expired, or inactive,
  or `--dockerhub-username` is set with an OAT.
- **HTTP 403 from a team or repository endpoint:** The OAT lacks one of the
  scopes in [Required permissions](#required-permissions), or the PAT owner
  isn't an organization owner.
- **`DockerHubPaginationError`:** A listing returned a `next` link to another
  host or path, repeated a page, passed 1,000 pages, or returned a different
  number of results than its `count`. The sync stops before cleanup, so the
  graph keeps the previous run's data. Rerun when the organization isn't
  changing mid-sync.
- **`DockerHubGrantError`:** Reading team grants would need more than 10,000
  repository and team lookups, or Docker Hub returned an unexpected grant. The
  sync stops before repositories are loaded or cleaned up.

## References

- [Docker Hub API](https://docs.docker.com/reference/api/hub/latest/)
- [Organization access tokens](https://docs.docker.com/security/access-tokens/organization-access-tokens/)
- [Access token reference](https://docs.docker.com/security/access-tokens/reference/)
