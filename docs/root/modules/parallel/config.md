# Parallel configuration

Use the opt-in Parallel module to inventory apps in one Parallel Web Systems
organization. The module reads only the Account API. It does not call the
Product API, fetch request inputs or outputs, or modify Parallel resources.

## Authentication

Obtain an OAuth access token outside Cartography using a supported
[Parallel OAuth grant](https://docs.parallel.ai/integrations/oauth-provider)
for the resource `https://api.parallel.ai/account/service`. Supply the short-lived
`access_token` through a secret environment variable and use the `org_id` from
that same OAuth response. For automation, request a fresh token before the run.
Cartography does not register OAuth clients, mint or refresh tokens, or accept a
Product API key, client secret, or refresh token.

## Required permissions

| Account API scope | What Cartography reads |
| --- | --- |
| `apps:read` | Organization ID and name, and the organization's app IDs and names. |

## Optional permissions

| Account API scope | What it enables |
| --- | --- |
| `usage:read` | Daily billed aggregates from an organization admin's usage access. |
| `balance:read` | Available prepaid credits, pending debits, and invoice status. |

Do not request the optional scopes unless you enable the corresponding reads.
A rejected enabled read fails the sync rather than treating missing data as empty.

## Configure Cartography

| Flag | Value |
| --- | --- |
| `--parallel-access-token-env-var` | Name of the environment variable containing the Account API OAuth access token. Without this option, the module does not run. |
| `--parallel-org-id` | Expected organization ID from the token response. Required when the module runs. |
| `--parallel-usage-days` | Number of completed UTC days to sync, from `0` (default, disabled) to `30`. |
| `--parallel-balance` | Read the organization balance. Off by default. |

## Run Cartography

With `PARALLEL_ACCOUNT_TOKEN` and `PARALLEL_ORG_ID` already set:

```sh
cartography --selected-modules parallel \
  --parallel-access-token-env-var PARALLEL_ACCOUNT_TOKEN \
  --parallel-org-id "$PARALLEL_ORG_ID"
```

Add `--parallel-usage-days 14` to include billed usage. Add
`--parallel-balance` independently to include balance.

## Advanced configuration

- The published apps and usage endpoints do not expose a pagination cursor.
  Cartography reads apps in one request and pages usage in non-overlapping chunks
  of up to seven days (at most five usage requests per run). The current UTC day
  is excluded. Parallel documents a usage limit of 10 requests per minute per
  organization; avoid overlapping syncs against the same organization.
- Usage reports a nullable `app_name`, not an app ID. Cartography links it only
  when the name exactly matches one current app in the same organization. A name
  can be renamed or reused, so the link does not prove historical ownership.
- A nullable `api_key_id` identifies only the key the usage was billed under, if
  reported. Keys can have been rotated or deleted; a key with no billed usage
  does not appear. There is no active-key inventory, key lifecycle state, or key
  secret in the graph. Cartography ignores key display names.
- Usage costs are before credits and commit drawdowns; they are not invoice totals.
  The graph holds the most recent synced lookback, not a billing archive.
- A fully read, verified snapshot can prune stale data for that organization only,
  including after an explicit empty usage result. Failed, malformed, or explicitly
  partial responses skip cleanup; batches already written before a failure may
  remain. Disabling usage or balance does not purge previously stored snapshots.
- An empty app list cannot identify the token's organization. Without a matching
  balance response, an empty list skips writes and cleanup instead of deleting
  another organization's data. Enable `--parallel-balance` if you need cleanup
  when the last app disappears.

## References

- [List Apps](https://docs.parallel.ai/service-api/apps/list-apps)
- [Usage Data API](https://docs.parallel.ai/integrations/usage-api)
- [Get Balance](https://docs.parallel.ai/service-api/balance/get-balance)
