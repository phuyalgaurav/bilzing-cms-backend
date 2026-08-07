from django.db import migrations, models

import apps.tenants.theme


def populate_admin_theme_defaults(apps_registry, schema_editor):
    tenant_site = apps_registry.get_model("tenants", "TenantSite")
    defaults = apps.tenants.theme.default_admin_theme()
    for tenant in tenant_site.objects.all().iterator():
        tenant.admin_theme = {**defaults, **(tenant.admin_theme or {})}
        tenant.save(update_fields=["admin_theme"])


class Migration(migrations.Migration):
    dependencies = [("tenants", "0003_tenant_modules")]

    operations = [
        migrations.RunPython(populate_admin_theme_defaults, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="tenantsite",
            name="admin_theme",
            field=models.JSONField(
                blank=True,
                default=apps.tenants.theme.default_admin_theme,
                help_text=apps.tenants.theme.ADMIN_THEME_HELP_TEXT,
            ),
        ),
    ]
