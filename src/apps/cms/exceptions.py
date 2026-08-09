from rest_framework.exceptions import Throttled
from rest_framework.views import exception_handler

from .throttling import RATE_LIMIT_POLICY_BY_SCOPE


def cms_exception_handler(exc, context):
    """Return machine-readable, human-friendly rate-limit responses."""
    response = exception_handler(exc, context)
    if response is None or not isinstance(exc, Throttled):
        return response

    request = context.get("request")
    scope = getattr(request, "rate_limit_scope", "tenant_api")
    policy = RATE_LIMIT_POLICY_BY_SCOPE.get(scope, RATE_LIMIT_POLICY_BY_SCOPE["tenant_api"])
    retry_after = max(1, int(exc.wait or 1))
    response.data = {
        "code": "rate_limited",
        "detail": "Too many requests. Please wait before trying again.",
        "rate_limit": {
            **policy,
            "retry_after_seconds": retry_after,
        },
    }
    response["X-RateLimit-Scope"] = scope
    response["X-RateLimit-Limit"] = policy["rate"]
    return response
