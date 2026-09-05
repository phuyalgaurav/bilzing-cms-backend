from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("tenants", "0011_site_drafts_theme_and_access")]

    operations = [
        migrations.RemoveField(
            model_name="tenantsite",
            name="provision_admin_frontend",
        ),
        migrations.RemoveField(
            model_name="tenantsite",
            name="admin_frontend_url",
        ),
        migrations.RemoveField(
            model_name="tenantsite",
            name="admin_deployment_provider",
        ),
        migrations.RemoveField(
            model_name="tenantsite",
            name="admin_deployment_domain",
        ),
    ]
