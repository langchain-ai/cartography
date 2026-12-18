# Gong configuration

Configure a company-specific Gong OAuth access token and API base URL before running the module.

## Authentication

Follow Gong's [OAuth app setup guide](https://help.gong.io/docs/create-an-app-for-gong) to create a shared-access integration with only the scopes below. Have a Gong technical admin for the target company approve those scopes. Exchange the authorization code outside Cartography and take both `access_token` and `api_base_url_for_customer` from the token response.

Inject the access token into an environment variable before each sync. Obtain or refresh the token outside Cartography; the module supports OAuth bearer tokens only and does not accept API keys, client secrets, or refresh tokens.

## Required permissions

| OAuth scope | Read-only endpoints |
| --- | --- |
| `api:users:read` | `GET /v2/users` and `GET /v2/permission-profile/users` |
| `api:workspaces:read` | `GET /v2/workspaces` |
| `api:permission-profile:read` | `GET /v2/all-permission-profiles` |

You don't need any write, calls, transcript, recordings, email-message, or CRM scopes. Cartography stores the corporate login `emailAddress` from the user directory as a trimmed, lowercase `GongUser.email` and projects it to `_ont_email`. The ontology sync uses that value to link a matching canonical `User` to the `GongUser` with `HAS_ACCOUNT`. It does not ingest other personal fields or fetch email messages.

## Configure Cartography

| Option | Value |
| --- | --- |
| `--gong-token-env-var` | Name of the environment variable containing the OAuth access token, not the token itself. |
| `--gong-tenant-id` | Stable, unique ID that you assign to this Gong company. Use 1–64 ASCII letters, digits, hyphens, or underscores, starting with a letter or digit. |
| `--gong-base-url` | The company-specific `api_base_url_for_customer` from the OAuth token response. Use an HTTPS origin like `https://company-17.api.gong.io`, or just its host, without a port or API path. |

## Run Cartography

With the access token in `GONG_ACCESS_TOKEN`, run the following command. Replace the example tenant ID and base URL with your values.

```bash
cartography \
  --selected-modules gong \
  --gong-token-env-var GONG_ACCESS_TOKEN \
  --gong-tenant-id example-company \
  --gong-base-url https://company-17.api.gong.io
```

## Advanced configuration

To sync multiple Gong companies into one graph, run the module separately for each company with its own token, API base URL, and tenant ID. Keep using the same tenant ID for that company across runs; changing the ID creates a separate set of graph nodes.

## Troubleshooting

The module supports up to 1,000 user pages of up to 100 records each, 50 workspaces per company, and 100 permission profiles per workspace. The workspace, profile, and profile membership endpoints return unpaginated lists. If an inventory exceeds its limit, Cartography treats that inventory as incomplete rather than using it to remove stale data.

The client spaces requests at least 350 milliseconds apart. Each request uses a 5-second connection timeout and a 30-second read timeout. Cartography retries transient connection errors, rate limits, and selected server errors up to four attempts total. If Gong asks for a retry delay longer than eight seconds, the read fails rather than retrying sooner.

The sync reports incomplete reads as failures after reconciling the scopes it could read. A user absent from a complete user listing remains in the graph while a retained profile membership still references it. If Gong denies authorization, verify the token's expiry, approved scopes, and company-specific base URL.

## References

- [Gong API documentation](https://help.gong.io/apidocs/introduction)
- [Gong permission profiles](https://help.gong.io/docs/about-permission-profiles)
