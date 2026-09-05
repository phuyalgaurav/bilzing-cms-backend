# Roles and action-level permissions

Authorization is tenant-local and action-specific. Frontend visibility is a
convenience; Django permissions are authoritative.

## Permission format

Permissions use `<resource>.<action>` entries, with wildcards supported:

```text
*
*.view
services.*
services.publish
```

Available actions are:

- `view`
- `create`
- `edit`
- `delete`
- `publish`
- `workflow`
- `bulk`
- `import`
- `export`

`GET /api/v1/admin/modules/` returns `allowed_actions` for each canonical
resource based on the authenticated member. Render controls from that list.

## Built-in roles

| Role | Default scope |
| --- | --- |
| Super Admin | Every resource and action, plus member management. |
| Administrator | Every resource and action. |
| Manager | View, create, edit, publish, workflow, bulk, import, and export on all resources; no default delete. |
| Editor | Content resources: view, create, edit, workflow, export, and publish. |
| Sales | Sales/CRM/customer/quotation/order resources: view, create, edit, workflow, export. |
| Accountant | Payment, invoice, plan, membership, subscription, and order resources: view, create, edit, workflow, export. |
| Support | Inquiry, customer, case, review, document, appointment, property-inquiry, and patient resources: view, create, edit, workflow, export. |
| Staff | Stock, supplier, warehouse, order, delivery, availability, appointment, registration, room, student, class, and treatment resources: view, create, edit, workflow, export. |
| Viewer | View and export on all resources. |

Tenant role rows may define a custom permission list. When present, it replaces
the built-in default for that role.

## Lifecycle protection

Create/edit permission does not implicitly grant publishing. Creating a record
as published or changing `status`, `visibility`, or `published_at` requires the
`publish` action. Workflow fields must change through the workflow action, not
ordinary PATCH data.

Deletion requires `delete`. Bulk operations additionally require `bulk`, then
the relevant publish/workflow/delete action for the chosen operation.

## Authentication enforcement

JWTs contain `tenant_key` and role information, but each request also verifies:

1. the token tenant matches the resolved request tenant;
2. a tenant member with the same email still exists;
3. that membership is active;
4. its current role/permission definition allows the action.

This means revocation and role changes apply immediately rather than waiting
for a 15-minute access token to expire.

## Public access

Anonymous users can read only resources explicitly marked `public_read` and
only records with published/public lifecycle state. Public-create resources
accept only allowlisted fields and force private lifecycle state. Anonymous
users cannot use admin record context, imports, exports, bulk actions, member
management, or private resources.

## Frontend implementation

- Load `/api/v1/admin/modules/` after login.
- Hide unavailable resources and actions using `allowed_actions`.
- Still handle `403`; permissions can change while the page is open.
- Never infer delete/publish access only from the JWT role name.
- Never trust a browser-provided tenant key over the server-derived admin
  hostname identity.
