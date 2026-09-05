from django.db import migrations, models

import apps.tenants.models


class Migration(migrations.Migration):
    dependencies = [("tenants", "0012_remove_per_tenant_frontend_deployment")]

    operations = [
        migrations.AlterField(
            model_name="tenantsite",
            name="tenant_key",
            field=models.CharField(
                blank=True,
                help_text="Internal immutable slug generated from the tenant name.",
                max_length=63,
                unique=True,
                validators=[apps.tenants.models.tenant_key_validator],
            ),
        ),
        migrations.AlterField(
            model_name="tenantsite",
            name="domain",
            field=models.CharField(
                blank=True,
                help_text="Optional custom public hostname. The demo hostname is automatic.",
                max_length=253,
                unique=True,
            ),
        ),
    ]
