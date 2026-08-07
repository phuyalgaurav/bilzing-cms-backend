# Architecture

`apps.base` contains reusable abstract models and generic helpers only. `apps.tenants` owns the global control plane, while `apps.cms` owns every tenant-scoped model and API.

The global PostgreSQL service stores tenants, deployment logs, global login users, Django sessions, and Celery Beat state. Tenant CMS content is isolated in `tenants/<tenant_key>.sqlite3` files.

`apps.tenants.middleware.TenantIdentificationMiddleware` resolves an active `TenantSite` from `X-Tenant-Key`, an exact custom domain, or a platform subdomain. It registers a validated database alias and sets a request-local `ContextVar`. The router sends the entire `apps.cms` application to that alias and rejects CMS model access without an active context.

The migration router creates every non-CMS table in the default PostgreSQL database and creates the entire `apps.cms` schema only in tenant SQLite databases. This is covered by integration tests.

## Provisioning sequence

1. A control-plane administrator creates `TenantSite`.
2. A post-save signal enqueues work only after the global transaction commits.
3. Celery registers the tenant alias and applies migrations.
4. SQLite is set to WAL mode with a 20-second busy timeout.
5. Viewer, Editor, and Super Admin roles are seeded with the initial admin membership.
6. If requested, the deployment adapter creates a configured instance of the one canonical admin frontend: a disposable copy and dev process locally, or an isolated Vercel project in production.
7. The admin app loads current non-secret branding from `/api/v1/tenant-config/` so tenant customization does not fork source code.
8. Brevo SMTP emails a signed, seven-day invitation when an admin frontend was deployed.
9. The invitation endpoint creates the global login and returns a tenant-bound JWT.
10. Success or failure is written to `DeploymentLog`.

Global credentials and tenant authorization are deliberately separate. One global user can be represented by a tenant-local `TenantMember` record in multiple isolated databases without copying Django auth tables into every file.

## Dynamic browser origins

Production does not maintain a hardcoded tenant CORS list. The `django-cors-headers` callback checks PostgreSQL for an active tenant whose custom domain, platform subdomain, or saved admin frontend URL matches the browser `Origin`. Disabling a tenant immediately removes its CORS authorization. Unknown origins receive no CORS response header.

`ALLOWED_HOSTS` validates the backend request's `Host`, not the calling frontend's `Origin`. It is wildcarded to support tenant-owned custom hostnames; tenant middleware still requires an active database record for CMS routes. `CSRF_TRUSTED_ORIGINS` contains only the fixed Django control-plane origin because tenant APIs authenticate with JWT bearer tokens rather than cookies.

## Concurrency and storage

SQLite WAL permits concurrent readers but still serializes writes per tenant. Nginx applies per-IP general and write burst limits, while Gunicorn uses a bounded worker/thread count. Database files must be persisted on local block storage. Cloudflare R2 holds media objects at `tenants/<tenant_key>/media/...`; media is never stored in the database volume in production.
