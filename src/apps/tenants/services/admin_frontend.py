from django.conf import settings

from .local_admin import delete_tenant_admin_locally, deploy_tenant_admin_locally
from .vercel import (
    delete_tenant_admin_from_vercel,
    deploy_tenant_admin_to_vercel,
    remove_tenant_admin_domain_from_vercel,
)


class AdminFrontendConfigurationError(RuntimeError):
    pass


def admin_domain_for(site_domain):
    """Return the dedicated hostname used by a tenant's CMS admin frontend."""

    domain = str(site_domain or "").lower().strip().strip(".")
    if not domain:
        raise AdminFrontendConfigurationError(
            "A tenant domain is required to create an admin deployment"
        )
    return domain if domain.startswith("admin.") else f"admin.{domain}"


def deploy_tenant_admin(tenant):
    """Deploy one configured instance of the canonical admin frontend."""
    mode = settings.ADMIN_PANEL_DEPLOYMENT_MODE.lower().strip()
    api_url = settings.PUBLIC_API_URL.rstrip("/")

    if mode == "local":
        result = deploy_tenant_admin_locally(
            tenant.tenant_key,
            api_url,
            settings.ADMIN_PANEL_INTERNAL_API_URL,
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
            admin_domain_for(tenant.domain),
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
        return delete_tenant_admin_locally(tenant.tenant_key)
    if provider != "vercel":
        raise AdminFrontendConfigurationError("Unknown admin deployment provider")
    domain = tenant.admin_deployment_domain or admin_domain_for(tenant.domain)
    return delete_tenant_admin_from_vercel(tenant.tenant_key, domain)


def remove_previous_tenant_admin_domain(tenant, domain):
    if not domain:
        return None
    provider = tenant.admin_deployment_provider or settings.ADMIN_PANEL_DEPLOYMENT_MODE
    if provider == "vercel":
        return remove_tenant_admin_domain_from_vercel(tenant.tenant_key, domain)
    return None
