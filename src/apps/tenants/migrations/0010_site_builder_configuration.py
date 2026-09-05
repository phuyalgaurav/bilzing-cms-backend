from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tenants", "0009_shared_runtime_domains_and_layout")]
    operations = [
        migrations.AddField(model_name="tenantsite", name="site_access", field=models.CharField(choices=[("public", "Public"), ("password_protected", "Password protected"), ("authenticated", "Authenticated"), ("invite_only", "Invite only")], default="public", max_length=24)),
        migrations.AddField(model_name="tenantsite", name="site_footer", field=models.JSONField(blank=True, default=dict)),
        migrations.AddField(model_name="tenantsite", name="site_hero", field=models.JSONField(blank=True, default=dict)),
        migrations.AddField(model_name="tenantsite", name="site_seo", field=models.JSONField(blank=True, default=dict)),
    ]
