"""Runtime presentation settings for deployed tenant admin frontends."""

from copy import deepcopy

from .modules import MODULE_CATALOG

DASHBOARD_WIDGET_CHOICES = (
    ("stats", "Content overview"),
    ("tools", "Workspace tools"),
    ("recent", "Recently updated"),
)
DASHBOARD_WIDGET_KEYS = tuple(key for key, _label in DASHBOARD_WIDGET_CHOICES)

SETTINGS_ONLY_MODULES = frozenset(
    {
        "website_pages",
        "media_library",
        "user_management",
        "blog",
        "settings",
        "seo_management",
        "gallery",
        "faq",
        "document_management",
        "notifications",
        "analytics",
    }
)

DEFAULT_SIDEBAR_NAVIGATION = (
    {
        "label": "Sales",
        "items": (
            "product_catalog",
            "orders",
            "payments",
            "offers",
            "quotation",
            "invoice",
            "subscription",
            "membership",
        ),
    },
    {
        "label": "Customers",
        "items": (
            "contact_management",
            "customer_management",
            "crm",
            "reviews",
        ),
    },
    {
        "label": "Operations",
        "items": (
            "inventory",
            "delivery",
            "booking",
            "service_catalog",
            "team_management",
            "location_management",
            "events",
            "patient_records",
            "room_management",
            "admissions",
            "student_management",
            "case_management",
            "menu_management",
            "property_listings",
        ),
    },
    {"label": "Settings", "items": ("settings",)},
)


def default_sidebar_navigation():
    return [
        {"label": category["label"], "items": list(category["items"])}
        for category in DEFAULT_SIDEBAR_NAVIGATION
    ]


def default_dashboard_widgets():
    return list(DASHBOARD_WIDGET_KEYS)


def normalized_dashboard_widgets(value):
    if not isinstance(value, (list, tuple)):
        return default_dashboard_widgets()
    selected = set(value)
    return [key for key in DASHBOARD_WIDGET_KEYS if key in selected]


def _default_category_for(module_key):
    for category in DEFAULT_SIDEBAR_NAVIGATION:
        if module_key in category["items"]:
            return category["label"]
    return "Operations"


def normalized_sidebar_navigation(value, enabled_modules=None):
    """Return an ordered, complete sidebar layout for one tenant.

    Unknown, disabled, and duplicate module keys are ignored. Enabled operational
    modules omitted from a custom layout are restored to their default category,
    so changing order can never make a tenant tool unreachable.
    """

    enabled = set(MODULE_CATALOG if enabled_modules is None else enabled_modules)
    operational = [
        key
        for key in MODULE_CATALOG
        if key in enabled and key not in SETTINGS_ONLY_MODULES
    ]
    allowed = set(operational) | {"settings"}
    source = value if isinstance(value, list) else default_sidebar_navigation()
    categories = []
    seen_items = set()
    seen_labels = set()

    for raw_category in source:
        if not isinstance(raw_category, dict):
            continue
        label = str(raw_category.get("label", "")).strip()[:60]
        if not label or label.casefold() in seen_labels:
            continue
        raw_items = raw_category.get("items", [])
        if not isinstance(raw_items, (list, tuple)):
            continue
        items = []
        for raw_item in raw_items:
            item = str(raw_item).strip()
            if item in allowed and item not in seen_items:
                items.append(item)
                seen_items.add(item)
        if items:
            categories.append({"label": label, "items": items})
            seen_labels.add(label.casefold())

    category_by_label = {
        category["label"].casefold(): category for category in categories
    }
    for module_key in operational:
        if module_key in seen_items:
            continue
        label = _default_category_for(module_key)
        category = category_by_label.get(label.casefold())
        if category is None:
            category = {"label": label, "items": []}
            categories.append(category)
            category_by_label[label.casefold()] = category
        category["items"].append(module_key)
        seen_items.add(module_key)

    if "settings" not in seen_items:
        category = category_by_label.get("settings")
        if category is None:
            category = {"label": "Settings", "items": []}
            categories.append(category)
        category["items"].append("settings")

    return deepcopy(categories)
