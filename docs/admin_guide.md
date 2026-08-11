# Tenant admin guide

The tenant admin is designed for nontechnical business users. It exposes only
enabled modules and uses the authenticated backend module directory to decide
which records and actions are available.

## Sign in and recover access

- The tenant owner signs in with the email/password created by the platform
  operator.
- Invited employees use the invitation link from email.
- Forgot password sends a reset link to an existing member without revealing
  whether an address exists.
- Sessions refresh through the server-side Next.js auth route. A `401` refresh
  before login is expected because no refresh cookie exists yet.

## Dashboard

The dashboard shows enabled content counts, operational module shortcuts, and
recently updated pages. Use the settings button to show or hide Content
overview, Workspace tools, and Recently updated. The preference is stored per
tenant in that browser.

## Navigation

Daily operational modules appear in the main sidebar. Website pages,
navigation, media, blog configuration, SEO, analytics, notifications,
documents, galleries, FAQs, business details, and team access are grouped under
Settings where appropriate. Disabled modules do not appear.

## Create and edit records

1. Open a module and choose its resource tab.
2. Select **New …**.
3. Complete the business fields. Required fields are marked.
4. Add related records inline when the relationship has no options.
5. Save as a draft or use **Save & publish** when allowed.

The editor is driven by the backend field contract, including plain text,
long text, email, URL, number, date/time, boolean, select, relationship, media,
list, key/value, and structured fields. Backend validation errors appear in the
form. Publishing is a separate permission from ordinary editing.

## Images and media

Use the media picker on image fields to select an existing asset or upload a
new one without leaving the form. Media records include a name/title, file,
alternative text, and metadata. Gallery fields support multiple assets.

Alternative text should describe informative images. Leave it empty only for
purely decorative media.

## Search, filters, and views

Resource pages support search, lifecycle filters, workflow filters, ordering,
pagination, and resource-specific presentations such as directories, catalogs,
inboxes, calendars, ledgers, galleries, and workflow boards. Empty results are
not errors; clear filters before assuming data is missing.

## Publishing and workflows

Publishing controls public visibility:

- Draft: private and not returned publicly.
- Published: public when the resource supports public reads.
- Archived: private and retained for history.

Operational workflow is independent. An order can be `confirmed` while its CMS
lifecycle remains private. Use the recommended next action or the status menu;
connected workflows update related records and timestamps where defined.

## Shared record tools

Saved module records can carry internal context:

- tags for organization;
- staff notes and assignments;
- file attachments;
- activity history.

These tools are under the record editor and are never part of anonymous public
responses.

## Bulk, CSV, and related records

Where the role allows it, module resources support bulk publishing, archiving,
workflow changes, and deletion. CSV export prevents spreadsheet-formula
injection. CSV import accepts UTF-8 files up to 5 MB and 5,000 rows and is
transactional: invalid rows stop the entire import and return row errors.

Orders, quotations, and invoices use domain line items. Documents have version
history, stock has movements, and students have attendance records through
their connected endpoints.

## Locations, maps, and directions

Locations support address, precise latitude/longitude, phone, image, opening
hours, visitor directions, parking/access notes, and primary-location status.
The editor can capture the browser’s current coordinates and preview the pin.
Saved records provide **View map** and **Directions** actions. Public responses
include Google, Apple Maps, and OpenStreetMap links without requiring a browser
maps API key.

## Members

Only Super Admins can open Team access, invite employees, change roles,
activate/deactivate access, or remove a member. The backend remains
authoritative even if a frontend button is hidden incorrectly.

## Errors

- `400`: correct the highlighted data.
- `401`: sign in again if refresh cannot restore the session.
- `403`: the current role lacks this action.
- `404`: the tenant, module, resource, or record is unavailable.
- `429`: wait for the displayed retry time; do not repeatedly submit.
- `5xx`: retain the user’s input where possible and report the request failure.

The admin displays rate-limit scope, policy, and retry timing returned by the
backend.
