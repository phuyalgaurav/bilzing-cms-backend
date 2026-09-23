from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cms", "0027_programs_school_fields")]

    operations = [
        migrations.AddField(model_name="post", name="notice_category", field=models.CharField(blank=True, max_length=64)),
        migrations.AddField(model_name="post", name="notice_locale", field=models.CharField(blank=True, default="en", max_length=12)),
        migrations.AddField(model_name="post", name="notice_pinned", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="post", name="notice_expires_at", field=models.DateField(blank=True, null=True)),
    ]
