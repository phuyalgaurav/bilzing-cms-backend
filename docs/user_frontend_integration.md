# Consumer frontend integration

This guide is for the customer-facing website, app, or mobile client. It is not
the tenant admin. Consumer code must use only public endpoints and must never
ship admin access/refresh tokens.

## 1. Configure one tenant

Recommended server-only Next.js variables:

```dotenv
CMS_API_URL=https://cms.example.com
CMS_TENANT_KEY=acme
```

Every request sends:

```http
X-Tenant-Key: acme
```

The tenant key is an identifier, not a secret, but it should come from trusted
deployment configuration. Do not accept an arbitrary visitor query parameter
and forward it as the tenant key.

Direct browser calls need public environment variables and an origin accepted
by the tenant’s dynamic CORS policy. Server-side calls avoid CORS and reduce
browser waterfalls.

## 2. Discover capabilities before building routes

```http
GET /api/v1/tenant-capabilities/
X-Tenant-Key: acme
```

The response contains:

- tenant identity and enabled modules;
- tenant-admin URL when available;
- public module contracts;
- canonical resource endpoints;
- public-read/public-create flags;
- field definitions and public-create allowlists;
- public workflow metadata.

Render a feature only when it appears in this response. Presets are initial
configuration, not a reliable runtime contract.

```ts
type PublicResource = {
  key: string;
  canonical_path: string;
  public_endpoint: string;
  public_read: boolean;
  public_create: boolean;
  public_create_fields: string[];
  fields: Array<{
    key: string;
    label: string;
    type: string;
    required: boolean;
  }>;
};
```

`GET /api/v1/public/modules/` returns the public module directory alone.
`GET /api/v1/tenant-config/` returns branding and enabled module keys. Consumer
feature discovery should normally use tenant capabilities.

## 3. Public API patterns

### Dedicated content

| Content | Collection | Detail |
| --- | --- | --- |
| Pages | `/api/v1/pages/` | `/api/v1/pages/{slug}/` |
| Posts | `/api/v1/posts/` | `/api/v1/posts/{slug}/` |
| Navigation | `/api/v1/navigations/` | `/api/v1/navigations/{slug}/` |
| Media | `/api/v1/media/` | `/api/v1/media/{id}/` |

Anonymous page/post reads contain published records. Navigation and media are
public site resources; do not place private data in them.

### Concrete module content

Public-readable optional resources use their canonical route:

```text
GET /api/v1/services/
GET /api/v1/services/<slug>/
GET /api/v1/products/
GET /api/v1/menu-items/
GET /api/v1/locations/
```

Responses contain concrete top-level fields. A service has `name`,
`description`, `price`, and `duration`; a menu item has section, price, image,
availability, and dietary fields; a location has address, coordinates, opening
hours, and direction links. There is no shared module `data` object.

Only records with published/public lifecycle state are returned.

### Public intake

Resources marked `public_create=true` accept anonymous POST requests. Examples
include inquiries, appointments, orders, reviews, memberships, leads, quote
requests, subscriptions, event registrations, applications, analytics events,
notification subscriptions, payment requests, and property inquiries.

```bash
curl -X POST https://cms.example.com/api/v1/inquiries/ \
  -H 'Content-Type: application/json' \
  -H 'X-Tenant-Key: acme' \
  -d '{"name":"Asha Rai","email":"asha@example.com","phone":"+977…","message":"Please contact me"}'
```

The backend accepts only `public_create_fields`, forces draft/private state,
and returns a restricted response. A visitor cannot list or retrieve submitted
personal data.

## 4. Shared Next.js server client

```ts
// lib/cms.ts
const apiUrl = process.env.CMS_API_URL?.replace(/\/$/, "");
const tenantKey = process.env.CMS_TENANT_KEY;

if (!apiUrl || !tenantKey) {
  throw new Error("CMS_API_URL and CMS_TENANT_KEY are required");
}

export class CMSApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public retryAfter?: number,
  ) {
    super(message);
  }
}

export async function cmsFetch<T>(path: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  headers.set("X-Tenant-Key", tenantKey);
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${apiUrl}${path}`, { ...init, headers });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new CMSApiError(
      data?.detail ?? `CMS request failed (${response.status})`,
      response.status,
      Number(response.headers.get("Retry-After")) || undefined,
    );
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function normalizeCollection<T>(value: T[] | { results: T[] }) {
  return Array.isArray(value) ? value : value.results;
}
```

## 5. Read content

```tsx
type Service = {
  id: number;
  name: string;
  slug: string;
  description: string | null;
  price: string | null;
  duration: number | null;
};

export default async function ServicesPage() {
  const response = await cmsFetch<Service[] | { results: Service[] }>(
    "/api/v1/services/?ordering=sort_order",
    { next: { revalidate: 300 } },
  );
  const services = normalizeCollection(response);

  return services.map((service) => (
    <article key={service.id}>
      <h2>{service.name}</h2>
      <p>{service.description}</p>
    </article>
  ));
}
```

For independent layout data, fetch in parallel:

```ts
const [navigation, profile, socials] = await Promise.all([
  cmsFetch("/api/v1/navigations/main/", { next: { revalidate: 300 } }),
  cmsFetch("/api/v1/business-profile/", { next: { revalidate: 300 } }),
  cmsFetch("/api/v1/social-links/", { next: { revalidate: 300 } }),
]);
```

When building a dynamic detail page, encode the slug and map API `404` to the
framework’s not-found UI.

## 6. Submit forms safely

Prefer a Server Action or backend-for-frontend route. Validate before
forwarding and use `cache: "no-store"`.

```ts
"use server";

