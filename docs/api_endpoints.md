# API endpoint reference

Base path: `/api/v1/`. Keep trailing slashes. Every CMS request must resolve an
active tenant using `X-Tenant-Key`, an exact configured domain, or a platform
subdomain.

Interactive schemas are available at `/swagger/` and `/redoc/`.

## Discovery and policy

| Method | Endpoint | Authentication | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/tenant-capabilities/` | Public | Complete consumer contract for this tenant. |
| GET | `/api/v1/tenant-config/` | Public | Branding, preset, and enabled module keys. |
| GET | `/api/v1/public/modules/` | Public | Public-readable/submittable resources only. |
| GET | `/api/v1/admin/modules/` | Viewer+ | Enabled admin resources, fields, workflows, and current `allowed_actions`. |
| GET | `/api/v1/admin/activity/` | Viewer+ | Permission-aware audit log with resource, record, action, actor, and timestamp. |
| GET | `/api/v1/rate-limits/` | Public | Current DRF throttle policies and 429 response contract. |

Start every consumer integration with tenant capabilities and every admin
session with the admin module directory. Do not guess endpoint names.

The activity endpoint is paginated and accepts `page`, `page_size`, `search`,
`resource_path`, `event`, and `actor_email`. Its `facets` object contains the
available resource, event, and actor filters for the signed-in member. Audit
rows from resources the member cannot view are excluded.

## Authentication

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/v1/auth/token/` | Email/password login; returns tenant-bound access/refresh tokens, role, and tenant key. |
| POST | `/api/v1/auth/token/refresh/` | Replace an access token using a valid refresh token. |
| POST | `/api/v1/auth/invitations/accept/` | Accept a signed employee invitation and set credentials. |
| POST | `/api/v1/auth/password-reset/` | Request a reset email; response does not disclose account existence. |
| POST | `/api/v1/auth/password-reset/confirm/` | Set a new password using a signed reset token. |

```bash
curl -X POST https://cms.example.com/api/v1/auth/token/ \
  -H 'Content-Type: application/json' \
  -H 'X-Tenant-Key: acme' \
  -d '{"email":"owner@example.com","password":"…"}'
```

Access tokens last 15 minutes; refresh tokens last seven days. Authenticated
requests use both:

```http
Authorization: Bearer <access-token>
X-Tenant-Key: acme
```

## Dedicated CMS resources

| Resource | Collection | Detail | Lookup |
| --- | --- | --- | --- |
| Pages | `/api/v1/pages/` | `/api/v1/pages/{slug}/` | slug |
| Posts | `/api/v1/posts/` | `/api/v1/posts/{slug}/` | slug |
| Navigations | `/api/v1/navigations/` | `/api/v1/navigations/{slug}/` | slug |
| Media | `/api/v1/media/` | `/api/v1/media/{id}/` | numeric ID |
| Members | `/api/v1/admin/members/` | `/api/v1/admin/members/{id}/` | numeric ID |

Pages/posts support normal CRUD according to action permission and public
published reads. Navigation and media are publicly readable dedicated content.
Media creation uses multipart form data. Member management requires Super Admin.

## Canonical module resources

Every optional resource uses these route shapes:

```text
Public collection: /api/v1/<canonical-resource>/
Public detail:     /api/v1/<canonical-resource>/<slug>/
Admin collection:  /api/v1/admin/<canonical-resource>/
Admin detail:      /api/v1/admin/<canonical-resource>/<slug>/
```

Methods:

| Route | Methods |
| --- | --- |
| Public collection | GET when `public_read`; POST when `public_create`. |
| Public detail | GET when `public_read`. |
| Admin collection | GET, POST. |
| Admin detail | GET, PUT, PATCH, DELETE. |

Canonical names usually equal the resource key. Name collisions use:

| Resource | Canonical path |
| --- | --- |
| Analytics events | `analytics-events` |
| Membership plans | `membership-plans` |
| Notification subscriptions | `notification-subscriptions` |
| Subscription plans | `subscription-plans` |
| Recurring subscriptions | `recurring-subscriptions` |

Examples:

```bash
# Admin creates and publishes a concrete service
curl -X POST https://cms.example.com/api/v1/admin/services/ \
  -H 'Authorization: Bearer ACCESS_TOKEN' \
  -H 'X-Tenant-Key: acme' \
  -H 'Content-Type: application/json' \
  -d '{"name":"Consulting","slug":"consulting","description":"Strategy session","price":"100.00","duration":60,"status":"published"}'

# Website reads it
curl https://cms.example.com/api/v1/services/ \
  -H 'X-Tenant-Key: acme'

# Website submits a private inquiry
curl -X POST https://cms.example.com/api/v1/inquiries/ \
  -H 'X-Tenant-Key: acme' \
  -H 'Content-Type: application/json' \
  -d '{"name":"Asha","email":"asha@example.com","message":"Please call me"}'
```

