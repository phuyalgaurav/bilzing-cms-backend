# Bilzing multi-tenant headless CMS

Production-oriented Django/DRF CMS with PostgreSQL for the global control plane and one isolated SQLite database per tenant. Feature apps inherit shared models and utilities from `apps.base`; global tenant management and tenant-scoped CMS content remain separate Django apps and database engines.

## Architecture

```text
bilzing-cms-backend/
├── .env.example                         # production-only variables
├── env/
│   ├── .env.local.example               # local development variables
│   └── .env.test.example                # isolated test variables
├── prod.yml                             # PostgreSQL, web, Nginx, Redis, worker + beat
├── compose/
│   ├── Dockerfile
│   └── production/
│       ├── entrypoint.sh                # global + tenant migrations, static files
│       └── nginx/nginx.conf             # wildcard/custom domains, TLS, throttling
└── src/
    ├── config/
    │   ├── celery.py
    │   ├── urls.py
    │   └── settings/base.py             # PostgreSQL, tenant SQLite and integrations
    └── apps/
        ├── base/                         # shared abstract models and API helpers
        ├── users/                        # global authentication users
        ├── tenants/                      # global tenant control plane
        │   ├── models.py                 # TenantSite and DeploymentLog
        │   ├── context.py                # ContextVar tenant context
        │   ├── databases.py              # safe lazy SQLite alias registration
        │   ├── middleware.py             # header/domain/subdomain discovery
        │   ├── router.py                 # global versus CMS app isolation
        │   ├── signals.py                # enqueue provisioning after commit
        │   ├── tasks.py                  # migration, WAL, seed, deploy
        │   ├── services/                 # local/Vercel admin deploy, Cloudflare DNS, Brevo email
        │   └── management/commands/
        │       └── migrate_tenants.py
        └── cms/                          # tenant database application
            ├── models.py                 # dedicated content, module records, RBAC
            ├── module_api.py             # all module/public capability contracts
            ├── serializers.py
            ├── permissions.py
            ├── views.py
            ├── urls.py
            └── storage.py                # tenant-prefixed Cloudflare R2 storage
```

The global PostgreSQL database contains `TenantSite`, `DeploymentLog`, global users, sessions, Celery Beat state, and Django control-plane tables. Each tenant database contains dedicated `Page`, `Post`, `Navigation`, `MediaBlock`, and concrete tables for every enabled module resource, plus tenant-local `TenantRole` and `TenantMember` tables. Tenant keys are validated before being used in filesystem paths.

## Production start

1. Copy `.env.example` to `.env` and replace every placeholder.
2. Put the full certificate chain and private key at the paths configured by `TLS_CERTIFICATE_PATH` and `TLS_PRIVATE_KEY_PATH`. The certificate must cover the platform wildcard and every custom domain routed by this Nginx instance.
3. Run `docker compose -f prod.yml up --build -d`.
4. Create a global superuser with `docker compose -f prod.yml exec web python manage.py createsuperuser`.
5. Add a `TenantSite` in the control-plane admin and set its initial administrator password. Enable **Provision admin frontend** to create a tenant-configured Vercel deployment from the one canonical admin repository. Celery creates and migrates the tenant database, enables WAL and a 20-second busy timeout, seeds all roles plus the initial Super Admin membership, configures Cloudflare DNS for the tenant's custom domain, and records the outcome in `DeploymentLog`. The owner signs in with the credentials created in Django Admin; no initial email is sent.

The web startup applies global PostgreSQL migrations and runs `migrate_tenants`. PostgreSQL data and tenant SQLite files use separate persistent Docker volumes.

## API

Consumer applications should start with the [user frontend integration guide](docs/user_frontend_integration.md), which covers backend structure, module discovery, every public resource, frontend-specific query plans, Next.js examples, caching, and security. See [the complete endpoint reference](docs/api_endpoints.md) for tenant-admin, public-frontend, and control-plane routes. The one canonical admin application must follow the [admin frontend specification](docs/admin_frontend_template.md).

Tenant resolution accepts `X-Tenant-Key`, an exact `TenantSite.domain`, or `<tenant_key>.<CMS_BASE_DOMAIN>`.

```text
POST /api/v1/auth/token/
POST /api/v1/auth/token/refresh/
POST /api/v1/auth/invitations/accept/
POST /api/v1/auth/password-reset/
POST /api/v1/auth/password-reset/confirm/
GET /api/v1/tenant-config/
GET /api/v1/public/modules/
GET /api/v1/services/
POST /api/v1/inquiries/
GET|POST /api/v1/pages/
GET|POST /api/v1/posts/
GET|POST /api/v1/navigations/
GET|POST /api/v1/media/
```

Anonymous reads are limited to published, public content. Private content requires an authenticated Viewer token. Editors can create/update, and only Super Admins can delete. JWTs carry both `tenant_key` and `role`; a token for one tenant is rejected on another tenant request.

Run all pending tenant migrations with:

```bash
python src/manage.py migrate_tenants
python src/manage.py migrate_tenants --tenant acme
```

Run the isolation/API tests with:

```bash
DJANGO_SETTINGS_MODULE=config.settings.test uv run python src/manage.py test apps.cms.tests apps.tenants.tests
```

## Operational limits

SQLite-per-tenant gives strong file-level isolation and simple backups, but each tenant still has a single-writer database. Nginx rate limits bursts and SQLite uses WAL plus a busy timeout; workloads requiring sustained concurrent writes should move that tenant to a server database. Tenant database files must live on a local persistent volume, not NFS or an ephemeral container layer.
