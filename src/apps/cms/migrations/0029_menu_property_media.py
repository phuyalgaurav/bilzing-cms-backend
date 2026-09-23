from urllib.parse import unquote, urlsplit

from django.db import migrations, models
import django.db.models.deletion


def normalize_path(value):
    path = unquote(urlsplit(str(value or "")).path).lstrip("/")
    return path[len("media/") :] if path.startswith("media/") else path


def migrate_primary_media(apps, schema_editor):
    MediaBlock = apps.get_model("cms", "MediaBlock")
    alias = schema_editor.connection.alias
    by_path = {}
    for media in MediaBlock.objects.using(alias).all().only("pk", "file"):
        name = str(media.file or "")
        if name:
            by_path[name.lstrip("/")] = media.pk
            by_path[normalize_path(name)] = media.pk
    for model_name, source in (("MenuSections", "image"), ("MenuItems", "image"), ("Properties", "featured_image")):
        model = apps.get_model("cms", model_name)
        for item in model.objects.using(alias).exclude(**{source: ""}):
            media_pk = by_path.get(normalize_path(getattr(item, source)))
            if media_pk:
                model.objects.using(alias).filter(pk=item.pk).update(**{"media_id" if model_name != "Properties" else "featured_media_id": media_pk})


class Migration(migrations.Migration):
    dependencies = [("cms", "0028_post_notice_fields")]
    operations = [
        migrations.AddField(model_name="menusections", name="media", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="menu_sections", to="cms.mediablock")),
        migrations.AddField(model_name="menuitems", name="media", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="menu_items", to="cms.mediablock")),
        migrations.AddField(model_name="properties", name="featured_media", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="featured_properties", to="cms.mediablock")),
        migrations.RunPython(migrate_primary_media, migrations.RunPython.noop),
    ]
