"""Explicit admin and public viewsets for every optional CMS resource."""

from uuid import uuid4

from rest_framework import filters, mixins, pagination, viewsets
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from django.core.exceptions import FieldDoesNotExist
from django.db import models
from django.utils import timezone
from django.utils.cache import patch_cache_control, patch_vary_headers
from apps.tenants.capabilities import public_request_allowed

from .audit import delete_record_context, move_record_context, record_activity
from .models import MediaBlock, Post
from .resource_models import (BusinessProfile, SocialLinks, Forms, Inquiries, SeoSettings, Redirects, Schema, AnalyticsEvents, Reports, Templates, NotificationSubscriptions, Authors, Categories, TeamMembers, Departments, JobPostings, Services, ServiceCategories, Products, ProductCategories, Variants, StockItems, Suppliers, Warehouses, Orders, PaymentMethods, PaymentRequests, DeliveryZones, Deliveries, Availability, Appointments, Customers, Reviews, Offers, MembershipPlans, Memberships, Documents, SchoolNotices, SchoolPublications, Albums, GalleryItems, Projects, Locations, Leads, Pipelines, QuoteRequests, Quotations, Invoices, SubscriptionPlans, RecurringSubscriptions, Events, Registrations, Faqs, FaqCategories, Patients, Treatments, Rooms, RoomTypes, Programs, Applications, Students, Classes, Cases, MenuSections, MenuItems, Properties, PropertyInquiries)
from .serializers import PostSerializer
from .resource_serializers import (BusinessProfileSerializer, SocialLinksSerializer, FormsSerializer, InquiriesSerializer, SeoSettingsSerializer, RedirectsSerializer, SchemaSerializer, AnalyticsEventsSerializer, ReportsSerializer, TemplatesSerializer, NotificationSubscriptionsSerializer, AuthorsSerializer, CategoriesSerializer, TeamMembersSerializer, DepartmentsSerializer, JobPostingsSerializer, ServicesSerializer, ServiceCategoriesSerializer, ProductsSerializer, ProductCategoriesSerializer, VariantsSerializer, StockItemsSerializer, SuppliersSerializer, WarehousesSerializer, OrdersSerializer, PaymentMethodsSerializer, PaymentRequestsSerializer, DeliveryZonesSerializer, DeliveriesSerializer, AvailabilitySerializer, AppointmentsSerializer, CustomersSerializer, ReviewsSerializer, OffersSerializer, MembershipPlansSerializer, MembershipsSerializer, DocumentsSerializer, SchoolNoticesSerializer, SchoolPublicationsSerializer, AlbumsSerializer, GalleryItemsSerializer, ProjectsSerializer, LocationsSerializer, LeadsSerializer, PipelinesSerializer, QuoteRequestsSerializer, QuotationsSerializer, InvoicesSerializer, SubscriptionPlansSerializer, RecurringSubscriptionsSerializer, EventsSerializer, RegistrationsSerializer, FaqsSerializer, FaqCategoriesSerializer, PatientsSerializer, TreatmentsSerializer, RoomsSerializer, RoomTypesSerializer, ProgramsSerializer, ApplicationsSerializer, StudentsSerializer, ClassesSerializer, CasesSerializer, MenuSectionsSerializer, MenuItemsSerializer, PropertiesSerializer, PropertyInquiriesSerializer)
from .resource_serializers import (
    PublicProgramsSerializer,
    PublicSchoolNoticesSerializer,
    PublicSchoolPublicationsSerializer,
    PublicServicesSerializer,
    PublicTeamMembersSerializer,
)
from .media import media_public_approval_error, media_rights_error
from .permissions import (
    HasResourceAction,
    TenantAdminAPIContentPermission,
    require_lifecycle_action,
)
from .module_api import (
    MODULE_APIS,
    PUBLIC_CREATE_FIELDS,
    PUBLIC_READ_HIDDEN_FIELDS,
    RESOURCE_WORKFLOWS,
    canonical_resource_path,
)
from .throttling import AdminMutationThrottle, PublicReadThrottle, PublicWriteThrottle, TenantClientThrottle


class AdminPageNumberPagination(pagination.PageNumberPagination):
    """Pagination for concrete tenant-admin resource collections."""

    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100

    def paginate_queryset(self, queryset, request, view=None):
        if "page" not in request.query_params:
            return None
        return super().paginate_queryset(queryset, request, view)

class AdminResourceViewSet(viewsets.ModelViewSet):
    permission_classes = [HasResourceAction]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    ordering_fields = ["title", "slug", "status", "created_at", "updated_at"]
    ordering = ["-updated_at"]
    search_fields = ["title", "slug"]
    lookup_field = "slug"
    pagination_class = AdminPageNumberPagination

    def get_throttles(self):
        throttles = [TenantClientThrottle()]
        if self.request.method not in {"GET", "HEAD", "OPTIONS"}:
            throttles.append(AdminMutationThrottle())
        return throttles

    def filter_queryset(self, queryset):
        searchable_types = ("CharField", "TextField", "EmailField")
        self.search_fields = [
            field.name
            for field in self.queryset.model._meta.fields
            if field.get_internal_type() in searchable_types
        ]
        return super().filter_queryset(queryset)

    def get_queryset(self):
        queryset = super().get_queryset()
        allowed_filters = ("status", "visibility", "operational_status")
        model_fields = {field.name for field in queryset.model._meta.fields}
        filters_to_apply = {
            key: self.request.query_params[key]
            for key in allowed_filters
            if key in model_fields and self.request.query_params.get(key)
        }
        return queryset.filter(**filters_to_apply).order_by(*self.ordering)

    def initial(self, request, *args, **kwargs):
        if not request.tenant.has_module(self.required_module):
            raise NotFound("This module is not enabled for the tenant.")
        return super().initial(request, *args, **kwargs)

    def get_permissions(self):
        self.permission_action = (
            "view"
            if self.request.method in {"GET", "HEAD", "OPTIONS"}
            else "delete"
            if self.request.method == "DELETE"
            else "create"
            if self.action == "create"
            else "edit"
        )
        return [permission() for permission in self.permission_classes]

    @property
    def canonical_path(self):
        return canonical_resource_path(self.required_module, self.resource_type)

    def perform_create(self, serializer):
        require_lifecycle_action(
            self.request, self.canonical_path, serializer.validated_data
        )
        instance = serializer.save()
        record_activity(self.request, self.canonical_path, instance, "created")

    def perform_update(self, serializer):
        instance = serializer.instance
        old_slug = instance.slug
        require_lifecycle_action(
            self.request, self.canonical_path, serializer.validated_data, instance
        )
        changes = {
            key: {"from": getattr(instance, key, None), "to": value}
            for key, value in serializer.validated_data.items()
            if getattr(instance, key, None) != value
        }
        instance = serializer.save()
        move_record_context(self.canonical_path, old_slug, instance.slug)
        record_activity(self.request, self.canonical_path, instance, "updated", changes)

    def perform_destroy(self, instance):
        record_activity(self.request, self.canonical_path, instance, "deleted")
        delete_record_context(self.canonical_path, instance.slug)
        super().perform_destroy(instance)

class PublicResourceViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    authentication_classes = []
    permission_classes = [AllowAny]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    ordering_fields = ["title", "slug", "created_at", "updated_at"]
    search_fields = ["title", "slug"]
    lookup_field = "slug"

    def create(self, request, *args, **kwargs):
        preview_token = request.headers.get("X-Site-Preview", "")
        request.site_preview = False
        if preview_token:
            from django.core import signing

            try:
                preview_data = signing.loads(
                    preview_token, salt="site-preview", max_age=3600
                )
            except signing.BadSignature as exc:
                raise ValidationError({"preview": "This preview link is invalid or expired."}) from exc
            if preview_data.get("tenant_key") != request.tenant.tenant_key:
                raise ValidationError({"preview": "This preview belongs to another site."})
            request.site_preview = True
        allowed = PUBLIC_CREATE_FIELDS.get(
            (self.required_module, self.resource_type), set()
        )
        unsupported = sorted(set(request.data) - allowed)
        if unsupported:
            raise ValidationError(
                {
                    "fields": [
                        f"Unsupported public submission field: {field}"
                        for field in unsupported
                    ]
                }
            )
        return super().create(request, *args, **kwargs)

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        field_owner = getattr(serializer, "child", serializer)
        resource = (self.required_module, self.resource_type)
        if self.request.method == "POST":
            allowed = PUBLIC_CREATE_FIELDS.get(resource, set()) | {
                "id",
                "created_at",
                "updated_at",
            }
            for field_name in set(field_owner.fields) - allowed:
                field_owner.fields.pop(field_name)
        else:
            for field_name in PUBLIC_READ_HIDDEN_FIELDS.get(resource, set()):
                field_owner.fields.pop(field_name, None)
        return serializer

    def get_throttles(self):
        return [PublicReadThrottle() if self.request.method in {"GET", "HEAD", "OPTIONS"} else PublicWriteThrottle()]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        if request.method in {"GET", "HEAD", "OPTIONS"} and response.status_code == 200:
            if self.resource_type in {"notices", "publications"}:
                # Expiry dates and media-rights changes must take effect without
                # a stale edge response surviving past the next request.
                patch_cache_control(
                    response,
                    public=True,
                    max_age=0,
                    s_maxage=0,
                    must_revalidate=True,
                )
            else:
                patch_cache_control(
                    response,
                    public=True,
                    max_age=60,
                    s_maxage=300,
                    stale_while_revalidate=60,
                )
            patch_vary_headers(response, ("X-Tenant-Key",))
        return response

    def initial(self, request, *args, **kwargs):
        if (self.required_module, self.resource_type) == (
            "document_management", "documents"
        ):
            raise NotFound("Internal documents are not available to the public site.")
        available = public_request_allowed(
            request.tenant, self.required_module, self.resource_type, request.method
        )
        if not request.tenant.has_module(self.required_module) or not available:
            raise NotFound("This resource is not available to the public site.")
        return super().initial(request, *args, **kwargs)

    def get_queryset(self):
        model = self.queryset.model
        queryset = self.queryset.filter(
            status=model.STATUS_PUBLISHED,
            visibility=model.VISIBILITY_PUBLIC,
        )
        try:
            operational_field = model._meta.get_field("operational_status")
        except FieldDoesNotExist:
            operational_field = None
        if operational_field and any(
            value == "inactive" for value, _label in operational_field.choices
        ):
            queryset = queryset.exclude(operational_status="inactive")
        if self.resource_type == "notices":
            today = timezone.localdate()
            queryset = queryset.filter(
                models.Q(expires_at__isnull=True) | models.Q(expires_at__gte=today),
                models.Q(published_at__isnull=True) | models.Q(published_at__lte=timezone.now()),
            ).order_by("-is_pinned", "pin_order", "-published_at", "slug")
        return queryset

    def perform_create(self, serializer):
        public_fields = {
            "slug": f"submission-{uuid4().hex}",
            "status": self.queryset.model.STATUS_DRAFT,
            "visibility": self.queryset.model.VISIBILITY_PRIVATE,
        }
        workflow = RESOURCE_WORKFLOWS.get(
            canonical_resource_path(self.required_module, self.resource_type)
        )
        if workflow:
            public_fields["operational_status"] = workflow[0][0]
        serializer.save(**public_fields)

class BusinessProfileViewSet(AdminResourceViewSet):
    required_module = 'settings'
    resource_type = 'business-profile'
    queryset = BusinessProfile.objects.all()
    serializer_class = BusinessProfileSerializer

class BusinessProfilePublicViewSet(PublicResourceViewSet):
    required_module = 'settings'
    resource_type = 'business-profile'
    queryset = BusinessProfile.objects.all()
    serializer_class = BusinessProfileSerializer

class SocialLinksViewSet(AdminResourceViewSet):
    required_module = 'settings'
    resource_type = 'social-links'
    queryset = SocialLinks.objects.all()
    serializer_class = SocialLinksSerializer

class SocialLinksPublicViewSet(PublicResourceViewSet):
    required_module = 'settings'
    resource_type = 'social-links'
    queryset = SocialLinks.objects.all()
    serializer_class = SocialLinksSerializer

class FormsViewSet(AdminResourceViewSet):
    required_module = 'contact_management'
    resource_type = 'forms'
    queryset = Forms.objects.all()
    serializer_class = FormsSerializer

