from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cms", "0012_convert_role_permissions_to_actions")]

    operations = [
        migrations.AlterField(
            model_name="locations",
            name="latitude",
            field=models.DecimalField(
                blank=True, decimal_places=6, max_digits=9, null=True
            ),
        ),
        migrations.AlterField(
            model_name="locations",
            name="longitude",
            field=models.DecimalField(
                blank=True, decimal_places=6, max_digits=9, null=True
            ),
        ),
    ]
