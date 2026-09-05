from django.db import migrations, models


def copy_published_to_drafts(apps, schema_editor):
    TenantSite = apps.get_model("tenants", "TenantSite")
    for tenant in TenantSite.objects.using(schema_editor.connection.alias).all():
        tenant.site_theme = tenant.admin_theme or {}
        tenant.site_draft_theme = tenant.site_theme
        tenant.site_draft_layout = tenant.site_layout or {}
        tenant.site_draft_seo = tenant.site_seo or {}
        tenant.site_draft_footer = tenant.site_footer or {}
        tenant.site_draft_hero = tenant.site_hero or {}
        tenant.save(update_fields=["site_theme", "site_draft_theme", "site_draft_layout", "site_draft_seo", "site_draft_footer", "site_draft_hero"])


class Migration(migrations.Migration):
    dependencies = [("tenants", "0010_site_builder_configuration")]
    operations = [
        migrations.AddField(model_name="tenantsite", name="site_theme", field=models.JSONField(blank=True, default=dict)),
        migrations.AddField(model_name="tenantsite", name="site_draft_layout", field=models.JSONField(blank=True, default=dict)),
        migrations.AddField(model_name="tenantsite", name="site_draft_seo", field=models.JSONField(blank=True, default=dict)),
        migrations.AddField(model_name="tenantsite", name="site_draft_footer", field=models.JSONField(blank=True, default=dict)),
        migrations.AddField(model_name="tenantsite", name="site_draft_hero", field=models.JSONField(blank=True, default=dict)),
        migrations.AddField(model_name="tenantsite", name="site_draft_theme", field=models.JSONField(blank=True, default=dict)),
        migrations.AddField(model_name="tenantsite", name="site_password_hash", field=models.CharField(blank=True, max_length=255)),
        migrations.AddField(model_name="tenantsite", name="site_access_version", field=models.PositiveIntegerField(default=1, editable=False)),
        migrations.RunPython(copy_published_to_drafts, migrations.RunPython.noop),
    ]
