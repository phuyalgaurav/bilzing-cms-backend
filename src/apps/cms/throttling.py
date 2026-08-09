"""Tenant-aware API throttles backed by the shared Redis cache."""

from rest_framework.throttling import SimpleRateThrottle


RATE_LIMIT_POLICIES = (
    {
        "scope": "tenant_api",
        "label": "Tenant API",
        "rate": "1200/min",
        "applies_to": "Authenticated tenant requests and tenant-scoped API traffic.",
    },
    {
        "scope": "public_read",
        "label": "Public reads",
        "rate": "600/min",
        "applies_to": "Public website reads, including published content and tenant configuration.",
    },
    {
        "scope": "public_write",
        "label": "Public submissions",
        "rate": "120/min",
        "applies_to": "Public forms such as inquiries, bookings, and reviews.",
    },
    {
        "scope": "admin_mutation",
        "label": "Admin changes",
        "rate": "240/min",
        "applies_to": "Create, update, delete, import, bulk, and workflow actions in the CMS admin.",
    },
    {
        "scope": "authentication",
        "label": "Sign-in and token refresh",
        "rate": "20/min",
        "applies_to": "Sign-in and token refresh attempts.",
    },
    {
        "scope": "password_recovery",
        "label": "Password recovery",
        "rate": "6/hour",
        "applies_to": "Password-reset requests and confirmations.",
    },
    {
        "scope": "invitation",
        "label": "Invitation acceptance",
        "rate": "12/hour",
        "applies_to": "Tenant invitation acceptance.",
    },
)

RATE_LIMIT_POLICY_BY_SCOPE = {
    policy["scope"]: policy for policy in RATE_LIMIT_POLICIES
}


class TenantClientThrottle(SimpleRateThrottle):
    """Rate limit authenticated users per tenant, anonymous clients per tenant/IP."""

    scope = "tenant_api"

    def allow_request(self, request, view):
        allowed = super().allow_request(request, view)
        if not allowed:
            request.rate_limit_scope = self.scope
            request.rate_limit_rate = self.rate
        return allowed

    def get_cache_key(self, request, view):
        tenant_key = getattr(request, "tenant_id", None) or "unresolved"
        if request.user and request.user.is_authenticated:
            identity = f"user:{request.user.pk}"
        else:
            identity = f"ip:{self.get_ident(request)}"
        return self.cache_format % {"scope": self.scope, "ident": f"{tenant_key}:{identity}"}


class PublicReadThrottle(TenantClientThrottle):
    scope = "public_read"


class PublicWriteThrottle(TenantClientThrottle):
    scope = "public_write"


class AdminMutationThrottle(TenantClientThrottle):
    scope = "admin_mutation"


class AuthenticationThrottle(TenantClientThrottle):
    scope = "authentication"


class PasswordRecoveryThrottle(TenantClientThrottle):
    scope = "password_recovery"


class InvitationThrottle(TenantClientThrottle):
    scope = "invitation"
