# Getting started

## Requirements

- Docker with Compose
- Git
- Node.js and npm for the shared admin/consumer frontends

The workspace root contains independent backend, admin, and consumer Git
repositories. Run Git commands inside the relevant repository.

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

From the parent workspace, `npm run local` starts this backend plus one shared
admin and one shared consumer process and seeds representative tenants.

## Create the first tenant

1. Open the Django control plane.
2. Add a Tenant Site.
3. Enter its name, optional custom domain, administrator email, and initial
   password. The immutable internal slug is generated from the name.
4. Under **What are you building?**, choose the closest recommended starting
   point. The form explains what it includes and immediately updates the
   grouped feature cards below it.
5. Add or remove optional features. Website pages, media, users and business
   settings are clearly marked as always included. Search works across feature
   names and descriptions.
6. Keep **Add starter content** enabled when the new owner would benefit from
   example pages and navigation. Public permissions, workspace layout and raw
   theme configuration already have safe defaults and can remain collapsed.
7. Save. Django provisions the tenant database and both sites before reporting
   success. Use **Provision / repair sites** or Deployment Logs if a retry is
   needed.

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
