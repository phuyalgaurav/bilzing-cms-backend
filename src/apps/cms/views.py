from uuid import uuid4

from django.db import transaction
from django.utils import timezone
from rest_framework import filters, mixins, status, viewsets
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.tenants.modules import MODULE_CATALOG

from .models import MediaBlock, Navigation, Page, Post, TenantMember
from .resource_models import (
    AttendanceRecords,
    DocumentVersions,
    StockMovements,
    resource_model,
)
from .module_api import (
    CANONICAL_RESOURCE_PATHS,
    MODULE_APIS,
    module_api_payload,
    resource_workflow,
)
from .permissions import (
    IsTenantAdmin,
    IsTenantViewer,
    TenantAdminAPIContentPermission,
    TenantContentPermission,
)
from .serializers import (
    AcceptTenantInvitationSerializer,
    MediaBlockSerializer,
    NavigationSerializer,
    PageSerializer,
    PostSerializer,
    TenantMemberSerializer,
    TenantPasswordResetConfirmSerializer,
    TenantPasswordResetRequestSerializer,
    TenantTokenObtainPairSerializer,
    TenantTokenRefreshSerializer,
)
from .resource_serializers import resource_serializer
from .resource_serializers import (
    AttendanceRecordsSerializer,
    DocumentVersionsSerializer,
    StockMovementsSerializer,
)


def enabled_module_contract(request, module_key):
    if module_key not in MODULE_CATALOG or not request.tenant.has_module(module_key):
        raise NotFound("This module is not enabled for the tenant.")
    return MODULE_APIS[module_key]


def checked_resource(
    request, module_key=None, resource_type=None, capability=None, resource_path=None
):
    if resource_path:
        try:
            module_key, resource_type = CANONICAL_RESOURCE_PATHS[resource_path]
        except KeyError as exc:
            raise NotFound("This resource is not available for the tenant.") from exc
    contract = enabled_module_contract(request, module_key)
    if resource_type not in contract.resources or resource_type in contract.dedicated:
        raise NotFound("This resource is not available at this endpoint.")
    if capability and resource_type not in getattr(contract, capability):
        raise NotFound("This resource is not available to the public site.")
    return module_key, resource_type, contract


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


class TenantPasswordResetRequestView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = TenantPasswordResetRequestSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {"detail": "If that account exists, a password reset email was sent."},
            status=status.HTTP_200_OK,
        )


class TenantPasswordResetConfirmView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = TenantPasswordResetConfirmSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {"detail": "Your password has been updated."},
            status=status.HTTP_200_OK,
        )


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


class AdminResourceActionView(APIView):
    """Apply a resource-specific workflow transition for a tenant record."""

    permission_classes = [TenantAdminAPIContentPermission]

    def post(self, request, resource_path, slug, action):
        module_key, resource_type, _ = checked_resource(
            request, resource_path=resource_path
        )
        model = resource_model(module_key, resource_type)
        try:
            instance = model.objects.get(slug=slug)
        except model.DoesNotExist as exc:
            raise NotFound("The resource record does not exist.") from exc
        if action == "publish":
            instance.status = model.STATUS_PUBLISHED
            instance.published_at = timezone.now()
        elif action == "unpublish":
            instance.status = model.STATUS_DRAFT
        elif action == "archive":
            instance.status = model.STATUS_ARCHIVED
        elif action.startswith("set-"):
            target = action.removeprefix("set-")
            allowed = {value for value, _ in resource_workflow(module_key, resource_type)}
            if target not in allowed:
                raise ValidationError({"action": "This workflow transition is not valid."})
            if not hasattr(instance, "operational_status"):
                raise ValidationError({"action": "This resource has no operational workflow."})
            instance.operational_status = target
        else:
            raise NotFound("This resource action is not available.")
        instance.save()
        return Response(resource_serializer(module_key, resource_type)(instance).data)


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


