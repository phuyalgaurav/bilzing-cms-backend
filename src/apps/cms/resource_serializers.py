"""Explicit serializers for every concrete optional CMS resource."""

from django.utils import timezone
from django.db import transaction
from decimal import Decimal
import json
import re
from datetime import timedelta
from uuid import uuid4
from rest_framework import serializers

from .media import media_rights_error, public_media_dto
from .models import MediaBlock

from .resource_models import (BusinessProfile, SocialLinks, Forms, Inquiries, SeoSettings, Redirects, Schema, AnalyticsEvents, Reports, Templates, NotificationSubscriptions, Authors, Categories, TeamMembers, Departments, JobPostings, Services, ServiceCategories, Products, ProductCategories, Variants, StockItems, Suppliers, Warehouses, Orders, PaymentMethods, PaymentRequests, DeliveryZones, Deliveries, Availability, Appointments, Customers, Reviews, Offers, MembershipPlans, Memberships, Documents, Albums, GalleryItems, Projects, Locations, Leads, Pipelines, QuoteRequests, Quotations, Invoices, SubscriptionPlans, RecurringSubscriptions, Events, Registrations, Faqs, FaqCategories, Patients, Treatments, Rooms, RoomTypes, Programs, Applications, Students, Classes, Cases, MenuSections, MenuItems, Properties, PropertyInquiries)
from .resource_models import (
    AttendanceRecords,
    DocumentVersions,
    InvoiceLines,
    OrderLines,
    QuotationLines,
    StockMovements,
)

