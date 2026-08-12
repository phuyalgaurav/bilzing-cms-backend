from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cms", "0015_location_maps_and_directions")]

    operations = [
        migrations.AddField(model_name="analyticsevents", name="client_event_id", field=models.CharField(blank=True, db_index=True, max_length=128)),
        migrations.AddField(model_name="analyticsevents", name="currency", field=models.CharField(blank=True, max_length=3)),
        migrations.AddField(model_name="analyticsevents", name="device_type", field=models.CharField(blank=True, max_length=32)),
        migrations.AddField(model_name="analyticsevents", name="duration_ms", field=models.PositiveIntegerField(blank=True, null=True)),
        migrations.AddField(model_name="analyticsevents", name="landing_page", field=models.CharField(blank=True, max_length=500)),
        migrations.AddField(model_name="analyticsevents", name="page_title", field=models.CharField(blank=True, max_length=255)),
        migrations.AddField(model_name="analyticsevents", name="referrer", field=models.CharField(blank=True, max_length=1000)),
        migrations.AddField(model_name="analyticsevents", name="utm_campaign", field=models.CharField(blank=True, max_length=255)),
        migrations.AddField(model_name="analyticsevents", name="utm_content", field=models.CharField(blank=True, max_length=255)),
        migrations.AddField(model_name="analyticsevents", name="utm_medium", field=models.CharField(blank=True, max_length=255)),
        migrations.AddField(model_name="analyticsevents", name="utm_source", field=models.CharField(blank=True, max_length=255)),
        migrations.AddField(model_name="analyticsevents", name="utm_term", field=models.CharField(blank=True, max_length=255)),
        migrations.AddField(model_name="analyticsevents", name="value", field=models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
        migrations.AlterField(model_name="analyticsevents", name="event_name", field=models.CharField(db_index=True, max_length=64)),
        migrations.AlterField(model_name="analyticsevents", name="occurred_at", field=models.DateTimeField(blank=True, db_index=True, null=True)),
        migrations.AlterField(model_name="analyticsevents", name="session_id", field=models.CharField(blank=True, db_index=True, max_length=128)),
        migrations.AlterField(model_name="analyticsevents", name="visitor_id", field=models.CharField(blank=True, db_index=True, max_length=128)),
        migrations.AlterModelOptions(name="analyticsevents", options={"verbose_name": "analytics events", "verbose_name_plural": "analytics events"}),
        migrations.AddIndex(model_name="analyticsevents", index=models.Index(fields=["occurred_at", "event_name"], name="cms_analytics_time_event")),
        migrations.AddIndex(model_name="analyticsevents", index=models.Index(fields=["session_id", "occurred_at"], name="cms_analytics_session_time")),
    ]
