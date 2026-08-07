# Nginx reverse proxy

The production Nginx container terminates TLS on ports 80/443. `server_name .${CMS_BASE_DOMAIN} _;` accepts platform subdomains and custom-domain passthrough. The official Nginx image expands only environment-backed variables from `compose/production/nginx/nginx.conf` before startup.

Nginx forwards `Host`, `X-Forwarded-For`, `X-Forwarded-Proto`, and `X-Tenant-Key` to Gunicorn. Django independently validates the header/domain against an active global `TenantSite` before registering a tenant database.

Two shared-memory rate-limit zones protect the application: a 20 request/second general API limit and a 5 request/second write limit, each with bounded bursts. Read methods do not consume the write zone.

The mounted certificate must cover `*.yourcms.com` plus every custom hostname handled by this instance. A wildcard certificate does not cover unrelated customer domains; use a multi-SAN certificate, an upstream certificate manager, or separate TLS virtual hosts for those domains.

Cloudflare may proxy DNS and provide edge protection, but use Full (strict) mode so the Cloudflare-to-origin connection validates the certificate. Preserve the original host header or tenant discovery will fail.
