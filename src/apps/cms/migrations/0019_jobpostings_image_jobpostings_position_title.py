# Generated manually for the job posting editor improvements.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("cms", "0018_jobpostings"),
    ]

    operations = [
        migrations.AddField(
            model_name="jobpostings",
            name="position_title",
            field=models.CharField(
                default="",
                help_text="The role applicants will see, for example Bakery Manager.",
                max_length=255,
                verbose_name="Job title",
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="jobpostings",
            name="image",
            field=models.URLField(
                blank=True,
                help_text="Choose a bakery or team photo from the media library.",
                verbose_name="Job photo",
            ),
        ),
    ]
