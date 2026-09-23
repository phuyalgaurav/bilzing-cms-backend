"""Module catalog and preset resolution for tenant provisioning."""

from dataclasses import dataclass

BASE_MODULES = (
    "website_pages",
    "media_library",
    "user_management",
    "settings",
)

MODULE_CATALOG = {
    "website_pages": (
        "Website pages",
        "Pages, navigation, footer, drafts and publishing",
    ),
    "media_library": (
        "Media library",
        "Images, documents, alt text and file organization",
    ),
    "user_management": (
        "Users and roles",
        "Administrators, editors, viewers and permissions",
    ),
    "settings": (
        "General settings",
        "Business details, branding, locale and social links",
    ),
    "contact_management": (
        "Contacts and inquiries",
        "Forms, inquiry inbox, assignment and notes",
    ),
    "seo_management": (
        "SEO",
        "Metadata, social previews, sitemap, schema and redirects",
    ),
    "analytics": (
        "Analytics",
        "Visitors, page views, sources, conversions and exports",
    ),
    "notifications": ("Notifications", "Email, SMS, reminders, alerts and templates"),
    "blog": ("Blog and news", "Posts, authors, categories, tags and scheduling"),
    "team_management": ("Team", "Staff profiles, departments, availability and job postings"),
    "service_catalog": (
        "Services",
        "Service categories, pricing, duration and availability",
    ),
    "product_catalog": (
        "Products",
        "Products, categories, variants, pricing and images",
    ),
    "inventory": ("Inventory", "Stock, suppliers, alerts, batches and warehouses"),
    "orders": ("Orders", "Cart, checkout, order status, invoices and refunds"),
    "payments": ("Payments", "Payment methods, receipts, refunds and tax"),
    "delivery": ("Delivery", "Zones, fees, assignment, tracking and pickup"),
    "booking": ("Bookings", "Availability, appointments, rescheduling and reminders"),
    "customer_management": ("Customers", "Profiles, history, notes, tags and segments"),
    "reviews": ("Reviews", "Ratings, approval, testimonials and responses"),
    "offers": ("Offers", "Discounts, bundles, expiry dates and usage limits"),
    "membership": ("Memberships", "Plans, renewals, benefits and recurring payments"),
    "document_management": (
        "Documents",
        "Secure files, versions, approvals and expiry",
    ),
    "gallery": ("Gallery and portfolio", "Photo, video, albums and project portfolios"),
    "location_management": (
        "Locations",
        "Branches, hours, maps and branch-specific data",
    ),
    "crm": ("CRM", "Lead capture, stages, assignment, follow-ups and conversion"),
    "quotation": ("Quotations", "Requests, line items, approvals, PDFs and conversion"),
    "invoice": ("Invoices", "Numbering, tax, partial payments, PDFs and receipts"),
    "subscription": ("Subscriptions", "Plans, recurring billing, trials and lifecycle"),
    "events": ("Events", "Calendar, registration, tickets, capacity and attendees"),
    "faq": ("FAQs", "Categories, searchable answers, ordering and featured items"),
    "patient_records": (
        "Patient records",
        "History, allergies, notes, treatments and consent",
    ),
    "room_management": (
        "Rooms",
        "Room types, facilities, rates, availability and status",
    ),
    "admissions": ("Admissions", "Applications, requirements, documents and decisions"),
    "student_management": (
        "Students",
        "Profiles, guardians, classes, attendance and records",
    ),
    "case_management": ("Cases", "Clients, matters, deadlines, documents and activity"),
    "menu_management": ("Menu", "Menu sections, items, prices and availability"),
    "property_listings": (
        "Properties",
        "Listings, details, media, availability and inquiries",
    ),
}