class FormsPublicViewSet(PublicResourceViewSet):
    required_module = 'contact_management'
    resource_type = 'forms'
    queryset = Forms.objects.all()
    serializer_class = FormsSerializer

class InquiriesViewSet(AdminResourceViewSet):
    required_module = 'contact_management'
    resource_type = 'inquiries'
    queryset = Inquiries.objects.all()
    serializer_class = InquiriesSerializer

class InquiriesPublicViewSet(PublicResourceViewSet):
    required_module = 'contact_management'
    resource_type = 'inquiries'
    queryset = Inquiries.objects.all()
    serializer_class = InquiriesSerializer

class SeoSettingsViewSet(AdminResourceViewSet):
    required_module = 'seo_management'
    resource_type = 'seo-settings'
    queryset = SeoSettings.objects.all()
    serializer_class = SeoSettingsSerializer

class SeoSettingsPublicViewSet(PublicResourceViewSet):
    required_module = 'seo_management'
    resource_type = 'seo-settings'
    queryset = SeoSettings.objects.all()
    serializer_class = SeoSettingsSerializer

class RedirectsViewSet(AdminResourceViewSet):
    required_module = 'seo_management'
    resource_type = 'redirects'
    queryset = Redirects.objects.all()
    serializer_class = RedirectsSerializer

class RedirectsPublicViewSet(PublicResourceViewSet):
    required_module = 'seo_management'
    resource_type = 'redirects'
    queryset = Redirects.objects.all()
    serializer_class = RedirectsSerializer

class SchemaViewSet(AdminResourceViewSet):
    required_module = 'seo_management'
    resource_type = 'schema'
    queryset = Schema.objects.all()
    serializer_class = SchemaSerializer

class SchemaPublicViewSet(PublicResourceViewSet):
    required_module = 'seo_management'
    resource_type = 'schema'
    queryset = Schema.objects.all()
    serializer_class = SchemaSerializer

class AnalyticsEventsViewSet(AdminResourceViewSet):
    required_module = 'analytics'
    resource_type = 'events'
    queryset = AnalyticsEvents.objects.all()
    serializer_class = AnalyticsEventsSerializer

class AnalyticsEventsPublicViewSet(PublicResourceViewSet):
    required_module = 'analytics'
    resource_type = 'events'
    queryset = AnalyticsEvents.objects.all()
    serializer_class = AnalyticsEventsSerializer

    def perform_create(self, serializer):
        event_name = serializer.validated_data["event_name"]
        serializer.save(
            title=event_name.replace("_", " ").title(),
            slug=f"event-{uuid4().hex}",
            status=self.queryset.model.STATUS_DRAFT,
            visibility=self.queryset.model.VISIBILITY_PRIVATE,
        )

class ReportsViewSet(AdminResourceViewSet):
    required_module = 'analytics'
    resource_type = 'reports'
    queryset = Reports.objects.all()
    serializer_class = ReportsSerializer

class ReportsPublicViewSet(PublicResourceViewSet):
    required_module = 'analytics'
    resource_type = 'reports'
    queryset = Reports.objects.all()
    serializer_class = ReportsSerializer

class TemplatesViewSet(AdminResourceViewSet):
    required_module = 'notifications'
    resource_type = 'templates'
    queryset = Templates.objects.all()
    serializer_class = TemplatesSerializer

class TemplatesPublicViewSet(PublicResourceViewSet):
    required_module = 'notifications'
    resource_type = 'templates'
    queryset = Templates.objects.all()
    serializer_class = TemplatesSerializer

class NotificationSubscriptionsViewSet(AdminResourceViewSet):
    required_module = 'notifications'
    resource_type = 'subscriptions'
    queryset = NotificationSubscriptions.objects.all()
    serializer_class = NotificationSubscriptionsSerializer

class NotificationSubscriptionsPublicViewSet(PublicResourceViewSet):
    required_module = 'notifications'
    resource_type = 'subscriptions'
    queryset = NotificationSubscriptions.objects.all()
    serializer_class = NotificationSubscriptionsSerializer

class AuthorsViewSet(AdminResourceViewSet):
    required_module = 'blog'
    resource_type = 'authors'
    queryset = Authors.objects.all()
    serializer_class = AuthorsSerializer

class AuthorsPublicViewSet(PublicResourceViewSet):
    required_module = 'blog'
    resource_type = 'authors'
    queryset = Authors.objects.all()
    serializer_class = AuthorsSerializer

class CategoriesViewSet(AdminResourceViewSet):
    required_module = 'blog'
    resource_type = 'categories'
    queryset = Categories.objects.all()
    serializer_class = CategoriesSerializer

class CategoriesPublicViewSet(PublicResourceViewSet):
    required_module = 'blog'
    resource_type = 'categories'
    queryset = Categories.objects.all()
    serializer_class = CategoriesSerializer

class TeamMembersViewSet(AdminResourceViewSet):
    required_module = 'team_management'
    resource_type = 'team-members'
    queryset = TeamMembers.objects.all()
    serializer_class = TeamMembersSerializer

class TeamMembersPublicViewSet(PublicResourceViewSet):
    required_module = 'team_management'
    resource_type = 'team-members'
    queryset = TeamMembers.objects.all()
    serializer_class = PublicTeamMembersSerializer

    def get_queryset(self):
        return super().get_queryset().exclude(operational_status="inactive")

class DepartmentsViewSet(AdminResourceViewSet):
    required_module = 'team_management'
    resource_type = 'departments'
    queryset = Departments.objects.all()
    serializer_class = DepartmentsSerializer

class DepartmentsPublicViewSet(PublicResourceViewSet):
    required_module = 'team_management'
    resource_type = 'departments'
    queryset = Departments.objects.all()
    serializer_class = DepartmentsSerializer

class JobPostingsViewSet(AdminResourceViewSet):
    required_module = 'team_management'
    resource_type = 'job-postings'
    queryset = JobPostings.objects.all()
    serializer_class = JobPostingsSerializer

class JobPostingsPublicViewSet(PublicResourceViewSet):
    required_module = 'team_management'
    resource_type = 'job-postings'
    queryset = JobPostings.objects.all()
    serializer_class = JobPostingsSerializer

    def get_queryset(self):
        today = timezone.localdate()
        return (
            super()
            .get_queryset()
            .filter(operational_status="open")
            .filter(models.Q(opens_at__isnull=True) | models.Q(opens_at__lte=today))
            .filter(models.Q(closes_at__isnull=True) | models.Q(closes_at__gte=today))
        )

