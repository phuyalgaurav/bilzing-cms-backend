# Consumer analytics and CRM signals

Bilzing Analytics is a first-party, tenant-isolated event pipeline. Consumer
sites send anonymous behavior and conversion events to their own CMS tenant.
The CMS dashboard turns those events into traffic, acquisition, engagement,
and conversion reporting.

It is designed for practical CRM questions:

- Which channels and campaigns bring visitors?
- Which pages create interest?
- Which actions become inquiries, orders, subscriptions, bookings, or quotes?
- Which CMS record was created by a conversion?
- Is traffic engaging or leaving after one page?

## Data flow

1. The consumer site creates an opaque visitor ID in browser local storage and
   a session ID in session storage.
2. Its same-origin `POST /api/analytics` route discovers the tenant's live
   Analytics resource and forwards the event to the CMS public API.
3. The CMS validates and stores the event in the tenant's isolated database
   schema.
4. Authenticated tenant staff read aggregated results from
   `GET /api/v1/admin/analytics/summary/?days=30`.

The browser never receives the CMS tenant key or CMS API URL. Analytics is
best-effort: a reporting outage must never block navigation, forms, or orders.

## Event envelope

Consumer sites submit this shape to the Analytics `events` public endpoint:

```json
{
  "client_event_id": "event_opaque-uuid",
  "visitor_id": "visitor_opaque-uuid",
  "session_id": "session_opaque-uuid",
  "event_name": "contact_submitted",
  "occurred_at": "2026-08-12T09:00:00Z",
  "path": "/#contact",
  "page_title": "Ganapati Bakers",
  "landing_page": "/?utm_source=instagram",
  "referrer": "https://instagram.com/",
  "source": "instagram",
  "utm_source": "instagram",
  "utm_medium": "social",
  "utm_campaign": "festival_cakes",
  "utm_content": "story_a",
  "utm_term": "",
  "device_type": "mobile",
  "duration_ms": 15000,
  "value": null,
  "currency": "NPR",
  "metadata": {
    "resource": "inquiries",
    "record_id": "184"
  }
}
```

Event names must be lower-case `snake_case`. Identifiers must be opaque, 8–128
characters, and contain only letters, numbers, `_`, or `-`. Events older than
90 days or more than five minutes in the future are rejected. Metadata is
limited to 8 KB.

## Recommended event taxonomy

Use the same names across every consumer site so reporting remains comparable.

## Admin reporting

`GET /api/v1/admin/analytics/summary/?days=30` returns a tenant-scoped report
for 7, 30, 90, 180, or 365 days. The response includes:

- current and previous-period traffic totals with percentage comparisons;
- unique visitors, new/returning visitors, sessions, pages per session,
  engagement, bounce rate, average session duration, and converted visitors;
- daily audience and conversion-rate trends;
- first-touch sources, campaigns, devices, and landing pages;
- top pages, conversion actions, the visitor journey, and tracked conversion
  value grouped by currency;
- current record counts and period activity for every enabled CMS module.

Acquisition is attributed from the first page view in each session. Send stable,
opaque `visitor_id` and `session_id` values on every event for reliable unique,
returning, engagement, and first-touch reporting. A conversion rate counts
distinct converted visitors rather than total conversion events, so one visitor
performing several actions cannot inflate the rate above 100%.

| Stage | Event | When to send | Useful non-personal metadata |
| --- | --- | --- | --- |
| Acquisition | `page_view` | A page becomes visible | route/template name |
| Engagement | `engagement` | Visitor remains active for 15 seconds | `seconds` |
| Engagement | `scroll_depth` | Visitor reaches 50% or 90% | `percent` |
| Experience | `web_vital` | Next.js reports a Core Web Vital | metric, rating, numeric value |
| Intent | `product_viewed` | Product/detail is intentionally opened | product/item ID |
| Intent | `form_started` | First interaction with a lead form | form/resource key |
| Intent | `order_started` | Order UI is opened | item ID/title |
| Conversion | `contact_submitted` | Inquiry record is successfully created | resource, record ID |
| Conversion | `lead_created` | Lead record is successfully created | resource, record ID |
| Conversion | `newsletter_subscribed` | Subscription succeeds | resource, record ID |
| Conversion | `order_requested` | Order request succeeds | resource, record ID, item ID |
| Conversion | `booking_requested` | Booking succeeds | resource, record ID |
| Conversion | `quote_requested` | Quote request succeeds | resource, record ID |
| Conversion | `application_submitted` | Application record succeeds | resource, record ID |
| Conversion | `review_submitted` | Moderated review succeeds | resource, record ID, rating |
| Conversion | `phone_clicked` | A `tel:` link is used | placement/CTA label |
| Conversion | `directions_clicked` | A map/directions link is used | placement/branch ID |