Optional resources return concrete top-level domain fields, not a shared
`data` object. Use discovery’s `fields` array for the exact current contract.

## Lifecycle and workflow actions

```text
POST /api/v1/admin/<resource>/<slug>/actions/publish/
POST /api/v1/admin/<resource>/<slug>/actions/unpublish/
POST /api/v1/admin/<resource>/<slug>/actions/archive/
POST /api/v1/admin/<resource>/<slug>/actions/set-<workflow-state>/
```

Publishing controls public visibility. `set-*` changes domain operational state
and may trigger connected records/timestamps. Required permission is `publish`
for lifecycle actions and `workflow` for operational actions.

## Bulk, CSV, and record context

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/v1/admin/<resource>/bulk/` | Publish, unpublish, archive, delete, or set workflow for `slugs`. |
| GET | `/api/v1/admin/<resource>/export/` | CSV export; repeat `?slug=` to select records. |
| POST | `/api/v1/admin/<resource>/import/` | Transactional UTF-8 CSV import, max 5 MB/5,000 rows. |
| GET | `/api/v1/admin/<resource>/<slug>/context/` | Tags, notes, attachments, activity. |
| POST | `/api/v1/admin/<resource>/<slug>/tags/` | Attach/create a tag. |
| DELETE | `/api/v1/admin/<resource>/<slug>/tags/<tag-slug>/` | Remove a tag. |
| POST | `/api/v1/admin/<resource>/<slug>/notes/` | Add an internal note. |
| POST | `/api/v1/admin/<resource>/<slug>/attachments/` | Add an internal attachment. |
| DELETE | `/api/v1/admin/<resource>/<slug>/attachments/<id>/` | Delete an attachment. |

## Connected resource endpoints

These dedicated admin collections support connected domain behavior:

```text
/api/v1/admin/stock-movements/
/api/v1/admin/document-versions/
/api/v1/admin/attendance-records/
```

Orders, quotations, and invoices expose nested line items through their
serializers/contracts. Discovery may also return `line_items` and `support`
metadata for the admin frontend.

## Filters and pagination

Canonical lists accept:

```text
?search=term
?ordering=title
?ordering=-updated_at
?page=2&page_size=25
```

Without `page`, current admin endpoints may return an array for backwards
compatibility with the admin client. With pagination, the response contains
`count`, `next`, `previous`, and `results`. Maximum page size is 100.

Public endpoints return published/public records only and use public-safe field
filtering. Public submissions return a restricted response and cannot retrieve
private submissions afterward.

## Maps and directions

`GET /api/v1/locations/` returns location fields plus:

```json
{
  "map_links": {
    "google": "https://www.google.com/maps/search/?…",
    "apple": "https://maps.apple.com/?…",
    "openstreetmap": "https://www.openstreetmap.org/?…"
  },
  "directions_links": {
    "google": "https://www.google.com/maps/dir/?…",
    "apple": "https://maps.apple.com/?…"
  }
}
```

Latitude and longitude must either both be present or both be blank. Latitude
range is −90…90; longitude range is −180…180. Address is the link fallback.

## Rate limits

| Scope | Policy |
| --- | --- |
| Tenant API | 1,200/minute |
| Public reads | 600/minute |
| Public submissions | 120/minute |
| Admin mutations | 240/minute |
| Authentication | 20/minute |
| Password recovery | 6/hour |
| Invitation acceptance | 12/hour |

A throttled response is HTTP `429` and includes `Retry-After`,
`X-RateLimit-Scope`, `X-RateLimit-Limit`, and structured `rate_limit` data.

## Status codes

| Status | Meaning |
| --- | --- |
| 200 | Successful read/update/action/authentication. |
| 201 | Record created. |
| 204 | Record deleted. |
| 400 | Field or workflow validation failed. |
| 401 | Missing, invalid, expired, or wrong-tenant authentication. |
| 403 | Current member lacks the required action. |
| 404 | Tenant/module/resource/record is unavailable. |
| 429 | Throttled; respect retry timing. |
| 5xx | Server or integration failure. |

## Platform endpoints

| Endpoint | Purpose |
| --- | --- |
| `/<DJANGO_ADMIN_URL>/` | Global Django control plane. |
| `/health/` | Lightweight process health. |
| `/ping/` | Django/global database check. |
| `/swagger/` | Swagger UI. |
| `/redoc/` | ReDoc. |
