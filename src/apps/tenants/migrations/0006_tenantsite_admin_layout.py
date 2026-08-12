import apps.tenants.presentation
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tenants", "0005_tenantsite_admin_deployment_domain")]

    operations = [
        migrations.AddField(
            model_name="tenantsite",
            name="sidebar_navigation",
            field=models.JSONField(
                blank=True,
                default=apps.tenants.presentation.default_sidebar_navigation,
                help_text="Ordered CMS admin sidebar categories and module keys.",
            ),
        ),
        migrations.AddField(
            model_name="tenantsite",
            name="dashboard_widgets",
            field=models.JSONField(
                blank=True,
                default=apps.tenants.presentation.default_dashboard_widgets,
                help_text="Dashboard sections visible to this tenant.",
            ),
        ),
    ]
