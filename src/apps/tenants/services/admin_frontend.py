from django.conf import settings

from .local_admin import deploy_tenant_admin_locally
from .vercel import deploy_tenant_admin_to_vercel


class AdminFrontendConfigurationError(RuntimeError):
    pass


def deploy_tenant_admin(tenant):
    """Deploy one configured instance of the canonical admin frontend."""
    mode = settings.ADMIN_PANEL_DEPLOYMENT_MODE.lower().strip()
    api_url = settings.PUBLIC_API_URL.rstrip("/")

    if mode == "local":
        result = deploy_tenant_admin_locally(
            tenant.tenant_key,
            api_url,
            tenant.admin_theme,
            tenant.module_preset,
            tenant.enabled_modules,
        )
    elif mode == "vercel":
        result = deploy_tenant_admin_to_vercel(
            tenant.tenant_key,
            api_url,
            tenant.admin_theme,
            tenant.module_preset,
            tenant.enabled_modules,
        )
    else:
        raise AdminFrontendConfigurationError(
            "ADMIN_PANEL_DEPLOYMENT_MODE must be 'local' or 'vercel'"
        )

    result["provider"] = mode
    return result
