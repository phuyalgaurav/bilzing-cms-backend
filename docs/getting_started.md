# Getting started

## Requirements

- Docker with Compose
- Git
- Node.js and npm only when running the admin frontend directly
- the sibling `bilzing-cms-admin` repository for local tenant-admin deployment

The workspace root contains two independent Git repositories. Run backend Git
commands inside `bilzing-cms-backend` and frontend Git commands inside
`bilzing-cms-admin`.

## Run the backend locally

```bash
cd bilzing-cms-backend
cp env/.env.local.example env/.env.local
docker compose -f local.yml up --build
```

Create the global control-plane administrator:

```bash
docker compose -f local.yml exec web python src/manage.py createsuperuser
```

Open the Django admin using `DJANGO_ADMIN_URL`. The API is available at
`http://localhost:8000`.

The local Compose configuration mounts `../bilzing-cms-admin` as the canonical
admin source. If it lives elsewhere, set
`ADMIN_PANEL_LOCAL_REPOSITORY_PATH=/absolute/path/to/bilzing-cms-admin` before
starting Compose. Tenant-admin workspaces are disposable copies under the
configured deployment directory and use ports 3000–3099 by default.

## Create the first tenant

1. Open the Django control plane.
2. Add a Tenant Site.
3. Enter its name, unique tenant key, domain, administrator email, and initial
   password.
4. Choose a preset, then adjust enabled modules.
5. Enable sample data only when wanted.
6. Enable admin-frontend provisioning when the tenant needs its admin site.
7. Save and monitor Deployment Logs.

The first owner is not emailed. Sign in using the credentials entered above.
Invite later employees from Members; those users receive email.

## Run the admin frontend independently

Connected mode:

```bash
cd ../bilzing-cms-admin
cp .env.example .env.local
npm ci
npm run dev
```

Standalone demo mode needs no backend and supports every module in browser
storage:

```bash
npm ci
npm run dev:demo
```

Demo credentials are `admin@bilzing.test` / `demo1234`.

## Run tests

```bash
cd ../bilzing-cms-backend
cp env/.env.test.example env/.env.test
docker compose -f test.yml up --build --abort-on-container-exit
```

Focused backend commands must run through the same Compose topology because the
test database hostname is available only inside Docker:

```bash
docker compose -f test.yml run --rm test python src/manage.py check
docker compose -f test.yml run --rm test python src/manage.py makemigrations --check --dry-run
docker compose -f test.yml run --rm test python src/manage.py test apps.cms.tests
```

Frontend checks:

```bash
cd ../bilzing-cms-admin
npm run lint
npm run typecheck
npm run build
```

## Apply migrations

Container startup applies global migrations and runs tenant migrations. For
manual maintenance:

```bash
docker compose -f local.yml exec web python src/manage.py migrate
docker compose -f local.yml exec web python src/manage.py migrate_tenants
docker compose -f local.yml exec web python src/manage.py migrate_tenants --tenant acme
```

## Next steps

- Configure all environments with [Configuration](configuration.md).
- Understand tenant creation and cleanup in [Tenant lifecycle](tenant_lifecycle.md).
- Integrate a website with [Consumer frontend integration](user_frontend_integration.md).
- Prepare production with [Deployment](deployment.md).
