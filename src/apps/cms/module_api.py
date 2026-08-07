"""Stable resource contracts for tenant modules.

Optional modules use the generic ``ModuleRecord`` store.  The four original CMS
resources keep their dedicated models, but are still described here so clients
can discover the complete API from one endpoint.
"""

from dataclasses import dataclass

from apps.tenants.modules import MODULE_CATALOG


@dataclass(frozen=True)
class ModuleAPI:
    resources: tuple[str, ...]
    public_read: tuple[str, ...] = ()
    public_create: tuple[str, ...] = ()
    dedicated: tuple[str, ...] = ()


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
        ("posts", "authors", "categories"),
        public_read=("posts", "authors", "categories"),
        dedicated=("posts",),
    ),
    "team_management": ModuleAPI(
        ("team-members", "departments"),
        public_read=("team-members", "departments"),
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
    "document_management": ModuleAPI(("documents",)),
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


def module_api_payload(module_key, *, public=False):
    contract = MODULE_APIS[module_key]
    resources = []
    for resource in contract.resources:
        if public and resource not in (*contract.public_read, *contract.public_create):
            continue
        dedicated = resource in contract.dedicated
        dedicated_endpoint = (
            "/api/v1/admin/members/"
            if resource == "members"
            else f"/api/v1/{resource}/"
        )
        resources.append(
            {
                "key": resource,
                "admin_endpoint": (
                    dedicated_endpoint
                    if dedicated
                    else f"/api/v1/admin/modules/{module_key}/{resource}/"
                ),
                "public_endpoint": (
                    dedicated_endpoint
                    if dedicated
                    else f"/api/v1/public/modules/{module_key}/{resource}/"
                ),
                "public_read": resource in contract.public_read,
                "public_create": resource in contract.public_create,
            }
        )
    name, description = MODULE_CATALOG[module_key]
    return {
        "key": module_key,
        "name": name,
        "description": description,
        "resources": resources,
    }
