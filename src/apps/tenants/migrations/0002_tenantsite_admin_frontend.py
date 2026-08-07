from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tenants", "0001_initial")]

    operations = [
        migrations.RenameField(
            model_name="tenantsite",
            old_name="vercel_deployment_url",
            new_name="admin_frontend_url",
        ),
        migrations.AddField(
            model_name="tenantsite",
            name="provision_admin_frontend",
            field=models.BooleanField(
                default=True,
                help_text=(
                    "Deploy a configured instance of the canonical admin frontend "
                    "while provisioning this tenant."
                ),
            ),
        ),
        migrations.AddField(
            model_name="tenantsite",
            name="admin_theme",
            field=models.JSONField(
                blank=True,
                default=dict,
                help_text=(
                    "Branding and layout tokens consumed by the canonical admin "
                    "frontend."
                ),
            ),
        ),
        migrations.AddField(
            model_name="tenantsite",
            name="admin_deployment_provider",
            field=models.CharField(
                blank=True,
                choices=[("local", "Local development"), ("vercel", "Vercel")],
                max_length=20,
            ),
        ),
    ]
