from urllib.parse import unquote, urlsplit

import django.db.models.deletion
from django.db import migrations, models


def normalize_path(value):
    path = unquote(urlsplit(str(value or "")).path).lstrip("/")
    return path[len("media/") :] if path.startswith("media/") else path


def migrate_primary_media(apps, schema_editor):
    MediaBlock = apps.get_model("cms", "MediaBlock")
    alias = schema_editor.connection.alias
    by_path = {}
    for media in MediaBlock.objects.using(alias).all().only("pk", "file"):
        file_name = str(media.file or "")
        if file_name:
            by_path[file_name.lstrip("/")] = media.pk
            by_path[normalize_path(file_name)] = media.pk
    for model_name in ("Services", "Products"):
        model = apps.get_model("cms", model_name)
        for item in model.objects.using(alias).exclude(image=""):
            media_pk = by_path.get(normalize_path(item.image))
            if media_pk:
                model.objects.using(alias).filter(pk=item.pk).update(media_id=media_pk)


class Migration(migrations.Migration):
    dependencies = [("cms", "0025_galleryitems_media")]

    operations = [
        migrations.AddField(
            model_name="services",
            name="media",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="services",
                to="cms.mediablock",
            ),
        ),
        migrations.AddField(
            model_name="products",
            name="media",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="products",
                to="cms.mediablock",
            ),
        ),
        migrations.RunPython(migrate_primary_media, migrations.RunPython.noop),
    ]
