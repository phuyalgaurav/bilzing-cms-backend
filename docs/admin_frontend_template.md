# Canonical tenant admin frontend contract

Bilzing CMS maintains one Next.js repository for every tenant. Provisioning
creates configured deployments; it never generates module source, forks a
tenant repository, or creates tenant-specific branches.

## Runtime contract

Each deployment receives:

| Variable | Purpose |
| --- | --- |
| `NEXT_PUBLIC_TENANT_KEY` | Immutable request tenant sent as `X-Tenant-Key`. |
| `NEXT_PUBLIC_API_URL` | Browser-facing shared Django backend. |
| `CMS_API_INTERNAL_URL` | Optional server-only backend URL for Docker/private networking. |
| `NEXT_PUBLIC_ADMIN_THEME` | JSON theme fallback captured at deployment. |
| `NEXT_PUBLIC_ENABLED_MODULES` | JSON module-list fallback. |
| `NEXT_PUBLIC_MODULE_PRESET` | Preset fallback. |

The app refetches public runtime configuration from:

```http
GET /api/v1/tenant-config/
X-Tenant-Key: <deployment tenant key>
```

It must reject a response whose tenant key differs from the immutable
deployment key.

## Theme

The Django Tenant Site form exposes one authoritative **Theme JSON** editor.
There are no duplicate color, typography, or layout inputs to merge at save
time. The validated JSON is persisted as one object and returned by
`/api/v1/tenant-config/`.

Logo, favicon, and login-background uploads remain separate because their files
must be stored in R2. Those controls update only their corresponding URL key
when the upload is replaced or cleared; an unchanged upload never rewrites a
JSON edit.

Supported keys:

```json
{
  "brand_name": "Content Studio",
  "logo_url": "",
  "favicon_url": "",
  "primary_color": "#2563eb",
  "secondary_color": "#0f172a",
  "accent_color": "#f59e0b",
  "background_color": "#f5f6f8",
  "surface_color": "#ffffff",
  "text_color": "#171717",
  "muted_text_color": "#666666",
  "font_family": "Geist",
  "heading_font_family": "Geist",
  "border_radius": "0.75rem",
  "sidebar_position": "left",
  "sidebar_style": "solid",
  "login_background_url": "",
  "support_url": ""
}
```

Colors, URLs, fonts, radius, and layout choices are validated before applying
CSS variables. Invalid/missing values fall back to the neutral theme. Unknown
keys are ignored.

## Authentication

Next.js server routes proxy login, refresh, logout, invitation, and password
recovery. Access tokens are held in application memory; the refresh token uses
an HTTP-only SameSite cookie and is Secure in production.

Supported routes:

- `/login`
- `/invite?token=…`
- `/forgot-password`
- `/reset-password?token=…`
- `/profile`

Every backend call includes the immutable tenant header. A browser value, JWT
claim, URL parameter, or API response must never replace it.

## Resource discovery

After authentication, load `GET /api/v1/admin/modules/`. It provides:

- enabled modules/resources;
- canonical endpoints;
- field types and relationships;
- line-item/support contracts;
- lifecycle/workflow actions;
- user-specific `allowed_actions`.

The admin must not use old `/modules/<module>/<resource>/` routes or build one
generic JSON form. Resource experiences can improve presentation, but backend
contracts remain authoritative.

## Required product capabilities

- Customizable dashboard.
- Pages, posts, menus, and media library.
- Members and roles for Super Admins.
- Every enabled optional module.
- Concrete create/edit forms with media and relationship pickers.
- Public lifecycle actions and domain workflow actions.
- Search, filters, ordering, pagination, empty/loading/error states.
- Bulk operations, CSV import/export when allowed.
- Internal tags, notes, attachments, and activity.
- Connected line items and support records.
- Clear structured handling of backend validation and rate limits.
- Accessible keyboard/focus behavior, mobile layouts, and reduced motion.

Technical website/setup tools belong in Settings. Daily business workflows
belong in the primary navigation.

## Local deployment

The backend worker copies canonical source into a disposable tenant directory,
excluding `.git`, `.next`, `node_modules`, and local environment files. It
writes tenant configuration, runs `npm ci`, starts the configured dev command
on an available port, and stores the URL.

Generated workspaces are not development sources. Update the canonical
repository, then redeploy.

## Vercel deployment

Production creates/reuses `<VERCEL_PROJECT_PREFIX>-<tenant-key>`, upserts tenant
environment values, attaches the custom domain, and forces a production
deployment from the current `main` head using the numeric GitHub repository ID.
Cloudflare DNS is created only after Vercel accepts the deployment.

## Standalone demo mode

`NEXT_PUBLIC_DEMO_MODE=true`, or the absence of an API URL, enables browser-
local demo mode. It must expose every module, realistic contracts/data, CRUD,
workflow actions, members, context tools, and uploads without a backend. Demo
state is stored in localStorage and is not production persistence.

## Verification

Before using the repository for tenant deployment:

```bash
npm ci
npm run lint
npm run typecheck
npm run build
```

Also verify login/refresh, tenant mismatch rejection, module discovery, one
public lifecycle flow, one operational workflow, media upload/picker, related
record creation, rate-limit UI, and demo mode in a browser.
