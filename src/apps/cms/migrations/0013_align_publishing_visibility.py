from django.db import migrations


def align_publishing_visibility(apps, schema_editor):
    database_alias = schema_editor.connection.alias
    existing_tables = set(schema_editor.connection.introspection.table_names())
    for model in apps.get_models():
        fields = {field.name for field in model._meta.fields}
        if (
            model._meta.db_table not in existing_tables
            or not {"status", "visibility"}.issubset(fields)
        ):
            continue
        records = model.objects.using(database_alias)
        records.filter(status="published").update(visibility="public")
        records.exclude(status="published").update(
            visibility="private", published_at=None
        )


class Migration(migrations.Migration):
    dependencies = [("cms", "0012_convert_role_permissions_to_actions")]

    operations = [migrations.RunPython(align_publishing_visibility, migrations.RunPython.noop)]
