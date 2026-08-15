from django.conf import settings

from .local_admin import delete_tenant_admin_locally, deploy_tenant_admin_locally
from .vercel import (
    delete_tenant_admin_from_vercel,
    deploy_tenant_admin_to_vercel,
    remove_tenant_admin_domain_from_vercel,
)


class AdminFrontendConfigurationError(RuntimeError):
    pass


def admin_domain_for(site_domain, tenant_key):
    """Return a Cloudflare-managed hostname for a tenant CMS admin frontend.

    Tenant records created before domain validation can contain a bare tenant
    key (for example ``ankit-sports``) or a custom hostname outside our
    Cloudflare zone.  Neither can be provisioned by the managed DNS workflow,
    so use the Bilzing hostname as a safe, deterministic fallback.
    """

    domain = str(site_domain or "").lower().strip().strip(".")
    tenant_key = str(tenant_key or "").lower().strip().strip(".")
    default_domain = (
        str(
            getattr(settings, "ADMIN_PANEL_DEFAULT_DOMAIN", "bilzing.com")
            or "bilzing.com"
        )
        .lower()
        .strip()
        .strip(".")
    )
    managed_zone = (
        str(getattr(settings, "CLOUDFLARE_ZONE_NAME", "") or default_domain)
        .lower()
        .strip()
        .strip(".")
    )

    if not tenant_key:
        raise AdminFrontendConfigurationError(
            "A tenant key is required to create an admin deployment"
        )

    if domain == managed_zone or domain.endswith(f".{managed_zone}"):
        return domain if domain.startswith("admin.") else f"admin.{domain}"
    return f"admin.{tenant_key}.{managed_zone}"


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
            admin_domain_for(tenant.domain, tenant.tenant_key),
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
    domain = tenant.admin_deployment_domain or admin_domain_for(
        tenant.domain, tenant.tenant_key
    )
    return delete_tenant_admin_from_vercel(tenant.tenant_key, domain)


def remove_previous_tenant_admin_domain(tenant, domain):
    if not domain:
        return None
    provider = tenant.admin_deployment_provider or settings.ADMIN_PANEL_DEPLOYMENT_MODE
    if provider == "vercel":
        return remove_tenant_admin_domain_from_vercel(tenant.tenant_key, domain)
    return None
