from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cms", "0021_mediablock_asset_id")]

    operations = [
        migrations.AddField(
            model_name="mediablock",
            name="status",
            field=models.CharField(
                choices=[("active", "Active"), ("archived", "Archived")],
                default="active",
                max_length=16,
            ),
        ),
    ]
