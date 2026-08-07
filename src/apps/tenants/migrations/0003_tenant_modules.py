from django.db import migrations, models

import apps.tenants.modules


class Migration(migrations.Migration):
    dependencies = [("tenants", "0002_tenantsite_admin_frontend")]

    operations = [
        migrations.AddField(
            model_name="tenantsite",
            name="module_preset",
            field=models.CharField(
                choices=[
                    ("general_business", "General business"),
                    ("dentist", "Dental clinic"),
                    ("hotel", "Hotel"),
                    ("school", "School or college"),
                    ("clinic", "Medical clinic"),
                    ("law_firm", "Law firm"),
                    ("restaurant", "Restaurant"),
                    ("retail", "Retail and ecommerce"),
                    ("services", "Appointment-based services"),
                    ("real_estate", "Real estate"),
                    ("portfolio", "Portfolio or studio"),
                ],
                default="general_business",
                max_length=50,
            ),
        ),
        migrations.AddField(
            model_name="tenantsite",
            name="enabled_modules",
            field=models.JSONField(
                blank=True,
                default=apps.tenants.modules.default_enabled_modules,
                help_text=(
                    "Resolved module keys. Required base modules are always restored."
                ),
            ),
        ),
        migrations.AddField(
            model_name="tenantsite",
            name="seed_dummy_data",
            field=models.BooleanField(
                default=True,
                help_text=(
                    "Create starter pages, navigation, and preset-aware sample content."
                ),
            ),
        ),
    ]
