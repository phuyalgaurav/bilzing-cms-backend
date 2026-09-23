from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cms", "0038_school_notice_publication_resources")]

    operations = [
        migrations.AddField(
            model_name="teammembers",
            name="specialties",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="teammembers",
            name="clinic_location_slugs",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="locations",
            name="operational_status",
            field=models.CharField(
                blank=True,
                choices=[("active", "Active"), ("inactive", "Inactive")],
                max_length=16,
                null=True,
            ),
        ),
    ]
