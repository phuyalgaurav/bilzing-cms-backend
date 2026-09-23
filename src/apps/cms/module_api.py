"""Stable resource contracts for tenant modules.

Every module resource is backed by a concrete tenant-scoped Django model. The
four original CMS resources are also described here so clients can discover the
complete API from one endpoint.
"""

from dataclasses import asdict, dataclass, replace

from apps.tenants.modules import MODULE_CATALOG


@dataclass(frozen=True)
class ModuleAPI:
    resources: tuple[str, ...]
    public_read: tuple[str, ...] = ()
    public_create: tuple[str, ...] = ()
    dedicated: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResourceField:
    key: str
    label: str
    type: str = "text"
    required: bool = False
    options: tuple[tuple[str, str], ...] = ()
    help_text: str = ""
    relation_endpoint: str = ""
    relation_label_field: str = ""


def _field(key, label=None, type="text", required=False, options=(), help_text=""):
    return ResourceField(key, label or key.replace("_", " ").title(), type, required, options, help_text)


_STATUS = _field("status", type="select", options=(("active", "Active"), ("inactive", "Inactive")))
_DESCRIPTION = _field("description", type="textarea")
_EMAIL = _field("email", type="email")
_PHONE = _field("phone", type="text")
_URL = _field("url", type="url")
_AMOUNT = _field("amount", type="number")
_PRICE = _field("price", type="number")
_NOTES = _field("notes", type="textarea")
_DATE = _field("date", type="date")

MEDIA_FIELD_NAMES = frozenset(
    {
        "avatar",
        "cover_image",
        "featured_image",
        "image",
        "logo",
        "og_image",
        "photo",
    }
)
MEDIA_LIST_FIELD_NAMES = frozenset({"gallery", "images"})
MEDIA_URL_FIELDS = frozenset({("GalleryItems", "url")})


def _workflow(*states):
    return tuple((state, state.replace("_", " ").title()) for state in states)


# Operational state is separate from the shared draft/published lifecycle.
# These are domain workflows, not one generic active/inactive dropdown.
RESOURCE_WORKFLOWS = {
    "inquiries": _workflow("new", "in_progress", "resolved", "closed"),
    "orders": _workflow("draft", "confirmed", "paid", "fulfilled", "cancelled"),
    "payment-requests": _workflow("pending", "paid", "failed", "refunded"),
    "deliveries": _workflow("pending", "dispatched", "delivered", "failed"),
    "appointments": _workflow("requested", "confirmed", "completed", "cancelled", "no_show"),
    "job-postings": _workflow("open", "paused", "closed", "filled"),
    "reviews": _workflow("pending", "approved", "rejected"),
    "memberships": _workflow("pending", "active", "suspended", "expired", "cancelled"),
    "leads": _workflow("new", "qualified", "proposal", "won", "lost"),
    "quote-requests": _workflow("new", "reviewing", "quoted", "closed"),
    "quotations": _workflow("draft", "sent", "accepted", "rejected", "expired"),
    "invoices": _workflow("draft", "sent", "paid", "overdue", "void"),
    "recurring-subscriptions": _workflow("pending", "active", "paused", "cancelled", "expired"),
    "registrations": _workflow("pending", "confirmed", "checked_in", "cancelled"),
    "applications": _workflow("submitted", "under_review", "accepted", "rejected", "enrolled"),
    "cases": _workflow("open", "in_progress", "resolved", "closed"),
    "property-inquiries": _workflow("new", "contacted", "viewing", "closed"),
    "stock-items": _workflow("in_stock", "low_stock", "out_of_stock", "discontinued"),
    "patients": _workflow("active", "inactive", "discharged"),
    "treatments": _workflow("planned", "in_progress", "completed", "cancelled"),
    "rooms": _workflow("available", "occupied", "maintenance", "unavailable"),
    "students": _workflow("applicant", "active", "graduated", "withdrawn"),
}


