# Usage

Every `/api/v1/` request must resolve a tenant through its host or `X-Tenant-Key` header. Public list/detail reads require no JWT and hide draft `Page` and `Post` records.

Obtain a tenant-bound token:

```bash
curl -X POST https://api.yourcms.com/api/v1/auth/token/ \
  -H 'Content-Type: application/json' \
  -H 'X-Tenant-Key: acme' \
  -d '{"email":"editor@example.com","password":"..."}'
```

Viewers can read, Editors can create and update, and Super Admins can delete. The signed tenant claim must match the tenant resolved by middleware.

Apply schema updates globally and to all existing tenants:

```bash
python src/manage.py migrate
python src/manage.py migrate_tenants
```

Apply only one tenant:

```bash
python src/manage.py migrate_tenants --tenant acme
```

Run verification:

```bash
DJANGO_SETTINGS_MODULE=config.settings.test uv run python src/manage.py test apps.cms.tests apps.tenants.tests
```
