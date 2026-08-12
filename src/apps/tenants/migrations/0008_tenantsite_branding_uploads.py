import apps.tenants.models
import apps.tenants.storage
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tenants", "0007_tenant_capability_controls")]

    operations = [
        migrations.AddField(
            model_name="tenantsite",
            name="admin_favicon",
            field=models.ImageField(
                blank=True,
                help_text="Upload the favicon for the tenant CMS. Stored in R2.",
                storage=apps.tenants.storage.TenantBrandingStorage(),
                upload_to=apps.tenants.models.tenant_branding_upload_path,
            ),
        ),
        migrations.AddField(
            model_name="tenantsite",
            name="admin_login_background",
            field=models.ImageField(
                blank=True,
                help_text="Upload the tenant CMS login background. Stored in R2.",
                storage=apps.tenants.storage.TenantBrandingStorage(),
                upload_to=apps.tenants.models.tenant_branding_upload_path,
            ),
        ),
        migrations.AddField(
            model_name="tenantsite",
            name="admin_logo",
            field=models.ImageField(
                blank=True,
                help_text="Upload the logo shown in the tenant CMS sidebar. Stored in R2.",
                storage=apps.tenants.storage.TenantBrandingStorage(),
                upload_to=apps.tenants.models.tenant_branding_upload_path,
            ),
        ),
    ]
