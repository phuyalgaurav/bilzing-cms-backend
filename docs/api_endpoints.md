# API endpoint reference

Consumer-frontend implementers should begin with the comprehensive
[user frontend integration guide](user_frontend_integration.md), then use this
page as the raw endpoint reference.

Live OpenAPI documentation is available at `/swagger/` and `/redoc/`. Every tenant API request must resolve a tenant using `X-Tenant-Key`, the tenant's exact custom domain, or `<tenant-key>.<CMS_BASE_DOMAIN>`.

## Rate limits

`GET /api/v1/rate-limits/` returns the current rate-limit policy. When a request is limited, the API returns `429` with a `rate_limit` object containing the applied scope, rate, and retry time. It also returns `Retry-After`, `X-RateLimit-Scope`, and `X-RateLimit-Limit` response headers. The CMS admin shows this information as a plain-language error with the exact wait time.

```http
X-Tenant-Key: acme
```

Unknown or inactive tenants receive `404`.

## Tenant admin frontend

The tenant's Next.js admin panel uses the following authentication and content-management endpoints.

Every tenant admin deployment is built from the one canonical repository described in [admin_frontend_template.md](./admin_frontend_template.md).

### Runtime tenant configuration

| Method | Endpoint | Authentication | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/v1/tenant-config/` | Public, tenant required | Returns the tenant name and current non-secret admin theme configuration. |
| `GET` | `/api/v1/tenant-capabilities/` | Public, tenant required | Consumer-frontend discovery contract: enabled public modules, routes, fields, public write capability, admin location, and rate-limit endpoint. |

### Authentication

| Method | Endpoint | Authentication | Request body | Purpose |
| --- | --- | --- | --- | --- |
| `POST` | `/api/v1/auth/token/` | Public, tenant required | `email`, `password` | Returns access and refresh JWTs containing `tenant_key` and `role`. |
| `POST` | `/api/v1/auth/token/refresh/` | Refresh token | `refresh` | Returns a new access token. |
| `POST` | `/api/v1/auth/invitations/accept/` | Signed employee invitation | `token`, `password` | Accepts an employee invitation, creates the global login, and returns tenant JWTs. |
| `POST` | `/api/v1/auth/password-reset/` | Public, tenant required | `email` | Sends a one-hour reset link when the address is an active tenant member. Always returns the same response. |
| `POST` | `/api/v1/auth/password-reset/confirm/` | Signed reset link | `token`, `password` | Sets a new global CMS password for the active tenant member. |

Access tokens expire after 15 minutes. Refresh tokens expire after seven days.

```bash
curl -X POST https://api.yourcms.com/api/v1/auth/token/ \
  -H 'Content-Type: application/json' \
  -H 'X-Tenant-Key: acme' \
  -d '{"email":"editor@example.com","password":"your-password"}'
```

### Content management

| Resource | Collection endpoint | Detail endpoint |
| --- | --- | --- |
| Pages | `/api/v1/pages/` | `/api/v1/pages/{slug}/` |
| Posts | `/api/v1/posts/` | `/api/v1/posts/{slug}/` |
| Navigations | `/api/v1/navigations/` | `/api/v1/navigations/{slug}/` |
| Media | `/api/v1/media/` | `/api/v1/media/{id}/` |

All resources support this method pattern:

| Method | Operation | Minimum role |
| --- | --- | --- |
| `GET` collection | List/search content | Public; matching Viewer JWT can also see drafts |
| `GET` detail | Retrieve one item | Public; matching Viewer JWT can also see drafts |
| `POST` collection | Create content | Editor |
| `PUT` detail | Replace content | Editor |
| `PATCH` detail | Partially update content | Editor |
| `DELETE` detail | Delete content | Super Admin |

Roles are ordered `Viewer < Editor < Super Admin`. A JWT issued for one tenant cannot write to or reveal drafts from another tenant.

List endpoints accept:

| Parameter | Example | Purpose |
| --- | --- | --- |
| `search` | `?search=about` | Searches configured text fields. |
| `ordering` | `?ordering=-updated_at` | Orders by `created_at` or `updated_at`. |

Page fields: `title`, `slug`, `status`, `published_at`, `excerpt`, `content`, and `seo`.

Post fields: `title`, `slug`, `status`, `published_at`, `excerpt`, `content`, `author_name`, `featured_image`, and `tags`.

Navigation fields: `name`, `slug`, and an `items` JSON array.

Media fields: `title`, multipart `file`, `alt_text`, and `metadata`. Production files are stored in Cloudflare R2 under `tenants/<tenant-key>/media/`.

```bash
curl -X POST https://api.yourcms.com/api/v1/pages/ \
  -H 'Content-Type: application/json' \
  -H 'X-Tenant-Key: acme' \
  -H 'Authorization: Bearer ACCESS_TOKEN' \
  -d '{"title":"About","slug":"about","status":"draft","content":{}}'
```

## Public website frontend

The public Next.js website uses read-only requests without a JWT.

| Method | Endpoint | Public behavior |
| --- | --- | --- |
| `GET` | `/api/v1/pages/` | Lists published pages only. |
| `GET` | `/api/v1/pages/{slug}/` | Retrieves a published page. |
| `GET` | `/api/v1/posts/` | Lists published posts only. |
| `GET` | `/api/v1/posts/{slug}/` | Retrieves a published post. |
| `GET` | `/api/v1/navigations/` | Lists tenant navigation structures. |
| `GET` | `/api/v1/navigations/{slug}/` | Retrieves one navigation structure. |
| `GET` | `/api/v1/media/` | Lists tenant media metadata and URLs. |
| `GET` | `/api/v1/media/{id}/` | Retrieves one media record. |

```bash
curl https://api.yourcms.com/api/v1/pages/about/ \
  -H 'X-Tenant-Key: acme'