# Workflow transitions also maintain the domain timestamps that staff and
# customer-facing applications use for reporting and fulfilment. Existing
# timestamps are preserved when an action is retried.
RESOURCE_TRANSITION_TIMESTAMPS = {
    "inquiries": {"resolved": "resolved_at"},
    "orders": {"confirmed": "placed_at"},
    "payment-requests": {"paid": "paid_at"},
    "deliveries": {
        "dispatched": "dispatched_at",
        "delivered": "delivered_at",
    },
    "quotations": {"sent": "sent_at"},
    "invoices": {"paid": "paid_at"},
    "recurring-subscriptions": {"cancelled": "cancelled_at"},
    "registrations": {"checked_in": "checked_in_at"},
    "applications": {
        "submitted": "submitted_at",
        "accepted": "decision_at",
        "rejected": "decision_at",
    },
}


RESOURCE_FIELD_OVERRIDES = {
    "business-profile": (_field("tagline"), _DESCRIPTION, _EMAIL, _PHONE, _URL),
    "social-links": (_field("platform"), _URL, _field("handle")),
    "forms": (_field("name", required=True), _DESCRIPTION, _EMAIL, _STATUS),
    "inquiries": (_field("name", required=True), _EMAIL, _PHONE, _field("message", type="textarea"), _STATUS),
    "seo-settings": (_field("page"), _field("meta_title"), _field("meta_description", type="textarea"), _field("canonical_url", type="url")),
    "redirects": (_field("from_path", required=True), _field("to_path", required=True), _field("code", type="number")),
    "schema": (_field("schema_type"), _field("json_ld", type="json")),
    "analytics-events": (
        _field("event_name", required=True),
        _field("occurred_at", type="datetime"),
        _field("path"),
        _field("page_title"),
        _field("source"),
        _field("utm_source"),
        _field("utm_medium"),
        _field("utm_campaign"),
        _field("device_type"),
        _field("duration_ms", type="number"),
        _field("value", type="number"),
        _field("currency"),
        _field("metadata", type="json"),
    ),
    "reports": (_field("name", required=True), _DATE, _field("filters", type="json")),
    "templates": (_field("name", required=True), _field("subject"), _field("body", type="textarea"), _STATUS),
    "notification-subscriptions": (_EMAIL, _field("channel", type="select", options=(("email", "Email"), ("sms", "SMS"), ("push", "Push"))), _STATUS),
    "authors": (_field("name", required=True), _field("avatar_media", type="media"), _EMAIL, _URL, _DESCRIPTION),
    "categories": (_field("name", required=True), _DESCRIPTION),
    "team-members": (_field("name", required=True), _field("photo_media", type="media"), _EMAIL, _PHONE, _field("role"), _field("credentials", type="json"), _field("jurisdictions", type="json"), _field("languages", type="json"), _URL, _STATUS),
    "departments": (_field("name", required=True), _DESCRIPTION, _STATUS),
    "job-postings": (_field("location"), _DESCRIPTION, _DATE, _STATUS),
    "services": (_field("name", required=True), _DESCRIPTION, _field("preparation", type="textarea"), _field("scope", type="json"), _field("process", type="json"), _field("related_practitioners", type="json"), _PRICE, _field("duration", type="number"), _STATUS),
    "service-categories": (_field("name", required=True), _DESCRIPTION, _STATUS),
    "products": (_field("name", required=True), _DESCRIPTION, _PRICE, _field("sku"), _field("quantity", type="number"), _STATUS),
    "product-categories": (_field("name", required=True), _DESCRIPTION, _STATUS),
    "variants": (_field("name", required=True), _field("sku"), _PRICE, _field("attributes", type="json")),
    "stock-items": (_field("name", required=True), _field("sku"), _field("quantity", type="number"), _field("reorder_level", type="number")),
    "suppliers": (_field("name", required=True), _EMAIL, _PHONE, _URL, _STATUS),
    "warehouses": (_field("name", required=True), _field("address", type="textarea"), _PHONE, _STATUS),
    "orders": (_field("customer", required=True), _field("items", type="json"), _AMOUNT, _STATUS, _field("shipping_address", type="textarea")),
    "payment-methods": (_field("name", required=True), _field("provider"), _STATUS),
    "payment-requests": (_field("order_id"), _AMOUNT, _field("currency"), _STATUS),
    "delivery-zones": (_field("name", required=True), _field("countries", type="json"), _AMOUNT, _STATUS),
    "deliveries": (_field("order_id"), _field("address", type="textarea"), _DATE, _STATUS),
    "availability": (_DATE, _field("start_time"), _field("end_time"), _field("capacity", type="number"), _STATUS),
    "appointments": (_field("customer", required=True), _DATE, _field("start_time"), _field("service"), _STATUS, _NOTES),
    "customers": (_field("name", required=True), _EMAIL, _PHONE, _field("address", type="textarea"), _NOTES),
    "reviews": (_field("author", required=True), _field("rating", type="number"), _field("comment", type="textarea"), _STATUS),
    "offers": (_field("name", required=True), _field("media", type="media"), _DESCRIPTION, _field("discount", type="number"), _DATE, _STATUS),
    "membership-plans": (_field("name", required=True), _DESCRIPTION, _PRICE, _field("interval"), _STATUS),
    "memberships": (_field("customer", required=True), _field("plan"), _DATE, _STATUS),
    "documents": (_field("name", required=True), _URL, _field("file_type"), _DESCRIPTION),
    "albums": (_field("name", required=True), _field("cover_media", type="media"), _DESCRIPTION, _field("url", type="media")),
    "gallery-items": (_field("name", required=True), _field("url", type="media"), _field("alt_text"), _DESCRIPTION),
    "projects": (_field("name", required=True), _field("cover_media", type="media"), _DESCRIPTION, _URL, _STATUS),
    "locations": (
        _field("name", required=True),
        _field("media", type="media"),
        _field(
            "address",
            type="textarea",
            help_text="The full visitor-facing street address.",
        ),
        _field(
            "latitude",
            type="number",
            help_text="Optional precise map coordinate, from -90 to 90.",
        ),
        _field(
            "longitude",
            type="number",
            help_text="Optional precise map coordinate, from -180 to 180.",
        ),
        _PHONE,
        _field(
            "directions",
            type="textarea",
            help_text="Helpful landmarks or arrival instructions for visitors.",
        ),
        _field(
            "parking_info",
            label="Parking and access",
            type="textarea",
            help_text="Parking, entrance, accessibility, or public transport details.",
        ),
        _field("opening_hours", type="json"),
        _field("is_primary", label="Primary location", type="boolean"),
    ),
    "leads": (_field("name", required=True), _EMAIL, _PHONE, _field("company"), _STATUS, _NOTES),
    "pipelines": (_field("name", required=True), _field("stages", type="json"), _STATUS),
    "quote-requests": (_field("name", required=True), _EMAIL, _field("requirements", type="textarea"), _STATUS),
    "quotations": (_field("customer", required=True), _field("items", type="json"), _AMOUNT, _STATUS),
    "invoices": (_field("customer", required=True), _AMOUNT, _DATE, _STATUS, _field("due_date", type="date")),
    "subscription-plans": (_field("name", required=True), _DESCRIPTION, _PRICE, _field("interval"), _STATUS),
    "recurring-subscriptions": (_field("customer", required=True), _field("plan"), _DATE, _STATUS),
    "events": (_field("name", required=True), _field("media", type="media"), _DESCRIPTION, _DATE, _field("start_time"), _field("location"), _STATUS),
    "registrations": (_field("event", required=True), _field("attendee", required=True), _EMAIL, _STATUS),
    "faqs": (_field("question", required=True), _field("answer", type="textarea"), _STATUS),
    "faq-categories": (_field("name", required=True), _DESCRIPTION, _STATUS),
    "patients": (_field("name", required=True), _EMAIL, _PHONE, _field("date_of_birth", type="date"), _NOTES),
    "treatments": (_field("patient", required=True), _field("treatment", required=True), _DATE, _NOTES),
    "rooms": (_field("name", required=True), _field("media", type="media"), _field("room_type"), _field("capacity", type="number"), _STATUS),
    "room-types": (_field("name", required=True), _field("media", type="media"), _DESCRIPTION, _field("capacity", type="number")),
    "programs": (_field("name", required=True), _DESCRIPTION, _field("programme_type"), _field("award"), _field("duration_months", type="number"), _field("requirements", type="textarea"), _field("application_start", type="date"), _field("application_end", type="date"), _field("curriculum", type="json"), _PRICE, _STATUS),
    "applications": (_field("applicant", required=True), _field("program"), _EMAIL, _STATUS, _NOTES),
    "students": (_field("name", required=True), _EMAIL, _field("program"), _STATUS),
    "classes": (_field("name", required=True), _field("teacher"), _DATE, _STATUS),
    "cases": (_field("name", required=True), _field("client"), _STATUS, _NOTES),
    "menu-sections": (_field("name", required=True), _field("media", type="media"), _DESCRIPTION, _STATUS),
    "menu-items": (_field("name", required=True), _field("media", type="media"), _DESCRIPTION, _PRICE, _field("section"), _STATUS),
    "properties": (_field("name", required=True), _field("featured_media", type="media"), _DESCRIPTION, _PRICE, _field("address", type="textarea"), _STATUS),
    "property-inquiries": (_field("name", required=True), _EMAIL, _PHONE, _field("property"), _NOTES, _STATUS),
}


