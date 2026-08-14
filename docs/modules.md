# Module and workflow reference

Every optional resource has a concrete tenant-scoped Django model and
serializer. The table below describes the stable registry. Runtime discovery
returns the exact fields, relationships, endpoints, workflows, and allowed
actions for the active tenant.

## Runtime sources of truth

- Consumer frontend: `GET /api/v1/tenant-capabilities/`
- Public directory: `GET /api/v1/public/modules/`
- Authenticated admin: `GET /api/v1/admin/modules/`

The four base modules are always enabled: `website_pages`, `media_library`,
`user_management`, and `settings`.

## Complete matrix

| Module | Business purpose | Resources | Public read | Public submit |
| --- | --- | --- | --- | --- |
| `website_pages` | Pages and menus | `pages`, `navigations` | both | — |
| `media_library` | Images and files | `media` | `media` | — |
| `user_management` | Employees and roles | `members` | — | — |
| `settings` | Business identity and social profiles | `business-profile`, `social-links` | both | — |
| `contact_management` | Website forms and inquiry inbox | `forms`, `inquiries` | `forms` | `inquiries` |
| `seo_management` | Metadata, redirects, structured data | `seo-settings`, `redirects`, `schema` | all | — |
| `analytics` | Event capture and reports | `events`, `reports` | — | `events` |
| `notifications` | Templates and subscribers | `templates`, `subscriptions` | — | `subscriptions` |
| `blog` | News content taxonomy | `posts`, `authors`, `categories` | all | — |
| `team_management` | People, departments, and hiring | `team-members`, `departments`, `job-postings` | all | — |
| `service_catalog` | Services, categories, price, duration | `services`, `service-categories` | both | — |
| `product_catalog` | Products, categories, variants | `products`, `product-categories`, `variants` | all | — |
| `inventory` | Stock, suppliers, warehouses, movements | `stock-items`, `suppliers`, `warehouses` | — | — |
| `orders` | Customer orders and line items | `orders` | — | `orders` |
| `payments` | Payment options and payment requests | `payment-methods`, `payment-requests` | `payment-methods` | `payment-requests` |
| `delivery` | Service zones and fulfillment | `delivery-zones`, `deliveries` | `delivery-zones` | — |
| `booking` | Availability and appointments | `availability`, `appointments` | `availability` | `appointments` |
| `customer_management` | Customer profiles and notes | `customers` | — | — |
| `reviews` | Ratings and moderation | `reviews` | `reviews` | `reviews` |
| `offers` | Discounts and campaigns | `offers` | `offers` | — |
| `membership` | Plans and customer memberships | `plans`, `memberships` | `plans` | `memberships` |
| `document_management` | Secure documents and versions | `documents` | — | — |
| `gallery` | Albums, media entries, projects | `albums`, `gallery-items`, `projects` | all | — |
| `location_management` | Branches, hours, maps, directions | `locations` | `locations` | — |
| `crm` | Leads and pipelines | `leads`, `pipelines` | — | `leads` |
| `quotation` | Quote requests and quotations | `quote-requests`, `quotations` | — | `quote-requests` |
| `invoice` | Invoices and line items | `invoices` | — | — |
| `subscription` | Plans and recurring subscriptions | `plans`, `subscriptions` | `plans` | `subscriptions` |
| `events` | Events, capacity, registration | `events`, `registrations` | `events` | `registrations` |
| `faq` | FAQ categories and answers | `faqs`, `faq-categories` | both | — |
| `patient_records` | Patients and treatments | `patients`, `treatments` | — | — |
| `room_management` | Rooms, types, capacity, state | `rooms`, `room-types` | both | — |
| `admissions` | Programs and applications | `programs`, `applications` | `programs` | `applications` |
| `student_management` | Students, classes, attendance | `students`, `classes` | — | — |
| `case_management` | Client cases and progress | `cases` | — | — |
| `menu_management` | Menu sections and items | `menu-sections`, `menu-items` | both | — |
| `property_listings` | Properties and inquiries | `properties`, `property-inquiries` | `properties` | `property-inquiries` |

## Domain functionality

- Commerce: products and variants feed orders; order line items preserve a
  snapshot; payments and delivery progress through separate workflows; stock
  movements adjust inventory and reject duplicate references or negative stock.
- Services: availability feeds appointments; confirmations and completion are
  explicit workflow actions.
- CRM: leads move through pipelines; quote requests become quotations;
  accepted quotations can create connected invoices through workflow rules.
- Billing: quotations, invoices, memberships, and subscriptions have concrete
  line-item/lifecycle fields rather than one generic schema.
- Education: programs receive applications; students connect to classes and
  attendance records.
- Healthcare: patient and treatment data remain admin-only and tenant-isolated.
- Property: published listings expose customer-safe fields; property inquiries
  are private submissions.
- Locations: map providers and directions links are generated from precise
  coordinates or address fallback.

## Operational workflows

| Resource | States |
| --- | --- |
| Inquiries | `new` → `in_progress` → `resolved` → `closed` |
| Orders | `draft` → `confirmed` → `paid` → `fulfilled` / `cancelled` |
| Payment requests | `pending` → `paid` / `failed` / `refunded` |
| Deliveries | `pending` → `dispatched` → `delivered` / `failed` |
| Appointments | `requested` → `confirmed` → `completed` / `cancelled` / `no_show` |
| Reviews | `pending` → `approved` / `rejected` |
| Memberships | `pending` → `active` → `suspended` / `expired` / `cancelled` |
| Leads | `new` → `qualified` → `proposal` → `won` / `lost` |
| Quote requests | `new` → `reviewing` → `quoted` → `closed` |
| Quotations | `draft` → `sent` → `accepted` / `rejected` / `expired` |
| Invoices | `draft` → `sent` → `paid` / `overdue` / `void` |
| Subscriptions | `pending` → `active` → `paused` / `cancelled` / `expired` |
| Registrations | `pending` → `confirmed` → `checked_in` / `cancelled` |
| Applications | `submitted` → `under_review` → `accepted` / `rejected` → `enrolled` |
| Cases | `open` → `in_progress` → `resolved` → `closed` |
| Property inquiries | `new` → `contacted` → `viewing` → `closed` |
| Stock items | `in_stock` → `low_stock` → `out_of_stock` / `discontinued` |
| Patients | `active` → `inactive` / `discharged` |
| Treatments | `planned` → `in_progress` → `completed` / `cancelled` |
| Rooms | `available` → `occupied` / `maintenance` / `unavailable` |
| Students | `applicant` → `active` → `graduated` / `withdrawn` |

## Public intake safety

Public submissions accept only the `public_create_fields` returned by discovery
and always become draft/private records. Sensitive response fields such as
product cost, payment configuration, review customer links, form recipient
email, redirect hit count, and offer usage count are removed from public
contracts where applicable.

Payments are request records, not raw card processing. Do not submit card data
to generic CMS fields. Integrate a PCI-compliant payment provider server-side.
