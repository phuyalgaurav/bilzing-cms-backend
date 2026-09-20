from urllib.parse import unquote, urlsplit

import django.db.models.deletion
from django.db import migrations, models


def normalize_path(value):
    if not value:
        return ""
    path = unquote(urlsplit(str(value)).path).lstrip("/")
    if path.startswith("media/"):
        return path[len("media/") :]
    return path


def migrate_featured_media(apps, schema_editor):
    MediaBlock = apps.get_model("cms", "MediaBlock")
    Page = apps.get_model("cms", "Page")
    Post = apps.get_model("cms", "Post")
    alias = schema_editor.connection.alias

    by_path = {}
    for media in MediaBlock.objects.using(alias).all().only("pk", "file"):
        file_name = str(media.file or "")
        normalized = normalize_path(file_name)
        if normalized:
            by_path[normalized] = media.pk
        if file_name:
            by_path[file_name.lstrip("/")] = media.pk

    for model in (Page, Post):
        for record in model.objects.using(alias).exclude(featured_image=""):
            path = normalize_path(record.featured_image)
            media_pk = by_path.get(path) or by_path.get(f"media/{path}")
            if media_pk:
                model.objects.using(alias).filter(pk=record.pk).update(
                    featured_media_id=media_pk
                )


class Migration(migrations.Migration):
    dependencies = [("cms", "0022_mediablock_status")]

    operations = [
        migrations.AddField(
            model_name="page",
            name="featured_media",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="featured_pages",
                to="cms.mediablock",
            ),
        ),
        migrations.AddField(
            model_name="post",
            name="featured_media",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="featured_posts",
                to="cms.mediablock",
            ),
        ),
        migrations.RunPython(migrate_featured_media, migrations.RunPython.noop),
    ]
