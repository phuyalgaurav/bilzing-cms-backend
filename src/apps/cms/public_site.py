"""Backend-owned catalog for visitor-facing module pages."""

from dataclasses import asdict, dataclass
import re
from urllib.parse import urlsplit


@dataclass(frozen=True)
class PublicSiteFeature:
    path: str
    module: str
    title: str
    description: str
    read: str = ""
    create: str = ""
    detail: bool = False
    submit_label: str = ""
    related_options: dict | None = None


PUBLIC_SITE_FEATURES = (
    PublicSiteFeature("/about", "settings", "About", "Business information and contact details.", read="business-profile"),
    PublicSiteFeature("/contact", "contact_management", "Contact us", "Send a message to the team.", create="inquiries", submit_label="Send message"),
    PublicSiteFeature("/newsletter", "notifications", "Newsletter", "Choose how you would like to receive updates.", create="subscriptions", submit_label="Subscribe"),
    PublicSiteFeature("/blog", "blog", "Blog and news", "Stories, updates and useful information.", read="posts", detail=True),
    PublicSiteFeature("/notices", "blog", "Notices", "Current announcements from the school or organisation.", read="notices", detail=True),
    PublicSiteFeature("/publications", "document_management", "Publications", "Public prospectuses and downloadable resources.", read="publications", detail=True),
    PublicSiteFeature("/blog/authors", "blog", "Authors", "Meet the people behind the stories.", read="authors"),
    PublicSiteFeature("/blog/categories", "blog", "Topics", "Browse news and articles by topic.", read="categories"),
    PublicSiteFeature("/team", "team_management", "Our team", "Meet the people who make the work possible.", read="team-members", detail=True),
    PublicSiteFeature("/team/departments", "team_management", "Departments", "Explore the teams across the organisation.", read="departments"),
    PublicSiteFeature("/careers", "team_management", "Careers", "Current opportunities to join the team.", read="job-postings", detail=True),
    PublicSiteFeature("/services", "service_catalog", "Services", "Explore the services currently available.", read="services", detail=True),
    PublicSiteFeature("/services/categories", "service_catalog", "Service categories", "Browse services by category.", read="service-categories"),
    PublicSiteFeature("/products", "product_catalog", "Products", "Browse the current product collection.", read="products", detail=True),
    PublicSiteFeature("/products/categories", "product_catalog", "Product categories", "Browse products by category.", read="product-categories"),
    PublicSiteFeature("/products/variants", "product_catalog", "Product options", "Available product variants and options.", read="variants"),
    PublicSiteFeature("/checkout", "orders", "Place an order", "Send an order request securely.", create="orders", submit_label="Place order", related_options={"items": {"module": "product_catalog", "resource": "products"}}),
    PublicSiteFeature("/payment", "payments", "Payments", "View accepted payment methods or submit a payment request.", read="payment-methods", create="payment-requests", submit_label="Submit payment request"),
    PublicSiteFeature("/delivery", "delivery", "Delivery", "Available delivery areas, charges and options.", read="delivery-zones"),
    PublicSiteFeature("/book", "booking", "Book an appointment", "Review availability and request a suitable time.", read="availability", create="appointments", submit_label="Request appointment", related_options={"service": {"module": "service_catalog", "resource": "services"}}),
    PublicSiteFeature("/reviews", "reviews", "Reviews", "Read customer experiences or share your own.", read="reviews", create="reviews", submit_label="Submit review", related_options={"service": {"module": "service_catalog", "resource": "services"}}),
    PublicSiteFeature("/offers", "offers", "Offers", "Current promotions, packages and limited-time offers.", read="offers", detail=True),
    PublicSiteFeature("/memberships", "membership", "Memberships", "Compare membership plans and apply to join.", read="plans", create="memberships", detail=True, submit_label="Apply for membership", related_options={"plan": {"module": "membership", "resource": "plans"}}),
    PublicSiteFeature("/gallery", "gallery", "Gallery", "A visual collection of recent work and moments.", read="gallery-items", detail=True),
    PublicSiteFeature("/gallery/albums", "gallery", "Albums", "Browse curated image and media collections.", read="albums", detail=True),
    PublicSiteFeature("/portfolio", "gallery", "Portfolio", "Selected projects, work and case studies.", read="projects", detail=True),
    PublicSiteFeature("/locations", "location_management", "Locations", "Find branches, opening hours and visitor information.", read="locations", detail=True),
    PublicSiteFeature("/sales-enquiry", "crm", "Talk to sales", "Tell the team what you need and how to reach you.", create="leads", submit_label="Send enquiry"),
    PublicSiteFeature("/request-a-quote", "quotation", "Request a quote", "Share your requirements for a tailored quotation.", create="quote-requests", submit_label="Request quote"),
    PublicSiteFeature("/subscriptions", "subscription", "Subscriptions", "Compare recurring plans and start a subscription.", read="plans", create="subscriptions", detail=True, submit_label="Start subscription", related_options={"plan": {"module": "subscription", "resource": "plans"}}),
    PublicSiteFeature("/events", "events", "Events", "Explore upcoming events and register your place.", read="events", create="registrations", detail=True, submit_label="Register", related_options={"event": {"module": "events", "resource": "events"}}),
    PublicSiteFeature("/faqs", "faq", "Frequently asked questions", "Clear answers to common questions.", read="faqs"),
    PublicSiteFeature("/faqs/categories", "faq", "FAQ categories", "Browse questions by topic.", read="faq-categories"),
    PublicSiteFeature("/rooms", "room_management", "Rooms", "Explore available rooms, features and capacity.", read="rooms", detail=True),
    PublicSiteFeature("/rooms/types", "room_management", "Room types", "Compare room categories and facilities.", read="room-types", detail=True),
    PublicSiteFeature("/admissions", "admissions", "Admissions", "Explore programmes and submit an application.", read="programs", create="applications", detail=True, submit_label="Submit application", related_options={"program": {"module": "admissions", "resource": "programs"}}),
    PublicSiteFeature("/menu", "menu_management", "Menu", "Browse currently available dishes and items.", read="menu-items", detail=True),
    PublicSiteFeature("/menu/sections", "menu_management", "Menu sections", "Browse the menu by section.", read="menu-sections"),
    PublicSiteFeature("/properties", "property_listings", "Properties", "Explore available properties and request more information.", read="properties", create="property-inquiries", detail=True, submit_label="Ask about a property", related_options={"property": {"module": "property_listings", "resource": "properties"}}),
)


