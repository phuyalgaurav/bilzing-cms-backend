from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tenants", "0004_default_admin_theme")]

    operations = [
        migrations.AddField(
            model_name="tenantsite",
            name="admin_deployment_domain",
            field=models.CharField(blank=True, max_length=253),
        ),
    ]