export async function submitContact(formData: FormData) {
  const name = String(formData.get("name") ?? "").trim();
  const email = String(formData.get("email") ?? "").trim();
  const message = String(formData.get("message") ?? "").trim();
  if (!name || !email || !message) {
    return { ok: false, message: "Complete all required fields." };
  }

  await cmsFetch("/api/v1/inquiries/", {
    method: "POST",
    body: JSON.stringify({ name, email, message, source: "website" }),
    cache: "no-store",
  });
  return { ok: true };
}
```

Add bot protection, consent, and retention appropriate to the use case. Never
send card data, medical history, privileged legal details, or account secrets
through generic public forms.

### Careers and job postings

When `team_management/job-postings` is advertised with `public_read: true`, read
published vacancies from `/api/v1/job-postings/`. The endpoint only returns
roles whose operational status is `open` and whose optional opening/closing
dates include today. Application contact email remains admin-only. Use a
separately discovered public intake resource, such as
`contact_management/inquiries`, for applications instead of accepting or
storing submissions through the public job-posting endpoint.

## 7. Maps and directions

Published locations are read from `/api/v1/locations/`. Each may include:

- address and phone;
- six-decimal latitude/longitude;
- opening hours;
- arrival directions and parking/access information;
- image and primary-location flag;
- `map_links` for Google, Apple Maps, and OpenStreetMap;
- `directions_links` for Google and Apple Maps.

Use the returned URL directly for “View map” and “Get directions”. If the record
has no coordinates, links use its address. No frontend API key is required.

## 8. Frontend patterns by business type

| Frontend | Public resources |
| --- | --- |
| Business website | pages, navigation, business profile, social links, services, team, posts, forms/inquiries, SEO |
| Portfolio | pages, projects, albums, gallery items, services, team, posts, inquiries |
| Appointment service | services, availability, appointments, team, offers, reviews, locations, payment methods |
| Clinic | pages, services, team, locations, reviews, FAQs, availability, appointments; never patient records |
| Hotel | rooms, room types, galleries, locations, offers, reviews, availability, booking intake |
| Restaurant | menu sections/items, availability, appointments, orders, zones, offers, reviews, payment methods |
| Store | products, categories, variants, offers, reviews, orders, zones, payment methods/requests |
| School | pages, posts, team, galleries, events, registrations, programs, applications, inquiries |
| Law firm | services, team, availability, appointments, leads; never cases/documents/invoices |
| Real estate | properties, team, galleries, locations, property inquiries, viewing appointments |

Always intersect these suggestions with capabilities. Missing resources mean
the feature is disabled for that tenant.

## 9. Caching

- Cache stable public presentation data for a few minutes.
- Use short or no caching for availability and other frequently changing data.
- Never cache form submissions, admin requests, authenticated requests, or
  personalized customer data as public content.
- Backend/Nginx public cache keys vary by host, URL, and tenant header.
- There is no public webhook for frontend tag invalidation; use time-based
  revalidation unless you add a separately authenticated integration.

## 10. First-party analytics

When Analytics is enabled, discover the `analytics/events` public-create
resource from tenant capabilities and send through a same-origin server route.
Do not expose the CMS URL or accept a visitor-controlled tenant key in browser
code.

Each event should have a unique `client_event_id`, stable opaque `visitor_id`,
tab-session `session_id`, lower-case snake-case `event_name`, ISO timestamp,
path, first-touch attribution, device class, and non-personal metadata. Capture
active page duration separately from Web Vital values; performance measurements
must not be added to session duration.

Emit business conversions only after their authoritative public-create request
succeeds. Include the returned resource and record ID, never the submitted
name, email, phone, address, notes, or other personal fields. Use
`docs/analytics.md` for the canonical event taxonomy, summary definitions,
privacy constraints, and production verification procedure.

## 11. Error handling

| Status | Consumer behavior |
| --- | --- |
| 400 | Show safe field-level validation feedback. |
| 401/403 | The public frontend probably used an admin route; do not add credentials. |
| 404 | Hide an optional feature or show route not found. |
| 429 | Respect `Retry-After`; disable resubmission until the retry time. |
| 5xx | Render a fallback and report through frontend observability. |

An empty array is a valid result. Optional home-page sections should disappear
cleanly rather than failing the entire page.

## 12. Security checklist

- Use only endpoints returned as public by capabilities.
- Never place access/refresh tokens or backend secrets in a browser bundle.
- Keep tenant selection in trusted deployment/host configuration.
- Validate public form input server-side.
- Escape text and sanitize any trusted rich-text format before rendering.
- Never inject arbitrary CMS HTML or scripts.
- Never expose admin-only fields or resources through a frontend proxy.
- Verify draft/private records never appear publicly.
- Use HTTPS and exact production CORS origins.

## 13. Launch checklist

1. Capabilities returns the expected tenant key.
2. Every rendered route exists in the returned public contract.
3. Dedicated and module list/detail reads work without JWTs.
4. Draft/private data stays invisible.
5. Every enabled form creates a private admin record.
6. Empty, 404, 429, and backend-unavailable states are usable.
7. Browser requests pass CORS when used.
8. Publishing changes appear within the intended cache window.
9. No admin token, password, or server secret appears in client assets.