class ServicesViewSet(AdminResourceViewSet):
    required_module = 'service_catalog'
    resource_type = 'services'
    queryset = Services.objects.all()
    serializer_class = ServicesSerializer

class ServicesPublicViewSet(PublicResourceViewSet):
    required_module = 'service_catalog'
    resource_type = 'services'
    queryset = Services.objects.all()
    serializer_class = PublicServicesSerializer

    def get_queryset(self):
        return super().get_queryset().exclude(operational_status="inactive")

class ServiceCategoriesViewSet(AdminResourceViewSet):
    required_module = 'service_catalog'
    resource_type = 'service-categories'
    queryset = ServiceCategories.objects.all()
    serializer_class = ServiceCategoriesSerializer

class ServiceCategoriesPublicViewSet(PublicResourceViewSet):
    required_module = 'service_catalog'
    resource_type = 'service-categories'
    queryset = ServiceCategories.objects.all()
    serializer_class = ServiceCategoriesSerializer

class ProductsViewSet(AdminResourceViewSet):
    required_module = 'product_catalog'
    resource_type = 'products'
    queryset = Products.objects.all()
    serializer_class = ProductsSerializer

class ProductsPublicViewSet(PublicResourceViewSet):
    required_module = 'product_catalog'
    resource_type = 'products'
    queryset = Products.objects.all()
    serializer_class = ProductsSerializer

class ProductCategoriesViewSet(AdminResourceViewSet):
    required_module = 'product_catalog'
    resource_type = 'product-categories'
    queryset = ProductCategories.objects.all()
    serializer_class = ProductCategoriesSerializer

class ProductCategoriesPublicViewSet(PublicResourceViewSet):
    required_module = 'product_catalog'
    resource_type = 'product-categories'
    queryset = ProductCategories.objects.all()
    serializer_class = ProductCategoriesSerializer

class VariantsViewSet(AdminResourceViewSet):
    required_module = 'product_catalog'
    resource_type = 'variants'
    queryset = Variants.objects.all()
    serializer_class = VariantsSerializer

class VariantsPublicViewSet(PublicResourceViewSet):
    required_module = 'product_catalog'
    resource_type = 'variants'
    queryset = Variants.objects.all()
    serializer_class = VariantsSerializer

class StockItemsViewSet(AdminResourceViewSet):
    required_module = 'inventory'
    resource_type = 'stock-items'
    queryset = StockItems.objects.all()
    serializer_class = StockItemsSerializer

class StockItemsPublicViewSet(PublicResourceViewSet):
    required_module = 'inventory'
    resource_type = 'stock-items'
    queryset = StockItems.objects.all()
    serializer_class = StockItemsSerializer

class SuppliersViewSet(AdminResourceViewSet):
    required_module = 'inventory'
    resource_type = 'suppliers'
    queryset = Suppliers.objects.all()
    serializer_class = SuppliersSerializer

class SuppliersPublicViewSet(PublicResourceViewSet):
    required_module = 'inventory'
    resource_type = 'suppliers'
    queryset = Suppliers.objects.all()
    serializer_class = SuppliersSerializer

class WarehousesViewSet(AdminResourceViewSet):
    required_module = 'inventory'
    resource_type = 'warehouses'
    queryset = Warehouses.objects.all()
    serializer_class = WarehousesSerializer

class WarehousesPublicViewSet(PublicResourceViewSet):
    required_module = 'inventory'
    resource_type = 'warehouses'
    queryset = Warehouses.objects.all()
    serializer_class = WarehousesSerializer

class OrdersViewSet(AdminResourceViewSet):
    required_module = 'orders'
    resource_type = 'orders'
    queryset = Orders.objects.all()
    serializer_class = OrdersSerializer

class OrdersPublicViewSet(PublicResourceViewSet):
    required_module = 'orders'
    resource_type = 'orders'
    queryset = Orders.objects.all()
    serializer_class = OrdersSerializer

class PaymentMethodsViewSet(AdminResourceViewSet):
    required_module = 'payments'
    resource_type = 'payment-methods'
    queryset = PaymentMethods.objects.all()
    serializer_class = PaymentMethodsSerializer

class PaymentMethodsPublicViewSet(PublicResourceViewSet):
    required_module = 'payments'
    resource_type = 'payment-methods'
    queryset = PaymentMethods.objects.all()
    serializer_class = PaymentMethodsSerializer

class PaymentRequestsViewSet(AdminResourceViewSet):
    required_module = 'payments'
    resource_type = 'payment-requests'
    queryset = PaymentRequests.objects.all()
    serializer_class = PaymentRequestsSerializer

class PaymentRequestsPublicViewSet(PublicResourceViewSet):
    required_module = 'payments'
    resource_type = 'payment-requests'
    queryset = PaymentRequests.objects.all()
    serializer_class = PaymentRequestsSerializer

class DeliveryZonesViewSet(AdminResourceViewSet):
    required_module = 'delivery'
    resource_type = 'delivery-zones'
    queryset = DeliveryZones.objects.all()
    serializer_class = DeliveryZonesSerializer

class DeliveryZonesPublicViewSet(PublicResourceViewSet):
    required_module = 'delivery'
    resource_type = 'delivery-zones'
    queryset = DeliveryZones.objects.all()
    serializer_class = DeliveryZonesSerializer

class DeliveriesViewSet(AdminResourceViewSet):
    required_module = 'delivery'
    resource_type = 'deliveries'
    queryset = Deliveries.objects.all()
    serializer_class = DeliveriesSerializer

class DeliveriesPublicViewSet(PublicResourceViewSet):
    required_module = 'delivery'
    resource_type = 'deliveries'
    queryset = Deliveries.objects.all()
    serializer_class = DeliveriesSerializer

class AvailabilityViewSet(AdminResourceViewSet):
    required_module = 'booking'
    resource_type = 'availability'
    queryset = Availability.objects.all()
    serializer_class = AvailabilitySerializer

class AvailabilityPublicViewSet(PublicResourceViewSet):
    required_module = 'booking'
    resource_type = 'availability'
    queryset = Availability.objects.all()
    serializer_class = AvailabilitySerializer

