from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cms", "0018_jobpostings")]

    operations = [
        migrations.AddField(
            model_name="inquiries",
            name="reference_image",
            field=models.ImageField(
                blank=True,
                help_text="Optional customer reference image for cake, design, or service enquiries.",
                upload_to="inquiries/%Y/%m/",
            ),
        ),
    ]
