import uuid

from django.db import migrations, models


def populate_asset_ids(apps, schema_editor):
    media_block = apps.get_model("cms", "MediaBlock")
    alias = schema_editor.connection.alias
    for media_id in media_block.objects.using(alias).values_list("pk", flat=True):
        media_block.objects.using(alias).filter(pk=media_id).update(
            asset_id=uuid.uuid4()
        )


class Migration(migrations.Migration):
    dependencies = [("cms", "0020_merge_0019_migrations")]

    operations = [
        migrations.AddField(
            model_name="mediablock",
            name="asset_id",
            field=models.UUIDField(editable=False, null=True),
        ),
        migrations.RunPython(populate_asset_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="mediablock",
            name="asset_id",
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
    ]
