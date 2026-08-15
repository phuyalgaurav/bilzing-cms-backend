# Configuration reference

Use `.env.example` for production, `env/.env.local.example` for local Compose,
and `env/.env.test.example` for tests. Never place server secrets in
`NEXT_PUBLIC_*` variables.

## Django and tenant routing

| Variable | Required | Purpose |
| --- | --- | --- |
| `DJANGO_SETTINGS_MODULE` | Yes | Settings module for the environment. |
| `DJANGO_SECRET_KEY` | Yes | Long unique signing key; use at least 50 random characters in production. |
| `DJANGO_DEBUG` | Yes | `False` in production. |
| `DJANGO_ALLOWED_HOSTS` | Yes | Backend Host validation. Production supports tenant domains; tenant middleware still validates them. |
| `DJANGO_ADMIN_URL` | Yes | Unpredictable control-plane path without leading/trailing slash. |
| `CMS_BASE_DOMAIN` | Yes | Base used for `<tenant-key>.<base-domain>`. |
| `PUBLIC_API_URL` | Yes | Browser-facing HTTPS backend URL used in emails and deployments. |
| `CSRF_TRUSTED_ORIGINS` | Production | Fixed control-plane origins. Tenant JWT APIs do not use cookie CSRF. |
| `TENANT_DATABASE_DIR` | Yes | Persistent local directory for tenant SQLite files. |
| `SQLITE_TIMEOUT` | Yes | SQLite lock wait in seconds; default 20. |

## PostgreSQL, Redis, and cache

| Variable | Required | Purpose |
| --- | --- | --- |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Compose production | PostgreSQL container credentials. |
| `DATABASE_URL` | Yes | Global PostgreSQL connection URL. |
| `CACHE_PREFIX` | Yes | Environment-specific Redis key prefix. |
| `CELERY_BROKER_URL` | Yes | Celery broker, normally Redis database 0. |
| `CELERY_RESULT_BACKEND` | Yes | Celery results backend. |
| `SECURE_HSTS_SECONDS` | Production | HSTS duration; default 31536000. |

## Tenant-admin deployment

| Variable | Mode | Purpose |
| --- | --- | --- |
| `ADMIN_PANEL_DEPLOYMENT_MODE` | All | `local` or `vercel`. |
| `ADMIN_PANEL_INTERNAL_API_URL` | All | Server-only API URL injected as `CMS_API_INTERNAL_URL`; use `http://web:8000` inside local Docker and leave blank when public URL is correct. |
| `ADMIN_PANEL_DEFAULT_DOMAIN` | Vercel | Fallback zone for admin deployments, default `bilzing.com`. Bare or external tenant domains deploy as `admin.<tenant-key>.bilzing.com`. |
| `ADMIN_PANEL_TEMPLATE_DIR` | Local | Mounted canonical admin source inside the worker. |
| `ADMIN_PANEL_DEPLOYMENTS_DIR` | Local | Disposable tenant-admin copies. |
| `ADMIN_PANEL_LOCAL_HOST` | Local | Host stored in local deployment URLs. |
| `ADMIN_PANEL_LOCAL_PORT_START` | Local | First candidate port, default 3000. |
| `ADMIN_PANEL_LOCAL_PORT_COUNT` | Local | Number of candidate ports, default 100. |
| `ADMIN_PANEL_LOCAL_DEV_COMMAND` | Local | Command template containing `{port}`. |
| `ADMIN_PANEL_REPOSITORY` | Vercel | Numeric GitHub repository ID, not a URL or slug. |
| `VERCEL_TOKEN` | Vercel | Vercel API token. |
| `VERCEL_TEAM_ID` | Vercel team | Optional team identifier. |
| `VERCEL_PROJECT_PREFIX` | Vercel | Project-name prefix. |

`ADMIN_PANEL_INTERNAL_API_URL` exists because a Next.js server inside Docker
cannot reach the host backend through `localhost`. Browser code still uses
`NEXT_PUBLIC_API_URL`; server-side auth routes use the internal URL.

## Cloudflare DNS

| Variable | Required for automation | Purpose |
| --- | --- | --- |
| `CLOUDFLARE_API_TOKEN` | Yes | Token with Zone Read and DNS Edit for the target zone. |
| `CLOUDFLARE_ZONE_ID` | Yes | Exact Cloudflare zone ID. |
| `CLOUDFLARE_ZONE_NAME` | Yes | Zone name such as `example.com`. |

The token and zone must belong to the same account/zone. Never print the token
in logs or commit it.

## Media storage

| Variable | Production | Purpose |
| --- | --- | --- |
| `R2_ACCESS_KEY_ID` | Required | Cloudflare R2 S3 access key. |
| `R2_SECRET_ACCESS_KEY` | Required | R2 secret key. |
| `R2_BUCKET_NAME` | Required | Media bucket. |
| `R2_ENDPOINT_URL` | Required | Account-level S3 endpoint (`https://<ACCOUNT_ID>.r2.cloudflarestorage.com`), without the bucket name. A trailing `/<bucket>` is normalized defensively. |
| `R2_CUSTOM_DOMAIN` | Recommended | Public media hostname. |
| `R2_QUERYSTRING_AUTH` | Optional | Whether generated file URLs are signed. |

## Brevo SMTP

| Variable | Production | Purpose |
| --- | --- | --- |
| `BREVO_SMTP_HOST` | Required | Usually `smtp-relay.brevo.com`. |
| `BREVO_SMTP_PORT` | Required | Usually 587. |
| `BREVO_SMTP_USER` | Required | Brevo SMTP login, not account email unless Brevo says so. |
| `BREVO_SMTP_KEY` | Required | SMTP key, not API key or account password. |
| `BREVO_SMTP_USE_TLS` | Required | `True` for port 587. |
| `BREVO_SMTP_TIMEOUT` | Optional | SMTP timeout in seconds. |
| `BREVO_FROM_EMAIL` | Required | Display name and authenticated sender address. |

The domain after `@` in `BREVO_FROM_EMAIL` must itself be authenticated, or the
exact sender must be verified. Authenticating `mail.example.com` does not make
`sender@example.com` valid.

## TLS and Nginx

| Variable | Production | Purpose |
| --- | --- | --- |
| `TLS_CERTIFICATE_PATH` | Required | Full certificate chain mounted in Nginx. |
| `TLS_PRIVATE_KEY_PATH` | Required | Matching private key. |

The certificate must cover the backend and every hostname terminated by this
Nginx instance. Use Cloudflare Full (strict) mode.

## Canonical admin frontend

| Variable | Exposure | Purpose |
| --- | --- | --- |
| `NEXT_PUBLIC_TENANT_KEY` | Browser | Immutable tenant key sent as `X-Tenant-Key`. |
| `NEXT_PUBLIC_API_URL` | Browser | Public Django API base URL. |
| `CMS_API_INTERNAL_URL` | Server only | Optional private/Docker URL for Next.js auth handlers. |
| `NEXT_PUBLIC_ADMIN_THEME` | Browser | JSON fallback theme captured at deployment. |
| `NEXT_PUBLIC_ENABLED_MODULES` | Browser | JSON array fallback for module navigation. |
| `NEXT_PUBLIC_MODULE_PRESET` | Browser | Preset fallback used by demo/config loading. |
| `NEXT_PUBLIC_DEMO_MODE` | Browser | `true` enables the standalone browser-local demo. |

Restart Next.js after changing environment variables. Build-time public values
do not update in an already-running process.
