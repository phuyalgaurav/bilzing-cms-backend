"""Explicit concrete models for optional CMS resources."""

from urllib.parse import urlencode

from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models

from .models import Post, ResourceTenantModel, TenantModel

class BusinessProfile(ResourceTenantModel):
    logo = models.URLField(blank=True)
    cover_image = models.URLField(blank=True)
    legal_name = models.CharField(max_length=255, blank=True)
    address = models.TextField(blank=True)
    timezone = models.CharField(max_length=64, default="UTC")
    currency = models.CharField(
        max_length=3,
        default="USD",
        choices=[
            ("USD", "USD"),
            ("NPR", "NPR"),
            ("INR", "INR"),
            ("EUR", "EUR"),
            ("GBP", "GBP"),
            ("AUD", "AUD"),
            ("CAD", "CAD"),
        ],
    )
    tagline = models.CharField(max_length=255, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    email = models.EmailField(max_length=254, blank=True, null=True)
    phone = models.CharField(max_length=255, blank=True, null=True)
    url = models.URLField(max_length=200, blank=True, null=True)

    class Meta:
        db_table = "cms_business_profile"
        verbose_name = "business profile"
        verbose_name_plural = "business profiles"


class SocialLinks(ResourceTenantModel):
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    platform = models.CharField(max_length=255, blank=True, null=True)
    url = models.URLField(max_length=200, blank=True, null=True)
    handle = models.CharField(max_length=255, blank=True, null=True)

    class Meta:
        db_table = "cms_social_links"
        verbose_name = "social links"
        verbose_name_plural = "social linkss"


class Forms(ResourceTenantModel):
    fields = models.JSONField(default=list, blank=True)
    success_message = models.TextField(blank=True)
    recipient_email = models.EmailField(blank=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    email = models.EmailField(max_length=254, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_forms"
        verbose_name = "forms"
        verbose_name_plural = "formss"


class Inquiries(ResourceTenantModel):
    customer = models.ForeignKey("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="inquiries")
    source = models.CharField(max_length=80, blank=True)
    assigned_to = models.EmailField(blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    name = models.CharField(max_length=255)
    email = models.EmailField(max_length=254, blank=True, null=True)
    phone = models.CharField(max_length=255, blank=True, null=True)
    message = models.TextField(blank=True, null=True)
    consent_at = models.DateTimeField(null=True, blank=True, editable=False)
    reference_image = models.ImageField(
        upload_to="inquiries/%Y/%m/",
        blank=True,
        help_text="Optional customer reference image for cake, design, or service enquiries.",
    )
    operational_status = models.CharField(max_length=255, choices=[('new', 'New'), ('in_progress', 'In Progress'), ('resolved', 'Resolved'), ('closed', 'Closed')], blank=True, null=True)

    class Meta:
        db_table = "cms_inquiries"
        verbose_name = "inquiries"
        verbose_name_plural = "inquiriess"


class SeoSettings(ResourceTenantModel):
    robots = models.CharField(max_length=120, default="index,follow")
    og_image = models.URLField(blank=True)
    sitemap_priority = models.DecimalField(max_digits=3, decimal_places=2, default=0.50)
    page = models.CharField(max_length=255, blank=True, null=True)
    meta_title = models.CharField(max_length=255, blank=True, null=True)
    meta_description = models.TextField(blank=True, null=True)
    canonical_url = models.URLField(max_length=200, blank=True, null=True)

    class Meta:
        db_table = "cms_seo_settings"
        verbose_name = "seo settings"
        verbose_name_plural = "seo settingss"


class Redirects(ResourceTenantModel):
    is_active = models.BooleanField(default=True)
    hit_count = models.PositiveIntegerField(default=0)
    from_path = models.CharField(max_length=255)
    to_path = models.CharField(max_length=255)
    code = models.PositiveSmallIntegerField(
        default=301,
        choices=[(301, "301 Permanent"), (302, "302 Temporary"), (307, "307 Temporary"), (308, "308 Permanent")],
    )

    class Meta:
        db_table = "cms_redirects"
        verbose_name = "redirects"
        verbose_name_plural = "redirectss"


class Schema(ResourceTenantModel):
    schema_type = models.CharField(max_length=255, blank=True, null=True)
    json_ld = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "cms_schema"
        verbose_name = "schema"
        verbose_name_plural = "schemas"


class AnalyticsEvents(ResourceTenantModel):
    client_event_id = models.CharField(max_length=128, blank=True, db_index=True)
    session_id = models.CharField(max_length=128, blank=True, db_index=True)
    path = models.CharField(max_length=500, blank=True)
    page_title = models.CharField(max_length=255, blank=True)
    landing_page = models.CharField(max_length=500, blank=True)
    referrer = models.CharField(max_length=1000, blank=True)
    visitor_id = models.CharField(max_length=128, blank=True, db_index=True)
    event_name = models.CharField(max_length=64, db_index=True)
    occurred_at = models.DateTimeField(blank=True, null=True, db_index=True)
    source = models.CharField(max_length=255, blank=True, null=True)
    utm_source = models.CharField(max_length=255, blank=True)
    utm_medium = models.CharField(max_length=255, blank=True)
    utm_campaign = models.CharField(max_length=255, blank=True)
    utm_content = models.CharField(max_length=255, blank=True)
    utm_term = models.CharField(max_length=255, blank=True)
    device_type = models.CharField(max_length=32, blank=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    value = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "cms_analytics_events"
        verbose_name = "analytics events"
        verbose_name_plural = "analytics events"
        indexes = [
            models.Index(fields=("occurred_at", "event_name"), name="cms_analytics_time_event"),
            models.Index(fields=("session_id", "occurred_at"), name="cms_analytics_session_time"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=("client_event_id",),
                condition=~models.Q(client_event_id=""),
                name="cms_analytics_client_event_unique",
            )
        ]


class Reports(ResourceTenantModel):
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    metrics = models.JSONField(default=dict, blank=True)
    name = models.CharField(max_length=255)
    date = models.DateField(blank=True, null=True)
    filters = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "cms_reports"
        verbose_name = "reports"
        verbose_name_plural = "reportss"


class Templates(ResourceTenantModel):
    channel = models.CharField(
        max_length=24,
        default="email",
        choices=[("email", "Email"), ("sms", "SMS"), ("push", "Push")],
    )
    variables = models.JSONField(default=list, blank=True)
    name = models.CharField(max_length=255)
    subject = models.CharField(max_length=255, blank=True, null=True)
    body = models.TextField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_templates"
        verbose_name = "templates"
        verbose_name_plural = "templatess"


class NotificationSubscriptions(ResourceTenantModel):
    verified_at = models.DateTimeField(null=True, blank=True)
    preferences = models.JSONField(default=dict, blank=True)
    email = models.EmailField(max_length=254, blank=True, null=True)
    channel = models.CharField(max_length=255, choices=[('email', 'Email'), ('sms', 'SMS'), ('push', 'Push')], blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_notification_subscriptions"
        verbose_name = "notification subscriptions"
        verbose_name_plural = "notification subscriptionss"


class Authors(ResourceTenantModel):
    bio = models.TextField(blank=True)
    avatar = models.URLField(blank=True)
    avatar_media = models.ForeignKey("cms.MediaBlock", null=True, blank=True, on_delete=models.PROTECT, related_name="author_avatars")
    name = models.CharField(max_length=255)
    email = models.EmailField(max_length=254, blank=True, null=True)
    url = models.URLField(max_length=200, blank=True, null=True)
    description = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "cms_authors"
        verbose_name = "authors"
        verbose_name_plural = "authorss"


class Categories(ResourceTenantModel):
    display_order = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "cms_categories"
        verbose_name = "categories"
        verbose_name_plural = "categoriess"


class TeamMembers(ResourceTenantModel):
    department = models.ForeignKey("cms.Departments", null=True, blank=True, on_delete=models.SET_NULL, related_name="members")
    bio = models.TextField(blank=True)
    credentials = models.JSONField(default=list, blank=True)
    jurisdictions = models.JSONField(default=list, blank=True)
    languages = models.JSONField(default=list, blank=True)
    specialties = models.JSONField(default=list, blank=True)
    clinic_location_slugs = models.JSONField(default=list, blank=True)
    photo = models.URLField(blank=True)
    photo_media = models.ForeignKey("cms.MediaBlock", null=True, blank=True, on_delete=models.PROTECT, related_name="team_member_photos")
    availability = models.JSONField(default=dict, blank=True)
    name = models.CharField(max_length=255)
    email = models.EmailField(max_length=254, blank=True, null=True)
    phone = models.CharField(max_length=255, blank=True, null=True)
    role = models.CharField(max_length=255, blank=True, null=True)
    url = models.URLField(max_length=200, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_team_members"
        verbose_name = "team members"
        verbose_name_plural = "team memberss"


class Departments(ResourceTenantModel):
    manager_email = models.EmailField(blank=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_departments"
        verbose_name = "departments"
        verbose_name_plural = "departmentss"


class JobPostings(ResourceTenantModel):
    position_title = models.CharField(
        max_length=255,
        verbose_name="Job title",
        help_text="The role applicants will see, for example Bakery Manager.",
    )
    image = models.URLField(
        blank=True,
        verbose_name="Job photo",
        help_text="Choose a bakery or team photo from the media library.",
    )
    department = models.ForeignKey(
        "cms.Departments",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="job_postings",
    )
    summary = models.TextField(blank=True)
    location = models.CharField(max_length=255, blank=True)
    employment_type = models.CharField(
        max_length=32,
        choices=[
            ("full_time", "Full time"),
            ("part_time", "Part time"),
            ("contract", "Contract"),
            ("temporary", "Temporary"),
            ("internship", "Internship"),
        ],
        default="full_time",
    )
    workplace_type = models.CharField(
        max_length=16,
        choices=[
            ("onsite", "On-site"),
            ("hybrid", "Hybrid"),
            ("remote", "Remote"),
        ],
        default="onsite",
    )
    responsibilities = models.JSONField(default=list, blank=True)
    requirements = models.JSONField(default=list, blank=True)
    compensation = models.CharField(max_length=255, blank=True)
    application_url = models.URLField(blank=True)
    application_email = models.EmailField(blank=True)
    application_instructions = models.TextField(blank=True)
    opens_at = models.DateField(null=True, blank=True)
    closes_at = models.DateField(null=True, blank=True)
    operational_status = models.CharField(
        max_length=16,
        choices=[
            ("open", "Open"),
            ("paused", "Paused"),
            ("closed", "Closed"),
            ("filled", "Filled"),
        ],
        default="open",
    )

    class Meta:
        db_table = "cms_job_postings"
        verbose_name = "job posting"
        verbose_name_plural = "job postings"


class Services(ResourceTenantModel):
    category = models.ForeignKey("cms.ServiceCategories", null=True, blank=True, on_delete=models.SET_NULL, related_name="services")
    preparation = models.TextField(blank=True, null=True)
    scope = models.JSONField(default=list, blank=True)
    process = models.JSONField(default=list, blank=True)
    related_practitioners = models.JSONField(default=list, blank=True)
    duration_minutes = models.PositiveIntegerField(null=True, blank=True)
    capacity = models.PositiveIntegerField(default=1, blank=True)
    image = models.URLField(blank=True)
    media = models.ForeignKey(
        "cms.MediaBlock",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="services",
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    duration = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_services"
        verbose_name = "services"
        verbose_name_plural = "servicess"


class ServiceCategories(ResourceTenantModel):
    display_order = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_service_categories"
        verbose_name = "service categories"
        verbose_name_plural = "service categoriess"


class Products(ResourceTenantModel):
    image = models.URLField(blank=True)
    media = models.ForeignKey(
        "cms.MediaBlock",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="products",
    )
    gallery = models.JSONField(default=list, blank=True)
    category = models.ForeignKey("cms.ProductCategories", null=True, blank=True, on_delete=models.SET_NULL, related_name="products")
    cost_price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    barcode = models.CharField(max_length=128, blank=True)
    track_inventory = models.BooleanField(default=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    sku = models.CharField(max_length=255, blank=True, null=True)
    quantity = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_products"
        verbose_name = "products"
        verbose_name_plural = "productss"


class ProductCategories(ResourceTenantModel):
    image = models.URLField(blank=True)
    display_order = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_product_categories"
        verbose_name = "product categories"
        verbose_name_plural = "product categoriess"


class Variants(ResourceTenantModel):
    product = models.ForeignKey("cms.Products", null=True, blank=True, on_delete=models.CASCADE, related_name="variants")
    stock_quantity = models.IntegerField(default=0)
    image = models.URLField(blank=True)
    name = models.CharField(max_length=255)
    sku = models.CharField(max_length=255, blank=True, null=True)
    price = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    attributes = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "cms_variants"
        verbose_name = "variants"
        verbose_name_plural = "variantss"


class StockItems(ResourceTenantModel):
    product = models.ForeignKey("cms.Products", null=True, blank=True, on_delete=models.SET_NULL, related_name="stock_items")
    variant = models.ForeignKey("cms.Variants", null=True, blank=True, on_delete=models.SET_NULL, related_name="stock_items")
    supplier = models.ForeignKey("cms.Suppliers", null=True, blank=True, on_delete=models.SET_NULL, related_name="stock_items")
    warehouse = models.ForeignKey("cms.Warehouses", null=True, blank=True, on_delete=models.SET_NULL, related_name="stock_items")
    name = models.CharField(max_length=255)
    sku = models.CharField(max_length=255, blank=True, null=True)
    quantity = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    reorder_level = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('in_stock', 'In Stock'), ('low_stock', 'Low Stock'), ('out_of_stock', 'Out Of Stock'), ('discontinued', 'Discontinued')], blank=True, null=True)

    class Meta:
        db_table = "cms_stock_items"
        verbose_name = "stock items"
        verbose_name_plural = "stock itemss"


class Suppliers(ResourceTenantModel):
    contact_name = models.CharField(max_length=255, blank=True)
    address = models.TextField(blank=True)
    name = models.CharField(max_length=255)
    email = models.EmailField(max_length=254, blank=True, null=True)
    phone = models.CharField(max_length=255, blank=True, null=True)
    url = models.URLField(max_length=200, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_suppliers"
        verbose_name = "suppliers"
        verbose_name_plural = "supplierss"


class Warehouses(ResourceTenantModel):
    code = models.CharField(max_length=32, blank=True)
    manager_email = models.EmailField(blank=True)
    name = models.CharField(max_length=255)
    address = models.TextField(blank=True, null=True)
    phone = models.CharField(max_length=255, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_warehouses"
        verbose_name = "warehouses"
        verbose_name_plural = "warehousess"


class Orders(ResourceTenantModel):
    customer_record = models.ForeignKey("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    order_number = models.CharField(max_length=64, unique=True, null=True, blank=True)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    shipping_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    placed_at = models.DateTimeField(null=True, blank=True)
    customer = models.CharField(max_length=255)
    items = models.JSONField(default=dict, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('draft', 'Draft'), ('confirmed', 'Confirmed'), ('paid', 'Paid'), ('fulfilled', 'Fulfilled'), ('cancelled', 'Cancelled')], blank=True, null=True)
    shipping_address = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "cms_orders"
        verbose_name = "orders"
        verbose_name_plural = "orderss"


class PaymentMethods(ResourceTenantModel):
    logo = models.URLField(blank=True)
    is_default = models.BooleanField(default=False)
    configuration = models.JSONField(default=dict, blank=True)
    name = models.CharField(max_length=255)
    provider = models.CharField(max_length=255, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_payment_methods"
        verbose_name = "payment methods"
        verbose_name_plural = "payment methodss"


class PaymentRequests(ResourceTenantModel):
    order_record = models.ForeignKey("cms.Orders", null=True, blank=True, on_delete=models.SET_NULL, related_name="payment_requests")
    payment_method = models.ForeignKey("cms.PaymentMethods", null=True, blank=True, on_delete=models.SET_NULL, related_name="payment_requests")
    reference = models.CharField(max_length=128, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    order_id = models.CharField(max_length=255, blank=True, null=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    currency = models.CharField(max_length=255, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('pending', 'Pending'), ('paid', 'Paid'), ('failed', 'Failed'), ('refunded', 'Refunded')], blank=True, null=True)

    class Meta:
        db_table = "cms_payment_requests"
        verbose_name = "payment requests"
        verbose_name_plural = "payment requestss"


class DeliveryZones(ResourceTenantModel):
    postal_codes = models.JSONField(default=list, blank=True)
    estimated_days = models.PositiveIntegerField(null=True, blank=True)
    name = models.CharField(max_length=255)
    countries = models.JSONField(default=dict, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_delivery_zones"
        verbose_name = "delivery zones"
        verbose_name_plural = "delivery zoness"


class Deliveries(ResourceTenantModel):
    order_record = models.ForeignKey("cms.Orders", null=True, blank=True, on_delete=models.SET_NULL, related_name="deliveries")
    zone = models.ForeignKey("cms.DeliveryZones", null=True, blank=True, on_delete=models.SET_NULL, related_name="deliveries")
    tracking_number = models.CharField(max_length=128, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    order_id = models.CharField(max_length=255, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    date = models.DateField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('pending', 'Pending'), ('dispatched', 'Dispatched'), ('delivered', 'Delivered'), ('failed', 'Failed')], blank=True, null=True)

    class Meta:
        db_table = "cms_deliveries"
        verbose_name = "deliveries"
        verbose_name_plural = "deliveriess"


class Availability(ResourceTenantModel):
    service = models.ForeignKey("cms.Services", null=True, blank=True, on_delete=models.CASCADE, related_name="availability_slots")
    staff_member = models.ForeignKey("cms.TeamMembers", null=True, blank=True, on_delete=models.SET_NULL, related_name="availability_slots")
    date = models.DateField(blank=True, null=True)
    start_time = models.CharField(max_length=255, blank=True, null=True)
    end_time = models.CharField(max_length=255, blank=True, null=True)
    capacity = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_availability"
        verbose_name = "availability"
        verbose_name_plural = "availabilitys"


class Appointments(ResourceTenantModel):
    customer_record = models.ForeignKey("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="appointments")
    service_record = models.ForeignKey("cms.Services", null=True, blank=True, on_delete=models.SET_NULL, related_name="appointments")
    staff_member = models.ForeignKey("cms.TeamMembers", null=True, blank=True, on_delete=models.SET_NULL, related_name="appointments")
    end_time = models.TimeField(null=True, blank=True)
    customer = models.CharField(max_length=255)
    date = models.DateField(blank=True, null=True)
    start_time = models.CharField(max_length=255, blank=True, null=True)
    service = models.CharField(max_length=255, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('requested', 'Requested'), ('confirmed', 'Confirmed'), ('completed', 'Completed'), ('cancelled', 'Cancelled'), ('no_show', 'No Show')], blank=True, null=True)
    notes = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "cms_appointments"
        verbose_name = "appointments"
        verbose_name_plural = "appointmentss"


class Customers(ResourceTenantModel):
    external_id = models.CharField(max_length=128, blank=True)
    tags = models.JSONField(default=list, blank=True)
    marketing_consent = models.BooleanField(default=False)
    name = models.CharField(max_length=255)
    email = models.EmailField(max_length=254, blank=True, null=True)
    phone = models.CharField(max_length=255, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    notes = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "cms_customers"
        verbose_name = "customers"
        verbose_name_plural = "customerss"


class Reviews(ResourceTenantModel):
    customer = models.ForeignKey("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="reviews")
    service = models.ForeignKey("cms.Services", null=True, blank=True, on_delete=models.SET_NULL, related_name="reviews")
    response = models.TextField(blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    author = models.CharField(max_length=255)
    rating = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    comment = models.TextField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('pending', 'Pending'), ('approved', 'Approved'), ('rejected', 'Rejected')], blank=True, null=True)

    class Meta:
        db_table = "cms_reviews"
        verbose_name = "reviews"
        verbose_name_plural = "reviewss"


class Offers(ResourceTenantModel):
    image = models.URLField(blank=True)
    media = models.ForeignKey("cms.MediaBlock", null=True, blank=True, on_delete=models.PROTECT, related_name="offers")
    code = models.CharField(max_length=64, blank=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    usage_limit = models.PositiveIntegerField(null=True, blank=True)
    usage_count = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    discount = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    date = models.DateField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_offers"
        verbose_name = "offers"
        verbose_name_plural = "offerss"


class MembershipPlans(ResourceTenantModel):
    image = models.URLField(blank=True)
    benefits = models.JSONField(default=list, blank=True)
    billing_interval = models.CharField(
        max_length=16,
        default="monthly",
        choices=[("daily", "Daily"), ("weekly", "Weekly"), ("monthly", "Monthly"), ("yearly", "Yearly")],
    )
    trial_days = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    interval = models.CharField(max_length=255, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_membership_plans"
        verbose_name = "membership plans"
        verbose_name_plural = "membership planss"


class Memberships(ResourceTenantModel):
    customer_record = models.ForeignKey("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="memberships")
    plan_record = models.ForeignKey("cms.MembershipPlans", null=True, blank=True, on_delete=models.SET_NULL, related_name="memberships")
    starts_at = models.DateField(null=True, blank=True)
    ends_at = models.DateField(null=True, blank=True)
    customer = models.CharField(max_length=255)
    plan = models.CharField(max_length=255, blank=True, null=True)
    date = models.DateField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('pending', 'Pending'), ('active', 'Active'), ('suspended', 'Suspended'), ('expired', 'Expired'), ('cancelled', 'Cancelled')], blank=True, null=True)

    class Meta:
        db_table = "cms_memberships"
        verbose_name = "memberships"
        verbose_name_plural = "membershipss"


class Documents(ResourceTenantModel):
    file = models.FileField(upload_to="documents/%Y/%m/", blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    access_level = models.CharField(
        max_length=24,
        default="private",
        choices=[("private", "Private"), ("team", "Team"), ("public", "Public")],
    )
    name = models.CharField(max_length=255)
    url = models.URLField(max_length=200, blank=True, null=True)
    file_type = models.CharField(max_length=255, blank=True, null=True)
    description = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "cms_documents"
        verbose_name = "documents"
        verbose_name_plural = "documentss"


class SchoolNotices(ResourceTenantModel):
    """A public, expiring school announcement, separate from internal posts."""

    category = models.CharField(max_length=64, blank=True)
    locale = models.CharField(
        max_length=12,
        default="en",
        validators=[
            RegexValidator(
                regex=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$",
                message="Use a BCP-47-like locale such as en, ne, or en-US.",
            )
        ],
    )
    summary = models.TextField(blank=True)
    body = models.TextField(blank=True)
    expires_at = models.DateField(null=True, blank=True)
    is_pinned = models.BooleanField(default=False)
    pin_order = models.PositiveSmallIntegerField(default=0)
    attachments = models.ManyToManyField(
        "cms.MediaBlock",
        blank=True,
        related_name="school_notice_attachments",
    )

    class Meta:
        db_table = "cms_school_notices"
        ordering = ("-is_pinned", "pin_order", "-published_at", "slug")
        verbose_name = "school notice"
        verbose_name_plural = "school notices"


class SchoolPublications(ResourceTenantModel):
    """A public catalogue entry whose downloadable file is a canonical media asset."""

    category = models.CharField(max_length=64, blank=True)
    locale = models.CharField(
        max_length=12,
        default="en",
        validators=[
            RegexValidator(
                regex=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$",
                message="Use a BCP-47-like locale such as en, ne, or en-US.",
            )
        ],
    )
    description = models.TextField(blank=True)
    expires_at = models.DateField(null=True, blank=True)
    file_media = models.ForeignKey(
        "cms.MediaBlock",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="school_publications",
    )

    class Meta:
        db_table = "cms_school_publications"
        ordering = ("sort_order", "-published_at", "slug")
        verbose_name = "school publication"
        verbose_name_plural = "school publications"


class Albums(ResourceTenantModel):
    cover_image = models.URLField(blank=True)
    cover_media = models.ForeignKey("cms.MediaBlock", null=True, blank=True, on_delete=models.PROTECT, related_name="cover_albums")
    display_order = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    url = models.URLField(max_length=200, blank=True, null=True)

    class Meta:
        db_table = "cms_albums"
        verbose_name = "albums"
        verbose_name_plural = "albumss"


class GalleryItems(ResourceTenantModel):
    album = models.ForeignKey("cms.Albums", null=True, blank=True, on_delete=models.SET_NULL, related_name="items")
    project = models.ForeignKey("cms.Projects", null=True, blank=True, on_delete=models.SET_NULL, related_name="gallery_items")
    media_type = models.CharField(
        max_length=16,
        default="image",
        choices=[("image", "Image"), ("video", "Video")],
    )
    name = models.CharField(max_length=255)
    url = models.URLField(max_length=200, blank=True, null=True)
    media = models.ForeignKey(
        "cms.MediaBlock",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="gallery_items",
    )
    alt_text = models.CharField(max_length=255, blank=True, null=True)
    description = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "cms_gallery_items"
        verbose_name = "gallery items"
        verbose_name_plural = "gallery itemss"


class Projects(ResourceTenantModel):
    cover_image = models.URLField(blank=True)
    cover_media = models.ForeignKey("cms.MediaBlock", null=True, blank=True, on_delete=models.PROTECT, related_name="cover_projects")
    client = models.CharField(max_length=255, blank=True)
    completed_on = models.DateField(null=True, blank=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    url = models.URLField(max_length=200, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_projects"
        verbose_name = "projects"
        verbose_name_plural = "projectss"


class Locations(ResourceTenantModel):
    image = models.URLField(blank=True)
    media = models.ForeignKey("cms.MediaBlock", null=True, blank=True, on_delete=models.PROTECT, related_name="locations")
    opening_hours = models.JSONField(default=dict, blank=True)
    is_primary = models.BooleanField(default=False)
    operational_status = models.CharField(
        max_length=16,
        choices=[("active", "Active"), ("inactive", "Inactive")],
        blank=True,
        null=True,
    )
    name = models.CharField(max_length=255)
    address = models.TextField(blank=True, null=True)
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        blank=True,
        null=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        blank=True,
        null=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    phone = models.CharField(max_length=255, blank=True, null=True)
    directions = models.TextField(blank=True)
    parking_info = models.TextField(blank=True)

    @property
    def map_destination(self):
        if self.latitude is not None and self.longitude is not None:
            return f"{self.latitude},{self.longitude}"
        return (self.address or "").strip()

    @property
    def map_links(self):
        destination = self.map_destination
        if not destination:
            return {}
        links = {
            "google": "https://www.google.com/maps/search/?"
            + urlencode({"api": "1", "query": destination}),
            "apple": "https://maps.apple.com/?"
            + urlencode({"q": destination}),
        }
        if self.latitude is not None and self.longitude is not None:
            links["openstreetmap"] = (
                "https://www.openstreetmap.org/"
                f"?mlat={self.latitude}&mlon={self.longitude}"
                f"#map=17/{self.latitude}/{self.longitude}"
            )
        else:
            links["openstreetmap"] = "https://www.openstreetmap.org/search?" + urlencode(
                {"query": destination}
            )
        return links

    @property
    def directions_links(self):
        destination = self.map_destination
        if not destination:
            return {}
        return {
            "google": "https://www.google.com/maps/dir/?"
            + urlencode({"api": "1", "destination": destination}),
            "apple": "https://maps.apple.com/?"
            + urlencode({"daddr": destination, "dirflg": "d"}),
        }

    class Meta:
        db_table = "cms_locations"
        verbose_name = "location"
        verbose_name_plural = "locations"


class Leads(ResourceTenantModel):
    pipeline = models.ForeignKey("cms.Pipelines", null=True, blank=True, on_delete=models.SET_NULL, related_name="leads")
    owner_email = models.EmailField(blank=True)
    next_follow_up_at = models.DateTimeField(null=True, blank=True)
    estimated_value = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    name = models.CharField(max_length=255)
    email = models.EmailField(max_length=254, blank=True, null=True)
    phone = models.CharField(max_length=255, blank=True, null=True)
    company = models.CharField(max_length=255, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('new', 'New'), ('qualified', 'Qualified'), ('proposal', 'Proposal'), ('won', 'Won'), ('lost', 'Lost')], blank=True, null=True)
    notes = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "cms_leads"
        verbose_name = "leads"
        verbose_name_plural = "leadss"


class Pipelines(ResourceTenantModel):
    is_default = models.BooleanField(default=False)
    name = models.CharField(max_length=255)
    stages = models.JSONField(default=dict, blank=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_pipelines"
        verbose_name = "pipelines"
        verbose_name_plural = "pipeliness"


class QuoteRequests(ResourceTenantModel):
    customer = models.ForeignKey("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="quote_requests")
    desired_by = models.DateField(null=True, blank=True)
    name = models.CharField(max_length=255)
    email = models.EmailField(max_length=254, blank=True, null=True)
    requirements = models.TextField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('new', 'New'), ('reviewing', 'Reviewing'), ('quoted', 'Quoted'), ('closed', 'Closed')], blank=True, null=True)

    class Meta:
        db_table = "cms_quote_requests"
        verbose_name = "quote requests"
        verbose_name_plural = "quote requestss"


class Quotations(ResourceTenantModel):
    customer_record = models.ForeignKey("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="quotations")
    quote_request = models.ForeignKey("cms.QuoteRequests", null=True, blank=True, on_delete=models.SET_NULL, related_name="quotations")
    valid_until = models.DateField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    customer = models.CharField(max_length=255)
    items = models.JSONField(default=dict, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('draft', 'Draft'), ('sent', 'Sent'), ('accepted', 'Accepted'), ('rejected', 'Rejected'), ('expired', 'Expired')], blank=True, null=True)

    class Meta:
        db_table = "cms_quotations"
        verbose_name = "quotations"
        verbose_name_plural = "quotationss"


class Invoices(ResourceTenantModel):
    customer_record = models.ForeignKey("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices")
    order = models.ForeignKey("cms.Orders", null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices")
    invoice_number = models.CharField(max_length=64, unique=True, null=True, blank=True)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    paid_at = models.DateTimeField(null=True, blank=True)
    customer = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    date = models.DateField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('draft', 'Draft'), ('sent', 'Sent'), ('paid', 'Paid'), ('overdue', 'Overdue'), ('void', 'Void')], blank=True, null=True)
    due_date = models.DateField(blank=True, null=True)

    class Meta:
        db_table = "cms_invoices"
        verbose_name = "invoices"
        verbose_name_plural = "invoicess"


class SubscriptionPlans(ResourceTenantModel):
    image = models.URLField(blank=True)
    features = models.JSONField(default=list, blank=True)
    billing_interval = models.CharField(
        max_length=16,
        default="monthly",
        choices=[("daily", "Daily"), ("weekly", "Weekly"), ("monthly", "Monthly"), ("yearly", "Yearly")],
    )
    trial_days = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    interval = models.CharField(max_length=255, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_subscription_plans"
        verbose_name = "subscription plans"
        verbose_name_plural = "subscription planss"


class RecurringSubscriptions(ResourceTenantModel):
    customer_record = models.ForeignKey("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="subscriptions")
    plan_record = models.ForeignKey("cms.SubscriptionPlans", null=True, blank=True, on_delete=models.SET_NULL, related_name="subscriptions")
    next_billing_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    customer = models.CharField(max_length=255)
    plan = models.CharField(max_length=255, blank=True, null=True)
    date = models.DateField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('pending', 'Pending'), ('active', 'Active'), ('paused', 'Paused'), ('cancelled', 'Cancelled'), ('expired', 'Expired')], blank=True, null=True)

    class Meta:
        db_table = "cms_recurring_subscriptions"
        verbose_name = "recurring subscriptions"
        verbose_name_plural = "recurring subscriptionss"


class Events(ResourceTenantModel):
    image = models.URLField(blank=True)
    media = models.ForeignKey("cms.MediaBlock", null=True, blank=True, on_delete=models.PROTECT, related_name="events")
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    capacity = models.PositiveIntegerField(null=True, blank=True)
    registration_deadline = models.DateTimeField(null=True, blank=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    date = models.DateField(blank=True, null=True)
    start_time = models.CharField(max_length=255, blank=True, null=True)
    location = models.CharField(max_length=255, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_events"
        verbose_name = "events"
        verbose_name_plural = "eventss"


class Registrations(ResourceTenantModel):
    event_record = models.ForeignKey("cms.Events", null=True, blank=True, on_delete=models.CASCADE, related_name="registrations")
    customer = models.ForeignKey("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="event_registrations")
    ticket_code = models.CharField(max_length=64, blank=True)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    event = models.CharField(max_length=255)
    attendee = models.CharField(max_length=255)
    email = models.EmailField(max_length=254, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('pending', 'Pending'), ('confirmed', 'Confirmed'), ('checked_in', 'Checked In'), ('cancelled', 'Cancelled')], blank=True, null=True)

    class Meta:
        db_table = "cms_registrations"
        verbose_name = "registrations"
        verbose_name_plural = "registrationss"


class Faqs(ResourceTenantModel):
    category = models.ForeignKey("cms.FaqCategories", null=True, blank=True, on_delete=models.SET_NULL, related_name="faqs")
    display_order = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    question = models.CharField(max_length=255)
    answer = models.TextField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_faqs"
        verbose_name = "faqs"
        verbose_name_plural = "faqss"


class FaqCategories(ResourceTenantModel):
    display_order = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_faq_categories"
        verbose_name = "faq categories"
        verbose_name_plural = "faq categoriess"


class Patients(ResourceTenantModel):
    customer = models.OneToOneField("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="patient_record")
    medical_history = models.TextField(blank=True)
    allergies = models.JSONField(default=list, blank=True)
    consent_at = models.DateTimeField(null=True, blank=True)
    name = models.CharField(max_length=255)
    email = models.EmailField(max_length=254, blank=True, null=True)
    phone = models.CharField(max_length=255, blank=True, null=True)
    date_of_birth = models.DateField(blank=True, null=True)
    notes = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "cms_patients"
        verbose_name = "patients"
        verbose_name_plural = "patientss"


class Treatments(ResourceTenantModel):
    patient_record = models.ForeignKey("cms.Patients", null=True, blank=True, on_delete=models.CASCADE, related_name="treatments")
    practitioner = models.ForeignKey("cms.TeamMembers", null=True, blank=True, on_delete=models.SET_NULL, related_name="treatments")
    cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    patient = models.CharField(max_length=255)
    treatment = models.CharField(max_length=255)
    date = models.DateField(blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('planned', 'Planned'), ('in_progress', 'In Progress'), ('completed', 'Completed'), ('cancelled', 'Cancelled')], blank=True, null=True)

    class Meta:
        db_table = "cms_treatments"
        verbose_name = "treatments"
        verbose_name_plural = "treatmentss"


class Rooms(ResourceTenantModel):
    image = models.URLField(blank=True)
    media = models.ForeignKey("cms.MediaBlock", null=True, blank=True, on_delete=models.PROTECT, related_name="rooms")
    room_type_record = models.ForeignKey("cms.RoomTypes", null=True, blank=True, on_delete=models.SET_NULL, related_name="rooms")
    rate = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    facilities = models.JSONField(default=list, blank=True)
    name = models.CharField(max_length=255)
    room_type = models.CharField(max_length=255, blank=True, null=True)
    capacity = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('available', 'Available'), ('occupied', 'Occupied'), ('maintenance', 'Maintenance'), ('unavailable', 'Unavailable')], blank=True, null=True)

    class Meta:
        db_table = "cms_rooms"
        verbose_name = "rooms"
        verbose_name_plural = "roomss"


class RoomTypes(ResourceTenantModel):
    image = models.URLField(blank=True)
    media = models.ForeignKey("cms.MediaBlock", null=True, blank=True, on_delete=models.PROTECT, related_name="room_types")
    base_rate = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    facilities = models.JSONField(default=list, blank=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    capacity = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)

    class Meta:
        db_table = "cms_room_types"
        verbose_name = "room types"
        verbose_name_plural = "room typess"


class Programs(ResourceTenantModel):
    PROGRAMME_TYPE_CHOICES = [
        ("long_term", "Long-term programme"),
        ("short_term", "Short-term programme"),
        ("pre_diploma", "Pre-diploma"),
        ("school_stage", "School stage"),
        ("other", "Other"),
    ]

    image = models.URLField(blank=True)
    featured_media = models.ForeignKey(
        "cms.MediaBlock", null=True, blank=True, on_delete=models.PROTECT,
        related_name="featured_programs",
    )
    programme_type = models.CharField(
        max_length=64, blank=True, choices=PROGRAMME_TYPE_CHOICES
    )
    locale = models.CharField(
        max_length=12,
        default="en",
        validators=[
            RegexValidator(
                regex=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$",
                message="Use a BCP-47-like locale such as en, ne, or en-US.",
            )
        ],
    )
    award = models.CharField(max_length=255, blank=True)
    requirements = models.TextField(blank=True)
    competencies = models.JSONField(default=list, blank=True)
    application_start = models.DateField(null=True, blank=True)
    application_end = models.DateField(null=True, blank=True)
    # Retained for compatibility with existing drafts. New curriculum content
    # is stored as ordered ProgramCurriculumStage/ProgramCurriculumSubject rows.
    curriculum = models.JSONField(default=list, blank=True)
    duration_months = models.PositiveIntegerField(null=True, blank=True)
    capacity = models.PositiveIntegerField(null=True, blank=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_programs"
        verbose_name = "programs"
        verbose_name_plural = "programss"


class ProgramCurriculumStage(TenantModel):
    """One ordered year, semester, or other curriculum section of a programme."""

    program = models.ForeignKey(
        Programs,
        on_delete=models.CASCADE,
        related_name="curriculum_stages",
    )
    title = models.CharField(max_length=255)
    year_number = models.PositiveSmallIntegerField(null=True, blank=True)
    semester_number = models.PositiveSmallIntegerField(null=True, blank=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "cms_program_curriculum_stages"
        ordering = ("display_order", "pk")


class ProgramCurriculumSubject(TenantModel):
    """A subject entry belonging to one ordered curriculum stage."""

    stage = models.ForeignKey(
        ProgramCurriculumStage,
        on_delete=models.CASCADE,
        related_name="subjects",
    )
    code = models.CharField(max_length=64, blank=True)
    title = models.CharField(max_length=255)
    theory_hours = models.PositiveSmallIntegerField(null=True, blank=True)
    practical_hours = models.PositiveSmallIntegerField(null=True, blank=True)
    maximum_marks = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    pass_marks = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "cms_program_curriculum_subjects"
        ordering = ("display_order", "pk")


class Applications(ResourceTenantModel):
    program_record = models.ForeignKey("cms.Programs", null=True, blank=True, on_delete=models.SET_NULL, related_name="applications")
    submitted_at = models.DateTimeField(null=True, blank=True)
    decision_at = models.DateTimeField(null=True, blank=True)
    applicant = models.CharField(max_length=255)
    program = models.CharField(max_length=255, blank=True, null=True)
    email = models.EmailField(max_length=254, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('submitted', 'Submitted'), ('under_review', 'Under Review'), ('accepted', 'Accepted'), ('rejected', 'Rejected'), ('enrolled', 'Enrolled')], blank=True, null=True)
    notes = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "cms_applications"
        verbose_name = "applications"
        verbose_name_plural = "applicationss"


class Students(ResourceTenantModel):
    customer = models.ForeignKey("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="student_records")
    program_record = models.ForeignKey("cms.Programs", null=True, blank=True, on_delete=models.SET_NULL, related_name="students")
    admission_number = models.CharField(max_length=64, blank=True)
    enrolled_at = models.DateField(null=True, blank=True)
    name = models.CharField(max_length=255)
    email = models.EmailField(max_length=254, blank=True, null=True)
    program = models.CharField(max_length=255, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('applicant', 'Applicant'), ('active', 'Active'), ('graduated', 'Graduated'), ('withdrawn', 'Withdrawn')], blank=True, null=True)

    class Meta:
        db_table = "cms_students"
        verbose_name = "students"
        verbose_name_plural = "studentss"


class Classes(ResourceTenantModel):
    program = models.ForeignKey("cms.Programs", null=True, blank=True, on_delete=models.SET_NULL, related_name="classes")
    instructor = models.ForeignKey("cms.TeamMembers", null=True, blank=True, on_delete=models.SET_NULL, related_name="classes")
    name = models.CharField(max_length=255)
    teacher = models.CharField(max_length=255, blank=True, null=True)
    date = models.DateField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_classes"
        verbose_name = "classes"
        verbose_name_plural = "classess"


class Cases(ResourceTenantModel):
    customer = models.ForeignKey("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="cases")
    lead = models.ForeignKey("cms.Leads", null=True, blank=True, on_delete=models.SET_NULL, related_name="cases")
    opened_at = models.DateTimeField(null=True, blank=True)
    due_at = models.DateTimeField(null=True, blank=True)
    name = models.CharField(max_length=255)
    client = models.CharField(max_length=255, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('open', 'Open'), ('in_progress', 'In Progress'), ('resolved', 'Resolved'), ('closed', 'Closed')], blank=True, null=True)
    notes = models.TextField(blank=True, null=True)

    class Meta:
        db_table = "cms_cases"
        verbose_name = "cases"
        verbose_name_plural = "casess"


class MenuSections(ResourceTenantModel):
    image = models.URLField(blank=True)
    media = models.ForeignKey("cms.MediaBlock", null=True, blank=True, on_delete=models.PROTECT, related_name="menu_sections")
    display_order = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_menu_sections"
        verbose_name = "menu sections"
        verbose_name_plural = "menu sectionss"


class MenuItems(ResourceTenantModel):
    image = models.URLField(blank=True)
    media = models.ForeignKey("cms.MediaBlock", null=True, blank=True, on_delete=models.PROTECT, related_name="menu_items")
    section_record = models.ForeignKey("cms.MenuSections", null=True, blank=True, on_delete=models.SET_NULL, related_name="items")
    dietary_tags = models.JSONField(default=list, blank=True)
    is_available = models.BooleanField(default=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    section = models.CharField(max_length=255, blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_menu_items"
        verbose_name = "menu items"
        verbose_name_plural = "menu itemss"


class Properties(ResourceTenantModel):
    featured_image = models.URLField(blank=True)
    featured_media = models.ForeignKey("cms.MediaBlock", null=True, blank=True, on_delete=models.PROTECT, related_name="featured_properties")
    gallery = models.JSONField(default=list, blank=True)
    bedrooms = models.PositiveIntegerField(null=True, blank=True)
    bathrooms = models.PositiveIntegerField(null=True, blank=True)
    area_sq_m = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    listing_type = models.CharField(
        max_length=24,
        default="sale",
        choices=[("sale", "For sale"), ("rent", "For rent")],
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('active', 'Active'), ('inactive', 'Inactive')], blank=True, null=True)

    class Meta:
        db_table = "cms_properties"
        verbose_name = "properties"
        verbose_name_plural = "propertiess"


class PropertyInquiries(ResourceTenantModel):
    property_record = models.ForeignKey("cms.Properties", null=True, blank=True, on_delete=models.SET_NULL, related_name="inquiries")
    customer = models.ForeignKey("cms.Customers", null=True, blank=True, on_delete=models.SET_NULL, related_name="property_inquiries")
    preferred_viewing_at = models.DateTimeField(null=True, blank=True)
    name = models.CharField(max_length=255)
    email = models.EmailField(max_length=254, blank=True, null=True)
    phone = models.CharField(max_length=255, blank=True, null=True)
    property = models.CharField(max_length=255, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    operational_status = models.CharField(max_length=255, choices=[('new', 'New'), ('contacted', 'Contacted'), ('viewing', 'Viewing'), ('closed', 'Closed')], blank=True, null=True)

    class Meta:
        db_table = "cms_property_inquiries"
        verbose_name = "property inquiries"
        verbose_name_plural = "property inquiriess"


class OrderLines(TenantModel):
    order = models.ForeignKey("cms.Orders", on_delete=models.CASCADE, related_name="line_items")
    product = models.ForeignKey("cms.Products", null=True, blank=True, on_delete=models.SET_NULL)
    variant = models.ForeignKey("cms.Variants", null=True, blank=True, on_delete=models.SET_NULL)
    description = models.CharField(max_length=255)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    class Meta:
        db_table = "cms_order_lines"


class StockMovements(TenantModel):
    stock_item = models.ForeignKey("cms.StockItems", on_delete=models.CASCADE, related_name="movements")
    quantity_delta = models.IntegerField()
    reason = models.CharField(max_length=32)
    reference = models.CharField(max_length=128, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "cms_stock_movements"
        constraints = [
            models.UniqueConstraint(
                fields=("stock_item", "reason", "reference"),
                condition=~models.Q(reference=""),
                name="cms_stock_movement_reference_unique",
            )
        ]


class QuotationLines(TenantModel):
    quotation = models.ForeignKey("cms.Quotations", on_delete=models.CASCADE, related_name="line_items")
    description = models.CharField(max_length=255)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "cms_quotation_lines"


class InvoiceLines(TenantModel):
    invoice = models.ForeignKey("cms.Invoices", on_delete=models.CASCADE, related_name="line_items")
    description = models.CharField(max_length=255)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    class Meta:
        db_table = "cms_invoice_lines"


class DocumentVersions(TenantModel):
    document = models.ForeignKey("cms.Documents", on_delete=models.CASCADE, related_name="versions")
    file = models.FileField(upload_to="documents/versions/%Y/%m/")
    version = models.PositiveIntegerField()
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "cms_document_versions"
        constraints = [models.UniqueConstraint(fields=("document", "version"), name="cms_document_version_unique")]


class AttendanceRecords(TenantModel):
    student = models.ForeignKey("cms.Students", on_delete=models.CASCADE, related_name="attendance_records")
    class_record = models.ForeignKey("cms.Classes", on_delete=models.CASCADE, related_name="attendance_records")
    date = models.DateField()
    present = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "cms_attendance_records"
        constraints = [models.UniqueConstraint(fields=("student", "class_record", "date"), name="cms_attendance_unique")]


# Explicit dispatch map used by the endpoint layer. No model is generated at runtime.
RESOURCE_MODELS = {
    ('blog', 'posts'): Post,
    ('settings', 'business-profile'): BusinessProfile,
    ('settings', 'social-links'): SocialLinks,
    ('contact_management', 'forms'): Forms,
    ('contact_management', 'inquiries'): Inquiries,
    ('seo_management', 'seo-settings'): SeoSettings,
    ('seo_management', 'redirects'): Redirects,
    ('seo_management', 'schema'): Schema,
    ('analytics', 'events'): AnalyticsEvents,
    ('analytics', 'reports'): Reports,
    ('notifications', 'templates'): Templates,
    ('notifications', 'subscriptions'): NotificationSubscriptions,
    ('blog', 'authors'): Authors,
    ('blog', 'categories'): Categories,
    ('team_management', 'team-members'): TeamMembers,
    ('team_management', 'departments'): Departments,
    ('team_management', 'job-postings'): JobPostings,
    ('service_catalog', 'services'): Services,
    ('service_catalog', 'service-categories'): ServiceCategories,
    ('product_catalog', 'products'): Products,
    ('product_catalog', 'product-categories'): ProductCategories,
    ('product_catalog', 'variants'): Variants,
    ('inventory', 'stock-items'): StockItems,
    ('inventory', 'suppliers'): Suppliers,
    ('inventory', 'warehouses'): Warehouses,
    ('orders', 'orders'): Orders,
    ('payments', 'payment-methods'): PaymentMethods,
    ('payments', 'payment-requests'): PaymentRequests,
    ('delivery', 'delivery-zones'): DeliveryZones,
    ('delivery', 'deliveries'): Deliveries,
    ('booking', 'availability'): Availability,
    ('booking', 'appointments'): Appointments,
    ('customer_management', 'customers'): Customers,
    ('reviews', 'reviews'): Reviews,
    ('offers', 'offers'): Offers,
    ('membership', 'plans'): MembershipPlans,
    ('membership', 'memberships'): Memberships,
    ('document_management', 'documents'): Documents,
    ('blog', 'notices'): SchoolNotices,
    ('document_management', 'publications'): SchoolPublications,
    ('gallery', 'albums'): Albums,
    ('gallery', 'gallery-items'): GalleryItems,
    ('gallery', 'projects'): Projects,
    ('location_management', 'locations'): Locations,
    ('crm', 'leads'): Leads,
    ('crm', 'pipelines'): Pipelines,
    ('quotation', 'quote-requests'): QuoteRequests,
    ('quotation', 'quotations'): Quotations,
    ('invoice', 'invoices'): Invoices,
    ('subscription', 'plans'): SubscriptionPlans,
    ('subscription', 'subscriptions'): RecurringSubscriptions,
    ('events', 'events'): Events,
    ('events', 'registrations'): Registrations,
    ('faq', 'faqs'): Faqs,
    ('faq', 'faq-categories'): FaqCategories,
    ('patient_records', 'patients'): Patients,
    ('patient_records', 'treatments'): Treatments,
    ('room_management', 'rooms'): Rooms,
    ('room_management', 'room-types'): RoomTypes,
    ('admissions', 'programs'): Programs,
    ('admissions', 'applications'): Applications,
    ('student_management', 'students'): Students,
    ('student_management', 'classes'): Classes,
    ('case_management', 'cases'): Cases,
    ('menu_management', 'menu-sections'): MenuSections,
    ('menu_management', 'menu-items'): MenuItems,
    ('property_listings', 'properties'): Properties,
    ('property_listings', 'property-inquiries'): PropertyInquiries,
}

SUPPORT_MODELS = (
    OrderLines,
    StockMovements,
    QuotationLines,
    InvoiceLines,
    DocumentVersions,
    AttendanceRecords,
)

def resource_model(module_key, resource_type):
    return RESOURCE_MODELS[(module_key, resource_type)]
