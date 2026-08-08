from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import TenantMember, TenantRole

ROLE_RANK = {
    TenantRole.VIEWER: 1,
    TenantRole.EDITOR: 2,
    TenantRole.SUPER_ADMIN: 3,
}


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
        member = TenantMember.objects.filter(
            email__iexact=request.user.email,
            is_active=True,
        ).only("role").first()
        return bool(
            member
            and ROLE_RANK.get(member.role, 0) >= ROLE_RANK[self.minimum_role]
        )


class IsTenantViewer(HasTenantRole):
    minimum_role = TenantRole.VIEWER


class IsTenantEditor(HasTenantRole):
    minimum_role = TenantRole.EDITOR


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
