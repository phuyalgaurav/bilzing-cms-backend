# Tenant lifecycle

## Control-plane responsibility

Tenants are created and destroyed in Django admin. The tenant admin frontend is
for the tenant’s employees; it does not create tenant databases or deployments.

## Create a tenant

In Tenant Sites, provide:

- business/workspace name;
- immutable unique `tenant_key`;
- intended custom admin domain;
- first administrator email;
- initial password and confirmation for a new global user;
- module preset and final enabled-module selection;
- optional sample data;
- whether to provision the admin frontend;
- branding/theme configuration.

Base modules—website pages, media, user management, and settings—are always
restored by module resolution. A preset is only a starting selection; the saved
enabled-module list is authoritative.

If the administrator email already has a global CMS login, leave the password
blank and reuse the existing credentials. A new global user requires a password
that passes Django validation.

## Provisioning result

After the global transaction commits, Celery:

1. creates/registers the tenant database;
2. applies every CMS migration;
3. enables SQLite WAL and the busy timeout;
4. creates built-in role definitions;
5. creates the first active Super Admin membership;
6. seeds optional sample content;
7. creates the admin deployment when requested;
8. stores deployment provider, domain, and final URL;
9. records the result in Deployment Logs.

The first owner receives no email. Email is used for invited employees and
password recovery.

## Deployment controls

The Tenant Site change page shows state-specific controls:

- **Create admin deployment** when no deployment exists;
- **Redeploy** when a deployment exists;
- **Delete deployment** when a deployment exists.

Redeploy uses the current head of the canonical admin repository’s configured
branch and the tenant’s current theme/module settings. It never deploys a stale
copy of the tenant workspace.

Deleting only the deployment removes hosting and managed DNS but preserves the
tenant database and CMS records. A later Create operation can restore the admin
site.

## Employee access

Only a Super Admin manages Members in the tenant admin:

1. enter an employee email;
2. choose a role;
3. save the member;
4. the backend creates or reuses the global identity and sends the appropriate
   invitation/access email;
5. a new user follows the signed invitation link and creates a password.

Invitations expire after seven days. Password-reset links expire after one
hour. Deactivating or removing a membership is enforced immediately because the
backend checks the tenant database, not only the role claim in an older JWT.

The backend prevents removing or demoting the last active Super Admin.

## Change modules or branding

Update the Tenant Site in Django admin, save it, then redeploy when build-time
fallback variables need refreshing. Runtime tenant configuration is loaded from
`/api/v1/tenant-config/`, so branding changes can appear without a source-code
fork. Disabled module APIs return `404`, and the admin hides their navigation.

Admin presentation is edited through the single Theme JSON field. The entire
validated object is authoritative; stale visual form controls are not merged
back into it. R2 logo, favicon, and login-background uploads replace only their
matching URL when the upload itself changes.

## Delete a tenant

Tenant deletion is intentionally destructive. The cleanup service removes:

- Vercel or local admin deployment;
- custom domain attachment and managed Cloudflare DNS;
- tenant SQLite database plus WAL/journal files;
- tenant-scoped local/R2 media;
- unshared non-staff global login accounts.

Global users retained by another tenant or Django staff status are not deleted.
Back up the tenant database and media before deletion when recovery may be
required.

## Audit and recovery

Use Deployment Logs as the first source for provisioning, redeployment, email,
DNS, and cleanup failures. Do not infer success from the admin redirect alone;
these operations are asynchronous.

For local recovery, `restore_local_admins` can restart saved local deployments.
Tenant schema repair uses `migrate_tenants`, optionally with `--tenant` for one
workspace.
