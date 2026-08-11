# Nginx reverse proxy

Production Nginx terminates TLS, forwards requests to Gunicorn, limits abusive
traffic, and briefly caches safe public reads.

## Forwarded request contract

Nginx preserves:

- `Host`
- `X-Forwarded-For`
- `X-Forwarded-Proto`
- `X-Tenant-Key`

Django still resolves and validates an active tenant before any tenant database
query. Preserving Host is required for domain-based tenant resolution.

## Trusted client IP

The configuration restores visitor IPs only from Cloudflare’s published proxy
ranges. Direct callers cannot choose a spoofed rate-limit identity through an
arbitrary forwarding header. Firewall the origin so HTTP/HTTPS accepts only
Cloudflare ranges and SSH accepts only operator/VPN addresses.

## Edge limits

- General API: 60 requests/second, burst 120.
- Public reads: 30 requests/second, burst 120.
- Writes: 15 requests/second, burst 60.
- Authentication: 30 requests/minute, burst 15.
- Concurrent connections: 30 per client identity.

Excess traffic returns `429`. Redis-backed DRF throttles provide the longer
tenant/user-or-IP limits documented in [API endpoints](api_endpoints.md).

## Public caching

Nginx caches eligible public GET/HEAD API responses for two minutes and may
serve stale content for one minute during refresh. The cache key includes host,
URL, and tenant header.

Never cached:

- authenticated requests;
- cookie-bearing requests;
- `/api/v1/admin/…`;
- `/api/v1/auth/…`;
- unsafe methods.

Django also emits `Vary: X-Tenant-Key` and short public cache headers. Restart
Nginx to clear its local cache when immediate invalidation is operationally
required.

## TLS

The mounted certificate must cover the backend and every hostname terminated by
this Nginx instance. A wildcard covers only that base domain, not unrelated
customer domains. Use Cloudflare Full (strict) so the origin certificate is
validated. Keep HSTS enabled only when every included subdomain supports HTTPS.
