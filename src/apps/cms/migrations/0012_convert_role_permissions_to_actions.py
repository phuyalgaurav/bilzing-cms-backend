from django.db import migrations


CONTENT_RESOURCES = {
    "pages", "posts", "navigations", "media", "authors", "categories",
    "team-members", "departments", "services", "service-categories",
    "products", "product-categories", "variants", "offers", "documents",
    "albums", "gallery-items", "projects", "locations", "faqs",
    "faq-categories", "menu-sections", "menu-items", "properties",
    "business-profile", "social-links", "seo-settings", "redirects", "schema",
}
SALES_RESOURCES = {
    "forms", "inquiries", "customers", "leads", "pipelines", "quote-requests",
    "quotations", "invoices", "payment-requests", "orders", "reviews",
    "property-inquiries",
}
ACCOUNTING_RESOURCES = {
    "payment-methods", "payment-requests", "invoices", "membership-plans",
    "memberships", "subscription-plans", "recurring-subscriptions", "orders",
}
SUPPORT_RESOURCES = {
    "inquiries", "customers", "cases", "reviews", "documents", "appointments",
    "property-inquiries", "patients",
}
STAFF_RESOURCES = {
    "stock-items", "suppliers", "warehouses", "orders", "deliveries", "availability",
    "appointments", "registrations", "rooms", "students", "classes", "treatments",
}


def builtin_policy(role):
    if role in {"super_admin", "administrator"}:
        return ["*"]
    if role == "manager":
        return [
            "*.view", "*.create", "*.edit", "*.publish", "*.workflow",
            "*.bulk", "*.export", "*.import",
        ]
    if role == "viewer":
        return ["*.view", "*.export"]
    resources = {
        "editor": CONTENT_RESOURCES,
        "sales": SALES_RESOURCES,
        "accountant": ACCOUNTING_RESOURCES,
        "support": SUPPORT_RESOURCES,
        "staff": STAFF_RESOURCES,
    }.get(role, set())
    actions = {"view", "create", "edit", "workflow", "export"}
    if role == "editor":
        actions.add("publish")
    return sorted(f"{resource}.{action}" for resource in resources for action in actions)


def convert_permissions(apps, schema_editor):
    TenantRole = apps.get_model("cms", "TenantRole")
    for role in TenantRole.objects.using(schema_editor.connection.alias).all():
        permissions = role.permissions or []
        if permissions and any(permission == "*" or "." in permission for permission in permissions):
            continue
        role.permissions = builtin_policy(role.name)
        role.save(update_fields=["permissions"])


class Migration(migrations.Migration):

    dependencies = [
        ("cms", "0011_cmsworkflowlink_and_action_roles"),
    ]

    operations = [
        migrations.RunPython(convert_permissions, migrations.RunPython.noop),
    ]
