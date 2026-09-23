from urllib.parse import unquote, urlsplit

from django.db import migrations, models
import django.db.models.deletion


def normalize_path(value):
    path = unquote(urlsplit(str(value or "")).path).lstrip("/")
    return path[len("media/") :] if path.startswith("media/") else path


def migrate_media(apps, schema_editor):
    MediaBlock = apps.get_model("cms", "MediaBlock")
    alias = schema_editor.connection.alias
    by_path = {}
    for media in MediaBlock.objects.using(alias).all().only("pk", "file"):
        name = str(media.file or "")
        if name:
            by_path[name.lstrip("/")] = media.pk
            by_path[normalize_path(name)] = media.pk
    for model_name, source, target in (
        ("Albums", "cover_image", "cover_media_id"),
        ("Projects", "cover_image", "cover_media_id"),
        ("Locations", "image", "media_id"),
        ("Rooms", "image", "media_id"),
        ("RoomTypes", "image", "media_id"),
    ):
        model = apps.get_model("cms", model_name)
        for item in model.objects.using(alias).exclude(**{source: ""}):
            media_pk = by_path.get(normalize_path(getattr(item, source)))
            if media_pk:
                model.objects.using(alias).filter(pk=item.pk).update(**{target: media_pk})


class Migration(migrations.Migration):
    dependencies = [("cms", "0029_menu_property_media")]
    operations = [
        migrations.AddField(model_name="albums", name="cover_media", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="cover_albums", to="cms.mediablock")),
        migrations.AddField(model_name="projects", name="cover_media", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="cover_projects", to="cms.mediablock")),
        migrations.AddField(model_name="locations", name="media", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="locations", to="cms.mediablock")),
        migrations.AddField(model_name="rooms", name="media", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="rooms", to="cms.mediablock")),
        migrations.AddField(model_name="roomtypes", name="media", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="room_types", to="cms.mediablock")),
        migrations.RunPython(migrate_media, migrations.RunPython.noop),
    ]
