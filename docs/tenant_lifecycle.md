# Tenant lifecycle

## One creation flow

Tenants are created in Django Admin. The shared tenant admin is for employees;
it cannot create another tenant or frontend deployment.

In Tenant Sites, enter the workspace name, optional custom public domain, owner
email, initial password for a new global user, module selection, optional
starter-data choice, and branding/configuration. The backend derives a unique,
immutable internal slug from the name; it is not an operator field. Base modules
are always restored by module resolution.

Saving a new `TenantSite` in Django Admin runs the canonical provisioning task
immediately, so the create action does not report success before the two sites
exist. Trusted programmatic creation queues that same task through Celery. The
task is idempotent and:

1. creates/registers and migrates the tenant SQLite database;
2. configures WAL and the busy timeout;
3. creates built-in roles and the owner Super Admin membership;
4. seeds starter content when selected;
5. initializes the default published and draft site layout;
6. creates and verifies `<tenant>.demo.<SHARED_FRONTEND_BASE_DOMAIN>`;
7. creates and verifies `<tenant>.admin.<SHARED_FRONTEND_BASE_DOMAIN>`;
8. records success or failure in Deployment Logs.

Both URLs point at already-deployed shared runtimes. No tenant-specific project,
repository copy, build, provider metadata, or deployment URL is created. The
admin URL used by capabilities and email is derived from the verified admin
hostname.

Production must route the two wildcard hostname families to the corresponding
shared frontend deployments. The database mapping makes the hostname usable by
the application; DNS/TLS wildcard setup is platform infrastructure performed
once, not once per tenant.

## Employee access

Only a Super Admin manages Members. New members receive a signed invitation;
existing global users receive an access link. Invitations expire after seven
days and password-reset links after one hour. Membership changes are checked
against the tenant database on every authenticated request.

## Changes after creation

Modules, branding, admin presentation, public layout, theme, SEO, footer, and
hero code are runtime data. Saving or publishing them updates the existing
tenant record and invalidates the relevant shared-consumer cache; it never
redeploys a frontend.

Custom public domains are additional verified `TenantDomain` mappings. They do
not create another site or runtime.

## Delete a tenant

Tenant deletion removes the tenant database and journal files, tenant-scoped
media, hostname mappings, and non-staff global users not shared by another
tenant. The shared admin and consumer deployments remain untouched. Back up
tenant data and media first when recovery may be required.

## Audit and recovery

Use Deployment Logs for detailed provisioning results. The tenant change page
and list bulk action provide **Provision / repair sites**, which safely reruns
the same idempotent lifecycle. Tenant schema repair also supports
`migrate_tenants`, optionally with `--tenant` for one workspace.