class ResourceSerializerMixin:
    """Shared publishing and relation rules for concrete serializers."""

    automatic_references = {
        Orders: ("order_number", "ORD"),
        Invoices: ("invoice_number", "INV"),
        Registrations: ("ticket_code", "TKT"),
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request is not None and not request.user.is_authenticated:
            for key in ("slug", "status", "visibility", "published_at", "sort_order"):
                if key in self.fields:
                    self.fields[key].read_only = True

    def to_internal_value(self, incoming):
        payload = incoming.copy() if hasattr(incoming, "copy") else dict(incoming)
        if "name" in self.fields and not payload.get("name") and payload.get("title"):
            payload["name"] = payload["title"]
        # Multipart requests encode JSON and nested serializer values as text.
        # Decode only fields whose serializers expect structured data so file
        # uploads can be submitted with the rest of a concrete resource.
        for key, serializer_field in self.fields.items():
            value = payload.get(key)
            if not isinstance(value, str):
                continue
            model_field = None
            try:
                model_field = self.Meta.model._meta.get_field(key)
            except Exception:
                pass
            if isinstance(serializer_field, serializers.ListSerializer) or (
                model_field is not None
                and model_field.get_internal_type() == "JSONField"
            ):
                try:
                    payload[key] = json.loads(value)
                except (TypeError, ValueError):
                    pass
        return super().to_internal_value(payload)

    def validate(self, attrs):
        model = self.Meta.model
        if (
            self.instance is not None
            and "operational_status" in attrs
            and attrs["operational_status"]
            != getattr(self.instance, "operational_status", None)
        ):
            raise serializers.ValidationError(
                {
                    "operational_status": (
                        "Use the record workflow action to change this status."
                    )
                }
            )
        current_status = getattr(self.instance, "status", model.STATUS_DRAFT)
        status = attrs.get("status", current_status)
        attrs["visibility"] = (
            model.VISIBILITY_PUBLIC
            if status == model.STATUS_PUBLISHED
            else model.VISIBILITY_PRIVATE
        )
        if status == model.STATUS_PUBLISHED and not attrs.get(
            "published_at", getattr(self.instance, "published_at", None)
        ):
            attrs["published_at"] = timezone.now()
        elif status != model.STATUS_PUBLISHED:
            attrs["published_at"] = None
        return attrs

    def create(self, validated_data):
        reference = self.automatic_references.get(self.Meta.model)
        if reference:
            field_name, prefix = reference
            if not validated_data.get(field_name):
                validated_data[field_name] = f"{prefix}-{uuid4().hex[:12].upper()}"
        return super().create(validated_data)


class PrimaryMediaResourceSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    """Canonical single-image authoring with a read-only legacy URL."""

    media_id = serializers.SlugRelatedField(
        source="media",
        slug_field="asset_id",
        queryset=MediaBlock.objects.filter(status=MediaBlock.STATUS_ACTIVE),
        allow_null=True,
        required=False,
    )
    media = serializers.SerializerMethodField()

    def get_media(self, instance):
        media = instance.media
        request = self.context.get("request")
        if media and request is not None and not request.user.is_authenticated and media_rights_error(media):
            return None
        return public_media_dto(media) if media else None

    def validate(self, attrs):
        attrs = super().validate(attrs)
        media = attrs["media"] if "media" in attrs else getattr(self.instance, "media", None)
        if media and (
            not isinstance(media.metadata, dict)
            or media.metadata.get("kind") != "image"
        ):
            raise serializers.ValidationError({"media_id": "Choose an image asset."})
        if "media" in attrs:
            attrs["image"] = ""
        status = attrs.get("status", getattr(self.instance, "status", "draft"))
        if media and status == "published" and (error := media_rights_error(media)):
            raise serializers.ValidationError({"media_id": error})
        return attrs

class BusinessProfileSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = BusinessProfile
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class SocialLinksSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = SocialLinks
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class FormsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Forms
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class InquiriesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Inquiries
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class SeoSettingsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = SeoSettings
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class RedirectsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Redirects
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class SchemaSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Schema
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class AnalyticsEventsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
    EVENT_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
    SENSITIVE_KEYS = {"email", "phone", "password", "name", "address"}

    class Meta:
        model = AnalyticsEvents
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

    def _contains_sensitive_key(self, value):
        if isinstance(value, dict):
            return bool(
                self.SENSITIVE_KEYS & {str(key).casefold() for key in value}
            ) or any(self._contains_sensitive_key(item) for item in value.values())
        if isinstance(value, list):
            return any(self._contains_sensitive_key(item) for item in value)
        return False

    def validate(self, attrs):
        for key in ("visitor_id", "session_id", "client_event_id"):
            value = attrs.get(key, "")
            if value and not self.IDENTIFIER_PATTERN.fullmatch(value):
                raise serializers.ValidationError({key: "Use an opaque 8-128 character identifier."})
        event_name = attrs.get("event_name", "")
        if not self.EVENT_PATTERN.fullmatch(event_name):
            raise serializers.ValidationError({"event_name": "Use lowercase snake_case."})
        occurred_at = attrs.get("occurred_at") or timezone.now()
        now = timezone.now()
        if occurred_at > now + timedelta(minutes=5) or occurred_at < now - timedelta(days=90):
            raise serializers.ValidationError({"occurred_at": "Events must be within the last 90 days."})
        attrs["occurred_at"] = occurred_at
        metadata = attrs.get("metadata") or {}
        if not isinstance(metadata, dict):
            raise serializers.ValidationError({"metadata": "Metadata must be an object."})
        if self._contains_sensitive_key(metadata):
            raise serializers.ValidationError({"metadata": "Do not send personal contact fields in analytics metadata."})
        if len(json.dumps(metadata, separators=(",", ":"), default=str)) > 8192:
            raise serializers.ValidationError({"metadata": "Metadata must be 8 KB or smaller."})
        return attrs

class ReportsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Reports
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class TemplatesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Templates
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class NotificationSubscriptionsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = NotificationSubscriptions
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class AuthorsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Authors
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class CategoriesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Categories
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class TeamMembersSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = TeamMembers
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class DepartmentsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Departments
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class JobPostingsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = JobPostings
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class ServicesSerializer(PrimaryMediaResourceSerializer):
    class Meta:
        model = Services
        fields = "__all__"
        read_only_fields = ("id", "image", "created_at", "updated_at")

class ServiceCategoriesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = ServiceCategories
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class ProductsSerializer(PrimaryMediaResourceSerializer):
    class Meta:
        model = Products
        fields = "__all__"
        read_only_fields = ("id", "image", "created_at", "updated_at")

class ProductCategoriesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = ProductCategories
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class VariantsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Variants
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class StockItemsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = StockItems
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class SuppliersSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Suppliers
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class WarehousesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Warehouses
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class PaymentMethodsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = PaymentMethods
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class PaymentRequestsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = PaymentRequests
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class DeliveryZonesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = DeliveryZones
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class DeliveriesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Deliveries
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class AvailabilitySerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Availability
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class AppointmentsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Appointments
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class CustomersSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Customers
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class ReviewsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Reviews
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class OffersSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Offers
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class MembershipPlansSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = MembershipPlans
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class MembershipsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Memberships
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class DocumentsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Documents
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class AlbumsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Albums
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class GalleryItemsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    media_id = serializers.SlugRelatedField(
        source="media",
        slug_field="asset_id",
        queryset=MediaBlock.objects.filter(status=MediaBlock.STATUS_ACTIVE),
        allow_null=True,
        required=False,
    )
    media = serializers.SerializerMethodField()

    def get_media(self, instance):
        media = instance.media
        request = self.context.get("request")
        if media and request is not None and not request.user.is_authenticated and media_rights_error(media):
            return None
        return public_media_dto(media) if media else None

    def validate(self, attrs):
        attrs = super().validate(attrs)
        media = attrs["media"] if "media" in attrs else getattr(self.instance, "media", None)
        if media and (
            not isinstance(media.metadata, dict)
            or media.metadata.get("kind") != "image"
        ):
            raise serializers.ValidationError({"media_id": "Gallery media must be an image."})
        if "media" in attrs:
            attrs["url"] = None
        status = attrs.get("status", getattr(self.instance, "status", "draft"))
        if media and status == "published" and (error := media_rights_error(media)):
            raise serializers.ValidationError({"media_id": error})
        return attrs

    class Meta:
        model = GalleryItems
        fields = "__all__"
        read_only_fields = ("id", "url", "created_at", "updated_at")

class ProjectsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Projects
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class LocationsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    map_links = serializers.ReadOnlyField()
    directions_links = serializers.ReadOnlyField()

    def validate(self, attrs):
        attrs = super().validate(attrs)
        latitude = attrs.get("latitude", getattr(self.instance, "latitude", None))
        longitude = attrs.get("longitude", getattr(self.instance, "longitude", None))
        if (latitude is None) != (longitude is None):
            raise serializers.ValidationError(
                {
                    "latitude": "Enter both latitude and longitude, or leave both blank.",
                    "longitude": "Enter both latitude and longitude, or leave both blank.",
                }
            )
        return attrs

    class Meta:
        model = Locations
        fields = "__all__"
        read_only_fields = (
            "id",
            "created_at",
            "updated_at",
            "map_links",
            "directions_links",
        )

class LeadsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Leads
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class PipelinesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Pipelines
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class QuoteRequestsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = QuoteRequests
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class SubscriptionPlansSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlans
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class RecurringSubscriptionsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = RecurringSubscriptions
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class EventsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Events
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class RegistrationsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Registrations
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class FaqsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Faqs
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class FaqCategoriesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = FaqCategories
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class PatientsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Patients
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class TreatmentsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Treatments
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class RoomsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Rooms
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class RoomTypesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = RoomTypes
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class ProgramsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Programs
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class ApplicationsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Applications
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class StudentsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Students
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class ClassesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Classes
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class CasesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Cases
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class MenuSectionsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = MenuSections
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class MenuItemsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = MenuItems
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class PropertiesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Properties
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class PropertyInquiriesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = PropertyInquiries
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

RESOURCE_SERIALIZERS = {
    ('settings', 'business-profile'): BusinessProfileSerializer,
    ('settings', 'social-links'): SocialLinksSerializer,
    ('contact_management', 'forms'): FormsSerializer,
    ('contact_management', 'inquiries'): InquiriesSerializer,
    ('seo_management', 'seo-settings'): SeoSettingsSerializer,
    ('seo_management', 'redirects'): RedirectsSerializer,
    ('seo_management', 'schema'): SchemaSerializer,
    ('analytics', 'events'): AnalyticsEventsSerializer,
    ('analytics', 'reports'): ReportsSerializer,
    ('notifications', 'templates'): TemplatesSerializer,
    ('notifications', 'subscriptions'): NotificationSubscriptionsSerializer,
    ('blog', 'authors'): AuthorsSerializer,
    ('blog', 'categories'): CategoriesSerializer,
    ('team_management', 'team-members'): TeamMembersSerializer,
    ('team_management', 'departments'): DepartmentsSerializer,
    ('team_management', 'job-postings'): JobPostingsSerializer,
    ('service_catalog', 'services'): ServicesSerializer,
    ('service_catalog', 'service-categories'): ServiceCategoriesSerializer,
    ('product_catalog', 'products'): ProductsSerializer,
    ('product_catalog', 'product-categories'): ProductCategoriesSerializer,
    ('product_catalog', 'variants'): VariantsSerializer,
    ('inventory', 'stock-items'): StockItemsSerializer,
    ('inventory', 'suppliers'): SuppliersSerializer,
    ('inventory', 'warehouses'): WarehousesSerializer,
    ('payments', 'payment-methods'): PaymentMethodsSerializer,
    ('payments', 'payment-requests'): PaymentRequestsSerializer,
    ('delivery', 'delivery-zones'): DeliveryZonesSerializer,
    ('delivery', 'deliveries'): DeliveriesSerializer,
    ('booking', 'availability'): AvailabilitySerializer,
    ('booking', 'appointments'): AppointmentsSerializer,
    ('customer_management', 'customers'): CustomersSerializer,
    ('reviews', 'reviews'): ReviewsSerializer,
    ('offers', 'offers'): OffersSerializer,
    ('membership', 'plans'): MembershipPlansSerializer,
    ('membership', 'memberships'): MembershipsSerializer,
    ('document_management', 'documents'): DocumentsSerializer,
    ('gallery', 'albums'): AlbumsSerializer,
    ('gallery', 'gallery-items'): GalleryItemsSerializer,
    ('gallery', 'projects'): ProjectsSerializer,
    ('location_management', 'locations'): LocationsSerializer,
    ('crm', 'leads'): LeadsSerializer,
    ('crm', 'pipelines'): PipelinesSerializer,
    ('quotation', 'quote-requests'): QuoteRequestsSerializer,
    ('subscription', 'plans'): SubscriptionPlansSerializer,
    ('subscription', 'subscriptions'): RecurringSubscriptionsSerializer,
    ('events', 'events'): EventsSerializer,
    ('events', 'registrations'): RegistrationsSerializer,
    ('faq', 'faqs'): FaqsSerializer,
    ('faq', 'faq-categories'): FaqCategoriesSerializer,
    ('patient_records', 'patients'): PatientsSerializer,
    ('patient_records', 'treatments'): TreatmentsSerializer,
    ('room_management', 'rooms'): RoomsSerializer,
    ('room_management', 'room-types'): RoomTypesSerializer,
    ('admissions', 'programs'): ProgramsSerializer,
    ('admissions', 'applications'): ApplicationsSerializer,
    ('student_management', 'students'): StudentsSerializer,
    ('student_management', 'classes'): ClassesSerializer,
    ('case_management', 'cases'): CasesSerializer,
    ('menu_management', 'menu-sections'): MenuSectionsSerializer,
    ('menu_management', 'menu-items'): MenuItemsSerializer,
    ('property_listings', 'properties'): PropertiesSerializer,
    ('property_listings', 'property-inquiries'): PropertyInquiriesSerializer,
}

def resource_serializer(module_key, resource_type):
    return RESOURCE_SERIALIZERS[(module_key, resource_type)]


class OrderLinesSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderLines
        fields = ("id", "product", "variant", "description", "quantity", "unit_price", "tax_rate")
        read_only_fields = ("id",)


def _line_totals(lines, include_tax=True):
    subtotal = sum(
        (line["unit_price"] * line.get("quantity", 1) for line in lines), Decimal("0")
    )
    tax = sum(
        (
            line["unit_price"]
            * line.get("quantity", 1)
            * line.get("tax_rate", Decimal("0"))
            / Decimal("100")
            for line in lines
        ),
        Decimal("0"),
    ) if include_tax else Decimal("0")
    return subtotal, tax


def _public_order_items_subtotal(items):
    """Calculate the display total for a validated public order basket."""
    if not isinstance(items, list):
        return Decimal("0")
    subtotal = Decimal("0")
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            price = Decimal(str(item.get("price") or 0))
            quantity = max(1, int(item.get("quantity") or 1))
        except (ArithmeticError, TypeError, ValueError):
            continue
        subtotal += price * quantity
    return subtotal


class InvoiceLinesSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceLines
        fields = ("id", "description", "quantity", "unit_price", "tax_rate")
        read_only_fields = ("id",)


class QuotationLinesSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuotationLines
        fields = ("id", "description", "quantity", "unit_price")
        read_only_fields = ("id",)


class StockMovementsSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockMovements
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")
        validators = []

    def validate(self, attrs):
        stock_item = attrs.get("stock_item", getattr(self.instance, "stock_item", None))
        reason = attrs.get("reason", getattr(self.instance, "reason", ""))
        reference = attrs.get("reference", getattr(self.instance, "reference", ""))
        if reference and stock_item:
            existing = StockMovements.objects.filter(
                stock_item=stock_item,
                reason=reason,
                reference=reference,
            )
            if self.instance:
                existing = existing.exclude(pk=self.instance.pk)
            if existing.exists():
                raise serializers.ValidationError(
                    {"reference": "This stock movement has already been recorded."}
                )
        return attrs

    def _adjust_stock(self, stock_item, delta):
        next_quantity = (stock_item.quantity or Decimal("0")) + Decimal(delta)
        if next_quantity < 0:
            raise serializers.ValidationError(
                {"quantity_delta": "This movement would make stock negative."}
            )
        stock_item.quantity = next_quantity
        stock_item.save(update_fields=("quantity", "updated_at"))

    def create(self, validated_data):
        with transaction.atomic():
            stock_item = validated_data["stock_item"].__class__.objects.select_for_update().get(
                pk=validated_data["stock_item"].pk
            )
            validated_data["stock_item"] = stock_item
            movement = super().create(validated_data)
            self._adjust_stock(stock_item, movement.quantity_delta)
        return movement

    def update(self, instance, validated_data):
        with transaction.atomic():
            old_stock = instance.stock_item.__class__.objects.select_for_update().get(
                pk=instance.stock_item_id
            )
            self._adjust_stock(old_stock, -instance.quantity_delta)
            instance = super().update(instance, validated_data)
            new_stock = instance.stock_item.__class__.objects.select_for_update().get(
                pk=instance.stock_item_id
            )
            self._adjust_stock(new_stock, instance.quantity_delta)
        return instance


class DocumentVersionsSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentVersions
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")


class AttendanceRecordsSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttendanceRecords
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")


class OrdersSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    line_items = OrderLinesSerializer(many=True, required=False)

    class Meta:
        model = Orders
        fields = "__all__"

    def create(self, validated_data):
        lines = validated_data.pop("line_items", [])
        validated_data.setdefault("operational_status", "draft")
        if lines:
            subtotal, tax = _line_totals(lines)
            validated_data["subtotal"] = subtotal
            validated_data["tax_amount"] = tax
            validated_data["amount"] = subtotal + tax + validated_data.get("shipping_amount", Decimal("0"))
        elif "items" in validated_data:
            subtotal = _public_order_items_subtotal(validated_data["items"])
            validated_data["subtotal"] = subtotal
            validated_data["amount"] = subtotal + validated_data.get("shipping_amount", Decimal("0"))
        with transaction.atomic():
            order = super().create(validated_data)
            OrderLines.objects.bulk_create(
                [OrderLines(order=order, **line) for line in lines]
            )
        return order

    def update(self, instance, validated_data):
        lines = validated_data.pop("line_items", None)
        if lines is not None:
            subtotal, tax = _line_totals(lines)
            validated_data["subtotal"] = subtotal
            validated_data["tax_amount"] = tax
            validated_data["amount"] = (
                subtotal + tax + validated_data.get("shipping_amount", instance.shipping_amount)
            )
        elif "items" in validated_data:
            subtotal = _public_order_items_subtotal(validated_data["items"])
            validated_data["subtotal"] = subtotal
            validated_data["amount"] = (
                subtotal + validated_data.get("shipping_amount", instance.shipping_amount)
            )
        with transaction.atomic():
            instance = super().update(instance, validated_data)
            if lines is not None:
                instance.line_items.all().delete()
                OrderLines.objects.bulk_create(
                    [OrderLines(order=instance, **line) for line in lines]
                )
        return instance


class QuotationsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    line_items = QuotationLinesSerializer(many=True, required=False)

    class Meta:
        model = Quotations
        fields = "__all__"

    def create(self, validated_data):
        lines = validated_data.pop("line_items", [])
        if lines:
            subtotal, _ = _line_totals(lines, include_tax=False)
            validated_data["amount"] = subtotal
        with transaction.atomic():
            quotation = super().create(validated_data)
            QuotationLines.objects.bulk_create(
                [QuotationLines(quotation=quotation, **line) for line in lines]
            )
        return quotation

    def update(self, instance, validated_data):
        lines = validated_data.pop("line_items", None)
        if lines is not None:
            subtotal, _ = _line_totals(lines, include_tax=False)
            validated_data["amount"] = subtotal
        with transaction.atomic():
            instance = super().update(instance, validated_data)
            if lines is not None:
                instance.line_items.all().delete()
                QuotationLines.objects.bulk_create(
                    [QuotationLines(quotation=instance, **line) for line in lines]
                )
        return instance


class InvoicesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    line_items = InvoiceLinesSerializer(many=True, required=False)

    class Meta:
        model = Invoices
        fields = "__all__"

    def create(self, validated_data):
        lines = validated_data.pop("line_items", [])
        if lines:
            subtotal, tax = _line_totals(lines)
            validated_data["subtotal"] = subtotal
            validated_data["tax_amount"] = tax
            validated_data["amount"] = subtotal + tax
        with transaction.atomic():
            invoice = super().create(validated_data)
            InvoiceLines.objects.bulk_create(
                [InvoiceLines(invoice=invoice, **line) for line in lines]
            )
        return invoice

    def update(self, instance, validated_data):
        lines = validated_data.pop("line_items", None)
        if lines is not None:
            subtotal, tax = _line_totals(lines)
            validated_data["subtotal"] = subtotal
            validated_data["tax_amount"] = tax
            validated_data["amount"] = subtotal + tax
        with transaction.atomic():
            instance = super().update(instance, validated_data)
            if lines is not None:
                instance.line_items.all().delete()
                InvoiceLines.objects.bulk_create(
                    [InvoiceLines(invoice=instance, **line) for line in lines]
                )
        return instance


RESOURCE_SERIALIZERS.update(
    {
        ("orders", "orders"): OrdersSerializer,
        ("quotation", "quotations"): QuotationsSerializer,
        ("invoice", "invoices"): InvoicesSerializer,
    }
)
