from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .module_api import CANONICAL_RESOURCE_PATHS
from .views import (
    AcceptTenantInvitationView,
    AttendanceRecordsViewSet,
    AdminResourceActionView,
    AdminModuleDirectoryView,
    LegacyAdminResourceViewSet,
    MediaBlockViewSet,
    DocumentVersionsViewSet,
    NavigationViewSet,
    PageViewSet,
    PostViewSet,
    PublicModuleDirectoryView,
    LegacyPublicResourceViewSet,
    TenantAdminConfigView,
    TenantMemberViewSet,
    TenantPasswordResetConfirmView,
    TenantPasswordResetRequestView,
    TenantTokenObtainPairView,
    TenantTokenRefreshView,
    StockMovementsViewSet,
)
from .resource_views import resource_viewsets

router = DefaultRouter()
router.register("pages", PageViewSet, basename="page")
router.register("posts", PostViewSet, basename="post")
router.register("navigations", NavigationViewSet, basename="navigation")
router.register("media", MediaBlockViewSet, basename="media")
router.register("admin/members", TenantMemberViewSet, basename="tenant-member")
router.register("admin/stock-movements", StockMovementsViewSet, basename="stock-movement")
router.register("admin/document-versions", DocumentVersionsViewSet, basename="document-version")
router.register("admin/attendance-records", AttendanceRecordsViewSet, basename="attendance-record")

admin_module_collection = LegacyAdminResourceViewSet.as_view(
    {"get": "list", "post": "create"}
)
admin_module_detail = LegacyAdminResourceViewSet.as_view(
    {
        "get": "retrieve",
        "put": "update",
        "patch": "partial_update",
        "delete": "destroy",
    }
)
admin_resource_action = AdminResourceActionView.as_view()
public_module_collection = LegacyPublicResourceViewSet.as_view(
    {"get": "list", "post": "create"}
)
public_module_detail = LegacyPublicResourceViewSet.as_view({"get": "retrieve"})


def canonical_resource_patterns():
    patterns = []
    for resource_path in sorted(CANONICAL_RESOURCE_PATHS):
        name = resource_path.replace("-", "_")
        module_key, resource_type = CANONICAL_RESOURCE_PATHS[resource_path]
        admin_viewset, public_viewset = resource_viewsets(module_key, resource_type)
        admin_collection_view = admin_viewset.as_view({"get": "list", "post": "create"})
        admin_detail_view = admin_viewset.as_view({"get": "retrieve", "put": "update", "patch": "partial_update", "delete": "destroy"})
        public_collection_view = public_viewset.as_view({"get": "list", "post": "create"})
        public_detail_view = public_viewset.as_view({"get": "retrieve"})
        patterns.extend(
            (
                path(
                    f"admin/{resource_path}/",
                    admin_collection_view,
                    name=f"admin-{name}-list",
                ),
                path(
                    f"admin/{resource_path}/<slug:slug>/actions/<slug:action>/",
                    admin_resource_action,
                    {"resource_path": resource_path},
                    name=f"admin-{name}-action",
                ),
                path(
                    f"admin/{resource_path}/<slug:slug>/",
                    admin_detail_view,
                    name=f"admin-{name}-detail",
                ),
                path(
                    f"{resource_path}/",
                    public_collection_view,
                    name=f"{name}-list",
                ),
                path(
                    f"{resource_path}/<slug:slug>/",
                    public_detail_view,
                    name=f"{name}-detail",
                ),
            )
        )
    return patterns


urlpatterns = [
    path("tenant-config/", TenantAdminConfigView.as_view(), name="tenant-config"),
    path("admin/modules/", AdminModuleDirectoryView.as_view(), name="admin-modules"),
    path("public/modules/", PublicModuleDirectoryView.as_view(), name="public-modules"),
    path(
        "admin/modules/<slug:module_key>/<slug:resource_type>/",
        admin_module_collection,
        name="admin-module-record-list",
    ),
    path(
        "admin/modules/<slug:module_key>/<slug:resource_type>/<slug:slug>/",
        admin_module_detail,
        name="admin-module-record-detail",
    ),
    path(
        "public/modules/<slug:module_key>/<slug:resource_type>/",
        public_module_collection,
        name="public-module-record-list",
    ),
    path(
        "public/modules/<slug:module_key>/<slug:resource_type>/<slug:slug>/",
        public_module_detail,
        name="public-module-record-detail",
    ),
    path(
        "auth/invitations/accept/",
        AcceptTenantInvitationView.as_view(),
        name="tenant-invite-accept",
    ),
    path(
        "auth/password-reset/",
        TenantPasswordResetRequestView.as_view(),
        name="tenant-password-reset",
    ),
    path(
        "auth/password-reset/confirm/",
        TenantPasswordResetConfirmView.as_view(),
        name="tenant-password-reset-confirm",
    ),
    path("auth/token/", TenantTokenObtainPairView.as_view(), name="tenant-token"),
    path(
        "auth/token/refresh/",
        TenantTokenRefreshView.as_view(),
        name="tenant-token-refresh",
    ),
    path("", include(router.urls)),
    *canonical_resource_patterns(),
]
