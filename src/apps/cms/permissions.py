from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import TenantMember, TenantRole

ROLE_RANK = {
    TenantRole.VIEWER: 1,
    TenantRole.EDITOR: 2,
    TenantRole.STAFF: 2,
    TenantRole.SUPPORT: 2,
    TenantRole.SALES: 2,
    TenantRole.ACCOUNTANT: 2,
    TenantRole.MANAGER: 3,
    TenantRole.ADMINISTRATOR: 4,
    TenantRole.SUPER_ADMIN: 5,
}


CONTENT_RESOURCES = {
    "pages", "posts", "navigations", "media", "authors", "categories",
    "team-members", "departments", "job-postings", "services", "service-categories",
    "products", "product-categories", "variants", "offers", "documents",
    "albums", "gallery-items", "projects", "locations", "faqs",
    "faq-categories", "menu-sections", "menu-items", "properties",
    "business-profile", "social-links", "seo-settings", "redirects", "schema",
}
SALES_RESOURCES = {
    "forms", "inquiries", "customers", "leads", "pipelines", "quote-requests",
    "quotations", "invoices", "payment-requests", "orders", "reviews",
    "property-inquiries",
}
ACCOUNTING_RESOURCES = {
    "payment-methods", "payment-requests", "invoices", "membership-plans",
    "memberships", "subscription-plans", "recurring-subscriptions", "orders",
}
SUPPORT_RESOURCES = {
    "inquiries", "customers", "cases", "reviews", "documents", "appointments",
    "property-inquiries", "patients",
}
STAFF_RESOURCES = {
    "stock-items", "suppliers", "warehouses", "orders", "deliveries", "availability",
    "appointments", "registrations", "rooms", "students", "classes", "treatments",
}


def default_permissions(role):
    """Return action permissions for built-in roles when no custom list is set."""

    if role in {TenantRole.SUPER_ADMIN, TenantRole.ADMINISTRATOR}:
        return {"*"}
    if role == TenantRole.MANAGER:
        return {"*.view", "*.create", "*.edit", "*.publish", "*.workflow", "*.bulk", "*.export", "*.import"}
    if role == TenantRole.VIEWER:
        return {"*.view", "*.export"}
    resources = (
        CONTENT_RESOURCES if role == TenantRole.EDITOR else
        SALES_RESOURCES if role == TenantRole.SALES else
        ACCOUNTING_RESOURCES if role == TenantRole.ACCOUNTANT else
        SUPPORT_RESOURCES if role == TenantRole.SUPPORT else
        STAFF_RESOURCES if role == TenantRole.STAFF else set()
    )
    actions = {"view", "create", "edit", "workflow", "export"}
    if role == TenantRole.EDITOR:
        actions.add("publish")
    return {f"{resource}.{action}" for resource in resources for action in actions}


def tenant_member(request):
    if not request.user or not request.user.is_authenticated or not request.auth:
        return None
    if request.auth.get("tenant_key") != getattr(request, "tenant_id", None):
        return None
    return TenantMember.objects.filter(
        email__iexact=request.user.email,
        is_active=True,
    ).only("role").first()


def has_tenant_action(request, resource_path, action):
    """Check a tenant member against configurable resource.action permissions."""

    member = tenant_member(request)
    if not member:
        return False
    role = TenantRole.objects.filter(name=member.role).only("permissions").first()
    permissions = set(role.permissions or []) if role and role.permissions else default_permissions(member.role)
    resource = resource_path.split("/")[-1]
    candidates = {
        "*",
        f"*.{action}",
        f"{resource_path}.*",
        f"{resource}.*",
        f"{resource_path}.{action}",
        f"{resource}.{action}",
    }
    return bool(permissions & candidates)


def require_tenant_action(request, resource_path, action):
    if not has_tenant_action(request, resource_path, action):
        raise PermissionDenied("You do not have permission for this action.")


def require_lifecycle_action(request, resource_path, validated_data, instance=None):
    """Prevent ordinary create/edit permissions from changing publication state."""
    if instance is None:
        exposes_record = (
            validated_data.get("status") == "published"
            or validated_data.get("visibility") == "public"
            or validated_data.get("published_at") is not None
        )
        if exposes_record:
            require_tenant_action(request, resource_path, "publish")
        return
    lifecycle_fields = {"status", "visibility", "published_at"}
    changed = any(
        field in validated_data
        and getattr(instance, field, None) != validated_data[field]
        for field in lifecycle_fields
    )
    if changed:
        require_tenant_action(request, resource_path, "publish")


class HasTenantRole(BasePermission):
    minimum_role = TenantRole.VIEWER

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated or not request.auth:
            return False
        if request.auth.get("tenant_key") != getattr(request, "tenant_id", None):
            return False
        # The tenant database is authoritative. This immediately applies role
        # changes and membership revocation instead of trusting a stale JWT
        # claim until the access token expires.
        member = tenant_member(request)
        return bool(
            member
            and ROLE_RANK.get(member.role, 0) >= ROLE_RANK[self.minimum_role]
        )


class IsTenantViewer(HasTenantRole):
    minimum_role = TenantRole.VIEWER


class IsTenantEditor(HasTenantRole):
    minimum_role = TenantRole.EDITOR


class IsPlatformDeveloper(IsTenantEditor):
    """Platform staff with a current, tenant-bound editor membership only."""

    message = "This tool is restricted to platform developers."

    def has_permission(self, request, view):
        return bool(
            super().has_permission(request, view)
            and request.user.is_active
            and request.user.is_staff
        )


class IsTenantAdmin(HasTenantRole):
    minimum_role = TenantRole.SUPER_ADMIN


class TenantContentPermission(BasePermission):
    """Permission for public-facing content views.

    - Anonymous users can read published + public content.
    - Authenticated tenant members with viewer+ role see all tenant content.
    - Editors can create/edit; admins can delete.
    """

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        if request.method == "DELETE":
            return IsTenantAdmin().has_permission(request, view)
        return IsTenantEditor().has_permission(request, view)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            if hasattr(obj, "visibility"):
                if obj.visibility == "private":
                    return IsTenantViewer().has_permission(request, view)
            return True
        if request.method == "DELETE":
            return IsTenantAdmin().has_permission(request, view)
        return IsTenantEditor().has_permission(request, view)


class TenantAdminAPIContentPermission(BasePermission):
    """Require a tenant JWT for every admin endpoint, including reads."""

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return IsTenantViewer().has_permission(request, view)
        if request.method == "DELETE":
            return IsTenantAdmin().has_permission(request, view)
        return IsTenantEditor().has_permission(request, view)


class HasResourceAction(BasePermission):
    """Action-level authorization for concrete admin resource viewsets."""

    def has_permission(self, request, view):
        resource_path = getattr(view, "canonical_path", None) or getattr(
            view, "resource_path", None
        )
        if callable(resource_path):
            resource_path = resource_path()
        if not resource_path:
            return TenantAdminAPIContentPermission().has_permission(request, view)
        action = getattr(view, "permission_action", None)
        if not action:
            action = "view" if request.method in SAFE_METHODS else (
                "delete" if request.method == "DELETE" else "create" if request.method == "POST" else "edit"
            )
        return has_tenant_action(request, resource_path, action)


class PublicReadOrResourceAction(HasResourceAction):
    """Keep public CMS reads public while applying actions to tenant members."""

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS and not tenant_member(request):
            return True
        return super().has_permission(request, view)
