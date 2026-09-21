from urllib.parse import unquote, urlsplit

import django.db.models.deletion
from django.db import migrations, models


def normalize_path(value):
    path = unquote(urlsplit(str(value or "")).path).lstrip("/")
    return path[len("media/") :] if path.startswith("media/") else path


def migrate_gallery_media(apps, schema_editor):
    GalleryItems = apps.get_model("cms", "GalleryItems")
    MediaBlock = apps.get_model("cms", "MediaBlock")
    alias = schema_editor.connection.alias
    by_path = {}
    for media in MediaBlock.objects.using(alias).all().only("pk", "file"):
        file_name = str(media.file or "")
        if file_name:
            by_path[file_name.lstrip("/")] = media.pk
            by_path[normalize_path(file_name)] = media.pk
    for item in GalleryItems.objects.using(alias).exclude(url__isnull=True).exclude(url=""):
        media_pk = by_path.get(normalize_path(item.url))
        if media_pk:
            GalleryItems.objects.using(alias).filter(pk=item.pk).update(media_id=media_pk)


class Migration(migrations.Migration):
    dependencies = [("cms", "0024_mediablock_rights")]

    operations = [
        migrations.AddField(
            model_name="galleryitems",
            name="media",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="gallery_items",
                to="cms.mediablock",
            ),
        ),
        migrations.RunPython(migrate_gallery_media, migrations.RunPython.noop),
    ]