def _model_fields(model, excluded=()):
    """Convert concrete Django fields into the tenant-admin form contract."""
    from django.db import models

    from .resource_models import RESOURCE_MODELS

    model_resources = {resource_model: keys for keys, resource_model in RESOURCE_MODELS.items()}
    fields = []
    for field in model._meta.fields:
        if field.name in excluded:
            continue
        field_type = "text"
        help_text = field.help_text
        if isinstance(field, (models.ForeignKey, models.OneToOneField)):
            field_type = "relation"
            help_text = f"Select a {field.related_model._meta.verbose_name}."
        elif field.choices:
            field_type = "select"
        elif isinstance(field, models.FileField):
            field_type = "file"
        elif isinstance(field, models.JSONField):
            field_type = "media_list" if field.name in MEDIA_LIST_FIELD_NAMES else "json"
        elif isinstance(field, models.BooleanField):
            field_type = "boolean"
        elif isinstance(field, models.DateTimeField):
            field_type = "datetime"
        elif isinstance(field, models.DateField):
            field_type = "date"
        elif isinstance(field, models.TimeField):
            field_type = "time"
        elif isinstance(field, models.EmailField):
            field_type = "email"
        elif isinstance(field, models.URLField):
            field_type = (
                "media"
                if field.name in MEDIA_FIELD_NAMES
                or (model.__name__, field.name) in MEDIA_URL_FIELDS
                else "url"
            )
        elif isinstance(field, (models.DecimalField, models.IntegerField)):
            field_type = "number"
        elif isinstance(field, models.TextField):
            field_type = "textarea"
        relation_endpoint = ""
        relation_label_field = ""
        if field_type == "relation" and field.related_model in model_resources:
            related_module, related_resource = model_resources[field.related_model]
            relation_endpoint = (
                f"/api/v1/admin/{canonical_resource_path(related_module, related_resource)}/"
            )
            related_names = {
                related_field.name for related_field in field.related_model._meta.fields
            }
            relation_label_field = next(
                (
                    name
                    for name in ("name", "title", "email", "slug")
                    if name in related_names
                ),
                "id",
            )
        fields.append(
            ResourceField(
                key=field.name,
                label=field.verbose_name.replace("_", " ").title(),
                type=field_type,
                required=not field.blank and not field.null and not field.has_default(),
                options=tuple(field.choices or ()),
                help_text=help_text,
                relation_endpoint=relation_endpoint,
                relation_label_field=relation_label_field,
            )
        )
    return tuple(fields)


