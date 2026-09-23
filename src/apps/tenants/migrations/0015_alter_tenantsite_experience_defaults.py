import apps.tenants.experiences
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tenants", "0014_tenantsite_experience")]

    operations = [
        migrations.AlterField(
            model_name="tenantsite",
            name="module_preset",
            field=models.CharField(
                choices=[
                    ("general_business", "General business"), ("dentist", "Dental clinic"),
                    ("hotel", "Hotel"), ("school", "School or educational institute"),
                    ("clinic", "Medical clinic"), ("law_firm", "Law firm"),
                    ("restaurant", "Restaurant"), ("retail", "Retail and ecommerce"),
                    ("services", "Appointment-based services"), ("real_estate", "Real estate"),
                    ("portfolio", "Portfolio or studio"),
                ], default="general_business", max_length=50,
            ),
        ),
        migrations.AlterField(
            model_name="tenantsite", name="site_draft_experience",
            field=models.JSONField(blank=True, default=apps.tenants.experiences.default_experience, help_text="Draft public experience identity and settings."),
        ),
        migrations.AlterField(
            model_name="tenantsite", name="site_experience",
            field=models.JSONField(blank=True, default=apps.tenants.experiences.default_experience, help_text="Published public experience identity and settings."),
        ),
    ]
