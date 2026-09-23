from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cms", "0032_team_member_public_profile_fields")]

    operations = [
        migrations.AddField(model_name="services", name="scope", field=models.JSONField(blank=True, default=list)),
        migrations.AddField(model_name="services", name="process", field=models.JSONField(blank=True, default=list)),
        migrations.AddField(model_name="services", name="related_practitioners", field=models.JSONField(blank=True, default=list)),
    ]
