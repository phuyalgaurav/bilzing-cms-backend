# Usage

Every `/api/v1/` request must resolve a tenant through its host or `X-Tenant-Key` header. Public list/detail reads require no JWT and hide draft and private records.

## Authentication

Obtain a tenant-bound token:

```bash
curl -X POST https://api.yourcms.com/api/v1/auth/token/ \
  -H 'Content-Type: application/json' \
  -H 'X-Tenant-Key: acme' \
  -d '{"email":"editor@example.com","password":"..."}'
```

The response includes `access`, `refresh`, `role`, and `tenant_key`. Include the access token as `Authorization: Bearer <token>` on subsequent requests.

Refresh an expiring token:

```bash
curl -X POST https://api.yourcms.com/api/v1/auth/token/refresh/ \
  -H 'Content-Type: application/json' \
  -H 'X-Tenant-Key: acme' \
  -d '{"refresh":"<refresh_token>"}'
```

## Role-based access control

| Role | Read | Create/Update | Delete |
|------|------|---------------|--------|
| Viewer | Published + private content | No | No |
| Editor | Published + private content | Yes | No |
| Super Admin | All content | Yes | Yes |

Anonymous users (no JWT) can only read published, public content. Private content requires at least a Viewer token. The signed tenant claim in the JWT must match the tenant resolved by middleware; cross-tenant tokens are rejected.

## Admin actions

From the Django control-plane admin, you can perform bulk or per-tenant operations:

- **Redeploy**: Triggers a fresh Vercel deployment with current branding/modules.
- **Delete deployment**: Removes the Vercel project and Cloudflare DNS record. CMS data is preserved.

The primary tenant owner uses the credentials created in Django Admin. Add employees from the tenant Members screen, which sends their invitation or access email. Forgot-password recovery sends a reset email.

All actions are asynchronous Celery tasks. Status is recorded in `DeploymentLog`.

## Migrations

Apply schema updates globally and to all existing tenants:

```bash
python src/manage.py migrate
python src/manage.py migrate_tenants
```

Apply only one tenant:

```bash
python src/manage.py migrate_tenants --tenant acme
```

## Tests

Run verification:

```bash
DJANGO_SETTINGS_MODULE=config.settings.test uv run python src/manage.py test apps.cms.tests apps.tenants.tests
```
