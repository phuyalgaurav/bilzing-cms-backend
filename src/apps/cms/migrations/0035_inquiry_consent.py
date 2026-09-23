from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cms", "0034_service_preparation")]

    operations = [
        migrations.AddField(
            model_name="inquiries",
            name="consent_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
    ]