def resource_fields(module_key, resource_type):
    """Expose fields from the concrete model instead of a parallel schema."""
    contract = MODULE_APIS.get(module_key)
    if contract and resource_type not in contract.dedicated:
        from .resource_models import resource_model

        excluded = {
            "id", "title", "slug", "status", "visibility", "published_at",
            "sort_order", "created_at", "updated_at",
        }
        if (module_key, resource_type) == ("contact_management", "inquiries"):
            excluded.add("consent_at")
        fields = _model_fields(resource_model(module_key, resource_type), excluded)
        if (module_key, resource_type) == ("team_management", "team-members"):
            return (
                *(
                    replace(
                        field,
                        label="Clinic locations",
                        relation_endpoint="/api/v1/admin/locations/",
                        relation_label_field="name",
                        help_text="Link this clinician to published clinic locations. Private, draft, or inactive locations will not appear publicly.",
                    ) if field.key == "clinic_location_slugs" else field
                    for field in fields
                    if field.key not in {"photo", "photo_media"}
                ),
                _field(
                    "photo_media_id",
                    label="Portrait",
                    type="media",
                    help_text="Choose an approved portrait from the Media Library.",
                ),
            )
        if (module_key, resource_type) == ("admissions", "programs"):
            return (
                *(field for field in fields if field.key not in {"image", "featured_media", "curriculum"}),
                _field(
                    "featured_media_id",
                    label="Programme image",
                    type="media",
                    help_text="Choose an approved image from this tenant's Media Library.",
                ),
                _field(
                    "curriculum_stages",
                    label="Ordered curriculum",
                    type="ordered_curriculum",
                    help_text=(
                        "Edit years or semesters and their ordered subjects. "
                        "Saving replaces the complete curriculum; removed stages and subjects are deleted."
                    ),
                ),
            )
        if (module_key, resource_type) == ("blog", "notices"):
            return (
                *fields,
                _field(
                    "attachment_media_ids",
                    label="Approved attachments",
                    type="media_asset_list",
                    help_text="Select up to 20 active, rights-cleared images or documents from this tenant's Media Library.",
                ),
            )
        if (module_key, resource_type) == ("document_management", "publications"):
            return (
                *(field for field in fields if field.key != "file_media"),
                _field(
                    "file_media_id",
                    label="Publication file",
                    type="media",
                    required=False,
                    help_text="Choose a rights-cleared document from this tenant's Media Library; required before public publishing.",
                ),
            )
        if (module_key, resource_type) in {
            ("service_catalog", "services"),
            ("product_catalog", "products"),
        }:
            return (
                *(
                    replace(
                        field,
                        label="Related practitioners",
                        relation_endpoint="/api/v1/admin/team-members/",
                        relation_label_field="name",
                        help_text="Only published, active profiles appear on the public page.",
                    ) if (module_key, resource_type) == ("service_catalog", "services") and field.key == "related_practitioners" else field
                    for field in fields
                    if field.key not in {"image", "media"}
                ),
                _field(
                    "media_id",
                    label="Primary image",
                    type="media",
                    help_text="Choose a canonical Media Library image.",
                ),
            )
        if (module_key, resource_type) == ("gallery", "gallery-items"):
            return (
                *(
                    field
                    for field in fields
                    if field.key not in {"url", "media"}
                ),
                _field(
                    "media_id",
                    label="Image",
                    type="media",
                    help_text="Choose a canonical Media Library image.",
                ),
            )
        return fields
    path = canonical_resource_path(module_key, resource_type)
    fields = RESOURCE_FIELD_OVERRIDES.get(
        path, (_field("name", required=True), _DESCRIPTION, _STATUS)
    )
    # Publishing is a shared, first-class lifecycle on every resource.  Module
    # specific "status" fields are therefore a separate operational state.
    return tuple(
        replace(
            field,
            key="operational_status",
            label="Operational status",
            options=RESOURCE_WORKFLOWS.get(path, field.options),
        )
        if field.key == "status"
        else field
        for field in fields
    )


