from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tenants", "0006_tenantsite_admin_layout")]

    operations = [
        migrations.AddField(
            model_name="tenantsite",
            name="public_capabilities",
            field=models.JSONField(blank=True, default=dict, help_text="Tenant restrictions for safe public read and submission resources."),
        ),
        migrations.AddField(
            model_name="tenantsite",
            name="role_permissions",
            field=models.JSONField(blank=True, default=dict, help_text="Action policies applied to this tenant's built-in staff roles."),
        ),
    ]
