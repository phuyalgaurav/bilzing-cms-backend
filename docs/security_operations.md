# Production security operations

The application now applies Nginx connection/request limits, Redis-backed API
throttles, tenant-isolated public caching, TLS-only transport, HSTS, secure
cookie defaults, `nosniff`, frame denial, and a restrictive referrer policy.

Before deploying, complete these operational controls:

1. At the VPS firewall, allow HTTP/HTTPS only from the current Cloudflare IP
   ranges. Keep SSH available only from operator IP addresses or a VPN. Do not
   expose PostgreSQL or Redis ports publicly.
2. In Cloudflare, use Full (strict) TLS, enable managed WAF rules, bot-fight
   protection, and rate-limit rules for the same auth/recovery paths. Keep the
   origin IP private where possible.
3. Use a unique 50+ character `DJANGO_SECRET_KEY`, strong database/Redis
   credentials, and rotate Brevo, Cloudflare, Vercel, and R2 credentials when
   staff access changes. Never store them in Git or browser environment values.
4. Apply migrations and run `python src/manage.py check --deploy` inside the
   production web container before each release. Review `429`, `401`, `403`,
   and repeated `404` patterns in Nginx logs.
5. Back up PostgreSQL and the tenant SQLite volume, test restoration regularly,
   and keep Docker images and host security updates current.

Public API caching is intentionally short-lived. It never caches authenticated,
cookie-bearing, auth, or admin responses. If a tenant needs an immediate public
content change, restart the Nginx container to clear its local cache; otherwise
the maximum normal delay is two minutes.