def resource_line_items(module_key, resource_type):
    """Describe real nested financial rows supported by resource serializers."""
    from .resource_models import InvoiceLines, OrderLines, QuotationLines

    configurations = {
        ("orders", "orders"): (OrderLines, "order", "Order lines"),
        ("quotation", "quotations"): (QuotationLines, "quotation", "Quotation lines"),
        ("invoice", "invoices"): (InvoiceLines, "invoice", "Invoice lines"),
    }
    configuration = configurations.get((module_key, resource_type))
    if not configuration:
        return None
    model, parent_field, label = configuration
    excluded = {"id", parent_field, "created_at", "updated_at"}
    return {
        "key": "line_items",
        "label": label,
        "fields": [asdict(field) for field in _model_fields(model, excluded)],
    }


def resource_support(module_key, resource_type):
    """Describe child records that are operated from a parent resource screen."""
    from .resource_models import AttendanceRecords, DocumentVersions, StockMovements

    configurations = {
        ("inventory", "stock-items"): (
            StockMovements, "stock_item", "Stock movements", "/api/v1/admin/stock-movements/"
        ),
        ("document_management", "documents"): (
            DocumentVersions, "document", "Document versions", "/api/v1/admin/document-versions/"
        ),
        ("student_management", "students"): (
            AttendanceRecords, "student", "Attendance", "/api/v1/admin/attendance-records/"
        ),
        ("student_management", "classes"): (
            AttendanceRecords, "class_record", "Attendance", "/api/v1/admin/attendance-records/"
        ),
    }
    configuration = configurations.get((module_key, resource_type))
    if not configuration:
        return None
    model, parent_field, label, endpoint = configuration
    excluded = {"id", parent_field, "created_at", "updated_at"}
    return {
        "label": label,
        "endpoint": endpoint,
        "parent_field": parent_field,
        "fields": [asdict(field) for field in _model_fields(model, excluded)],
    }


