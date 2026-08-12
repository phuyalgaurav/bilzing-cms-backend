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


def role_policy_selection(permissions, enabled_modules):
    """Convert stored resource permissions into the CMS role editor shape."""
    from apps.cms.module_api import MODULE_APIS, canonical_resource_path

    permissions = set(permissions or [])
    all_access = "*" in permissions
    actions = [
        action
        for action, _label in ROLE_ACTION_CHOICES
        if all_access
        or f"*.{action}" in permissions
        or any(item.endswith(f".{action}") for item in permissions)
    ]
    modules = []
    for module_key in enabled_modules:
        contract = MODULE_APIS.get(module_key)
        if not contract:
            continue
        resource_names = set(contract.resources)
        canonical_paths = {
            canonical_resource_path(module_key, resource)
            for resource in contract.resources
        }
        if all_access or any(
            permission.split(".", 1)[0] in resource_names | canonical_paths
            for permission in permissions
            if "." in permission
        ):
            modules.append(module_key)
    return {"modules": modules, "actions": actions}


def role_permissions_from_selections(selections):
    """Build the canonical resource-action map saved in both tenant stores."""
    from apps.cms.module_api import MODULE_APIS, canonical_resource_path

    policies = {"super_admin": ["*"]}
    for role, values in selections.items():
        permissions = set()
        for module_key in values["modules"]:
            for resource in MODULE_APIS[module_key].resources:
                path = canonical_resource_path(module_key, resource)
                permissions.update(
                    f"{path}.{action}" for action in values["actions"]
                )
        policies[role] = sorted(permissions)
    return policies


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
