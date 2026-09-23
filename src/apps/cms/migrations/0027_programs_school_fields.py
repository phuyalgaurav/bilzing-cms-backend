from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("cms", "0026_services_products_media")]

    operations = [
        migrations.AddField(model_name="programs", name="featured_media", field=models.ForeignKey(blank=True, null=True, on_delete=models.deletion.PROTECT, related_name="featured_programs", to="cms.mediablock")),
        migrations.AddField(model_name="programs", name="programme_type", field=models.CharField(blank=True, max_length=64)),
        migrations.AddField(model_name="programs", name="award", field=models.CharField(blank=True, max_length=255)),
        migrations.AddField(model_name="programs", name="requirements", field=models.TextField(blank=True)),
        migrations.AddField(model_name="programs", name="application_start", field=models.DateField(blank=True, null=True)),
        migrations.AddField(model_name="programs", name="application_end", field=models.DateField(blank=True, null=True)),
        migrations.AddField(model_name="programs", name="curriculum", field=models.JSONField(blank=True, default=list)),
    ]
