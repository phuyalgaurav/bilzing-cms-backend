from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cms", "0031_identity_offer_event_media")]

    operations = [
        migrations.AddField(
            model_name="teammembers",
            name="credentials",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="teammembers",
            name="jurisdictions",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="teammembers",
            name="languages",
            field=models.JSONField(blank=True, default=list),
        ),
    ]