```

## Module APIs

Every selectable tenant module has an API contract. Clients should discover the
enabled contract instead of hardcoding a preset:

| Method | Endpoint | Authentication | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/v1/admin/modules/` | Viewer | Lists every enabled admin resource and its exact canonical endpoint. |
| `GET` | `/api/v1/public/modules/` | Public | Lists only resources usable by the consumer site and their exact canonical endpoint. |
| `GET/POST` | `/api/v1/{resource}/` | Public or Editor | Canonical resource collection. Exact paths are returned by the module directory. |
| `GET/PUT/PATCH/DELETE` | `/api/v1/{resource}/{slug}/` | Public or role-based | Canonical resource detail. |
| `GET/POST` | `/api/v1/admin/{resource}/` | Viewer to read, Editor to create | Canonical admin collection. |
| `GET/PUT/PATCH/DELETE` | `/api/v1/admin/{resource}/{slug}/` | Viewer to read, Editor to update, Super Admin to delete | Canonical admin detail. |
| `GET` | `/api/v1/{resource}/` | Public | Published, public records only. |
| `GET` | `/api/v1/{resource}/{slug}/` | Public | One published, public record. |
| `POST` | `/api/v1/{resource}/` | Public, supported submission resources only | Creates a private draft for inquiries, bookings, orders, registrations, and similar intake flows. |

Generic module records contain `title`, `slug`, `status`, `visibility`,
`published_at`, `sort_order`, and a module-specific JSON object in `data`.
Public reads require both `status=published` and `visibility=public`. Public
submissions always override client input to `status=draft` and
`visibility=private`, so a consumer cannot publish or read submitted personal
data. Disabled modules, unknown resources, dedicated resources used at the
wrong path, and unsupported public operations return `404`.

Pages, navigations, posts, media, and members use their dedicated models. The
module directory points clients to exact canonical paths such as
`/api/v1/services/`, `/api/v1/products/`, `/api/v1/inquiries/`,
`/api/v1/appointments/`, `/api/v1/properties/`, and `/api/v1/patients/`.
The legacy `/api/v1/(admin|public)/modules/{module}/{resource}/` routes remain
supported for existing clients. Colliding resource names use explicit paths:
`membership-plans`, `subscription-plans`, `notification-subscriptions`,
`recurring-subscriptions`, and `analytics-events`.

```bash
# Admin publishes a service
curl -X POST https://api.yourcms.com/api/v1/admin/services/ \
  -H 'Content-Type: application/json' \
  -H 'X-Tenant-Key: acme' \
  -H 'Authorization: Bearer ACCESS_TOKEN' \
  -d '{"title":"Consulting","slug":"consulting","status":"published","visibility":"public","data":{"duration_minutes":60}}'

# Consumer site reads published services
curl https://api.yourcms.com/api/v1/services/ \
  -H 'X-Tenant-Key: acme'

# Consumer site sends an inquiry; the server stores it as a private draft
curl -X POST https://api.yourcms.com/api/v1/inquiries/ \
  -H 'Content-Type: application/json' \
  -H 'X-Tenant-Key: acme' \
  -d '{"title":"Website enquiry","data":{"name":"Asha","email":"asha@example.com","message":"Please call me"}}'
```

## Global control plane and operations

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET/POST` | `/<DJANGO_ADMIN_URL>/` | Django admin for global users, tenants, deployment logs, schedules, and provisioning. Login required. |
| `POST` | `/users/create/` | Creates a global email/password user. |
| `GET` | `/health/` | Lightweight process check. Returns `ok`. |
| `GET` | `/ping/` | Checks Django and the global database. |
| `GET` | `/test-celery/` | Runs the Celery test task synchronously. Testing/operations only. |
| `GET` | `/swagger/` | Interactive Swagger documentation. |
| `GET` | `/redoc/` | Read-only ReDoc documentation. |

Creating a `TenantSite` in Django admin queues provisioning after the global database transaction commits. Enable **Provision admin frontend** to create a configured deployment from the canonical admin repository. Local settings create a disposable local development instance; production settings create a Vercel project and deployment.

## Response status codes

| Status | Meaning |
| --- | --- |
| `200` | Successful read, update, login, or invitation acceptance. |
| `201` | Resource created. |
| `204` | Resource deleted. |
| `400` | Request validation failed. |
| `401` | JWT is missing, invalid, or expired. |
| `403` | The tenant role is insufficient. |
| `404` | Resource or active tenant was not found. |
| `429` | Nginx rate limit exceeded. |
## Tenant modules and site provisioning

Tenant sites are created only from Django Admin. Choose a feature preset, then
tick the exact optional modules required by that tenant. The base modules
(`website_pages`, `media_library`, `user_management`, and `settings`) are
mandatory and are restored by the backend if omitted.

Saving a new `TenantSite` queues database creation and a separate deployment of
the canonical CMS admin template. The selected preset and resolved module list
are written into that deployment and are also returned by
`GET /api/v1/tenant-config/`. Disabled module endpoints return `404` and the
tenant admin does not display their navigation or dashboard entries.

When **Seed dummy data** is enabled, provisioning creates editable Home, About,
Services, and Contact pages, main and footer navigation, and a sample post only
when the Blog module is enabled.