Only send success conversion events after the underlying CMS write succeeds.
This keeps dashboard conversions aligned with actual CRM records.

## CRM correlation and privacy

Analytics metadata must never contain a person's name, email address, phone
number, password, or street address. The API rejects these keys recursively.
Personal details belong in the purpose-built CRM resource (`inquiries`,
`orders`, `leads`, `appointments`, and similar resources).

After a successful CRM submission, attach only:

```json
{ "resource": "orders", "record_id": "184", "item_id": 12 }
```

This gives staff a stable connection from a conversion to the authoritative
record without duplicating personal data. Do not put contact details in URLs,
UTM parameters, event names, or free-form metadata.

The reference consumer implementation honors browser Do Not Track and the
site-level opt-out value `localStorage["bilzing_analytics"] = "denied"`.
Projects that require a consent banner should set that value until consent is
granted, then remove it. Legal consent and retention requirements vary by
jurisdiction and remain the site operator's responsibility.

## Dashboard definitions

- **Visitors**: distinct non-empty visitor IDs in the selected period.
- **Sessions**: distinct non-empty session IDs in the selected period.
- **Page views**: count of `page_view` events.
- **Conversions**: count of standardized conversion events.
- **Conversion rate**: distinct visitors with at least one conversion divided
  by distinct visitors. Repeated actions by one person do not inflate the rate.
- **Bounce rate**: sessions with exactly one page view and no engagement or
  conversion event, divided by all identified sessions.
- **Acquisition source**: `utm_source`, then detected referrer source, then
  `Direct`.

Dashboard periods are 7, 30, 90, 180, or 365 days. Raw event timestamps are
kept for attribution and investigation; dashboard queries remain tenant-scoped.

## Integrating another consumer site

1. Enable `analytics` for the tenant in Django admin.
2. Discover `analytics/events` from `/api/v1/tenant-capabilities/`; do not
   hard-code a resource URL.
3. Add a same-origin server route that forwards validated JSON to the CMS.
4. Generate opaque visitor/session IDs and capture first-touch attribution once
   per session.
5. Track navigation, engagement, scroll depth, useful performance metrics, and
   business-specific intent events.
6. Emit conversion events only after successful CMS submissions, including
   only the returned record ID and resource key.
7. Respect DNT/consent and verify that no PII enters metadata.

## Operations and troubleshooting

- **Dashboard says Analytics is disabled:** enable the module for that tenant
  in Django admin and reload tenant capabilities.
- **Dashboard is empty:** inspect the consumer site's `POST /api/analytics`
  response, then confirm the Analytics resource appears in capability
  discovery. A `204` from the consumer proxy means collection is unavailable
  but the customer flow was deliberately allowed to continue.
- **Events return 400:** check snake-case names, identifier format, event time,
  metadata size, and prohibited personal keys.
- **Events return 429:** the public-write throttle applies. Avoid sending events
  on every scroll or mouse movement; use meaningful milestones.
- **Campaigns show as Direct:** use standard `utm_source`, `utm_medium`, and
  `utm_campaign` query parameters on campaign links.

For database growth, define a tenant-appropriate retention policy and archive
or delete expired raw events in an operational job. Aggregated dashboard ranges
do not themselves remove old rows.

## Release and end-to-end verification

Analytics spans three independently deployed systems. Release contract changes
in this order so no consumer sends fields that the live API cannot accept:

1. Run backend analytics and tenant tests, then release the backend through
   `dev` to a reviewed pull request into protected `main`.
2. Verify the live summary endpoint before releasing the tenant-admin UI that
   consumes the expanded response.
3. Release each consumer tracker and verify its same-origin proxy against the
   live capability directory.
4. Redeploy existing generated tenant admins; updating the admin template
   repository alone does not rebuild already-created tenant deployments.

A production smoke test is complete only when all of these are true:

- capability discovery advertises `analytics/events` as public-create;
- a synthetic, non-personal event returns `202` through the consumer proxy;
- the event changes the authenticated tenant summary, proving ingestion and
  aggregation rather than merely proving proxy acceptance;
- the live tenant admin renders traffic and conversion charts without a client
  exception;
- the consumer request contains no personal form fields or admin credential.
