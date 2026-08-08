from uuid import uuid4

from rest_framework import filters, mixins, status, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.tenants.modules import MODULE_CATALOG

from .models import MediaBlock, ModuleRecord, Navigation, Page, Post, TenantMember
from .module_api import MODULE_APIS, module_api_payload
from .permissions import (
    IsTenantAdmin,
    IsTenantViewer,
    TenantAdminAPIContentPermission,
    TenantContentPermission,
)
from .serializers import (
    AcceptTenantInvitationSerializer,
    MediaBlockSerializer,
    ModuleRecordSerializer,
    NavigationSerializer,
    PageSerializer,
    PostSerializer,
    PublicModuleSubmissionSerializer,
    TenantMemberSerializer,
    TenantTokenObtainPairSerializer,
    TenantTokenRefreshSerializer,
)


def enabled_module_contract(request, module_key):
    if module_key not in MODULE_CATALOG or not request.tenant.has_module(module_key):
        raise NotFound("This module is not enabled for the tenant.")
    return MODULE_APIS[module_key]


def checked_resource(request, module_key, resource_type, capability=None):
    contract = enabled_module_contract(request, module_key)
    if resource_type not in contract.resources or resource_type in contract.dedicated:
        raise NotFound("This resource is not available at this endpoint.")
    if capability and resource_type not in getattr(contract, capability):
        raise NotFound("This resource is not available to the public site.")
    return contract


class TenantTokenObtainPairView(TokenObtainPairView):
    serializer_class = TenantTokenObtainPairSerializer


class TenantTokenRefreshView(TokenRefreshView):
    serializer_class = TenantTokenRefreshSerializer


class AcceptTenantInvitationView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = AcceptTenantInvitationSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        return Response(serializer.save(), status=status.HTTP_200_OK)


class TenantAdminConfigView(APIView):
    """Public, non-secret runtime branding for the canonical admin app."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        tenant = request.tenant
        return Response(
            {
                "tenant_key": tenant.tenant_key,
                "name": tenant.name,
                "admin_theme": tenant.admin_theme,
                "module_preset": tenant.module_preset,
                "enabled_modules": tenant.enabled_modules,
            }
        )


class AdminModuleDirectoryView(APIView):
    permission_classes = [IsTenantViewer]

    def get(self, request):
        return Response(
            [
                module_api_payload(module_key)
                for module_key in request.tenant.enabled_modules
                if module_key in MODULE_APIS
            ]
        )


class PublicModuleDirectoryView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(
            [
                module_api_payload(module_key, public=True)
                for module_key in request.tenant.enabled_modules
                if module_key in MODULE_APIS
                and (
                    MODULE_APIS[module_key].public_read
                    or MODULE_APIS[module_key].public_create
                )
            ]
        )


class AdminModuleRecordViewSet(viewsets.ModelViewSet):
    serializer_class = ModuleRecordSerializer
    permission_classes = [TenantAdminAPIContentPermission]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["title", "slug"]
    ordering_fields = ["title", "sort_order", "created_at", "updated_at"]
    lookup_field = "slug"

    def get_queryset(self):
        checked_resource(
            self.request,
            self.kwargs["module_key"],
            self.kwargs["resource_type"],
        )
        return ModuleRecord.objects.filter(
            module_key=self.kwargs["module_key"],
            resource_type=self.kwargs["resource_type"],
        )

    def perform_create(self, serializer):
        checked_resource(
            self.request,
            self.kwargs["module_key"],
            self.kwargs["resource_type"],
        )
        serializer.save(
            module_key=self.kwargs["module_key"],
            resource_type=self.kwargs["resource_type"],
        )


class PublicModuleRecordViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    authentication_classes = []
    permission_classes = [AllowAny]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["title", "slug"]
    ordering_fields = ["title", "sort_order", "created_at", "updated_at"]
    lookup_field = "slug"

    def get_serializer_class(self):
        if self.action == "create":
            return PublicModuleSubmissionSerializer
        return ModuleRecordSerializer

    def get_queryset(self):
        checked_resource(
            self.request,
            self.kwargs["module_key"],
            self.kwargs["resource_type"],
            "public_read",
        )
        return ModuleRecord.objects.filter(
            module_key=self.kwargs["module_key"],
            resource_type=self.kwargs["resource_type"],
            status=ModuleRecord.STATUS_PUBLISHED,
            visibility=ModuleRecord.VISIBILITY_PUBLIC,
        )

    def create(self, request, *args, **kwargs):
        checked_resource(
            request,
            kwargs["module_key"],
            kwargs["resource_type"],
            "public_create",
        )
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(
            module_key=self.kwargs["module_key"],
            resource_type=self.kwargs["resource_type"],
            slug=f"submission-{uuid4().hex}",
            status=ModuleRecord.STATUS_DRAFT,
            visibility=ModuleRecord.VISIBILITY_PRIVATE,
        )


class TenantMemberViewSet(viewsets.ModelViewSet):
    queryset = TenantMember.objects.all()
    serializer_class = TenantMemberSerializer
    permission_classes = [IsTenantAdmin]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["email", "role"]
    ordering_fields = ["email", "role", "created_at", "updated_at"]

    def initial(self, request, *args, **kwargs):
        enabled_module_contract(request, "user_management")
        return super().initial(request, *args, **kwargs)


class TenantModelViewSet(viewsets.ModelViewSet):
    permission_classes = [TenantContentPermission]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    ordering_fields = ["created_at", "updated_at"]
    required_module = None

    def initial(self, request, *args, **kwargs):
        if self.required_module and not request.tenant.has_module(self.required_module):
            from rest_framework.exceptions import NotFound

            raise NotFound("This module is not enabled for the tenant.")
        return super().initial(request, *args, **kwargs)

    def get_queryset(self):
        queryset = self.queryset.all()
        if not IsTenantViewer().has_permission(self.request, self):
            queryset = queryset.filter(status="published")
            if hasattr(queryset.model, "visibility"):
                queryset = queryset.filter(visibility="public")
        return queryset


class PageViewSet(TenantModelViewSet):
    required_module = "website_pages"
    queryset = Page.objects.all()
    serializer_class = PageSerializer
    search_fields = ["title", "slug", "excerpt"]
    lookup_field = "slug"


class PostViewSet(TenantModelViewSet):
    required_module = "blog"
    queryset = Post.objects.all()
    serializer_class = PostSerializer
    search_fields = ["title", "slug", "excerpt", "author_name"]
    lookup_field = "slug"


class NavigationViewSet(TenantModelViewSet):
    required_module = "website_pages"
    queryset = Navigation.objects.all()
    serializer_class = NavigationSerializer
    search_fields = ["name", "slug"]
    lookup_field = "slug"


class MediaBlockViewSet(TenantModelViewSet):
    required_module = "media_library"
    queryset = MediaBlock.objects.all()
    serializer_class = MediaBlockSerializer
    search_fields = ["title", "alt_text"]
