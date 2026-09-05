from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("tenants", "0008_tenantsite_branding_uploads")]

    operations = [
        migrations.AddField(
            model_name="tenantsite",
            name="site_layout",
            field=models.JSONField(blank=True, default=dict, help_text="Public page composition for the shared consumer renderer. This only describes sections; CMS resource data remains in the tenant database."),
        ),
        migrations.AddField(
            model_name="tenantsite",
            name="site_manifest_version",
            field=models.PositiveIntegerField(default=1, editable=False),
        ),
        migrations.AlterField(
            model_name="tenantsite",
            name="provision_admin_frontend",
            field=models.BooleanField(default=False, help_text="Legacy per-tenant admin deployment flag. Shared runtime admin frontends do not need a deployment per tenant."),
        ),
        migrations.CreateModel(
            name="TenantDomain",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("hostname", models.CharField(db_index=True, max_length=253, unique=True)),
                ("kind", models.CharField(choices=[("demo", "Demo"), ("custom", "Custom"), ("admin", "Admin")], max_length=20)),
                ("is_primary", models.BooleanField(default=False)),
                ("is_verified", models.BooleanField(default=False)),
                ("tenant", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="domains", to="tenants.tenantsite")),
            ],
            options={"ordering": ("tenant__name", "kind", "hostname")},
        ),
        migrations.AddConstraint(
            model_name="tenantdomain",
            constraint=models.UniqueConstraint(condition=models.Q(is_primary=True), fields=("tenant", "kind"), name="tenant_one_primary_domain_per_kind"),
        ),
    ]