class AppointmentsViewSet(AdminResourceViewSet):
    required_module = 'booking'
    resource_type = 'appointments'
    queryset = Appointments.objects.all()
    serializer_class = AppointmentsSerializer

class AppointmentsPublicViewSet(PublicResourceViewSet):
    required_module = 'booking'
    resource_type = 'appointments'
    queryset = Appointments.objects.all()
    serializer_class = AppointmentsSerializer

class CustomersViewSet(AdminResourceViewSet):
    required_module = 'customer_management'
    resource_type = 'customers'
    queryset = Customers.objects.all()
    serializer_class = CustomersSerializer

class CustomersPublicViewSet(PublicResourceViewSet):
    required_module = 'customer_management'
    resource_type = 'customers'
    queryset = Customers.objects.all()
    serializer_class = CustomersSerializer

class ReviewsViewSet(AdminResourceViewSet):
    required_module = 'reviews'
    resource_type = 'reviews'
    queryset = Reviews.objects.all()
    serializer_class = ReviewsSerializer

class ReviewsPublicViewSet(PublicResourceViewSet):
    required_module = 'reviews'
    resource_type = 'reviews'
    queryset = Reviews.objects.all()
    serializer_class = ReviewsSerializer

    def get_queryset(self):
        return super().get_queryset().filter(operational_status="approved")

class OffersViewSet(AdminResourceViewSet):
    required_module = 'offers'
    resource_type = 'offers'
    queryset = Offers.objects.all()
    serializer_class = OffersSerializer

class OffersPublicViewSet(PublicResourceViewSet):
    required_module = 'offers'
    resource_type = 'offers'
    queryset = Offers.objects.all()
    serializer_class = OffersSerializer

class MembershipPlansViewSet(AdminResourceViewSet):
    required_module = 'membership'
    resource_type = 'plans'
    queryset = MembershipPlans.objects.all()
    serializer_class = MembershipPlansSerializer

class MembershipPlansPublicViewSet(PublicResourceViewSet):
    required_module = 'membership'
    resource_type = 'plans'
    queryset = MembershipPlans.objects.all()
    serializer_class = MembershipPlansSerializer

class MembershipsViewSet(AdminResourceViewSet):
    required_module = 'membership'
    resource_type = 'memberships'
    queryset = Memberships.objects.all()
    serializer_class = MembershipsSerializer

class MembershipsPublicViewSet(PublicResourceViewSet):
    required_module = 'membership'
    resource_type = 'memberships'
    queryset = Memberships.objects.all()
    serializer_class = MembershipsSerializer

class DocumentsViewSet(AdminResourceViewSet):
    required_module = 'document_management'
    resource_type = 'documents'
    queryset = Documents.objects.all()
    serializer_class = DocumentsSerializer

class DocumentsPublicViewSet(PublicResourceViewSet):
    required_module = 'document_management'
    resource_type = 'documents'
    queryset = Documents.objects.all()
    serializer_class = DocumentsSerializer

class SchoolNoticesViewSet(AdminResourceViewSet):
    required_module = "blog"
    resource_type = "notices"
    queryset = SchoolNotices.objects.prefetch_related("attachments")
    serializer_class = SchoolNoticesSerializer

class SchoolNoticesPublicViewSet(PublicResourceViewSet):
    required_module = "blog"
    resource_type = "notices"
    queryset = SchoolNotices.objects.prefetch_related("attachments")
    serializer_class = PublicSchoolNoticesSerializer

class SchoolPublicationsViewSet(AdminResourceViewSet):
    required_module = "document_management"
    resource_type = "publications"
    queryset = SchoolPublications.objects.select_related("file_media")
    serializer_class = SchoolPublicationsSerializer

class SchoolPublicationsPublicViewSet(PublicResourceViewSet):
    required_module = "document_management"
    resource_type = "publications"
    queryset = SchoolPublications.objects.select_related("file_media")
    serializer_class = PublicSchoolPublicationsSerializer

    def get_queryset(self):
        today = timezone.localdate()
        queryset = super().get_queryset().filter(
            file_media__status=MediaBlock.STATUS_ACTIVE,
            file_media__rights_status=MediaBlock.RIGHTS_CLEARED,
            file_media__metadata__kind="document",
        )
        return queryset.filter(
            models.Q(expires_at__isnull=True) | models.Q(expires_at__gte=today),
            models.Q(file_media__rights_expires_at__isnull=True)
            | models.Q(file_media__rights_expires_at__gte=today),
            models.Q(published_at__isnull=True)
            | models.Q(published_at__lte=timezone.now()),
        )

class PostsAdminResourceViewSet(AdminResourceViewSet):
    required_module = "blog"
    resource_type = "posts"
    queryset = Post.objects.select_related("featured_media")
    serializer_class = PostSerializer

class PostsPublicResourceViewSet(PublicResourceViewSet):
    required_module = "blog"
    resource_type = "posts"
    queryset = Post.objects.select_related("featured_media")
    serializer_class = PostSerializer

class AlbumsViewSet(AdminResourceViewSet):
    required_module = 'gallery'
    resource_type = 'albums'
    queryset = Albums.objects.all()
    serializer_class = AlbumsSerializer

class AlbumsPublicViewSet(PublicResourceViewSet):
    required_module = 'gallery'
    resource_type = 'albums'
    queryset = Albums.objects.all()
    serializer_class = AlbumsSerializer

class GalleryItemsViewSet(AdminResourceViewSet):
    required_module = 'gallery'
    resource_type = 'gallery-items'
    queryset = GalleryItems.objects.all()
    serializer_class = GalleryItemsSerializer

class GalleryItemsPublicViewSet(PublicResourceViewSet):
    required_module = 'gallery'
    resource_type = 'gallery-items'
    queryset = GalleryItems.objects.all()
    serializer_class = GalleryItemsSerializer

class ProjectsViewSet(AdminResourceViewSet):
    required_module = 'gallery'
    resource_type = 'projects'
    queryset = Projects.objects.all()
    serializer_class = ProjectsSerializer

class ProjectsPublicViewSet(PublicResourceViewSet):
    required_module = 'gallery'
    resource_type = 'projects'
    queryset = Projects.objects.all()
    serializer_class = ProjectsSerializer

class LocationsViewSet(AdminResourceViewSet):
    required_module = 'location_management'
    resource_type = 'locations'
    queryset = Locations.objects.all()
    serializer_class = LocationsSerializer

