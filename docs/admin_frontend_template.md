# Shared admin frontend contract

`bilzing-cms-admin` is one independently deployed Next.js application serving
every tenant. It is not copied, generated, or rebuilt during tenant creation.

## Tenant identity

The browser opens `<tenant>.admin.<base-domain>`. The Next.js server extracts
the tenant key from that trusted hostname and uses it for backend requests. A
plain production hostname that does not identify a tenant is rejected.

The browser does not choose a tenant key and tenant configuration is not stored
in cookies. Cookies contain authentication tokens only. Django validates that
the token tenant, requested tenant, and active tenant membership agree.

## Runtime configuration

After authentication, the admin reads `/api/v1/tenant-config/` and
`/api/v1/admin/modules/`. These responses control branding, navigation,
dashboard sections, enabled modules, capabilities, and canonical resource
routes. Changing configuration does not redeploy Next.js.

Required runtime variables are:

| Variable | Purpose |
| --- | --- |
| `NEXT_PUBLIC_API_URL` | Browser-facing Django API URL. |
| `CMS_API_INTERNAL_URL` | Optional server-only Django URL for auth proxies. |
| `NEXT_PUBLIC_DEMO_MODE` | Standalone mock mode only; `false` for connected use. |

## Provisioning boundary

The backend provisioning task creates a verified
`<tenant>.admin.<SHARED_FRONTEND_BASE_DOMAIN>` mapping. Infrastructure must
already route the wildcard to this shared application and provide TLS. There
is no deployment API in the tenant lifecycle.

## Local testing

From the parent workspace run `npm run local`, then open
`http://acme-local.admin.localhost:3002/login`. The root runner starts this one
admin process alongside Django and the shared consumer.
