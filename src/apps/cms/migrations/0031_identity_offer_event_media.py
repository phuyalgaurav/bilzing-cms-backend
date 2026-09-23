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
    for model_name, source, target in (("Authors", "avatar", "avatar_media_id"), ("TeamMembers", "photo", "photo_media_id"), ("Offers", "image", "media_id"), ("Events", "image", "media_id")):
        model = apps.get_model("cms", model_name)
        for item in model.objects.using(alias).exclude(**{source: ""}):
            media_pk = by_path.get(normalize_path(getattr(item, source)))
            if media_pk:
                model.objects.using(alias).filter(pk=item.pk).update(**{target: media_pk})


class Migration(migrations.Migration):
    dependencies = [("cms", "0030_public_media_refs")]
    operations = [
        migrations.AddField(model_name="authors", name="avatar_media", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="author_avatars", to="cms.mediablock")),
        migrations.AddField(model_name="teammembers", name="photo_media", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="team_member_photos", to="cms.mediablock")),
        migrations.AddField(model_name="offers", name="media", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="offers", to="cms.mediablock")),
        migrations.AddField(model_name="events", name="media", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="events", to="cms.mediablock")),
        migrations.RunPython(migrate_media, migrations.RunPython.noop),
    ]
