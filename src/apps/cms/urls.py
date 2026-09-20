from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .module_api import CANONICAL_RESOURCE_PATHS, MODULE_APIS
from .views import (
    AcceptTenantInvitationView,
    AdminActivityView,
    AnalyticsSummaryView,
    AttendanceRecordsViewSet,
    AdminResourceActionView,
    AdminResourceBulkView,
    AdminResourceExportView,
    AdminResourceImportView,
    AdminModuleDirectoryView,
    MediaBlockViewSet,
    DocumentVersionsViewSet,
    NavigationViewSet,
    PageViewSet,
    PostViewSet,
    PublicModuleDirectoryView,
    PublicSiteManifestView,
    PublicSiteAccessView,
    SiteBuilderView,
    SiteMediaPlacementView,
    ReactRendererView,
    SiteDomainView,
    RateLimitPolicyView,
    TenantAdminConfigView,
    TenantCapabilitiesView,
    TenantMemberViewSet,
    TenantRolePolicyView,
    TenantPasswordResetConfirmView,
    TenantPasswordResetRequestView,
    TenantTokenObtainPairView,
    TenantTokenRefreshView,
    StockMovementsViewSet,
    RecordAttachmentView,
    RecordContextView,
    RecordNoteView,
    RecordTagView,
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

admin_resource_action = AdminResourceActionView.as_view()


def canonical_resource_patterns():
    patterns = []
    for resource_path in sorted(CANONICAL_RESOURCE_PATHS):
        name = resource_path.replace("-", "_")
        module_key, resource_type = CANONICAL_RESOURCE_PATHS[resource_path]
        contract = MODULE_APIS[module_key]
        admin_viewset, public_viewset = resource_viewsets(module_key, resource_type)
        admin_collection_view = admin_viewset.as_view({"get": "list", "post": "create"})
        admin_detail_view = admin_viewset.as_view({"get": "retrieve", "put": "update", "patch": "partial_update", "delete": "destroy"})
        public_collection_actions = {}
        if resource_type in contract.public_read:
            public_collection_actions["get"] = "list"
        if resource_type in contract.public_create:
            public_collection_actions["post"] = "create"
        patterns.extend(
            (
                path(
                    f"admin/{resource_path}/",
                    admin_collection_view,
                    name=f"admin-{name}-list",
                ),
                path(
                    f"admin/{resource_path}/bulk/",
                    AdminResourceBulkView.as_view(),
                    {"resource_path": resource_path},
                    name=f"admin-{name}-bulk",
                ),
                path(
                    f"admin/{resource_path}/export/",
                    AdminResourceExportView.as_view(),
                    {"resource_path": resource_path},
                    name=f"admin-{name}-export",
                ),
                path(
                    f"admin/{resource_path}/import/",
                    AdminResourceImportView.as_view(),
                    {"resource_path": resource_path},
                    name=f"admin-{name}-import",
                ),
                path(
                    f"admin/{resource_path}/<slug:slug>/actions/<slug:action>/",
                    admin_resource_action,
                    {"resource_path": resource_path},
                    name=f"admin-{name}-action",
                ),
                path(
                    f"admin/{resource_path}/<slug:slug>/context/",
                    RecordContextView.as_view(),
                    {"resource_path": resource_path},
                    name=f"admin-{name}-context",
                ),
                path(
                    f"admin/{resource_path}/<slug:slug>/tags/",
                    RecordTagView.as_view(),
                    {"resource_path": resource_path},
                    name=f"admin-{name}-tags",
                ),
                path(
                    f"admin/{resource_path}/<slug:slug>/tags/<slug:tag_slug>/",
                    RecordTagView.as_view(),
                    {"resource_path": resource_path},
                    name=f"admin-{name}-tag-detail",
                ),
                path(
                    f"admin/{resource_path}/<slug:slug>/notes/",
                    RecordNoteView.as_view(),
                    {"resource_path": resource_path},
                    name=f"admin-{name}-notes",
                ),
                path(
                    f"admin/{resource_path}/<slug:slug>/attachments/",
                    RecordAttachmentView.as_view(),
                    {"resource_path": resource_path},
                    name=f"admin-{name}-attachments",
                ),
                path(
                    f"admin/{resource_path}/<slug:slug>/attachments/<int:attachment_id>/",
                    RecordAttachmentView.as_view(),
                    {"resource_path": resource_path},
                    name=f"admin-{name}-attachment-detail",
                ),
                path(
                    f"admin/{resource_path}/<slug:slug>/",
                    admin_detail_view,
                    name=f"admin-{name}-detail",
                ),
            )
        )
        if public_collection_actions:
            patterns.append(
                path(
                    f"{resource_path}/",
                    public_viewset.as_view(public_collection_actions),
                    name=f"{name}-list",
                )
            )
        if resource_type in contract.public_read:
            patterns.append(
                path(
                    f"{resource_path}/<slug:slug>/",
                    public_viewset.as_view({"get": "retrieve"}),
                    name=f"{name}-detail",
                )
            )
    return patterns


urlpatterns = [
    path("public/site-manifest/", PublicSiteManifestView.as_view(), name="public-site-manifest"),
    path("public/site-access/", PublicSiteAccessView.as_view(), name="public-site-access"),
    path("rate-limits/", RateLimitPolicyView.as_view(), name="rate-limits"),
    path("tenant-capabilities/", TenantCapabilitiesView.as_view(), name="tenant-capabilities"),
    path("tenant-config/", TenantAdminConfigView.as_view(), name="tenant-config"),
    path("admin/activity/", AdminActivityView.as_view(), name="admin-activity"),
    path("admin/modules/", AdminModuleDirectoryView.as_view(), name="admin-modules"),
    path("admin/role-policies/", TenantRolePolicyView.as_view(), name="admin-role-policies"),
    path("admin/analytics/summary/", AnalyticsSummaryView.as_view(), name="admin-analytics-summary"),
    path("admin/site-builder/", SiteBuilderView.as_view(), name="admin-site-builder"),
    path("admin/site-media/", SiteMediaPlacementView.as_view(), name="admin-site-media"),
    path("admin/react-renderer/", ReactRendererView.as_view(), name="admin-react-renderer"),
    path("admin/site-domains/", SiteDomainView.as_view(), name="admin-site-domains"),
    path("admin/site-domains/<int:domain_id>/", SiteDomainView.as_view(), name="admin-site-domain-detail"),
    path("public/modules/", PublicModuleDirectoryView.as_view(), name="public-modules"),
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