def resource_workflow(module_key, resource_type):
    path = canonical_resource_path(module_key, resource_type)
    return RESOURCE_WORKFLOWS.get(path, ())


def resource_transition_timestamp(module_key, resource_type, target):
    path = canonical_resource_path(module_key, resource_type)
    return RESOURCE_TRANSITION_TIMESTAMPS.get(path, {}).get(target)


MODULE_APIS = {
    "website_pages": ModuleAPI(
        ("pages", "navigations"),
        public_read=("pages", "navigations"),
        dedicated=("pages", "navigations"),
    ),
    "media_library": ModuleAPI(
        ("media",), public_read=("media",), dedicated=("media",)
    ),
    "user_management": ModuleAPI(("members",), dedicated=("members",)),
    "settings": ModuleAPI(
        ("business-profile", "social-links"),
        public_read=("business-profile", "social-links"),
    ),
    "contact_management": ModuleAPI(
        ("forms", "inquiries"),
        public_read=("forms",),
        public_create=("inquiries",),
    ),
    "seo_management": ModuleAPI(
        ("seo-settings", "redirects", "schema"),
        public_read=("seo-settings", "redirects", "schema"),
    ),
    "analytics": ModuleAPI(("events", "reports"), public_create=("events",)),
    "notifications": ModuleAPI(
        ("templates", "subscriptions"), public_create=("subscriptions",)
    ),
    "blog": ModuleAPI(
        ("posts", "authors", "categories", "notices"),
        public_read=("posts", "authors", "categories", "notices"),
        dedicated=("posts",),
    ),
    "team_management": ModuleAPI(
        ("team-members", "departments", "job-postings"),
        public_read=("team-members", "departments", "job-postings"),
    ),
    "service_catalog": ModuleAPI(
        ("services", "service-categories"),
        public_read=("services", "service-categories"),
    ),
    "product_catalog": ModuleAPI(
        ("products", "product-categories", "variants"),
        public_read=("products", "product-categories", "variants"),
    ),
    "inventory": ModuleAPI(("stock-items", "suppliers", "warehouses")),
    "orders": ModuleAPI(("orders",), public_create=("orders",)),
    "payments": ModuleAPI(
        ("payment-methods", "payment-requests"),
        public_read=("payment-methods",),
        public_create=("payment-requests",),
    ),
    "delivery": ModuleAPI(
        ("delivery-zones", "deliveries"), public_read=("delivery-zones",)
    ),
    "booking": ModuleAPI(
        ("availability", "appointments"),
        public_read=("availability",),
        public_create=("appointments",),
    ),
    "customer_management": ModuleAPI(("customers",)),
    "reviews": ModuleAPI(
        ("reviews",), public_read=("reviews",), public_create=("reviews",)
    ),
    "offers": ModuleAPI(("offers",), public_read=("offers",)),
    "membership": ModuleAPI(
        ("plans", "memberships"),
        public_read=("plans",),
        public_create=("memberships",),
    ),
    "document_management": ModuleAPI(
        ("documents", "publications"), public_read=("publications",)
    ),
    "gallery": ModuleAPI(
        ("albums", "gallery-items", "projects"),
        public_read=("albums", "gallery-items", "projects"),
    ),
    "location_management": ModuleAPI(("locations",), public_read=("locations",)),
    "crm": ModuleAPI(("leads", "pipelines"), public_create=("leads",)),
    "quotation": ModuleAPI(
        ("quote-requests", "quotations"), public_create=("quote-requests",)
    ),
    "invoice": ModuleAPI(("invoices",)),
    "subscription": ModuleAPI(
        ("plans", "subscriptions"),
        public_read=("plans",),
        public_create=("subscriptions",),
    ),
    "events": ModuleAPI(
        ("events", "registrations"),
        public_read=("events",),
        public_create=("registrations",),
    ),
    "faq": ModuleAPI(
        ("faqs", "faq-categories"), public_read=("faqs", "faq-categories")
    ),
    "patient_records": ModuleAPI(("patients", "treatments")),
    "room_management": ModuleAPI(
        ("rooms", "room-types"), public_read=("rooms", "room-types")
    ),
    "admissions": ModuleAPI(
        ("programs", "applications"),
        public_read=("programs",),
        public_create=("applications",),
    ),
    "student_management": ModuleAPI(("students", "classes")),
    "case_management": ModuleAPI(("cases",)),
    "menu_management": ModuleAPI(
        ("menu-sections", "menu-items"),
        public_read=("menu-sections", "menu-items"),
    ),
    "property_listings": ModuleAPI(
        ("properties", "property-inquiries"),
        public_read=("properties",),
        public_create=("property-inquiries",),
    ),
}

