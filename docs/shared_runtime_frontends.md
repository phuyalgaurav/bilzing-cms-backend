# Shared runtime frontends

Bilzing now supports one deployed admin frontend and one deployed consumer
frontend for all tenants. Tenant identity is runtime data; it is never injected
into a frontend build for a new tenant.

## Runtime domains

`TenantDomain` is the authoritative hostname registry. Each mapping has a
tenant, a kind (`admin`, `demo`, or `custom`), and an explicit verification
state. Hostnames are normalized before persistence and lookup.

The intended production routing is:

```text
<tenant>.admin.bilzing.com  -> shared admin deployment
<tenant>.demo.bilzing.com   -> shared consumer deployment
customer custom hostname    -> shared consumer deployment
```

Only active tenants with verified mappings can resolve through the public site
manifest endpoint. Admin mappings are intentionally rejected by that endpoint.

## Admin runtime

The shared admin extracts the tenant key from `<tenant>.admin.<base-domain>`.
Authentication cookies contain tokens, not tenant configuration. Django checks
the token tenant, requested tenant, and active membership on each request.
After authentication, `/api/v1/tenant-config/` and `/api/v1/admin/modules/`
provide branding, navigation, enabled modules, resource routes, and permissions.
Configuration changes do not require a frontend rebuild.

Set `NEXT_PUBLIC_API_URL` to the public backend URL,
`CMS_API_INTERNAL_URL` to the backend URL used by server-side proxies, and
`NEXT_PUBLIC_DEMO_MODE=false` on the admin deployment. For local development,
the workspace `npm run local` starts the shared admin at port 3002.

## Consumer manifest

The shared consumer calls:

```text
GET /api/v1/public/site-manifest/?hostname=<request-host>
```

The response contains only public shell and composition data: tenant identity,
canonical hostname, branding, navigation, published page definitions, ordered
sections, enabled public module contracts, and their canonical public endpoints.
It never includes admin fields, memberships, or private CMS records.

The manifest describes layout. Module components continue to fetch actual data
from the existing canonical public endpoints using `X-Tenant-Key` from the
trusted manifest.

The `features` manifest key is the source of truth for generated visitor
routes. Its catalog covers every supported public module journey and is
filtered by the tenant's enabled modules plus the existing public read/create
contracts. The tenant Website editor stores per-route visibility, copy,
collection/form placement, introductory sections, and navigation choices in
the draft layout. Publication materializes those choices in the manifest,
including nested paths that cannot be represented by the flat `Page.slug`
model. Safe enabled routes join primary navigation by default; an explicit
`show_in_navigation: false` is the tenant-level opt-out. A module without a
safe public contract remains admin-only.

Manifest keys are versioned. Tenant settings, page/navigation changes, and
domain changes bump the version, allowing cache-safe invalidation without
removing a shared cache key in place.

The consumer caches anonymous public manifests and module-resource reads for
five minutes. Backend saves call the authenticated consumer revalidation route
after the database transaction commits, expiring the affected hostname and
tenant tags immediately. Preview and site-access-authorized manifests always
bypass shared caches. If the callback is temporarily unavailable, the finite
TTL is the freshness fallback rather than an indefinitely stale entry.

Configure the same random secret on both deployments:

```text
# Backend
SHARED_CONSUMER_REVALIDATE_URL=https://consumer-runtime.example.com/api/revalidate
SHARED_CONSUMER_REVALIDATE_SECRET=long-random-secret

# Consumer
CACHE_REVALIDATE_SECRET=long-random-secret
```

## Provisioning

New tenant provisioning creates the tenant SQLite database, roles, owner
membership, enabled modules, starter content, default site layout, and both
verified `TenantDomain` rows. This is the only site-creation flow. There is no
per-tenant frontend project, build, deployment flag, provider, or stored URL.
The admin URL is derived from the verified admin mapping. If no custom public
domain is entered, the generated slug becomes `<slug>.demo.localhost` locally or
`<slug>.demo.bilzing.com` in production. The admin is always
`<slug>.admin.<base-domain>`.

## Required production cutover

1. Deploy `bilzing-cms-admin` once and attach `*.admin.bilzing.com`.
2. Deploy the independent `bilzing-cms-consumer` repository once and attach
   `*.demo.bilzing.com`.
3. Configure verified customer domains to point at the same consumer project.
4. Apply all current backend and tenant database migrations; do not stop at a
   historical migration number.
5. Verify two tenants through the same consumer deployment, then two tenants
   through the same admin deployment.
6. Run the backfill below before retiring any externally managed old projects.
## Existing tenant backfill

Preview the collision-checked domain mapping backfill before changing data:

```sh
python src/manage.py backfill_shared_runtime_domains
```

Apply only after reviewing the preview:

```sh
python src/manage.py backfill_shared_runtime_domains --apply
```

The command never overwrites an existing hostname. It stops with an error if a
generated hostname is already assigned to a different tenant.

## Custom hero sandbox

The admin `/website` route is a platform-developer React workspace, not a
tenant-facing website builder. It uses `/api/v1/admin/react-renderer/` to load
and save React source and publish it without publishing unrelated site drafts.
Access requires an active platform staff user (`is_staff`) with a current
tenant-bound editor-or-higher membership. Tenant owners do not receive access
just because they hold the tenant `super_admin` role. The legacy builder API
has the same platform-staff restriction. Deploy the backend before the admin
update; existing sessions pick up the developer flag when refreshed.

The admin Website screen stores the tenant's custom hero as one `source`
string containing executable React JSX. The draft preview and published
consumer both compile that same source, mount it in a React root, and run it in
an iframe with `sandbox="allow-scripts"` and a restrictive CSP. The iframe is
edge-to-edge on the public site; it is not placed inside a consumer card.

Custom code cannot make network requests, submit forms, create nested frames,
read the parent page, or navigate the top-level page directly. It can request a
safe same-site navigation through:

```js
await bilzing.navigation.go("/contact");
```

It can use React hooks, an approved `lucide-react` / `motion` package gateway,
and the tenant-configured hero CTA without hard-coding it:

```js
const cta = await bilzing.cta.get();
await bilzing.cta.activate();
```

The backend rejects source larger than 250 KB and frame heights outside
320-900 pixels.
