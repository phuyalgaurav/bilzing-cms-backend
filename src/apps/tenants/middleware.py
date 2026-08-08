from django.conf import settings
from django.http import JsonResponse

from .context import reset_current_tenant_key, set_current_tenant_key
from .databases import register_tenant_database
from .models import TenantSite

PUBLIC_API_PREFIXES = ("/api/v1/auth/invitations/accept/",)
ADMIN_TENANT_SESSION_KEY = "cms_admin_tenant_key"


class TenantIdentificationMiddleware:
    """Resolve an active tenant from an API header, custom domain, or subdomain."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.tenant = None
        request.tenant_id = None
        token = None
        try:
            tenant = self._resolve_tenant(request)
            if tenant:
                request.tenant = tenant
                request.tenant_id = tenant.tenant_key
                register_tenant_database(tenant.tenant_key)
                token = set_current_tenant_key(tenant.tenant_key)
            elif request.path.startswith("/api/v1/"):
                if not any(request.path.startswith(p) for p in PUBLIC_API_PREFIXES):
                    return JsonResponse(
                        {"detail": "An active tenant could not be resolved."},
                        status=404,
                    )
            return self.get_response(request)
        finally:
            if token is not None:
                reset_current_tenant_key(token)

    def _resolve_tenant(self, request):
        key = request.headers.get("X-Tenant-Key", "").lower().strip()
        if key:
            return (
                TenantSite.objects.using("default")
                .filter(tenant_key=key, is_active=True)
                .first()
            )
        admin_prefix = f"/{settings.ADMIN_URL.strip('/')}/"
        if request.path.startswith(admin_prefix):
            key = request.session.get(ADMIN_TENANT_SESSION_KEY, "").lower().strip()
            if key:
                return (
                    TenantSite.objects.using("default")
                    .filter(tenant_key=key, is_active=True)
                    .first()
                )
        host = request.get_host().split(":", 1)[0].lower().rstrip(".")
        tenant = (
            TenantSite.objects.using("default")
            .filter(domain__iexact=host, is_active=True)
            .first()
        )
        if tenant:
            return tenant
        base_domain = settings.CMS_BASE_DOMAIN.lower().strip(".")
        suffix = f".{base_domain}"
        if host.endswith(suffix):
            subdomain = host[: -len(suffix)]
            if subdomain and "." not in subdomain:
                return (
                    TenantSite.objects.using("default")
                    .filter(tenant_key=subdomain, is_active=True)
                    .first()
                )
        return None