class LocationsPublicViewSet(PublicResourceViewSet):
    required_module = 'location_management'
    resource_type = 'locations'
    queryset = Locations.objects.all()
    serializer_class = LocationsSerializer

    def get_queryset(self):
        return super().get_queryset().exclude(operational_status="inactive")

class LeadsViewSet(AdminResourceViewSet):
    required_module = 'crm'
    resource_type = 'leads'
    queryset = Leads.objects.all()
    serializer_class = LeadsSerializer

class LeadsPublicViewSet(PublicResourceViewSet):
    required_module = 'crm'
    resource_type = 'leads'
    queryset = Leads.objects.all()
    serializer_class = LeadsSerializer

class PipelinesViewSet(AdminResourceViewSet):
    required_module = 'crm'
    resource_type = 'pipelines'
    queryset = Pipelines.objects.all()
    serializer_class = PipelinesSerializer

class PipelinesPublicViewSet(PublicResourceViewSet):
    required_module = 'crm'
    resource_type = 'pipelines'
    queryset = Pipelines.objects.all()
    serializer_class = PipelinesSerializer

class QuoteRequestsViewSet(AdminResourceViewSet):
    required_module = 'quotation'
    resource_type = 'quote-requests'
    queryset = QuoteRequests.objects.all()
    serializer_class = QuoteRequestsSerializer

class QuoteRequestsPublicViewSet(PublicResourceViewSet):
    required_module = 'quotation'
    resource_type = 'quote-requests'
    queryset = QuoteRequests.objects.all()
    serializer_class = QuoteRequestsSerializer

class QuotationsViewSet(AdminResourceViewSet):
    required_module = 'quotation'
    resource_type = 'quotations'
    queryset = Quotations.objects.all()
    serializer_class = QuotationsSerializer

class QuotationsPublicViewSet(PublicResourceViewSet):
    required_module = 'quotation'
    resource_type = 'quotations'
    queryset = Quotations.objects.all()
    serializer_class = QuotationsSerializer

class InvoicesViewSet(AdminResourceViewSet):
    required_module = 'invoice'
    resource_type = 'invoices'
    queryset = Invoices.objects.all()
    serializer_class = InvoicesSerializer

class InvoicesPublicViewSet(PublicResourceViewSet):
    required_module = 'invoice'
    resource_type = 'invoices'
    queryset = Invoices.objects.all()
    serializer_class = InvoicesSerializer

class SubscriptionPlansViewSet(AdminResourceViewSet):
    required_module = 'subscription'
    resource_type = 'plans'
    queryset = SubscriptionPlans.objects.all()
    serializer_class = SubscriptionPlansSerializer

class SubscriptionPlansPublicViewSet(PublicResourceViewSet):
    required_module = 'subscription'
    resource_type = 'plans'
    queryset = SubscriptionPlans.objects.all()
    serializer_class = SubscriptionPlansSerializer

class RecurringSubscriptionsViewSet(AdminResourceViewSet):
    required_module = 'subscription'
    resource_type = 'subscriptions'
    queryset = RecurringSubscriptions.objects.all()
    serializer_class = RecurringSubscriptionsSerializer

class RecurringSubscriptionsPublicViewSet(PublicResourceViewSet):
    required_module = 'subscription'
    resource_type = 'subscriptions'
    queryset = RecurringSubscriptions.objects.all()
    serializer_class = RecurringSubscriptionsSerializer

class EventsViewSet(AdminResourceViewSet):
    required_module = 'events'
    resource_type = 'events'
    queryset = Events.objects.all()
    serializer_class = EventsSerializer

class EventsPublicViewSet(PublicResourceViewSet):
    required_module = 'events'
    resource_type = 'events'
    queryset = Events.objects.all()
    serializer_class = EventsSerializer

class RegistrationsViewSet(AdminResourceViewSet):
    required_module = 'events'
    resource_type = 'registrations'
    queryset = Registrations.objects.all()
    serializer_class = RegistrationsSerializer

class RegistrationsPublicViewSet(PublicResourceViewSet):
    required_module = 'events'
    resource_type = 'registrations'
    queryset = Registrations.objects.all()
    serializer_class = RegistrationsSerializer

class FaqsViewSet(AdminResourceViewSet):
    required_module = 'faq'
    resource_type = 'faqs'
    queryset = Faqs.objects.all()
    serializer_class = FaqsSerializer

class FaqsPublicViewSet(PublicResourceViewSet):
    required_module = 'faq'
    resource_type = 'faqs'
    queryset = Faqs.objects.all()
    serializer_class = FaqsSerializer

class FaqCategoriesViewSet(AdminResourceViewSet):
    required_module = 'faq'
    resource_type = 'faq-categories'
    queryset = FaqCategories.objects.all()
    serializer_class = FaqCategoriesSerializer

class FaqCategoriesPublicViewSet(PublicResourceViewSet):
    required_module = 'faq'
    resource_type = 'faq-categories'
    queryset = FaqCategories.objects.all()
    serializer_class = FaqCategoriesSerializer

class PatientsViewSet(AdminResourceViewSet):
    required_module = 'patient_records'
    resource_type = 'patients'
    queryset = Patients.objects.all()
    serializer_class = PatientsSerializer

class PatientsPublicViewSet(PublicResourceViewSet):
    required_module = 'patient_records'
    resource_type = 'patients'
    queryset = Patients.objects.all()
    serializer_class = PatientsSerializer

class TreatmentsViewSet(AdminResourceViewSet):
    required_module = 'patient_records'
    resource_type = 'treatments'
    queryset = Treatments.objects.all()
    serializer_class = TreatmentsSerializer

class TreatmentsPublicViewSet(PublicResourceViewSet):
    required_module = 'patient_records'
    resource_type = 'treatments'
    queryset = Treatments.objects.all()
    serializer_class = TreatmentsSerializer

class RoomsViewSet(AdminResourceViewSet):
    required_module = 'room_management'
    resource_type = 'rooms'
    queryset = Rooms.objects.all()
    serializer_class = RoomsSerializer

class RoomsPublicViewSet(PublicResourceViewSet):
    required_module = 'room_management'
    resource_type = 'rooms'
    queryset = Rooms.objects.all()
    serializer_class = RoomsSerializer

