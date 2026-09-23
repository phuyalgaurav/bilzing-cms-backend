from django.db import migrations, models

from apps.tenants.experiences import default_experience


def legacy_experience(_apps, schema_editor):
    model = _apps.get_model("tenants", "TenantSite")
    model.objects.using(schema_editor.connection.alias).update(
        site_experience={"id": "legacy", "version": 1, "variant": "default", "settings": {}},
        site_draft_experience={"id": "legacy", "version": 1, "variant": "default", "settings": {}},
    )


class Migration(migrations.Migration):
    dependencies = [("tenants", "0013_automatic_tenant_slug_and_optional_domain")]

    operations = [
        migrations.AddField(
            model_name="tenantsite",
            name="site_experience",
            field=models.JSONField(blank=True, default=default_experience),
        ),
        migrations.AddField(
            model_name="tenantsite",
            name="site_draft_experience",
            field=models.JSONField(blank=True, default=default_experience),
        ),
        migrations.RunPython(legacy_experience, migrations.RunPython.noop),
    ]