class LegacyAdminResourceViewSet(viewsets.ModelViewSet):
    permission_classes = [TenantAdminAPIContentPermission]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["title", "slug"]
    ordering_fields = ["title", "sort_order", "created_at", "updated_at"]
    lookup_field = "slug"

    def resource_identity(self):
        module_key, resource_type, _ = checked_resource(
            self.request,
            self.kwargs.get("module_key"),
            self.kwargs.get("resource_type"),
            resource_path=self.kwargs.get("resource_path"),
        )
        return module_key, resource_type

    def get_serializer_class(self):
        return resource_serializer(*self.resource_identity())

    def get_queryset(self):
        return resource_model(*self.resource_identity()).objects.all()

    def perform_create(self, serializer):
        serializer.save()


class LegacyPublicResourceViewSet(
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
        module_key, resource_type, _ = checked_resource(
            self.request,
            self.kwargs.get("module_key"),
            self.kwargs.get("resource_type"),
            "public_create" if self.action == "create" else "public_read",
            resource_path=self.kwargs.get("resource_path"),
        )
        return resource_serializer(module_key, resource_type)

    def get_queryset(self):
        module_key, resource_type, _ = checked_resource(
            self.request,
            self.kwargs.get("module_key"),
            self.kwargs.get("resource_type"),
            "public_read",
            resource_path=self.kwargs.get("resource_path"),
        )
        model = resource_model(module_key, resource_type)
        return model.objects.filter(
            status=model.STATUS_PUBLISHED,
            visibility=model.VISIBILITY_PUBLIC,
        )

    def create(self, request, *args, **kwargs):
        checked_resource(
            request,
            kwargs.get("module_key"),
            kwargs.get("resource_type"),
            "public_create",
            resource_path=kwargs.get("resource_path"),
        )
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        module_key, resource_type, _ = checked_resource(
            self.request,
            self.kwargs.get("module_key"),
            self.kwargs.get("resource_type"),
            resource_path=self.kwargs.get("resource_path"),
        )
        serializer.save(
            slug=f"submission-{uuid4().hex}",
            status=resource_model(module_key, resource_type).STATUS_DRAFT,
            visibility=resource_model(module_key, resource_type).VISIBILITY_PRIVATE,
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

    def perform_destroy(self, instance):
        if instance.email.lower() == self.request.tenant.admin_email.lower():
            raise ValidationError("The primary tenant administrator cannot be removed.")
        super().perform_destroy(instance)


class AdminSupportViewSet(viewsets.ModelViewSet):
    permission_classes = [TenantAdminAPIContentPermission]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ["created_at", "updated_at"]
    ordering = ["-created_at"]
    parent_filters = ()

    def initial(self, request, *args, **kwargs):
        enabled_module_contract(request, self.required_module)
        return super().initial(request, *args, **kwargs)

    def get_queryset(self):
        queryset = super().get_queryset()
        filters_to_apply = {
            field: self.request.query_params[field]
            for field in self.parent_filters
            if self.request.query_params.get(field)
        }
        return queryset.filter(**filters_to_apply)


class StockMovementsViewSet(AdminSupportViewSet):
    required_module = "inventory"
    queryset = StockMovements.objects.all()
    serializer_class = StockMovementsSerializer
    parent_filters = ("stock_item",)

    def perform_destroy(self, instance):
        stock_item = instance.stock_item
        with transaction.atomic():
            stock_item.quantity = (stock_item.quantity or 0) - instance.quantity_delta
            stock_item.save(update_fields=("quantity", "updated_at"))
            super().perform_destroy(instance)


class DocumentVersionsViewSet(AdminSupportViewSet):
    required_module = "document_management"
    queryset = DocumentVersions.objects.all()
    serializer_class = DocumentVersionsSerializer
    parent_filters = ("document",)

    def perform_destroy(self, instance):
        stored_file = instance.file
        super().perform_destroy(instance)
        if stored_file:
            stored_file.delete(save=False)


class AttendanceRecordsViewSet(AdminSupportViewSet):
    required_module = "student_management"
    queryset = AttendanceRecords.objects.all()
    serializer_class = AttendanceRecordsSerializer
    parent_filters = ("student", "class_record")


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
            model_fields = {field.name for field in queryset.model._meta.fields}
            if "status" in model_fields:
                queryset = queryset.filter(status="published")
            if "visibility" in model_fields:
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

    def perform_destroy(self, instance):
        stored_file = instance.file
        super().perform_destroy(instance)
        if stored_file:
            stored_file.delete(save=False)
