from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AcceptTenantInvitationView,
    AdminModuleDirectoryView,
    AdminModuleRecordViewSet,
    MediaBlockViewSet,
    NavigationViewSet,
    PageViewSet,
    PostViewSet,
    PublicModuleDirectoryView,
    PublicModuleRecordViewSet,
    TenantAdminConfigView,
    TenantMemberViewSet,
    TenantTokenObtainPairView,
    TenantTokenRefreshView,
)

router = DefaultRouter()
router.register("pages", PageViewSet, basename="page")
router.register("posts", PostViewSet, basename="post")
router.register("navigations", NavigationViewSet, basename="navigation")
router.register("media", MediaBlockViewSet, basename="media")
router.register("admin/members", TenantMemberViewSet, basename="tenant-member")

admin_module_collection = AdminModuleRecordViewSet.as_view(
    {"get": "list", "post": "create"}
)
admin_module_detail = AdminModuleRecordViewSet.as_view(
    {
        "get": "retrieve",
        "put": "update",
        "patch": "partial_update",
        "delete": "destroy",
    }
)
public_module_collection = PublicModuleRecordViewSet.as_view(
    {"get": "list", "post": "create"}
)
public_module_detail = PublicModuleRecordViewSet.as_view({"get": "retrieve"})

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
    path("auth/token/", TenantTokenObtainPairView.as_view(), name="tenant-token"),
    path(
        "auth/token/refresh/",
        TenantTokenRefreshView.as_view(),
        name="tenant-token-refresh",
    ),
    path("", include(router.urls)),
]