# Stable resource URLs for consumer and tenant-admin frontends.
CANONICAL_RESOURCE_PATH_OVERRIDES = {
    ("analytics", "events"): "analytics-events",
    ("membership", "plans"): "membership-plans",
    ("notifications", "subscriptions"): "notification-subscriptions",
    ("subscription", "plans"): "subscription-plans",
    ("subscription", "subscriptions"): "recurring-subscriptions",
}


def canonical_resource_path(module_key, resource_type):
    return CANONICAL_RESOURCE_PATH_OVERRIDES.get(
        (module_key, resource_type), resource_type
    )


CANONICAL_RESOURCE_PATHS = {
    canonical_resource_path(module_key, resource_type): (module_key, resource_type)
    for module_key, contract in MODULE_APIS.items()
    for resource_type in contract.resources
    if resource_type not in contract.dedicated
}


PUBLIC_CREATE_FIELDS = {
    ("contact_management", "inquiries"): {"name", "email", "phone", "message", "source", "reference_image", "consent"},
    ("analytics", "events"): {
        "client_event_id", "event_name", "occurred_at", "source", "metadata",
        "session_id", "path", "page_title", "landing_page", "referrer",
        "visitor_id", "utm_source", "utm_medium", "utm_campaign", "utm_content",
        "utm_term", "device_type", "duration_ms", "value", "currency",
    },
    ("notifications", "subscriptions"): {"email", "channel", "preferences"},
    ("orders", "orders"): {"customer", "items", "shipping_address"},
    ("payments", "payment-requests"): {"order_id", "amount", "currency"},
    ("booking", "appointments"): {"customer", "date", "start_time", "service", "notes"},
    ("reviews", "reviews"): {"author", "rating", "comment", "service"},
    ("membership", "memberships"): {"customer", "plan", "date"},
    ("crm", "leads"): {"name", "email", "phone", "company", "notes"},
    ("quotation", "quote-requests"): {"name", "email", "requirements"},
    ("subscription", "subscriptions"): {"customer", "plan", "date"},
    ("events", "registrations"): {"event", "attendee", "email"},
    ("admissions", "applications"): {"applicant", "program", "email", "notes"},
    ("property_listings", "property-inquiries"): {"name", "email", "phone", "property", "notes"},
}


