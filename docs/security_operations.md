# Production security operations

Application controls include tenant database routing, tenant-bound JWTs,
action-level RBAC, secure cookie defaults, TLS/HSTS, request and connection
limits, Redis throttles, public-only caching, file/CSV validation, security
headers, and tenant-prefixed storage.

## Before launch

1. Allow HTTP/HTTPS at the VPS only from current Cloudflare IP ranges.
2. Restrict SSH to operators or a VPN; disable password login when key access is
   proven.
3. Do not publish PostgreSQL or Redis ports.
4. Use Cloudflare Full (strict), managed WAF rules, bot protection, and rate
   limits for auth/recovery/submission paths.
5. Use a unique long Django key and unique database/Redis credentials.
6. Authenticate the actual Brevo sender domain and rotate integration tokens
   when access changes.
7. Scope frontend-hosting, DNS, R2, and GitHub credentials to the minimum
   required account, zone, repository, bucket, and operations.
8. Store tenant SQLite files on persistent local block storage.
9. Back up PostgreSQL, tenant databases, and media; test restoration.
10. Run `python src/manage.py check --deploy`, migration checks, and the full
    tests before releases.

## Ongoing monitoring

Review:

- repeated `401`, `403`, `404`, and `429` patterns;
- Celery task failures and Deployment Logs;
- Brevo bounces, sender rejections, and suppressions;
- shared frontend hosting and DNS failures;
- tenant SQLite lock pressure and volume capacity;
- unusual public submission volume;
- incorrect or unverified hostname mappings;
- dependency and operating-system security updates.

Internet scanners routinely request unrelated paths and leaked-file names.
Expected `404` entries are not application breaches, but repeated exploit
patterns can be blocked at Cloudflare. Never log secrets or full reset/invite
tokens while investigating.

## Data privacy

- Keep patient, case, student, customer, invoice, inventory, delivery, and
  internal documents out of public-readable resources.
- Public submissions are private by construction but still require retention,
  consent, access, and deletion policies.
- Never accept raw card details in CMS records.
- Internal notes/attachments/activity require authenticated admin access.
- Delete tenant data only through the complete cleanup workflow.

## Incident response

1. Disable the affected tenant or integration credential.
2. Preserve relevant application, Nginx, DNS, Brevo, hosting, and audit
   logs without copying secrets into tickets/chat.
3. Rotate exposed credentials and revoke sessions/tokens as appropriate.
4. Verify cross-tenant isolation with direct tests before re-enabling.
5. Restore from a known-good complete backup when integrity is uncertain.
6. Document scope, timeline, remediation, and follow-up controls.
