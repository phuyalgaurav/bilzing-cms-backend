from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cms", "0013_align_publishing_visibility")]

    operations = [
        migrations.AddConstraint(
            model_name="stockmovements",
            constraint=models.UniqueConstraint(
                condition=~models.Q(reference=""),
                fields=("stock_item", "reason", "reference"),
                name="cms_stock_movement_reference_unique",
            ),
        ),
    ]
