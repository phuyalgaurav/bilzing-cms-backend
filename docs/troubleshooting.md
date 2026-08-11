# Troubleshooting

## Next.js login returns 502

The Next.js server route cannot reach Django. Browser and server networking are
different.

- Browser/public URL: `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000` locally or
  the production HTTPS backend.
- Next.js inside backend Docker: `CMS_API_INTERNAL_URL=http://web:8000`.

Restart Next.js after changing environment values. Test connectivity from the
same container/process network, not only from the host.

## Refresh returns 401 before login

Expected: no refresh cookie/session exists yet. Investigate only when it occurs
after a successful login.

## Tenant config or module returns 404

Check in order:

1. `X-Tenant-Key` exactly matches `TenantSite.tenant_key`;
2. the tenant is active;
3. the module is enabled;
4. the canonical endpoint comes from discovery;
5. the request uses the correct public/admin namespace.

A 404 is intentionally used for disabled/private capabilities.

## Public endpoint returns `[]` but admin has records

Confirm the records are in the same tenant database and have both published
status and public visibility. Draft/private admin records are correctly hidden.
Check for stale edge cache within the documented cache window.

## Django admin shows wrong or incomplete CMS data

Select the tenant-management context first. CMS tables are tenant-local and
must not be queried as global PostgreSQL content. The tenant admin frontend is
the primary daily CMS UI; Django admin is the operator control plane.

## Vercel says repository cannot be found

`ADMIN_PANEL_REPOSITORY` must be the numeric GitHub repository ID. Ensure the
Vercel GitHub App for the configured account/team can access it. A URL or
`owner/repository` slug causes `incorrect_git_source_info`.

## Cloudflare DNS authentication error

Confirm the worker container has all three values, not only the host shell:

- `CLOUDFLARE_API_TOKEN`
- `CLOUDFLARE_ZONE_ID`
- `CLOUDFLARE_ZONE_NAME`

The token needs Zone Read and DNS Edit for that exact zone. Recreate Celery
containers after `.env` changes. Minimal containers may not include `curl`; use
Python/management checks or install debugging tools in a disposable container,
not the production image.

## Email request succeeds but no message arrives

The password-reset endpoint always returns a neutral `200`. Inspect Celery and
Brevo history. A Brevo “sender is not valid” error means the From address’s
actual domain is not authenticated/verified. See [Email](email.md).

## GitHub deployment says remote username is invalid

Set `VPS_USER` to only `root` (or another username). Do not use `root@host`, a
path, whitespace, or URL. Set `VPS_HOST` separately and `VPS_DEPLOY_PATH` to an
absolute path such as `/root/bilzing-cms-backend`.

## SSH key errors

- `error in libcrypto`: the private key secret lost formatting or is not a
  valid supported private key.
- `Permission denied (publickey)`: the key parsed but its public key is not
  authorized for `VPS_USER` on that host/port.

## Production deploy refuses a dirty checkout

This is intentional. Inspect `git status` on the VPS and preserve/reconcile the
changes. Do not reset or overwrite unknown production edits automatically.

## Rate-limited requests

Read the structured `rate_limit` response and `Retry-After`. Stop automatic
retry loops, wait, then retry once. `/api/v1/rate-limits/` exposes policies.

## SQLite database is locked

Confirm WAL and busy timeout were applied, the tenant directory is local
persistent storage, and writes are not held by long transactions. Sustained
concurrent writes exceed the intended SQLite-per-tenant operating envelope.

## Useful commands

```bash
docker compose -f prod.yml ps
docker compose -f prod.yml logs --tail=200 web celery_worker nginx
docker compose -f prod.yml exec -T web python src/manage.py check --deploy
curl -i https://cms.example.com/health/
curl -i -H 'X-Tenant-Key: acme' https://cms.example.com/api/v1/tenant-capabilities/
```
