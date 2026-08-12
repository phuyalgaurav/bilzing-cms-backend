"""Tenant-owned public exposure and role-policy helpers."""

ROLE_CHOICES = (
    ("viewer", "Viewer"),
    ("editor", "Editor"),
    ("staff", "Staff"),
    ("support", "Support"),
    ("sales", "Sales"),
    ("accountant", "Accountant"),
    ("manager", "Manager"),
    ("administrator", "Administrator"),
    ("super_admin", "Super Admin"),
)

ROLE_ACTION_CHOICES = (
    ("view", "View records"),
    ("create", "Create records"),
    ("edit", "Edit records"),
    ("delete", "Delete records"),
    ("publish", "Publish and unpublish"),
    ("workflow", "Change workflow status"),
    ("bulk", "Run bulk actions"),
    ("import", "Import data"),
    ("export", "Export data"),
)


def default_role_permissions():
    """Return action-level defaults without importing CMS models at module load."""
    from apps.cms.permissions import default_permissions

    return {
        role: sorted(default_permissions(role))
        for role, _label in ROLE_CHOICES
    }


def role_permissions_for(tenant, role):
    overrides = tenant.role_permissions or {}
    if role in overrides:
        return list(overrides[role])
    return default_role_permissions()[role]


def public_resource_allowed(tenant, module_key, resource, capability):
    """Apply tenant restrictions on top of the platform's safe public contract."""
    from apps.cms.module_api import MODULE_APIS

    contract = MODULE_APIS[module_key]
    contract_key = "public_read" if capability == "read" else "public_create"
    platform_allowed = resource in getattr(contract, contract_key)
    if not platform_allowed:
        return False
    overrides = tenant.public_capabilities or {}
    module = overrides.get(module_key)
    if not isinstance(module, dict) or capability not in module:
        return True
    selected = module.get(capability)
    return isinstance(selected, list) and resource in selected


def public_request_allowed(tenant, module_key, resource, method):
    """Apply overrides without replacing DRF's 405 response for unsupported verbs."""
    from apps.cms.module_api import MODULE_APIS

    contract = MODULE_APIS[module_key]
    platform_read = resource in contract.public_read
    platform_create = resource in contract.public_create
    if method == "OPTIONS":
        return (
            platform_read
            and public_resource_allowed(tenant, module_key, resource, "read")
        ) or (
            platform_create
            and public_resource_allowed(tenant, module_key, resource, "create")
        )
    if method in {"GET", "HEAD"}:
        return not platform_read or public_resource_allowed(
            tenant, module_key, resource, "read"
        )
    return not platform_create or public_resource_allowed(
        tenant, module_key, resource, "create"
    )
