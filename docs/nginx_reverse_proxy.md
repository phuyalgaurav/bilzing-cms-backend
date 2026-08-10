# Nginx reverse proxy

The production Nginx container terminates TLS on ports 80/443. `server_name .${CMS_BASE_DOMAIN} _;` accepts platform subdomains and custom-domain passthrough. The official Nginx image expands only environment-backed variables from `compose/production/nginx/nginx.conf` before startup.

Nginx forwards `Host`, `X-Forwarded-For`, `X-Forwarded-Proto`, and `X-Tenant-Key` to Gunicorn. Django independently validates the header/domain against an active global `TenantSite` before registering a tenant database.

Nginx restores the original visitor IP only from Cloudflare's published IP
ranges, so direct callers cannot spoof a rate-limit identity. The origin must
also be firewalled so that only Cloudflare may reach ports 80 and 443, with a
separate SSH allowlist for operators.

The limits are deliberately generous for normal businesses: 60 requests/second
for general API traffic (burst 120), 30 requests/second for public reads (burst
120), 15 writes/second (burst 60), and 30 authentication attempts/minute
(burst 15). A client may hold up to 30 concurrent connections. Exceeding a
limit returns `429`.

Public `GET` and `HEAD` API responses are cached in Nginx for two minutes and
may be served stale for up to one minute while the origin refreshes. Cache keys
include host, URL, and tenant header. Authenticated, cookie-bearing, admin, and
auth requests are never cached. Django also emits tenant-varying public cache
headers for these responses.

Redis-backed Django REST Framework throttles provide a second layer: normal
tenant API traffic is allowed 1,200 requests/minute per tenant and user/IP;
public reads 600/minute; public submissions 120/minute; admin mutations
240/minute; authentication 20/minute; password recovery 6/hour; and invitation
acceptance 12/hour. These are abuse controls, not a replacement for the edge
limits or firewall.

The mounted certificate must cover `*.yourcms.com` plus every custom hostname handled by this instance. A wildcard certificate does not cover unrelated customer domains; use a multi-SAN certificate, an upstream certificate manager, or separate TLS virtual hosts for those domains.

Cloudflare may proxy DNS and provide edge protection, but use Full (strict) mode so the Cloudflare-to-origin connection validates the certificate. Preserve the original host header or tenant discovery will fail.
