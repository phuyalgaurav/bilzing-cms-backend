# Architecture

`apps.base` contains reusable abstract models and generic helpers only. `apps.tenants` owns the global control plane, while `apps.cms` owns every tenant-scoped model and API.

The global PostgreSQL service stores tenants, deployment logs, global login users, Django sessions, and Celery Beat state. Tenant CMS content is isolated in `tenants/<tenant_key>.sqlite3` files.

`apps.tenants.middleware.TenantIdentificationMiddleware` resolves an active `TenantSite` from `X-Tenant-Key`, an exact custom domain, or a platform subdomain. It registers a validated database alias and sets a request-local `ContextVar`. The router sends the entire `apps.cms` application to that alias and rejects CMS model access without an active context.

The migration router creates every non-CMS table in the default PostgreSQL database and creates the entire `apps.cms` schema only in tenant SQLite databases. This is covered by integration tests.

## Provisioning sequence

1. A control-plane administrator creates `TenantSite` and its initial global administrator credentials.
2. A post-save signal enqueues work only after the global transaction commits.
3. Celery registers the tenant alias and applies migrations.
4. SQLite is set to WAL mode with a 20-second busy timeout.
5. Viewer, Editor, and Super Admin roles are seeded with the initial admin membership.
6. If requested, the deployment adapter creates a configured instance of the one canonical admin frontend: a disposable copy and dev process locally, or an isolated Vercel project in production.
7. The Vercel adapter attaches the tenant's custom domain to the project and configures Cloudflare DNS automatically (CNAME for subdomains, A record for apex domains).
8. The admin app loads current non-secret branding from `/api/v1/tenant-config/` so tenant customization does not fork source code.
9. The initial administrator signs in with the credentials created in Django Admin; provisioning sends no email.
10. Adding a new employee sends a signed, seven-day invitation. Forgot-password requests send a one-hour reset link.
11. Success or failure is written to `DeploymentLog`.

Global credentials and tenant authorization are deliberately separate. One global user can be represented by a tenant-local `TenantMember` record in multiple isolated databases without copying Django auth tables into every file.

## Dynamic browser origins

Production does not maintain a hardcoded tenant CORS list. The `django-cors-headers` callback checks PostgreSQL for an active tenant whose custom domain, platform subdomain, or saved admin frontend URL matches the browser `Origin`. Disabling a tenant immediately removes its CORS authorization. Unknown origins receive no CORS response header.

`ALLOWED_HOSTS` validates the backend request's `Host`, not the calling frontend's `Origin`. It is wildcarded to support tenant-owned custom hostnames; tenant middleware still requires an active database record for CMS routes. `CSRF_TRUSTED_ORIGINS` contains only the fixed Django control-plane origin because tenant APIs authenticate with JWT bearer tokens rather than cookies.

## Concurrency and storage

SQLite WAL permits concurrent readers but still serializes writes per tenant. Nginx applies per-IP general and write burst limits, while Gunicorn uses a bounded worker/thread count. Database files must be persisted on local block storage. Cloudflare R2 holds media objects at `tenants/<tenant_key>/media/...`; media is never stored in the database volume in production.

## Deployment management

Tenants can be managed from the Django admin control plane at any time after provisioning:

- **Create/Redeploy**: The "Create admin deployment" button provisions a new Vercel project (or local dev server) when none exists. The "Redeploy" button triggers a fresh deployment with the current branding and module selection.
- **Delete deployment**: Removes the Vercel project and its Cloudflare DNS record while retaining all CMS data in the tenant's SQLite database.

Tenant-owner credentials are managed when the tenant is created. Email is reserved for employee access and forgot-password recovery.

All deployment operations are Celery tasks that write status and error details to `DeploymentLog`. Bulk actions are available from the tenant list view.

## Cloudflare DNS automation

When `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ZONE_ID`, and `CLOUDFLARE_ZONE_NAME` are configured, the Vercel deployment adapter automatically manages DNS records for each tenant's custom domain:

- **Subdomains** (e.g., `app.yourcms.com`): A CNAME record pointing to `cname.vercel-dns.com`.
- **Apex domains** (e.g., `yourcms.com`): An A record pointing to `76.76.21.21`.

Deleting an admin deployment explicitly detaches its custom domain from Vercel, deletes the Vercel project, and removes the managed Cloudflare DNS record. Deleting a tenant from Django Admin performs that cleanup first, then removes the tenant SQLite database, SQLite journal files, tenant-scoped media (including orphaned R2 objects), and login accounts that are not members of another tenant. Shared or Django-staff accounts are retained.

Records are created during provisioning and redeployment, and removed when a deployment is deleted. The DNS records are set to DNS-only mode (no Cloudflare proxy) to avoid interfering with Vercel's SSL certificate issuance. A comment tag identifies them as managed by Bilzing CMS.

## RBAC

Each tenant database contains `TenantRole` and `TenantMember` tables. Three roles are seeded at provisioning:

| Role | Permissions |
|------|------------|
| **Viewer** | Read-only access to published content |
| **Editor** | Create, update, and publish content |
| **Super Admin** | Full access including delete and user management |

JWT tokens carry both `tenant_key` and `role`. The backend verifies that the token's tenant claim matches the request's resolved tenant on every API call. Private (non-public) content requires an authenticated viewer token even for read operations. Anonymous users can only see published, public content.