def _page_config(layout, path):
    pages = layout.get("pages", {}) if isinstance(layout, dict) else {}
    value = pages.get(path, {}) if isinstance(pages, dict) else {}
    return value if isinstance(value, dict) else {}


def _public_path(value, fallback):
    """Allow a tenant to rename a generated route without changing its API."""
    candidate = str(value or "").strip()
    if not candidate:
        return fallback
    parsed = urlsplit(candidate)
    if (
        parsed.scheme
        or parsed.netloc
        or parsed.query
        or parsed.fragment
        or not parsed.path.startswith("/")
        or "//" in parsed.path
    ):
        return fallback
    normalized = parsed.path.rstrip("/") or "/"
    if not re.fullmatch(
        r"/(?:[a-z0-9][a-z0-9-]*(?:/[a-z0-9][a-z0-9-]*)*)?",
        normalized,
    ):
        return fallback
    return normalized


def public_site_feature_payloads(tenant, layout=None, *, include_unavailable=False):
    """Return routes that are safe for this tenant and their presentation controls."""
    from apps.tenants.capabilities import public_resource_allowed

    layout = layout if isinstance(layout, dict) else {}
    enabled_modules = set(tenant.enabled_modules)
    payloads = []
    for feature in PUBLIC_SITE_FEATURES:
        module_enabled = feature.module in enabled_modules
        if not module_enabled and not include_unavailable:
            continue
        read_available = module_enabled and bool(feature.read) and public_resource_allowed(
            tenant, feature.module, feature.read, "read"
        )
        create_available = module_enabled and bool(feature.create) and public_resource_allowed(
            tenant, feature.module, feature.create, "create"
        )
        available = read_available or create_available
        config = _page_config(layout, feature.path)
        enabled = available and config.get("enabled", True) is not False
        if not include_unavailable and not enabled:
            continue
        payload = asdict(feature)
        payload["path"] = _public_path(config.get("public_path"), feature.path)
        payload["submitLabel"] = payload.pop("submit_label") or None
        payload["relatedOptions"] = payload.pop("related_options") or {}
        payload["read"] = feature.read or None
        payload["create"] = feature.create or None
        payload.update(
            {
                "title": str(config.get("title") or feature.title),
                "description": str(config.get("description") or feature.description),
                "enabled": enabled,
                "available": available,
                "readAvailable": read_available,
                "createAvailable": create_available,
                "showRead": config.get("show_read", True) is not False,
                "showCreate": config.get("show_create", True) is not False,
                # A capability can be public without becoming global navigation.
                # Only an explicit page-level opt-in may advertise a generated
                # feature route; authored Navigation records remain independent.
                "showInNavigation": config.get("show_in_navigation") is True,
                "navigationLabel": str(config.get("navigation_label") or config.get("title") or feature.title),
                **({"moduleEnabled": module_enabled} if include_unavailable else {}),
                **({"configuredPath": feature.path} if include_unavailable else {}),
            }
        )
        payloads.append(payload)
    return payloads
