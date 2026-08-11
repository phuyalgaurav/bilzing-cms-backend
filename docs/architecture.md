# Architecture

## System boundaries

Bilzing CMS separates the platform control plane from tenant content.

```text
Operator browser
  └─ Django admin control plane
       ├─ PostgreSQL: tenants, global users, deployments, schedules
       ├─ Celery/Redis: provisioning, email, deployment, cleanup
       └─ Vercel + Cloudflare: tenant-admin hosting and DNS

Tenant admin / consumer frontend
  └─ Django REST API
       ├─ tenant middleware resolves one active tenant
       ├─ database router selects that tenant SQLite database
       └─ R2 or local storage serves tenant-prefixed media
```

`apps.tenants` owns the global control plane. `apps.cms` owns tenant-local
models, concrete module resources, permissions, workflows, and APIs.
`apps.users` owns global login identities. `apps.base` contains reusable
abstract utilities only.

## Tenant resolution

`TenantIdentificationMiddleware` resolves one active `TenantSite` in this
order:

1. `X-Tenant-Key`;
2. an exact configured tenant domain;
3. `<tenant-key>.<CMS_BASE_DOMAIN>`.

After validation, it registers a safe database alias and sets request-local
tenant context. The database router rejects CMS access without that context.
A token cannot switch tenants: its `tenant_key` claim must equal the resolved
tenant, and the active membership is checked in the tenant database.

## Data ownership

| Store | Data |
| --- | --- |
| PostgreSQL | `TenantSite`, `DeploymentLog`, global users, Django sessions, Celery Beat state, control-plane tables |
| Tenant SQLite | pages, posts, navigation, media metadata, all optional-module tables, members, roles, tags, notes, attachments, audit activity |
| Cloudflare R2 | production media under `tenants/<tenant-key>/media/…` |
| Redis | Celery transport/results, cache, DRF throttle counters |

Tenant databases use WAL and a configurable busy timeout. They support many
readers but serialize writes. A tenant with sustained high write concurrency
should move to a server database rather than stretching SQLite.

## Resource architecture

Pages, posts, navigations, media, and members have dedicated APIs. Every
optional module resource also has its own concrete Django model and serializer.
Resources share publishing fields where appropriate, but domain fields differ:
orders have line items, locations have coordinates and direction links, stock
has movements, documents have versions, and operational records have their own
workflow states.

Canonical routes are generated from the module registry:

```text
Public: /api/v1/<canonical-resource>/
Admin:  /api/v1/admin/<canonical-resource>/
```

Colliding names receive explicit paths such as `membership-plans`,
`subscription-plans`, `analytics-events`, `notification-subscriptions`, and
`recurring-subscriptions`. Clients must read these paths from discovery.

## Provisioning lifecycle

1. An operator creates a tenant and first administrator in Django admin.
2. The transaction commits, then Celery provisions the tenant.
3. Tenant migrations run and SQLite WAL/busy timeout are configured.
4. built-in roles and the initial Super Admin membership are created.
5. Optional sample content is seeded.
6. When requested, the canonical admin frontend is deployed locally or to
   Vercel with immutable tenant configuration.
7. Vercel receives the custom domain; Cloudflare DNS is created when configured.
8. The resulting URL and provider metadata are stored on `TenantSite`.
9. Every stage records success or failure in `DeploymentLog`.

The first administrator uses the credentials entered by the operator. Email is
reserved for employee invitations and password recovery.

## Deletion lifecycle

Deleting only an admin deployment removes its Vercel/local deployment and
managed DNS while retaining tenant data. Deleting the tenant performs complete
cleanup: deployment, domain, tenant database and journal files, tenant media,
and unshared non-staff global login identities. Shared and Django-staff users
are retained.

## Caching and request protection

Public GET/HEAD responses carry short tenant-varying cache headers and may be
cached by Nginx. Authenticated, cookie-bearing, admin, and auth requests bypass
public caching. Nginx limits bursts and connections; Redis-backed DRF throttles
enforce tenant/user-or-IP policy deeper in the application.

## Dynamic browser origins

Tenant browser origins are not maintained as a static production list. The
CORS signal accepts origins belonging to active tenants: configured custom
domains, platform subdomains, and saved admin frontend URLs. Disabling a tenant
removes that authorization. `ALLOWED_HOSTS` validates the backend Host header;
it is not a CORS origin list.
