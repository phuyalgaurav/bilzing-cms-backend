from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cms", "0033_service_practice_fields")]

    operations = [
        migrations.AddField(
            model_name="services",
            name="preparation",
            field=models.TextField(blank=True, null=True),
        ),
    ]