PUBLIC_READ_HIDDEN_FIELDS = {
    ("document_management", "documents"): {"access_level"},
    ("contact_management", "forms"): {"recipient_email"},
    ("seo_management", "redirects"): {"hit_count"},
    ("team_management", "departments"): {"manager_email"},
    ("team_management", "job-postings"): {"application_email"},
    ("product_catalog", "products"): {"cost_price"},
    ("payments", "payment-methods"): {"configuration"},
    ("reviews", "reviews"): {"customer"},
    ("offers", "offers"): {"usage_count"},
}


def module_api_payload(module_key, *, public=False, request=None, tenant=None, experience=None):
    contract = MODULE_APIS[module_key]
    resources = []
    for resource in contract.resources:
        public_read = resource in contract.public_read
        public_create = resource in contract.public_create
        if public and tenant is not None:
            from apps.tenants.capabilities import public_resource_allowed

            public_read = public_resource_allowed(tenant, module_key, resource, "read")
            public_create = public_resource_allowed(tenant, module_key, resource, "create")
        if public and not (public_read or public_create):
            continue
        dedicated = resource in contract.dedicated
        dedicated_endpoint = (
            "/api/v1/admin/members/"
            if resource == "members"
            else f"/api/v1/{resource}/"
        )
        canonical_path = canonical_resource_path(module_key, resource)
        allowed_actions = []
        if request is not None and not dedicated:
            from .permissions import has_tenant_action

            allowed_actions = [
                action
                for action in (
                    "view", "create", "edit", "delete", "publish", "workflow",
                    "bulk", "import", "export",
                )
                if has_tenant_action(request, canonical_path, action)
            ]
        fields = resource_fields(module_key, resource)
        public_create_fields = PUBLIC_CREATE_FIELDS.get((module_key, resource), set())
        if public and (module_key, resource) == ("contact_management", "inquiries"):
            selected = experience if experience is not None else getattr(tenant, "site_experience", None)
            is_law = (selected or {}).get("id") == "law_firm"
            if is_law:
                fields = (*fields, _field(
                    "consent", label="I agree to be contacted about this consultation request",
                    type="boolean", required=True,
                    help_text="Sending a request does not create an attorney-client relationship.",
                ))
            else:
                public_create_fields = public_create_fields - {"consent"}
        if public:
            hidden_fields = PUBLIC_READ_HIDDEN_FIELDS.get(
                (module_key, resource), set()
            )
            fields = tuple(field for field in fields if field.key not in hidden_fields)
            if not public_read:
                fields = tuple(
                    field for field in fields if field.key in public_create_fields
                )
        resources.append(
            {
                "key": resource,
                "canonical_path": canonical_path,
                "admin_endpoint": (
                    dedicated_endpoint
                    if dedicated
                    else f"/api/v1/admin/{canonical_resource_path(module_key, resource)}/"
                ),
                "public_endpoint": (
                    dedicated_endpoint
                    if dedicated
                    else f"/api/v1/{canonical_resource_path(module_key, resource)}/"
                ),
                "public_read": public_read,
                "public_create": public_create,
                "fields": [asdict(field) for field in fields],
                "public_create_fields": sorted(public_create_fields),
                "line_items": (
                    None if public else resource_line_items(module_key, resource)
                ),
                "support": None if public else resource_support(module_key, resource),
                "workflow": [
                    {"value": value, "label": label}
                    for value, label in resource_workflow(module_key, resource)
                ],
                "actions": (
                    (["list", "retrieve"] if public_read else [])
                    + (["create"] if public_create else [])
                    if public
                    else ["publish", "unpublish", "archive"]
                    + [
                        f"set-{value}"
                        for value, _ in resource_workflow(module_key, resource)
                    ]
                ),
                "allowed_actions": allowed_actions,
            }
        )
    name, description = MODULE_CATALOG[module_key]
    return {
        "key": module_key,
        "name": name,
        "description": description,
        "resources": resources,
    }
