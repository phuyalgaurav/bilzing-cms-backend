# Bilzing CMS backend

Bilzing CMS is a multi-tenant Django REST Framework backend with a global
PostgreSQL control plane and an isolated SQLite content database for every
tenant. It powers two clients:

- the canonical Next.js tenant admin in `../bilzing-cms-admin`;
- customer-facing websites and applications using the public REST API.

The Django admin is the platform control plane. It creates tenants, selects
modules, creates the first administrator, and manages verified tenant domains.
Daily content and business operations belong in the tenant admin frontend.

## Start here

| Goal | Guide |
| --- | --- |
| Run locally or execute tests | [Getting started](docs/getting_started.md) |
| Understand the system | [Architecture](docs/architecture.md) |
| Configure environments | [Configuration](docs/configuration.md) |
| Create, configure, or delete tenants | [Tenant lifecycle](docs/tenant_lifecycle.md) |
| Connect the shared admin and consumer sites | [Shared runtimes](docs/shared_runtime_frontends.md) |
| Use the tenant admin | [Tenant admin guide](docs/admin_guide.md) |
| Understand every module | [Module reference](docs/modules.md) |
| Integrate a consumer frontend | [Consumer frontend guide](docs/user_frontend_integration.md) |
| Track consumer traffic and CRM conversions | [Analytics guide](docs/analytics.md) |
| Look up raw routes | [API reference](docs/api_endpoints.md) |
| Understand roles and permissions | [RBAC](docs/rbac.md) |
| Deploy and operate production | [Deployment](docs/deployment.md) |
| Configure email | [Email](docs/email.md) |
| Secure and monitor production | [Security operations](docs/security_operations.md) |
| Diagnose a failure | [Troubleshooting](docs/troubleshooting.md) |

## Local start

```bash
cp env/.env.local.example env/.env.local
docker compose -f local.yml up --build
docker compose -f local.yml exec web python src/manage.py createsuperuser
```

The shared API is available at `http://localhost:8000`. Use the configured
`DJANGO_ADMIN_URL` for the control plane. Tenant requests must include a valid
`X-Tenant-Key` unless the request host resolves the tenant.

## Test

The intended test topology uses PostgreSQL in Docker and isolated tenant SQLite
files:

```bash
cp env/.env.test.example env/.env.test
docker compose -f test.yml up --build --abort-on-container-exit
```

Useful focused checks:

```bash
docker compose -f test.yml run --rm test python src/manage.py check
docker compose -f test.yml run --rm test python src/manage.py makemigrations --check --dry-run
```

## Production overview

```bash
cp .env.example .env
./compose/production/deploy.sh
docker compose -f prod.yml exec web python src/manage.py createsuperuser
```

Production requires PostgreSQL, Redis, persistent tenant storage, TLS, Brevo
SMTP and Cloudflare R2. Admin and consumer frontends are deployed separately
on Vercel; tenant creation does not require Vercel or Cloudflare DNS credentials.
Replace every placeholder before
starting. Never commit `.env`, tenant databases, media credentials, TLS keys,
deployment keys, or database dumps.

## Core API contract

```text
GET  /api/v1/tenant-capabilities/
GET  /api/v1/tenant-config/
GET  /api/v1/public/modules/
GET  /api/v1/admin/modules/
POST /api/v1/auth/token/
POST /api/v1/auth/token/refresh/
GET  /api/v1/pages/
GET  /api/v1/services/
POST /api/v1/inquiries/
```

Public clients discover enabled resources from tenant capabilities. Tenant
admins discover canonical endpoints and allowed actions from the authenticated
module directory. Disabled modules return `404`.

## Important boundaries

- Global users, tenants, deployment logs, sessions, and schedules live in
  PostgreSQL.
- CMS models live only in the active tenant database.
- Public responses contain only published, public records.
- Public intake creates private records and cannot publish them.
- JWTs are tenant-bound; the database membership and action permissions remain
  authoritative after a token is issued.
- SQLite tenant files must use local persistent block storage, not NFS or an
  ephemeral container layer.