class RoomTypesViewSet(AdminResourceViewSet):
    required_module = 'room_management'
    resource_type = 'room-types'
    queryset = RoomTypes.objects.all()
    serializer_class = RoomTypesSerializer

class RoomTypesPublicViewSet(PublicResourceViewSet):
    required_module = 'room_management'
    resource_type = 'room-types'
    queryset = RoomTypes.objects.all()
    serializer_class = RoomTypesSerializer

class ProgramsViewSet(AdminResourceViewSet):
    required_module = 'admissions'
    resource_type = 'programs'
    queryset = Programs.objects.select_related("featured_media").prefetch_related(
        "curriculum_stages__subjects"
    )
    serializer_class = ProgramsSerializer

class ProgramsPublicViewSet(PublicResourceViewSet):
    required_module = 'admissions'
    resource_type = 'programs'
    queryset = Programs.objects.select_related("featured_media").prefetch_related(
        "curriculum_stages__subjects"
    )
    serializer_class = PublicProgramsSerializer

    def get_queryset(self):
        return super().get_queryset().exclude(operational_status="inactive")

class ApplicationsViewSet(AdminResourceViewSet):
    required_module = 'admissions'
    resource_type = 'applications'
    queryset = Applications.objects.all()
    serializer_class = ApplicationsSerializer

class ApplicationsPublicViewSet(PublicResourceViewSet):
    required_module = 'admissions'
    resource_type = 'applications'
    queryset = Applications.objects.all()
    serializer_class = ApplicationsSerializer

    def create(self, request, *args, **kwargs):
        experience = getattr(request.tenant, "site_experience", None) or {}
        if experience.get("id") == "school":
            programme_label = str(request.data.get("program", "")).strip()
            if not programme_label:
                raise ValidationError({"program": "Choose a programme that is accepting applications."})

            programmes = Programs.objects.filter(
                status=Programs.STATUS_PUBLISHED,
                visibility=Programs.VISIBILITY_PUBLIC,
            ).exclude(operational_status="inactive").filter(
                models.Q(title__iexact=programme_label)
                | models.Q(name__iexact=programme_label)
            )
            today = timezone.localdate()
            is_accepting = any(
                (programme.application_start is not None or programme.application_end is not None)
                and not (programme.application_start and programme.application_start > today)
                and not (programme.application_end and programme.application_end < today)
                for programme in programmes.only("application_start", "application_end")
            )
            if not is_accepting:
                raise ValidationError({"program": "This programme is not currently accepting applications. Contact the school for intake information."})

        return super().create(request, *args, **kwargs)

class StudentsViewSet(AdminResourceViewSet):
    required_module = 'student_management'
    resource_type = 'students'
    queryset = Students.objects.all()
    serializer_class = StudentsSerializer

class StudentsPublicViewSet(PublicResourceViewSet):
    required_module = 'student_management'
    resource_type = 'students'
    queryset = Students.objects.all()
    serializer_class = StudentsSerializer

class ClassesViewSet(AdminResourceViewSet):
    required_module = 'student_management'
    resource_type = 'classes'
    queryset = Classes.objects.all()
    serializer_class = ClassesSerializer

class ClassesPublicViewSet(PublicResourceViewSet):
    required_module = 'student_management'
    resource_type = 'classes'
    queryset = Classes.objects.all()
    serializer_class = ClassesSerializer

class CasesViewSet(AdminResourceViewSet):
    required_module = 'case_management'
    resource_type = 'cases'
    queryset = Cases.objects.all()
    serializer_class = CasesSerializer

class CasesPublicViewSet(PublicResourceViewSet):
    required_module = 'case_management'
    resource_type = 'cases'
    queryset = Cases.objects.all()
    serializer_class = CasesSerializer

class MenuSectionsViewSet(AdminResourceViewSet):
    required_module = 'menu_management'
    resource_type = 'menu-sections'
    queryset = MenuSections.objects.all()
    serializer_class = MenuSectionsSerializer

class MenuSectionsPublicViewSet(PublicResourceViewSet):
    required_module = 'menu_management'
    resource_type = 'menu-sections'
    queryset = MenuSections.objects.all()
    serializer_class = MenuSectionsSerializer

class MenuItemsViewSet(AdminResourceViewSet):
    required_module = 'menu_management'
    resource_type = 'menu-items'
    queryset = MenuItems.objects.all()
    serializer_class = MenuItemsSerializer

class MenuItemsPublicViewSet(PublicResourceViewSet):
    required_module = 'menu_management'
    resource_type = 'menu-items'
    queryset = MenuItems.objects.all()
    serializer_class = MenuItemsSerializer

class PropertiesViewSet(AdminResourceViewSet):
    required_module = 'property_listings'
    resource_type = 'properties'
    queryset = Properties.objects.all()
    serializer_class = PropertiesSerializer

class PropertiesPublicViewSet(PublicResourceViewSet):
    required_module = 'property_listings'
    resource_type = 'properties'
    queryset = Properties.objects.all()
    serializer_class = PropertiesSerializer

class PropertyInquiriesViewSet(AdminResourceViewSet):
    required_module = 'property_listings'
    resource_type = 'property-inquiries'
    queryset = PropertyInquiries.objects.all()
    serializer_class = PropertyInquiriesSerializer

class PropertyInquiriesPublicViewSet(PublicResourceViewSet):
    required_module = 'property_listings'
    resource_type = 'property-inquiries'
    queryset = PropertyInquiries.objects.all()
    serializer_class = PropertyInquiriesSerializer

