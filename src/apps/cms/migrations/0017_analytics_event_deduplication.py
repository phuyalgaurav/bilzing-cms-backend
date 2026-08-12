from django.db import migrations, models


def remove_duplicate_client_event_ids(apps, schema_editor):
    AnalyticsEvents = apps.get_model("cms", "AnalyticsEvents")
    events = AnalyticsEvents.objects.using(schema_editor.connection.alias)
    duplicate_ids = (
        events.exclude(client_event_id="")
        .values("client_event_id")
        .annotate(first_id=models.Min("id"), count=models.Count("id"))
        .filter(count__gt=1)
    )
    for duplicate in duplicate_ids.iterator():
        events.filter(
            client_event_id=duplicate["client_event_id"]
        ).exclude(id=duplicate["first_id"]).delete()


class Migration(migrations.Migration):
    dependencies = [("cms", "0016_analytics_event_attribution")]

    operations = [
        migrations.RunPython(
            remove_duplicate_client_event_ids,
            migrations.RunPython.noop,
            hints={"model_name": "analyticsevents"},
        ),
        migrations.AddConstraint(
            model_name="analyticsevents",
            constraint=models.UniqueConstraint(
                fields=("client_event_id",),
                condition=~models.Q(client_event_id=""),
                name="cms_analytics_client_event_unique",
            ),
        ),
    ]
