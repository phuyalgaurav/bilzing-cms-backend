import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tenants", "0015_alter_tenantsite_experience_defaults"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TenantSiteSnapshot",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("schema_version", models.PositiveSmallIntegerField(default=1)),
                ("content_revision", models.PositiveIntegerField()),
                ("configuration", models.JSONField()),
                ("checksum", models.CharField(editable=False, max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="published_site_snapshots",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "tenant",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="site_snapshots",
                        to="tenants.tenantsite",
                    ),
                ),
            ],
            options={
                "ordering": ("-content_revision",),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("tenant", "content_revision"),
                        name="tenant_snapshot_revision_uniq",
                    ),
                ],
            },
        ),
    ]