PRESETS = {
    "general_business": {
        "label": "General business",
        "description": "A flexible company website with inquiries, services and reporting.",
        "modules": (
            "contact_management",
            "seo_management",
            "analytics",
            "notifications",
            "service_catalog",
            "team_management",
            "blog",
        ),
    },
    "dentist": {
        "label": "Dental clinic",
        "description": "Patient-facing services, appointments and clinical records.",
        "modules": (
            "service_catalog",
            "booking",
            "team_management",
            "customer_management",
            "document_management",
            "payments",
            "invoice",
            "notifications",
            "reviews",
            "patient_records",
        ),
    },
    "hotel": {
        "label": "Hotel",
        "description": "Rooms, reservations, guests, payments and guest communications.",
        "modules": (
            "booking",
            "payments",
            "customer_management",
            "gallery",
            "reviews",
            "offers",
            "location_management",
            "invoice",
            "notifications",
            "room_management",
        ),
    },
    "school": {
        "label": "School or educational institute",
        "description": "Admissions, programmes, people, news, events and campus media.",
        "modules": (
            "blog",
            "events",
            "team_management",
            "document_management",
            "notifications",
            "gallery",
            "contact_management",
            "seo_management",
            "analytics",
            "faq",
            "admissions",
            "student_management",
        ),
    },
    "clinic": {
        "label": "Medical clinic",
        "description": "Appointments, patients, practitioners, billing and records.",
        "modules": (
            "service_catalog",
            "booking",
            "team_management",
            "customer_management",
            "document_management",
            "payments",
            "invoice",
            "notifications",
            "location_management",
            "patient_records",
        ),
    },
    "law_firm": {
        "label": "Law firm",
        "description": "Clients, cases, secure documents, time and invoicing.",
        "modules": (
            "service_catalog",
            "booking",
            "team_management",
            "customer_management",
            "document_management",
            "invoice",
            "notifications",
            "crm",
            "case_management",
        ),
    },
    "restaurant": {
        "label": "Restaurant",
        "description": "Menu, reservations, orders, delivery and promotions.",
        "modules": (
            "menu_management",
            "booking",
            "orders",
            "payments",
            "delivery",
            "customer_management",
            "reviews",
            "offers",
            "notifications",
        ),
    },
    "retail": {
        "label": "Retail and ecommerce",
        "description": "Products, stock, checkout, delivery and customer management.",
        "modules": (
            "product_catalog",
            "inventory",
            "orders",
            "payments",
            "delivery",
            "customer_management",
            "offers",
            "reviews",
            "notifications",
        ),
    },
    "services": {
        "label": "Appointment-based services",
        "description": "Services, staff calendars, customers, payments and reviews.",
        "modules": (
            "service_catalog",
            "booking",
            "team_management",
            "customer_management",
            "payments",
            "invoice",
            "notifications",
            "reviews",
            "offers",
        ),
    },
    "real_estate": {
        "label": "Real estate",
        "description": "Property listings, agents, inquiries, viewings and documents.",
        "modules": (
            "property_listings",
            "team_management",
            "gallery",
            "crm",
            "booking",
            "document_management",
            "location_management",
            "contact_management",
        ),
    },
    "portfolio": {
        "label": "Portfolio or studio",
        "description": "A visual portfolio with services, team, news and inquiries.",
        "modules": (
            "gallery",
            "service_catalog",
            "team_management",
            "blog",
            "contact_management",
            "seo_management",
            "analytics",
        ),
    },
}


@dataclass(frozen=True)
class ModuleSelection:
    preset: str
    enabled_modules: tuple[str, ...]


def resolve_modules(preset: str, selected_modules=None) -> ModuleSelection:
    if preset not in PRESETS:
        raise ValueError(f"Unknown module preset: {preset}")
    requested = (
        PRESETS[preset]["modules"] if selected_modules is None else selected_modules
    )
    unknown = sorted(set(requested) - set(MODULE_CATALOG))
    if unknown:
        raise ValueError(f"Unknown modules: {', '.join(unknown)}")
    enabled = tuple(dict.fromkeys((*BASE_MODULES, *requested)))
    return ModuleSelection(preset=preset, enabled_modules=enabled)


def default_enabled_modules():
    return list(resolve_modules("general_business").enabled_modules)


def configuration_payload():
    return {
        "version": "1.0.0",
        "base_modules": list(BASE_MODULES),
        "module_catalog": {
            key: {"key": key, "name": value[0], "description": value[1]}
            for key, value in MODULE_CATALOG.items()
        },
        "presets": {
            key: {
                "key": key,
                "label": value["label"],
                "description": value["description"],
                "modules": list(value["modules"]),
            }
            for key, value in PRESETS.items()
        },
    }
