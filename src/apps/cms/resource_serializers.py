"""Explicit serializers for every concrete optional CMS resource."""

from django.utils import timezone
from django.db import router, transaction
from decimal import Decimal
import json
import re
from datetime import timedelta
from uuid import uuid4
from rest_framework import serializers

from .media import (
    media_public_approval_error,
    media_rights_error,
    public_media_dto,
)
from .models import MediaBlock

from .resource_models import (BusinessProfile, SocialLinks, Forms, Inquiries, SeoSettings, Redirects, Schema, AnalyticsEvents, Reports, Templates, NotificationSubscriptions, Authors, Categories, TeamMembers, Departments, JobPostings, Services, ServiceCategories, Products, ProductCategories, Variants, StockItems, Suppliers, Warehouses, Orders, PaymentMethods, PaymentRequests, DeliveryZones, Deliveries, Availability, Appointments, Customers, Reviews, Offers, MembershipPlans, Memberships, Documents, SchoolNotices, SchoolPublications, Albums, GalleryItems, Projects, Locations, Leads, Pipelines, QuoteRequests, Quotations, Invoices, SubscriptionPlans, RecurringSubscriptions, Events, Registrations, Faqs, FaqCategories, Patients, Treatments, Rooms, RoomTypes, Programs, Applications, Students, Classes, Cases, MenuSections, MenuItems, Properties, PropertyInquiries)
from .resource_models import (
    AttendanceRecords,
    DocumentVersions,
    InvoiceLines,
    OrderLines,
    QuotationLines,
    StockMovements,
    ProgramCurriculumStage,
    ProgramCurriculumSubject,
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
    consent = serializers.BooleanField(write_only=True, required=False)

    class Meta:
        model = Inquiries
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at", "consent_at")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        request = self.context.get("request")
        tenant = getattr(request, "tenant", None)
        is_public_submission = request is not None and request.method == "POST" and not request.user.is_authenticated
        selected = getattr(tenant, "site_draft_experience", None) if getattr(request, "site_preview", False) else getattr(tenant, "site_experience", None)
        is_law = (selected or {}).get("id") == "law_firm"
        if is_public_submission and is_law and attrs.get("consent") is not True:
            raise serializers.ValidationError({"consent": "Agree to be contacted about this request before sending it."})
        return attrs

    def create(self, validated_data):
        if validated_data.pop("consent", False):
            validated_data["consent_at"] = timezone.now()
        return super().create(validated_data)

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
    photo_media_id = serializers.SlugRelatedField(
        source="photo_media",
        slug_field="asset_id",
        queryset=MediaBlock.objects.filter(status=MediaBlock.STATUS_ACTIVE),
        allow_null=True,
        required=False,
    )
    photo_media = serializers.SerializerMethodField()
    credentials = serializers.ListField(child=serializers.CharField(max_length=255), max_length=30, required=False)
    jurisdictions = serializers.ListField(child=serializers.CharField(max_length=255), max_length=30, required=False)
    languages = serializers.ListField(child=serializers.CharField(max_length=100), max_length=30, required=False)
    specialties = serializers.ListField(child=serializers.CharField(max_length=160), max_length=30, required=False)
    clinic_location_slugs = serializers.ListField(child=serializers.SlugField(max_length=220), max_length=20, required=False)

    def validate_clinic_location_slugs(self, slugs):
        if len(slugs) != len(set(slugs)):
            raise serializers.ValidationError("Choose each clinic location only once.")
        found = set(Locations.objects.filter(slug__in=slugs).values_list("slug", flat=True))
        if found != set(slugs):
            raise serializers.ValidationError("Every clinic location must belong to this tenant.")
        return slugs

    def _clinic_experience(self):
        request = self.context.get("request")
        tenant = getattr(request, "tenant", None)
        if tenant is None:
            return False
        experience = tenant.site_draft_experience or tenant.site_experience or {}
        return isinstance(experience, dict) and experience.get("id") == "clinic"

    def get_photo_media(self, instance):
        return public_media_dto(instance.photo_media) if instance.photo_media else None

    def validate(self, attrs):
        attrs = super().validate(attrs)
        media = attrs.get("photo_media", getattr(self.instance, "photo_media", None))
        if media and (
            not isinstance(media.metadata, dict)
            or media.metadata.get("kind") != "image"
        ):
            raise serializers.ValidationError({"photo_media_id": "Choose an image asset."})
        if "photo_media" in attrs:
            attrs["photo"] = ""
        if media and attrs.get("status", getattr(self.instance, "status", None)) == TeamMembers.STATUS_PUBLISHED:
            error = (
                media_public_approval_error(media, allowed_kinds={"image"})
                if self._clinic_experience()
                else media_rights_error(media)
            )
            if error:
                raise serializers.ValidationError({"photo_media_id": error})
        return attrs

    class Meta:
        model = TeamMembers
        fields = "__all__"
        read_only_fields = ("id", "photo", "created_at", "updated_at")


class PublicTeamMembersSerializer(serializers.ModelSerializer):
    """Only approved profile copy and tenant-owned media leave the public API."""

    photo_media = serializers.SerializerMethodField()
    clinic_locations = serializers.SerializerMethodField()

    def _clinic_experience(self):
        request = self.context.get("request")
        tenant = getattr(request, "tenant", None)
        if tenant is None:
            return False
        experience = tenant.site_experience or {}
        return isinstance(experience, dict) and experience.get("id") == "clinic"

    def get_photo_media(self, instance):
        media = instance.photo_media
        if not media:
            return None
        if self._clinic_experience():
            if media_public_approval_error(media, allowed_kinds={"image"}):
                return None
        elif media_rights_error(media):
            return None
        return public_media_dto(media)

    def get_clinic_locations(self, instance):
        request = self.context.get("request")
        tenant = getattr(request, "tenant", None)
        if not self._clinic_experience() or tenant is None or not tenant.has_module("location_management"):
            return []
        slugs = instance.clinic_location_slugs
        if not isinstance(slugs, list):
            return []
        cache = self.context.setdefault("_public_clinic_locations", {})
        missing = [slug for slug in slugs if isinstance(slug, str) and slug not in cache]
        if missing:
            records = Locations.objects.select_related("media").filter(
                slug__in=missing,
                status=Locations.STATUS_PUBLISHED,
                visibility=Locations.VISIBILITY_PUBLIC,
            ).exclude(operational_status="inactive")
            for location in records:
                image = location.media
                approved_image = (
                    public_media_dto(image)
                    if image and not media_public_approval_error(image, allowed_kinds={"image"})
                    else None
                )
                cache[location.slug] = {
                    "slug": location.slug,
                    "name": location.name,
                    "address": location.address or "",
                    "phone": location.phone or "",
                    "directions": location.directions,
                    "parking_info": location.parking_info,
                    "opening_hours": location.opening_hours if isinstance(location.opening_hours, dict) else {},
                    "map_links": location.map_links,
                    "media": approved_image,
                }
            for slug in missing:
                cache.setdefault(slug, None)
        return [cache[slug] for slug in slugs if isinstance(slug, str) and cache.get(slug)]

    class Meta:
        model = TeamMembers
        fields = (
            "slug", "title", "name", "role", "bio", "credentials", "jurisdictions",
            "languages", "specialties", "clinic_locations", "photo_media", "url", "sort_order",
        )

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
    scope = serializers.ListField(child=serializers.CharField(max_length=1000), max_length=30, required=False)
    process = serializers.ListField(child=serializers.CharField(max_length=1000), max_length=30, required=False)
    related_practitioners = serializers.ListField(child=serializers.SlugField(max_length=220), max_length=20, required=False)

    def validate_related_practitioners(self, slugs):
        if len(slugs) != len(set(slugs)):
            raise serializers.ValidationError("Choose each practitioner only once.")
        found = set(TeamMembers.objects.filter(slug__in=slugs).values_list("slug", flat=True))
        if found != set(slugs):
            raise serializers.ValidationError("Every practitioner must belong to this tenant.")
        return slugs

    def _clinic_experience(self):
        request = self.context.get("request")
        tenant = getattr(request, "tenant", None)
        if tenant is None:
            return False
        experience = tenant.site_draft_experience or tenant.site_experience or {}
        return isinstance(experience, dict) and experience.get("id") == "clinic"

    def validate(self, attrs):
        attrs = super().validate(attrs)
        media = attrs.get("media", getattr(self.instance, "media", None))
        status = attrs.get("status", getattr(self.instance, "status", "draft"))
        if self._clinic_experience() and media and status == Services.STATUS_PUBLISHED:
            if error := media_public_approval_error(media, allowed_kinds={"image"}):
                raise serializers.ValidationError({"media_id": error})
        return attrs

    class Meta:
        model = Services
        fields = "__all__"
        read_only_fields = ("id", "image", "created_at", "updated_at")


class PublicServicesSerializer(serializers.ModelSerializer):
    """A service can link only to practitioner profiles currently public."""

    media = serializers.SerializerMethodField()
    related_practitioners = serializers.SerializerMethodField()

    def get_media(self, instance):
        media = instance.media
        if not media:
            return None
        request = self.context.get("request")
        tenant = getattr(request, "tenant", None)
        experience = getattr(tenant, "site_experience", None) if tenant else None
        if isinstance(experience, dict) and experience.get("id") == "clinic":
            return public_media_dto(media) if not media_public_approval_error(media, allowed_kinds={"image"}) else None
        return public_media_dto(media) if not media_rights_error(media) else None

    def get_related_practitioners(self, instance):
        slugs = instance.related_practitioners
        if not isinstance(slugs, list):
            return []
        approved = set(
            TeamMembers.objects.filter(
                slug__in=[slug for slug in slugs if isinstance(slug, str)],
                status=TeamMembers.STATUS_PUBLISHED,
                visibility=TeamMembers.VISIBILITY_PUBLIC,
            ).exclude(operational_status="inactive").values_list("slug", flat=True)
        )
        return [slug for slug in slugs if isinstance(slug, str) and slug in approved]

    class Meta:
        model = Services
        fields = (
            "slug", "title", "name", "description", "category", "scope", "process",
            "preparation", "related_practitioners", "media", "price",
            "duration", "duration_minutes", "sort_order",
        )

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


def _public_attachment_dto(media):
    """Return only download/display data; never publish private rights metadata."""
    dto = public_media_dto(media)
    return {
        key: dto[key]
        for key in ("id", "url", "kind", "mime_type", "bytes", "title", "alt", "credit")
    }


class SchoolNoticesSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    title = serializers.CharField(max_length=255, allow_blank=False)
    attachment_media_ids = serializers.ListField(
        child=serializers.UUIDField(),
        max_length=20,
        required=False,
        write_only=True,
    )
    attachments = serializers.SerializerMethodField()

    def get_attachments(self, instance):
        return [
            public_media_dto(media)
            for media in instance.attachments.all().order_by("title", "asset_id")
        ]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        attachment_ids = attrs.get("attachment_media_ids")
        using = (
            self.instance._state.db
            if self.instance is not None and self.instance._state.db
            else router.db_for_write(SchoolNotices)
        )
        if attachment_ids is None:
            attachments = list(self.instance.attachments.using(using).all()) if self.instance else []
        else:
            if len(attachment_ids) != len(set(attachment_ids)):
                raise serializers.ValidationError({"attachment_media_ids": "An asset may appear only once."})
            assets_by_id = {
                str(asset.asset_id): asset
                for asset in MediaBlock.objects.using(using).filter(
                    asset_id__in=attachment_ids,
                    status=MediaBlock.STATUS_ACTIVE,
                )
            }
            if len(assets_by_id) != len(attachment_ids):
                raise serializers.ValidationError(
                    {"attachment_media_ids": "Choose active media from this tenant's library."}
                )
            attachments = [assets_by_id[str(asset_id)] for asset_id in attachment_ids]
        status = attrs.get("status", getattr(self.instance, "status", SchoolNotices.STATUS_DRAFT))
        visibility = attrs.get(
            "visibility",
            getattr(self.instance, "visibility", SchoolNotices.VISIBILITY_PRIVATE),
        )
        expires_at = attrs.get("expires_at", getattr(self.instance, "expires_at", None))
        if (
            status == SchoolNotices.STATUS_PUBLISHED
            and visibility == SchoolNotices.VISIBILITY_PUBLIC
            and expires_at is not None
            and expires_at < timezone.localdate()
        ):
            raise serializers.ValidationError({"expires_at": "An expired notice cannot be published."})
        if status == SchoolNotices.STATUS_PUBLISHED and visibility == SchoolNotices.VISIBILITY_PUBLIC:
            body = attrs.get("body", getattr(self.instance, "body", ""))
            if not isinstance(body, str) or not body.strip():
                raise serializers.ValidationError({"body": "Add the notice text before publishing."})
            for media in attachments:
                if error := media_public_approval_error(
                    media, allowed_kinds={"document", "image"}
                ):
                    raise serializers.ValidationError({"attachment_media_ids": error})
        return attrs

    @staticmethod
    def _set_attachments(instance, attachment_ids, using):
        if attachment_ids is None:
            return
        assets = MediaBlock.objects.using(using).filter(
            asset_id__in=attachment_ids,
            status=MediaBlock.STATUS_ACTIVE,
        )
        instance.attachments.set(assets)

    def create(self, validated_data):
        attachment_ids = validated_data.pop("attachment_media_ids", None)
        using = router.db_for_write(SchoolNotices)
        with transaction.atomic(using=using):
            instance = super().create(validated_data)
            self._set_attachments(instance, attachment_ids, instance._state.db or using)
        return instance

    def update(self, instance, validated_data):
        attachment_ids = validated_data.pop("attachment_media_ids", None)
        using = instance._state.db or router.db_for_write(SchoolNotices, instance=instance)
        with transaction.atomic(using=using):
            instance = super().update(instance, validated_data)
            self._set_attachments(instance, attachment_ids, instance._state.db or using)
        return instance

    class Meta:
        model = SchoolNotices
        fields = (
            "id", "title", "slug", "status", "visibility", "published_at",
            "sort_order", "category", "locale", "summary", "body", "expires_at",
            "is_pinned", "pin_order", "attachment_media_ids", "attachments",
            "created_at", "updated_at",
        )
        read_only_fields = ("id", "attachments", "created_at", "updated_at")


class PublicSchoolNoticesSerializer(serializers.ModelSerializer):
    attachments = serializers.SerializerMethodField()

    def get_attachments(self, instance):
        return [
            _public_attachment_dto(media)
            for media in instance.attachments.all().order_by("title", "asset_id")
            if not media_public_approval_error(
                media, allowed_kinds={"document", "image"}
            )
        ]

    class Meta:
        model = SchoolNotices
        fields = (
            "slug", "title", "category", "locale", "summary", "body",
            "published_at", "expires_at", "is_pinned", "pin_order", "attachments",
        )


class SchoolPublicationsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    title = serializers.CharField(max_length=255, allow_blank=False)
    file_media_id = serializers.SlugRelatedField(
        source="file_media",
        slug_field="asset_id",
        queryset=MediaBlock.objects.filter(status=MediaBlock.STATUS_ACTIVE),
        allow_null=True,
        required=False,
    )
    file_media = serializers.SerializerMethodField()

    def get_file_media(self, instance):
        media = instance.file_media
        if not media:
            return None
        request = self.context.get("request")
        if request is not None and request.user.is_authenticated:
            return public_media_dto(media)
        if media_public_approval_error(media, allowed_kinds={"document"}):
            return None
        return _public_attachment_dto(media)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        media = attrs.get("file_media", getattr(self.instance, "file_media", None))
        status = attrs.get(
            "status", getattr(self.instance, "status", SchoolPublications.STATUS_DRAFT)
        )
        visibility = attrs.get(
            "visibility",
            getattr(self.instance, "visibility", SchoolPublications.VISIBILITY_PRIVATE),
        )
        expires_at = attrs.get("expires_at", getattr(self.instance, "expires_at", None))
        publicly_published = (
            status == SchoolPublications.STATUS_PUBLISHED
            and visibility == SchoolPublications.VISIBILITY_PUBLIC
        )
        if publicly_published and media is None:
            raise serializers.ValidationError({"file_media_id": "Choose a publication file before publishing."})
        metadata = media.metadata if media and isinstance(media.metadata, dict) else {}
        if media and metadata.get("kind") != "document":
            raise serializers.ValidationError({"file_media_id": "Choose a document from the Media Library."})
        if (
            publicly_published
            and expires_at is not None
            and expires_at < timezone.localdate()
        ):
            raise serializers.ValidationError({"expires_at": "An expired publication cannot be published."})
        if publicly_published and media:
            if error := media_public_approval_error(media, allowed_kinds={"document"}):
                raise serializers.ValidationError({"file_media_id": error})
        return attrs

    class Meta:
        model = SchoolPublications
        fields = (
            "id", "title", "slug", "status", "visibility", "published_at",
            "sort_order", "category", "locale", "description", "expires_at",
            "file_media_id", "file_media", "created_at", "updated_at",
        )
        read_only_fields = ("id", "file_media", "created_at", "updated_at")


class PublicSchoolPublicationsSerializer(serializers.ModelSerializer):
    file_media_id = serializers.SerializerMethodField()
    file_media = serializers.SerializerMethodField()

    def _approved_media(self, instance):
        media = instance.file_media
        return media if not media_public_approval_error(media, allowed_kinds={"document"}) else None

    def get_file_media_id(self, instance):
        media = self._approved_media(instance)
        return str(media.asset_id) if media else None

    def get_file_media(self, instance):
        media = self._approved_media(instance)
        return _public_attachment_dto(media) if media else None

    class Meta:
        model = SchoolPublications
        fields = (
            "slug", "title", "category", "locale", "description", "published_at",
            "expires_at", "sort_order", "file_media_id", "file_media",
        )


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

class ProgramCurriculumSubjectInputSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False)
    display_order = serializers.IntegerField(read_only=True)

    class Meta:
        model = ProgramCurriculumSubject
        fields = (
            "id", "code", "title", "theory_hours", "practical_hours",
            "maximum_marks", "pass_marks", "display_order",
        )
        extra_kwargs = {"title": {"max_length": 255, "required": False}}

    def validate(self, attrs):
        attrs = super().validate(attrs)
        maximum = attrs.get("maximum_marks", getattr(self.instance, "maximum_marks", None))
        passing = attrs.get("pass_marks", getattr(self.instance, "pass_marks", None))
        if maximum is not None and passing is not None and passing > maximum:
            raise serializers.ValidationError({"pass_marks": "Pass marks cannot exceed maximum marks."})
        return attrs


class ProgramCurriculumStageInputSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False)
    subjects = ProgramCurriculumSubjectInputSerializer(many=True, required=False, max_length=120)
    display_order = serializers.IntegerField(read_only=True)

    class Meta:
        model = ProgramCurriculumStage
        fields = (
            "id", "title", "year_number", "semester_number", "display_order",
            "subjects",
        )
        extra_kwargs = {"title": {"max_length": 255, "required": False}}

    def validate(self, attrs):
        attrs = super().validate(attrs)
        subjects = attrs.get("subjects")
        subject_ids = [subject.get("id") for subject in subjects or () if subject.get("id")]
        if len(subject_ids) != len(set(subject_ids)):
            raise serializers.ValidationError({"subjects": "A subject may appear only once."})
        return attrs


class PublicProgramCurriculumSubjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProgramCurriculumSubject
        fields = (
            "code", "title", "theory_hours", "practical_hours",
            "maximum_marks", "pass_marks", "display_order",
        )


class PublicProgramCurriculumStageSerializer(serializers.ModelSerializer):
    subjects = PublicProgramCurriculumSubjectSerializer(many=True, read_only=True)

    class Meta:
        model = ProgramCurriculumStage
        fields = ("title", "year_number", "semester_number", "display_order", "subjects")


class ProgramsSerializer(ResourceSerializerMixin, serializers.ModelSerializer):
    featured_media_id = serializers.SlugRelatedField(
        source="featured_media",
        slug_field="asset_id",
        queryset=MediaBlock.objects.filter(status=MediaBlock.STATUS_ACTIVE),
        allow_null=True,
        required=False,
    )
    featured_media = serializers.SerializerMethodField()
    competencies = serializers.ListField(
        child=serializers.CharField(max_length=500), max_length=100, required=False
    )
    curriculum_stages = ProgramCurriculumStageInputSerializer(
        many=True, required=False, max_length=80
    )

    def get_featured_media(self, instance):
        media = instance.featured_media
        request = self.context.get("request")
        if media and request is not None and not request.user.is_authenticated and media_rights_error(media):
            return None
        return public_media_dto(media) if media else None

    def validate_curriculum_stages(self, stages):
        stage_ids = [stage.get("id") for stage in stages if stage.get("id")]
        if len(stage_ids) != len(set(stage_ids)):
            raise serializers.ValidationError("A curriculum stage may appear only once.")
        using = (
            self.instance._state.db
            if self.instance is not None and self.instance._state.db
            else router.db_for_write(ProgramCurriculumStage)
        )
        existing_stage_ids = set(
            self.instance.curriculum_stages.using(using).values_list("pk", flat=True)
        ) if self.instance is not None else set()
        if not set(stage_ids) <= existing_stage_ids:
            raise serializers.ValidationError("A stage ID must belong to this programme.")
        existing_stages = {
            stage.pk: stage
            for stage in self.instance.curriculum_stages.using(using).all()
        } if self.instance is not None else {}
        for stage in stages:
            stage_id = stage.get("id")
            existing_stage = existing_stages.get(stage_id)
            if existing_stage is None and not stage.get("title"):
                raise serializers.ValidationError(
                    "A new curriculum stage requires a title."
                )
            year_number = stage.get(
                "year_number",
                existing_stage.year_number if existing_stage is not None else None,
            )
            semester_number = stage.get(
                "semester_number",
                existing_stage.semester_number if existing_stage is not None else None,
            )
            if semester_number is not None and year_number is None:
                raise serializers.ValidationError(
                    {"curriculum_stages": "A semester must belong to a curriculum year."}
                )
            subject_ids = [
                subject.get("id")
                for subject in stage.get("subjects", ())
                if subject.get("id")
            ]
            if len(subject_ids) != len(set(subject_ids)):
                raise serializers.ValidationError("A subject may appear only once in a stage.")
            existing_subjects = {
                subject.pk: subject
                for subject in ProgramCurriculumSubject.objects.using(using).filter(
                    stage_id=stage_id,
                    stage__program=self.instance,
                )
            } if stage_id and self.instance is not None else {}
            if subject_ids:
                owned_subject_ids = set(
                    existing_subjects
                )
                if not set(subject_ids) <= owned_subject_ids:
                    raise serializers.ValidationError(
                        "A subject ID must belong to the supplied curriculum stage."
                    )
            for subject in stage.get("subjects", ()):
                subject_id = subject.get("id")
                existing_subject = existing_subjects.get(subject_id)
                if existing_subject is None and not subject.get("title"):
                    raise serializers.ValidationError(
                        "A new curriculum subject requires a title."
                    )
                maximum = subject.get(
                    "maximum_marks",
                    existing_subject.maximum_marks
                    if existing_subject is not None else None,
                )
                passing = subject.get(
                    "pass_marks",
                    existing_subject.pass_marks
                    if existing_subject is not None else None,
                )
                if maximum is not None and passing is not None and passing > maximum:
                    raise serializers.ValidationError({
                        "curriculum_stages": "Pass marks cannot exceed maximum marks."
                    })
        return stages

    def validate(self, attrs):
        attrs = super().validate(attrs)
        start = attrs.get("application_start", getattr(self.instance, "application_start", None))
        end = attrs.get("application_end", getattr(self.instance, "application_end", None))
        if start and end and end < start:
            raise serializers.ValidationError(
                {"application_end": "The application end date must be on or after its start date."}
            )
        media = attrs.get("featured_media", getattr(self.instance, "featured_media", None))
        if media and (
            not isinstance(media.metadata, dict)
            or media.metadata.get("kind") != "image"
        ):
            raise serializers.ValidationError({"featured_media_id": "Choose an image asset."})
        status = attrs.get("status", getattr(self.instance, "status", Programs.STATUS_DRAFT))
        if media and status == Programs.STATUS_PUBLISHED:
            if error := media_rights_error(media):
                raise serializers.ValidationError({"featured_media_id": error})
        if media:
            attrs["image"] = ""
        return attrs

    def _replace_curriculum(self, program, stage_values, using):
        existing_stages = {
            stage.pk: stage
            for stage in ProgramCurriculumStage.objects.using(using).filter(program=program)
        }
        retained_stage_ids = []
        for position, stage_data in enumerate(stage_values):
            values = dict(stage_data)
            subjects = values.pop("subjects", serializers.empty)
            stage_id = values.pop("id", None)
            stage = existing_stages.get(stage_id) if stage_id else None
            if stage_id and stage is None:
                raise serializers.ValidationError(
                    {"curriculum_stages": "A stage ID must belong to this programme."}
                )
            stage = stage or ProgramCurriculumStage(program=program)
            for field in ("title", "year_number", "semester_number"):
                if field in values:
                    setattr(stage, field, values[field])
            stage.display_order = position
            stage.save(using=using)
            retained_stage_ids.append(stage.pk)
            if subjects is not serializers.empty:
                self._replace_subjects(stage, subjects, using)
        ProgramCurriculumStage.objects.using(using).filter(program=program).exclude(
            pk__in=retained_stage_ids
        ).delete()

    @staticmethod
    def _replace_subjects(stage, subject_values, using):
        existing_subjects = {
            subject.pk: subject
            for subject in ProgramCurriculumSubject.objects.using(using).filter(stage=stage)
        }
        retained_subject_ids = []
        for position, subject_data in enumerate(subject_values):
            values = dict(subject_data)
            subject_id = values.pop("id", None)
            subject = existing_subjects.get(subject_id) if subject_id else None
            if subject_id and subject is None:
                raise serializers.ValidationError(
                    {"curriculum_stages": "A subject ID must belong to this stage."}
                )
            subject = subject or ProgramCurriculumSubject(stage=stage)
            for field in (
                "code", "title", "theory_hours", "practical_hours",
                "maximum_marks", "pass_marks",
            ):
                if field in values:
                    setattr(subject, field, values[field])
            subject.display_order = position
            subject.save(using=using)
            retained_subject_ids.append(subject.pk)
        ProgramCurriculumSubject.objects.using(using).filter(stage=stage).exclude(
            pk__in=retained_subject_ids
        ).delete()

    def create(self, validated_data):
        stage_values = validated_data.pop("curriculum_stages", serializers.empty)
        using = router.db_for_write(Programs)
        with transaction.atomic(using=using):
            program = super().create(validated_data)
            if stage_values is not serializers.empty:
                self._replace_curriculum(program, stage_values, program._state.db or using)
            return program

    def update(self, instance, validated_data):
        stage_values = validated_data.pop("curriculum_stages", serializers.empty)
        using = instance._state.db or router.db_for_write(Programs, instance=instance)
        with transaction.atomic(using=using):
            program = super().update(instance, validated_data)
            if stage_values is not serializers.empty:
                self._replace_curriculum(program, stage_values, program._state.db or using)
            return program

    class Meta:
        model = Programs
        fields = "__all__"
        read_only_fields = (
            "id", "image", "curriculum", "created_at", "updated_at",
        )


class PublicProgramsSerializer(serializers.ModelSerializer):
    featured_media_id = serializers.SerializerMethodField()
    featured_media = serializers.SerializerMethodField()
    competencies = serializers.SerializerMethodField()
    curriculum_stages = PublicProgramCurriculumStageSerializer(many=True, read_only=True)

    def get_featured_media_id(self, instance):
        media = instance.featured_media
        return str(media.asset_id) if media and not media_rights_error(media) else None

    def get_featured_media(self, instance):
        media = instance.featured_media
        return public_media_dto(media) if media and not media_rights_error(media) else None

    def get_competencies(self, instance):
        values = instance.competencies
        if not isinstance(values, list):
            return []
        return [
            value.strip()
            for value in values[:100]
            if isinstance(value, str) and value.strip()
        ]

    class Meta:
        model = Programs
        fields = (
            "slug", "title", "name", "description", "programme_type", "locale", "award",
            "duration_months", "requirements", "competencies", "application_start",
            "application_end", "price", "sort_order", "featured_media_id",
            "featured_media", "curriculum_stages",
        )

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
    ('blog', 'notices'): SchoolNoticesSerializer,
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
    ('document_management', 'publications'): SchoolPublicationsSerializer,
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
