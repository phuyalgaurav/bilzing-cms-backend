from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cms", "0014_stock_movement_reference_unique")]

    operations = [
        migrations.AlterField(
            model_name="locations",
            name="latitude",
            field=models.DecimalField(
                blank=True,
                decimal_places=6,
                max_digits=9,
                null=True,
                validators=[MinValueValidator(-90), MaxValueValidator(90)],
            ),
        ),
        migrations.AlterField(
            model_name="locations",
            name="longitude",
            field=models.DecimalField(
                blank=True,
                decimal_places=6,
                max_digits=9,
                null=True,
                validators=[MinValueValidator(-180), MaxValueValidator(180)],
            ),
        ),
        migrations.AddField(
            model_name="locations",
            name="directions",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="locations",
            name="parking_info",
            field=models.TextField(blank=True),
        ),
        migrations.AlterModelOptions(
            name="locations",
            options={"verbose_name": "location", "verbose_name_plural": "locations"},
        ),
    ]
