# Operator command reference

## Local stack

```bash
docker compose -f local.yml up --build
docker compose -f local.yml ps
docker compose -f local.yml logs -f web celery_worker celery_beat
docker compose -f local.yml down
```

Do not add `-v` to `down` unless persistent data deletion is explicitly
intended.

## Django management

```bash
docker compose -f local.yml exec web python src/manage.py createsuperuser
docker compose -f local.yml exec web python src/manage.py check
docker compose -f local.yml exec web python src/manage.py migrate
docker compose -f local.yml exec web python src/manage.py migrate_tenants
docker compose -f local.yml exec web python src/manage.py migrate_tenants --tenant acme
docker compose -f local.yml exec web python src/manage.py collectstatic --noinput
```

## Local tenant-admin recovery

```bash
docker compose -f local.yml exec web python src/manage.py restore_local_admins
```

This restarts known disposable tenant-admin workspaces. Edit only the canonical
`bilzing-cms-admin` repository; generated tenant copies are deployment artifacts.

## Test and migration drift

```bash
docker compose -f test.yml build test
docker compose -f test.yml run --rm test
docker compose -f test.yml run --rm test python src/manage.py check
docker compose -f test.yml run --rm test python src/manage.py makemigrations --check --dry-run
docker compose -f test.yml down -v --remove-orphans
```

## Production

```bash
docker compose -f prod.yml config -q
docker compose -f prod.yml ps
docker compose -f prod.yml logs --tail=200 web celery_worker celery_beat nginx
docker compose -f prod.yml exec -T web python src/manage.py check --deploy
docker compose -f prod.yml run --rm --no-deps --entrypoint python web src/manage.py check_brevo_delivery
```

The supported release script is:

```bash
./compose/production/deploy.sh
```

It validates Compose, builds first, tests Brevo from the new image, restarts
without deleting volumes, waits for health, and runs Django checks.

## API smoke tests

```bash
curl -i https://cms.example.com/health/
curl -i -H 'X-Tenant-Key: acme' https://cms.example.com/api/v1/tenant-capabilities/
curl -i -H 'X-Tenant-Key: acme' https://cms.example.com/api/v1/pages/
curl -i -H 'X-Tenant-Key: acme' https://cms.example.com/api/v1/locations/
```

An empty JSON array means the resolved tenant has no published records for that
resource; it is not a network failure.

## Backups

Back up all three persistent domains together:

- PostgreSQL global control plane;
- tenant SQLite volume/directory;
- R2/local media objects.

Test restoration. PostgreSQL without tenant files—or tenant files without
global TenantSite records—is not a complete recovery set.
