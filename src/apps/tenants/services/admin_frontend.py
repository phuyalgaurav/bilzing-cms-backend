from django.conf import settings

from .local_admin import deploy_tenant_admin_locally
from .vercel import delete_tenant_admin_from_vercel, deploy_tenant_admin_to_vercel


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
            tenant.domain,
        )
    else:
        raise AdminFrontendConfigurationError(
            "ADMIN_PANEL_DEPLOYMENT_MODE must be 'local' or 'vercel'"
        )

    result["provider"] = mode
    return result


def delete_tenant_admin(tenant):
    """Delete a tenant's provisioned admin deployment from its provider."""
    provider = tenant.admin_deployment_provider or settings.ADMIN_PANEL_DEPLOYMENT_MODE
    if provider == "local":
        raise AdminFrontendConfigurationError(
            "Local admin deployments must be removed from the local deployment directory."
        )
    if provider != "vercel":
        raise AdminFrontendConfigurationError("Unknown admin deployment provider")
    return delete_tenant_admin_from_vercel(tenant.tenant_key, tenant.domain)
