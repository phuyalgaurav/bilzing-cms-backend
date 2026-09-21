from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cms", "0023_page_post_featured_media")]

    operations = [
        migrations.AddField(
            model_name="mediablock",
            name="source_url",
            field=models.URLField(blank=True),
        ),
        migrations.AddField(
            model_name="mediablock",
            name="credit",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="mediablock",
            name="copyright_owner",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="mediablock",
            name="rights_status",
            field=models.CharField(
                choices=[
                    ("unknown", "Unknown"),
                    ("cleared", "Cleared"),
                    ("restricted", "Restricted"),
                    ("expired", "Expired"),
                ],
                default="unknown",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="mediablock",
            name="rights_expires_at",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="mediablock",
            name="rights_notes",
            field=models.TextField(blank=True),
        ),
    ]