RESOURCE_VIEWSETS = {
    ('blog', 'posts'): (PostsAdminResourceViewSet, PostsPublicResourceViewSet),
    ('blog', 'notices'): (SchoolNoticesViewSet, SchoolNoticesPublicViewSet),
    ('settings', 'business-profile'): (BusinessProfileViewSet, BusinessProfilePublicViewSet),
    ('settings', 'social-links'): (SocialLinksViewSet, SocialLinksPublicViewSet),
    ('contact_management', 'forms'): (FormsViewSet, FormsPublicViewSet),
    ('contact_management', 'inquiries'): (InquiriesViewSet, InquiriesPublicViewSet),
    ('seo_management', 'seo-settings'): (SeoSettingsViewSet, SeoSettingsPublicViewSet),
    ('seo_management', 'redirects'): (RedirectsViewSet, RedirectsPublicViewSet),
    ('seo_management', 'schema'): (SchemaViewSet, SchemaPublicViewSet),
    ('analytics', 'events'): (AnalyticsEventsViewSet, AnalyticsEventsPublicViewSet),
    ('analytics', 'reports'): (ReportsViewSet, ReportsPublicViewSet),
    ('notifications', 'templates'): (TemplatesViewSet, TemplatesPublicViewSet),
    ('notifications', 'subscriptions'): (NotificationSubscriptionsViewSet, NotificationSubscriptionsPublicViewSet),
    ('blog', 'authors'): (AuthorsViewSet, AuthorsPublicViewSet),
    ('blog', 'categories'): (CategoriesViewSet, CategoriesPublicViewSet),
    ('team_management', 'team-members'): (TeamMembersViewSet, TeamMembersPublicViewSet),
    ('team_management', 'departments'): (DepartmentsViewSet, DepartmentsPublicViewSet),
    ('team_management', 'job-postings'): (JobPostingsViewSet, JobPostingsPublicViewSet),
    ('service_catalog', 'services'): (ServicesViewSet, ServicesPublicViewSet),
    ('service_catalog', 'service-categories'): (ServiceCategoriesViewSet, ServiceCategoriesPublicViewSet),
    ('product_catalog', 'products'): (ProductsViewSet, ProductsPublicViewSet),
    ('product_catalog', 'product-categories'): (ProductCategoriesViewSet, ProductCategoriesPublicViewSet),
    ('product_catalog', 'variants'): (VariantsViewSet, VariantsPublicViewSet),
    ('inventory', 'stock-items'): (StockItemsViewSet, StockItemsPublicViewSet),
    ('inventory', 'suppliers'): (SuppliersViewSet, SuppliersPublicViewSet),
    ('inventory', 'warehouses'): (WarehousesViewSet, WarehousesPublicViewSet),
    ('orders', 'orders'): (OrdersViewSet, OrdersPublicViewSet),
    ('payments', 'payment-methods'): (PaymentMethodsViewSet, PaymentMethodsPublicViewSet),
    ('payments', 'payment-requests'): (PaymentRequestsViewSet, PaymentRequestsPublicViewSet),
    ('delivery', 'delivery-zones'): (DeliveryZonesViewSet, DeliveryZonesPublicViewSet),
    ('delivery', 'deliveries'): (DeliveriesViewSet, DeliveriesPublicViewSet),
    ('booking', 'availability'): (AvailabilityViewSet, AvailabilityPublicViewSet),
    ('booking', 'appointments'): (AppointmentsViewSet, AppointmentsPublicViewSet),
    ('customer_management', 'customers'): (CustomersViewSet, CustomersPublicViewSet),
    ('reviews', 'reviews'): (ReviewsViewSet, ReviewsPublicViewSet),
    ('offers', 'offers'): (OffersViewSet, OffersPublicViewSet),
    ('membership', 'plans'): (MembershipPlansViewSet, MembershipPlansPublicViewSet),
    ('membership', 'memberships'): (MembershipsViewSet, MembershipsPublicViewSet),
    ('document_management', 'documents'): (DocumentsViewSet, DocumentsPublicViewSet),
    ('document_management', 'publications'): (SchoolPublicationsViewSet, SchoolPublicationsPublicViewSet),
    ('gallery', 'albums'): (AlbumsViewSet, AlbumsPublicViewSet),
    ('gallery', 'gallery-items'): (GalleryItemsViewSet, GalleryItemsPublicViewSet),
    ('gallery', 'projects'): (ProjectsViewSet, ProjectsPublicViewSet),
    ('location_management', 'locations'): (LocationsViewSet, LocationsPublicViewSet),
    ('crm', 'leads'): (LeadsViewSet, LeadsPublicViewSet),
    ('crm', 'pipelines'): (PipelinesViewSet, PipelinesPublicViewSet),
    ('quotation', 'quote-requests'): (QuoteRequestsViewSet, QuoteRequestsPublicViewSet),
    ('quotation', 'quotations'): (QuotationsViewSet, QuotationsPublicViewSet),
    ('invoice', 'invoices'): (InvoicesViewSet, InvoicesPublicViewSet),
    ('subscription', 'plans'): (SubscriptionPlansViewSet, SubscriptionPlansPublicViewSet),
    ('subscription', 'subscriptions'): (RecurringSubscriptionsViewSet, RecurringSubscriptionsPublicViewSet),
    ('events', 'events'): (EventsViewSet, EventsPublicViewSet),
    ('events', 'registrations'): (RegistrationsViewSet, RegistrationsPublicViewSet),
    ('faq', 'faqs'): (FaqsViewSet, FaqsPublicViewSet),
    ('faq', 'faq-categories'): (FaqCategoriesViewSet, FaqCategoriesPublicViewSet),
    ('patient_records', 'patients'): (PatientsViewSet, PatientsPublicViewSet),
    ('patient_records', 'treatments'): (TreatmentsViewSet, TreatmentsPublicViewSet),
    ('room_management', 'rooms'): (RoomsViewSet, RoomsPublicViewSet),
    ('room_management', 'room-types'): (RoomTypesViewSet, RoomTypesPublicViewSet),
    ('admissions', 'programs'): (ProgramsViewSet, ProgramsPublicViewSet),
    ('admissions', 'applications'): (ApplicationsViewSet, ApplicationsPublicViewSet),
    ('student_management', 'students'): (StudentsViewSet, StudentsPublicViewSet),
    ('student_management', 'classes'): (ClassesViewSet, ClassesPublicViewSet),
    ('case_management', 'cases'): (CasesViewSet, CasesPublicViewSet),
    ('menu_management', 'menu-sections'): (MenuSectionsViewSet, MenuSectionsPublicViewSet),
    ('menu_management', 'menu-items'): (MenuItemsViewSet, MenuItemsPublicViewSet),
    ('property_listings', 'properties'): (PropertiesViewSet, PropertiesPublicViewSet),
    ('property_listings', 'property-inquiries'): (PropertyInquiriesViewSet, PropertyInquiriesPublicViewSet),
}

def resource_viewsets(module_key, resource_type):
    return RESOURCE_VIEWSETS[(module_key, resource_type)]
