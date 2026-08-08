from django.db import migrations


def migrate_records(apps, schema_editor):
    from apps.cms.module_api import canonical_resource_path

    legacy_model = apps.get_model("cms", "ModuleRecord")
    if legacy_model._meta.db_table not in schema_editor.connection.introspection.table_names():
        return
    # Materialise first: tenant migrations run against PostgreSQL connections
    # where a server-side cursor cannot be kept open while inserting rows.
    database = schema_editor.connection.alias
    for record in list(legacy_model.objects.using(database).all()):
        try:
            path = canonical_resource_path(record.module_key, record.resource_type)
            model_name = "".join(part.capitalize() for part in path.replace("-", "_").split("_"))
            destination = apps.get_model("cms", model_name)
        except LookupError:
            continue
        destination_fields = {field.name for field in destination._meta.fields}
        values = {
            key: getattr(record, key)
            for key in ("title", "slug", "status", "visibility", "published_at", "sort_order", "created_at", "updated_at")
            if key in destination_fields
        }
        for key, value in (record.data or {}).items():
            mapped_key = key
            if key == "status" and "operational_status" in destination_fields:
                mapped_key = "operational_status"
            if mapped_key in destination_fields:
                values[mapped_key] = value
        if "name" in destination_fields and not values.get("name"):
            values["name"] = record.title or record.slug
        destination.objects.using(database).get_or_create(
            slug=record.slug, defaults=values
        )


class Migration(migrations.Migration):
    dependencies = [("cms", "0003_albums_analyticsevents_applications_appointments_and_more")]
    operations = [migrations.RunPython(migrate_records, migrations.RunPython.noop)]
