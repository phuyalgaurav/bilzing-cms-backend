import json
from base64 import b64decode
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.users.models import CustomUser
from config.r2 import normalize_r2_endpoint

from .admin import TenantSiteAdmin, TenantSiteAdminForm
from .context import get_current_tenant_key
from .models import TenantSite, tenant_branding_upload_path
from .modules import BASE_MODULES, configuration_payload, resolve_modules
from .presentation import normalized_sidebar_navigation
from .storage import TenantBrandingStorage
from .theme import DEFAULT_ADMIN_THEME, default_admin_theme


class R2ConfigurationTests(SimpleTestCase):
    def test_account_endpoint_is_left_unchanged(self):
        self.assertEqual(
            normalize_r2_endpoint(
                "https://account.r2.cloudflarestorage.com", "bilzing"
            ),
            "https://account.r2.cloudflarestorage.com",
        )

    def test_bucket_suffix_is_removed_from_s3_endpoint(self):
        self.assertEqual(
            normalize_r2_endpoint(
                "https://account.r2.cloudflarestorage.com/bilzing/", "bilzing"
            ),
            "https://account.r2.cloudflarestorage.com",
        )

    def test_unrelated_endpoint_path_is_preserved(self):
        self.assertEqual(
            normalize_r2_endpoint("https://storage.example.com/s3", "bilzing"),
            "https://storage.example.com/s3",
        )


class TenantCleanupTests(SimpleTestCase):
    @patch("apps.tenants.services.tenant_cleanup.default_storage")
    def test_storage_cleanup_activates_the_tenant_namespace(self, storage):
        from .services.tenant_cleanup import _delete_tenant_storage

        storage.connection = None
        storage.delete.side_effect = lambda _name: self.assertEqual(
            get_current_tenant_key(), "cleanup-tenant"
        )

        _delete_tenant_storage("cleanup-tenant", ["media/example.jpg"])

        storage.delete.assert_called_once_with("media/example.jpg")


class ModuleConfigurationTests(TestCase):
    def _tenant(self, tenant_key="managed-tenant"):
        with patch("apps.tenants.tasks.provision_tenant_task.delay"):
            return TenantSite.objects.create(
                name="Managed Tenant",
                tenant_key=tenant_key,
                domain=f"{tenant_key}.example.com",
                admin_email=f"owner@{tenant_key}.example.com",
            )

    def test_manage_cms_opens_the_full_tenant_scoped_admin_index(self):
        operator = CustomUser.objects.create_superuser(
            "operator@example.com", "Operator-password-726!"
        )
        tenant = self._tenant()
        self.client.force_login(operator)

        response = self.client.post(
            reverse("admin:tenants_tenantsite_manage_cms", args=(tenant.pk,))
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"],
            reverse("admin:tenants_tenantsite_cms_hub", args=(tenant.pk,)),
        )
        self.assertEqual(self.client.session["cms_admin_tenant_key"], tenant.tenant_key)

    @patch("apps.tenants.admin.delete_tenant_resources")
    def test_admin_tenant_delete_runs_infrastructure_cleanup_first(self, cleanup):
        operator = CustomUser.objects.create_superuser(
            "operator@example.com", "Operator-password-726!"
        )
        tenant = self._tenant("delete-tenant")
        self.client.force_login(operator)

        response = self.client.post(
            reverse("admin:tenants_tenantsite_delete", args=(tenant.pk,)),
            {"post": "yes"},
        )

        self.assertEqual(response.status_code, 302)
        cleanup.assert_called_once()
        self.assertFalse(TenantSite.objects.filter(pk=tenant.pk).exists())

    def test_django_admin_creates_tenant_owner_credentials_before_provisioning(self):
        operator = CustomUser.objects.create_superuser(
            "operator@example.com", "Operator-password-726!"
        )
        self.client.force_login(operator)

        with (
            patch("apps.tenants.tasks.provision_tenant_task.delay") as provision,
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self.client.post(
                reverse("admin:tenants_tenantsite_add"),
                {
                    "name": "Credential Tenant",
                    "tenant_key": "credential-tenant",
                    "domain": "credential.example.com",
                    "admin_email": "owner@credential.example.com",
                    "admin_password": "A9!River-Cobalt-Quartz-726",
                    "confirm_admin_password": "A9!River-Cobalt-Quartz-726",
                    "module_preset": "general_business",
                    "enabled_modules": ["blog"],
                    "seed_dummy_data": "on",
                    "provision_admin_frontend": "on",
                    "admin_theme": json.dumps(default_admin_theme()),
                    "is_active": "on",
                    "_save": "Save",
                },
            )

        self.assertEqual(response.status_code, 302)
        tenant = TenantSite.objects.get(tenant_key="credential-tenant")
        owner = CustomUser.objects.get(email=tenant.admin_email)
        self.assertTrue(owner.check_password("A9!River-Cobalt-Quartz-726"))
        self.assertFalse(owner.is_staff)
        provision.assert_called_once_with(tenant.pk)
        self.assertEqual(len(mail.outbox), 0)

    def test_preset_is_customizable_but_base_modules_are_mandatory(self):
        selection = resolve_modules("hotel", ["booking", "reviews"])

        self.assertEqual(
            selection.enabled_modules,
            (*BASE_MODULES, "booking", "reviews"),
        )

    def test_configuration_payload_references_known_modules(self):
        payload = configuration_payload()
        known = set(payload["module_catalog"])

        for preset in payload["presets"].values():
            self.assertLessEqual(set(preset["modules"]), known)

    def test_django_admin_form_saves_only_checked_and_base_modules(self):
        form = TenantSiteAdminForm(
            data={
                "name": "New Restaurant",
                "tenant_key": "new-restaurant",
                "domain": "restaurant.example",
                "admin_email": "owner@example.com",
                "admin_password": "A9!River-Cobalt-Quartz-726",
                "confirm_admin_password": "A9!River-Cobalt-Quartz-726",
                "module_preset": "restaurant",
                "enabled_modules": ["orders", "menu_management"],
                "sidebar_navigation": (
                    "Kitchen: menu_management\nSales: orders\nSettings: settings"
                ),
                "dashboard_widgets": ["tools", "recent"],
                "admin_theme": "{}",
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            form.cleaned_data["enabled_modules"],
            [*BASE_MODULES, "orders", "menu_management"],
        )
        presets = json.loads(
            form.fields["module_preset"].widget.attrs["data-module-presets"]
        )
        self.assertIn("orders", presets["restaurant"])
        self.assertIn("tenants/admin/tenant_modules.js", str(form.media))
        self.assertIn("visual2", str(form.media))
        sidebar_widget = form.fields["sidebar_navigation"].widget
        self.assertIn("tenant-sidebar-source", sidebar_widget.attrs["class"])
        self.assertEqual(
            json.loads(sidebar_widget.attrs["data-module-labels"])["orders"],
            "Orders",
        )
        self.assertEqual(
            json.loads(sidebar_widget.attrs["data-default-navigation"])[-1],
            {"label": "Settings", "items": ["settings"]},
        )
        self.assertEqual(form.cleaned_data["admin_theme"], DEFAULT_ADMIN_THEME)
        self.assertEqual(
            form.cleaned_data["sidebar_navigation"],
            [
                {"label": "Kitchen", "items": ["menu_management"]},
                {"label": "Sales", "items": ["orders"]},
                {"label": "Settings", "items": ["settings"]},
            ],
        )
        self.assertEqual(form.cleaned_data["dashboard_widgets"], ["tools", "recent"])

    def test_sidebar_navigation_restores_enabled_tools_without_reordering_custom_items(
        self,
    ):
        navigation = normalized_sidebar_navigation(
            [
                {"label": "Kitchen", "items": ["menu_management"]},
                {"label": "Settings", "items": ["settings"]},
            ],
            [*BASE_MODULES, "orders", "menu_management"],
        )

        self.assertEqual(
            navigation[0], {"label": "Kitchen", "items": ["menu_management"]}
        )
        self.assertEqual(
            navigation[1], {"label": "Settings", "items": ["settings"]}
        )
        self.assertEqual(navigation[2], {"label": "Sales", "items": ["orders"]})

    def test_sidebar_navigation_form_rejects_duplicate_items(self):
        form = TenantSiteAdminForm(
            data={
                "name": "Duplicate Layout",
                "tenant_key": "duplicate-layout",
                "domain": "duplicate.example",
                "admin_email": "owner@example.com",
                "admin_password": "A9!River-Cobalt-Quartz-726",
                "confirm_admin_password": "A9!River-Cobalt-Quartz-726",
                "module_preset": "restaurant",
                "enabled_modules": ["orders"],
                "sidebar_navigation": "Sales: orders\nAgain: orders",
                "admin_theme": "{}",
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("listed more than once", str(form.errors))

    def test_admin_theme_is_prefilled_and_preserves_custom_values(self):
        form = TenantSiteAdminForm()
        self.assertEqual(form.initial["admin_theme"], DEFAULT_ADMIN_THEME)

        tenant_theme = default_admin_theme()
        tenant_theme["primary_color"] = "#d4ff00"
        form = TenantSiteAdminForm(
            data={
                "name": "Custom Theme",
                "tenant_key": "custom-theme",
                "domain": "theme.example",
                "admin_email": "owner@example.com",
                "admin_password": "A9!River-Cobalt-Quartz-726",
                "confirm_admin_password": "A9!River-Cobalt-Quartz-726",
                "module_preset": "general_business",
                "enabled_modules": [],
                "admin_theme": json.dumps(tenant_theme),
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["admin_theme"]["primary_color"], "#d4ff00")
        self.assertIn("login_background_url", form.cleaned_data["admin_theme"])

    def test_branding_is_uploaded_instead_of_entering_image_urls(self):
        image = SimpleUploadedFile(
            "brand.png",
            b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
            ),
            content_type="image/png",
        )
        form = TenantSiteAdminForm(
            data={
                "name": "Branded CMS",
                "tenant_key": "branded-cms",
                "domain": "branded.example",
                "admin_email": "owner@example.com",
                "admin_password": "A9!River-Cobalt-Quartz-726",
                "confirm_admin_password": "A9!River-Cobalt-Quartz-726",
                "module_preset": "general_business",
                "enabled_modules": [],
                "admin_theme": json.dumps(default_admin_theme()),
            },
            files={"admin_logo": image},
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["admin_logo"].name, "brand.png")
        self.assertIn("admin_favicon", form.fields)
        self.assertIn("admin_login_background", form.fields)
        self.assertNotIn("logo_url", form.fields)
        self.assertNotIn("favicon_url", form.fields)
        self.assertNotIn("login_background_url", form.fields)

    def test_branding_uploads_use_the_tenant_s3_namespace(self):
        tenant = TenantSite(tenant_key="branded-cms")

        path = tenant_branding_upload_path(tenant, "My Brand Logo.png")

        self.assertTrue(path.startswith("tenants/branded-cms/branding/"))
        self.assertTrue(path.endswith("-My_Brand_Logo.png"))
        self.assertIsInstance(
            TenantSite._meta.get_field("admin_logo").storage,
            TenantBrandingStorage,
        )

    def test_admin_theme_rejects_unknown_layout_choices(self):
        theme = default_admin_theme()
        theme["sidebar_position"] = "top"
        form = TenantSiteAdminForm(
            data={
                "name": "Invalid Theme",
                "tenant_key": "invalid-theme",
                "domain": "invalid.example",
                "admin_email": "owner@example.com",
                "admin_password": "A9!River-Cobalt-Quartz-726",
                "confirm_admin_password": "A9!River-Cobalt-Quartz-726",
                "module_preset": "general_business",
                "enabled_modules": [],
                "admin_theme": json.dumps(theme),
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("sidebar_position must be left or right", str(form.errors))

    def test_tenant_form_builds_public_capabilities_without_role_controls(self):
        form = TenantSiteAdminForm(
            data={
                "name": "Controlled Restaurant",
                "tenant_key": "controlled-restaurant",
                "domain": "controlled.example",
                "admin_email": "owner@example.com",
                "admin_password": "A9!River-Cobalt-Quartz-726",
                "confirm_admin_password": "A9!River-Cobalt-Quartz-726",
                "module_preset": "restaurant",
                "enabled_modules": ["orders", "contact_management"],
                "public_read_resources": ["contact_management/forms"],
                "public_create_resources": ["contact_management/inquiries"],
                "admin_theme": json.dumps(default_admin_theme()),
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            form.cleaned_data["public_capabilities"]["contact_management"],
            {"read": ["forms"], "create": ["inquiries"]},
        )
        self.assertNotIn("role_permissions", form.fields)
        self.assertFalse(any(name.startswith("role_") for name in form.fields))
        self.assertNotIn(
            "Staff role policies",
            [heading for heading, _options in TenantSiteAdmin.fieldsets],
        )

    def test_structured_theme_controls_are_authoritative(self):
        form = TenantSiteAdminForm(
            data={
                "name": "Controlled Theme",
                "tenant_key": "controlled-theme",
                "domain": "controlled-theme.example",
                "admin_email": "owner@example.com",
                "admin_password": "A9!River-Cobalt-Quartz-726",
                "confirm_admin_password": "A9!River-Cobalt-Quartz-726",
                "module_preset": "general_business",
                "enabled_modules": [],
                "admin_theme": json.dumps(default_admin_theme()),
                "brand_name": "Northstar Console",
                "primary_color": "#112233",
                "content_width": "full",
                "density": "compact",
                "show_sidebar_search": "on",
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        theme = form.cleaned_data["admin_theme"]
        self.assertEqual(theme["brand_name"], "Northstar Console")
        self.assertEqual(theme["primary_color"], "#112233")
        self.assertEqual(theme["content_width"], "full")
        self.assertEqual(theme["density"], "compact")
        self.assertTrue(theme["show_sidebar_search"])
        self.assertFalse(theme["show_breadcrumbs"])

    def test_direct_theme_json_edit_is_authoritative_over_visual_controls(self):
        theme = default_admin_theme()
        theme["primary_color"] = "#d4ff00"
        theme["brand_name"] = "JSON-controlled admin"
        form = TenantSiteAdminForm(
            data={
                "name": "JSON Theme",
                "tenant_key": "json-theme",
                "domain": "json-theme.example",
                "admin_email": "owner@example.com",
                "admin_password": "A9!River-Cobalt-Quartz-726",
                "confirm_admin_password": "A9!River-Cobalt-Quartz-726",
                "module_preset": "general_business",
                "enabled_modules": [],
                "admin_theme": json.dumps(theme),
                "primary_color": "#112233",
                "brand_name": "Visual value",
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["admin_theme"]["primary_color"], "#d4ff00")
        self.assertEqual(
            form.cleaned_data["admin_theme"]["brand_name"],
            "JSON-controlled admin",
        )

    def test_existing_tenant_json_edit_does_not_need_browser_source_marker(self):
        tenant = self._tenant("existing-json-theme")
        theme = default_admin_theme()
        theme.update(
            {
                "primary_color": "#b23a5c",
                "background_color": "#1a0e12",
                "heading_font_family": "Fraunces",
            }
        )
        form = TenantSiteAdminForm(
            instance=tenant,
            data={
                "name": tenant.name,
                "tenant_key": tenant.tenant_key,
                "domain": tenant.domain,
                "admin_email": tenant.admin_email,
                "admin_password": "A9!River-Cobalt-Quartz-726",
                "confirm_admin_password": "A9!River-Cobalt-Quartz-726",
                "module_preset": tenant.module_preset,
                "enabled_modules": tenant.enabled_modules,
                "admin_theme": json.dumps(theme),
                "primary_color": "#2563eb",
                "background_color": "#f5f6f8",
                "heading_font_family": "Geist",
            },
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["admin_theme"]["primary_color"], "#b23a5c")
        self.assertEqual(
            form.cleaned_data["admin_theme"]["background_color"], "#1a0e12"
        )
        self.assertEqual(
            form.cleaned_data["admin_theme"]["heading_font_family"], "Fraunces"
        )


@override_settings(
    VERCEL_TOKEN="token",
    VERCEL_TEAM_ID="team_1",
    VERCEL_PROJECT_PREFIX="cms",
    ADMIN_PANEL_REPOSITORY="123456789",
)
class VercelServiceTests(SimpleTestCase):
    def test_admin_domain_is_namespaced_below_the_public_site_domain(self):
        from .services.admin_frontend import admin_domain_for

        self.assertEqual(
            admin_domain_for("ganapati-bakers.bilzing.com"),
            "admin.ganapati-bakers.bilzing.com",
        )
        self.assertEqual(
            admin_domain_for("admin.ganapati-bakers.bilzing.com"),
            "admin.ganapati-bakers.bilzing.com",
        )

    @override_settings(ADMIN_PANEL_DEPLOYMENT_MODE="vercel")
    @patch("apps.tenants.services.admin_frontend.deploy_tenant_admin_to_vercel")
    def test_new_deployment_uses_dedicated_admin_subdomain(self, deploy):
        from .services.admin_frontend import deploy_tenant_admin

        deploy.return_value = {
            "url": "https://admin.ganapati-bakers.bilzing.com",
            "domain": "admin.ganapati-bakers.bilzing.com",
        }
        tenant = Mock(
            tenant_key="ganapati-bakers",
            domain="ganapati-bakers.bilzing.com",
            admin_theme={},
            module_preset="restaurant",
            enabled_modules=BASE_MODULES,
        )

        result = deploy_tenant_admin(tenant)

        self.assertEqual(result["provider"], "vercel")
        self.assertEqual(
            deploy.call_args.args[-1],
            "admin.ganapati-bakers.bilzing.com",
        )

    @patch("apps.tenants.services.admin_frontend.delete_tenant_admin_from_vercel")
    def test_deletion_uses_the_domain_recorded_by_the_deployment(self, delete):
        from .services.admin_frontend import delete_tenant_admin

        tenant = Mock(
            tenant_key="acme",
            domain="new.example.com",
            admin_deployment_domain="deployed.example.com",
            admin_deployment_provider="vercel",
        )

        delete_tenant_admin(tenant)

        delete.assert_called_once_with("acme", "deployed.example.com")

    @patch("apps.tenants.services.admin_frontend.delete_tenant_admin_from_vercel")
    def test_deletion_fallback_never_targets_the_public_site_domain(self, delete):
        from .services.admin_frontend import delete_tenant_admin

        tenant = Mock(
            tenant_key="acme",
            domain="acme.bilzing.com",
            admin_deployment_domain="",
            admin_deployment_provider="vercel",
        )

        delete_tenant_admin(tenant)

        delete.assert_called_once_with("acme", "admin.acme.bilzing.com")

    @override_settings(ADMIN_PANEL_REPOSITORY="phuyalgaurav/bilzing-cms-admin")
    @patch("apps.tenants.services.vercel.requests.post")
    @patch("apps.tenants.services.vercel.requests.get")
    def test_rejects_a_repository_slug_before_provisioning(self, get, post):
        from .services.vercel import (
            VercelConfigurationError,
            deploy_tenant_admin_to_vercel,
        )

        with self.assertRaisesMessage(
            VercelConfigurationError,
            "must be the numeric GitHub repository ID",
        ):
            deploy_tenant_admin_to_vercel(
                "acme",
                "https://api.example.com",
                {},
                "general_business",
                BASE_MODULES,
                "acme.example.com",
            )

        get.assert_not_called()
        post.assert_not_called()

    @patch("apps.tenants.services.vercel.requests.post")
    @patch("apps.tenants.services.vercel.requests.get")
    def test_creates_project_upserts_environment_then_deploys(self, get, post):
        from .services.vercel import deploy_tenant_admin_to_vercel

        missing = Mock(status_code=404)
        project = Mock(status_code=200)
        project.json.return_value = {"id": "prj_tenant"}
        environment = Mock(status_code=200)
        domain = Mock(status_code=201)
        deployment = Mock(status_code=200)
        deployment.json.return_value = {
            "id": "dpl_1",
            "url": "cms-acme.vercel.app",
        }
        get.return_value = missing
        post.side_effect = [project, environment, domain, deployment]

        result = deploy_tenant_admin_to_vercel(
            "acme",
            "https://api.example.com",
            {"brand_name": "Acme", "primary_color": "#123456"},
            "retail",
            [*BASE_MODULES, "product_catalog", "orders"],
            "acme.example.com",
        )

        self.assertEqual(result["url"], "https://cms-acme.vercel.app")
        env_call = post.call_args_list[1]
        self.assertEqual(env_call.kwargs["params"]["upsert"], "true")
        self.assertEqual(
            {item["key"] for item in env_call.kwargs["json"]},
            {
                "NEXT_PUBLIC_TENANT_KEY",
                "NEXT_PUBLIC_API_URL",
                "NEXT_PUBLIC_ADMIN_THEME",
                "NEXT_PUBLIC_MODULE_PRESET",
                "NEXT_PUBLIC_ENABLED_MODULES",
            },
        )
        environment_values = {
            item["key"]: item["value"] for item in env_call.kwargs["json"]
        }
        self.assertEqual(environment_values["NEXT_PUBLIC_MODULE_PRESET"], "retail")
        self.assertEqual(
            json.loads(environment_values["NEXT_PUBLIC_ENABLED_MODULES"]),
            [*BASE_MODULES, "product_catalog", "orders"],
        )
        domain_call = post.call_args_list[2]
        self.assertEqual(domain_call.kwargs["json"], {"name": "acme.example.com"})
        deployment_call = post.call_args_list[3]
        self.assertNotIn("env", deployment_call.kwargs["json"])
        self.assertEqual(deployment_call.kwargs["json"]["project"], "prj_tenant")
        self.assertEqual(deployment_call.kwargs["json"]["target"], "production")
        self.assertEqual(deployment_call.kwargs["json"]["gitSource"]["ref"], "main")

    @patch("apps.tenants.services.vercel.configure_tenant_domain")
    @patch("apps.tenants.services.vercel.requests.post")
    @patch("apps.tenants.services.vercel.requests.get")
    def test_uses_the_cloudflare_custom_domain_as_the_tenant_url(
        self, get, post, configure_dns
    ):
        from .services.vercel import deploy_tenant_admin_to_vercel

        configure_dns.return_value = {"status": "created", "zone": "example.com"}
        existing_project = Mock(status_code=200)
        existing_project.json.return_value = {"id": "prj_tenant"}
        environment = Mock(status_code=200)
        domain = Mock(status_code=201)
        domain.content = b"{}"
        domain.json.return_value = {}
        deployment = Mock(status_code=200)
        deployment.json.return_value = {"id": "dpl_1", "url": "cms-acme.vercel.app"}
        get.return_value = existing_project
        post.side_effect = [environment, domain, deployment]

        result = deploy_tenant_admin_to_vercel(
            "acme",
            "https://api.example.com",
            {},
            "general_business",
            BASE_MODULES,
            "admin.example.com",
        )

        self.assertEqual(result["url"], "https://admin.example.com")
        self.assertEqual(result["deployment_url"], "https://cms-acme.vercel.app")
        self.assertEqual(result["domain"], "admin.example.com")

    @patch("apps.tenants.services.vercel.configure_tenant_domain")
    @patch("apps.tenants.services.vercel.requests.post")
    @patch("apps.tenants.services.vercel.requests.get")
    def test_fails_after_deploying_but_does_not_publish_a_broken_domain(
        self, get, post, configure_dns
    ):
        from .services.vercel import (
            VercelConfigurationError,
            deploy_tenant_admin_to_vercel,
        )

        existing_project = Mock(status_code=200)
        existing_project.json.return_value = {"id": "prj_tenant"}
        environment = Mock(status_code=200)
        domain = Mock(status_code=201, content=b"{}")
        domain.json.return_value = {}
        deployment = Mock(status_code=200, ok=True)
        deployment.json.return_value = {
            "id": "dpl_1",
            "url": "cms-acme.vercel.app",
        }
        get.return_value = existing_project
        post.side_effect = [environment, domain, deployment]
        configure_dns.return_value = {"status": "error", "message": "zone unavailable"}

        with self.assertRaisesMessage(VercelConfigurationError, "zone unavailable"):
            deploy_tenant_admin_to_vercel(
                "acme",
                "https://api.example.com",
                {},
                "general_business",
                BASE_MODULES,
                "admin.example.com",
            )

        self.assertEqual(post.call_count, 3)

    @patch("apps.tenants.services.vercel.remove_tenant_domain")
    @patch("apps.tenants.services.vercel.requests.delete")
    def test_deployment_deletion_detaches_domain_before_project_and_dns(
        self, delete, remove_dns
    ):
        from .services.vercel import delete_tenant_admin_from_vercel

        detached = Mock(status_code=204)
        deleted_project = Mock(status_code=204)
        delete.side_effect = [detached, deleted_project]
        remove_dns.return_value = {"status": "deleted"}

        result = delete_tenant_admin_from_vercel("acme", "admin.example.com")

        self.assertEqual(result["domain"], "deleted")
        self.assertEqual(result["project"], "deleted")
        self.assertEqual(result["dns"], {"status": "deleted"})
        self.assertIn(
            "/v9/projects/cms-acme/domains/admin.example.com",
            delete.call_args_list[0].args[0],
        )
        self.assertIn("/v9/projects/cms-acme", delete.call_args_list[1].args[0])

    @patch("apps.tenants.services.vercel.configure_tenant_domain")
    @patch("apps.tenants.services.vercel._add_project_domain")
    @patch("apps.tenants.services.vercel._upsert_environment")
    @patch("apps.tenants.services.vercel._ensure_project")
    @patch("apps.tenants.services.vercel.requests.post")
    def test_explains_missing_vercel_github_access(self, post, *_):
        from .services.vercel import (
            VercelConfigurationError,
            deploy_tenant_admin_to_vercel,
        )

        deployment = Mock(status_code=400)
        deployment.ok = False
        deployment.text = '{"error":{"code":"incorrect_git_source_info"}}'
        post.return_value = deployment

        with self.assertRaisesMessage(
            VercelConfigurationError,
            "Vercel cannot access the configured GitHub repository",
        ):
            deploy_tenant_admin_to_vercel(
                "acme",
                "https://api.example.com",
                {},
                "general_business",
                BASE_MODULES,
                "acme.example.com",
            )


class LocalAdminServiceTests(SimpleTestCase):
    @patch("apps.tenants.services.local_admin.time.sleep")
    @patch("apps.tenants.services.local_admin.subprocess.Popen")
    @patch("apps.tenants.services.local_admin._install_dependencies")
    @patch("apps.tenants.services.local_admin._available_port", return_value=3042)
    def test_copies_one_source_repo_and_starts_configured_instance(
        self, available_port, install, popen, sleep
    ):
        process = Mock(pid=4210)
        process.poll.return_value = None
        popen.return_value = process

        with TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "canonical-admin"
            deployments = root / "deployments"
            source.mkdir()
            (source / "package.json").write_text("{}", encoding="utf-8")
            (source / "app.tsx").write_text("export default {};", encoding="utf-8")
            (source / ".git").mkdir()

            with override_settings(
                ADMIN_PANEL_TEMPLATE_DIR=str(source),
                ADMIN_PANEL_DEPLOYMENTS_DIR=str(deployments),
                ADMIN_PANEL_LOCAL_HOST="localhost",
                ADMIN_PANEL_LOCAL_DEV_COMMAND=(
                    "npm run dev -- --hostname 0.0.0.0 --port {port}"
                ),
            ):
                from .services.local_admin import deploy_tenant_admin_locally

                result = deploy_tenant_admin_locally(
                    "acme",
                    "http://localhost:8000",
                    "http://web:8000",
                    {"brand_name": "Acme"},
                    "portfolio",
                    [*BASE_MODULES, "gallery"],
                )

            workspace = deployments / "acme"
            self.assertEqual(result["url"], "http://localhost:3042")
            self.assertTrue((workspace / "app.tsx").is_file())
            self.assertFalse((workspace / ".git").exists())
            config = json.loads(
                (workspace / "tenant-admin-config.json").read_text(encoding="utf-8")
            )
            self.assertEqual(config["theme"]["brand_name"], "Acme")
            self.assertEqual(config["module_preset"], "portfolio")
            self.assertEqual(config["enabled_modules"], [*BASE_MODULES, "gallery"])
            environment = (workspace / ".env.local").read_text(encoding="utf-8")
            self.assertIn("NEXT_PUBLIC_MODULE_PRESET=portfolio", environment)
            self.assertIn("CMS_API_INTERNAL_URL=http://web:8000", environment)
            install.assert_called_once_with(workspace.resolve())
            popen.assert_called_once()

    @patch("apps.tenants.services.local_admin._stop_admin_process", return_value=True)
    def test_deletes_local_workspace_after_stopping_process(self, stop):
        with TemporaryDirectory() as temporary_directory:
            deployments = Path(temporary_directory)
            workspace = deployments / "acme"
            workspace.mkdir()
            (workspace / "package.json").write_text("{}", encoding="utf-8")

            with override_settings(ADMIN_PANEL_DEPLOYMENTS_DIR=str(deployments)):
                from .services.local_admin import delete_tenant_admin_locally

                result = delete_tenant_admin_locally("acme")

            self.assertEqual(result, {"status": "deleted", "stopped": True})
            self.assertFalse(workspace.exists())
            stop.assert_called_once_with(workspace.resolve())

    @patch("apps.tenants.services.local_admin._start_admin_process")
    @patch("apps.tenants.services.local_admin.socket.socket")
    def test_restores_saved_admin_on_its_existing_port(self, socket_factory, start):
        socket_factory.return_value.__enter__.return_value.connect_ex.return_value = 1

        with TemporaryDirectory() as temporary_directory:
            deployments = Path(temporary_directory)
            workspace = deployments / "acme"
            workspace.mkdir()
            (workspace / "package.json").write_text("{}", encoding="utf-8")
            (workspace / ".env.local").write_text(
                "NEXT_PUBLIC_TENANT_KEY=acme\n", encoding="utf-8"
            )

            with override_settings(
                ADMIN_PANEL_DEPLOYMENTS_DIR=str(deployments),
                ADMIN_PANEL_LOCAL_PORT_START=3000,
                ADMIN_PANEL_LOCAL_PORT_COUNT=100,
            ):
                from .services.local_admin import restore_tenant_admin_locally

                result = restore_tenant_admin_locally("acme", "http://localhost:3042")

        self.assertEqual(result, {"url": "http://localhost:3042", "started": True})
        start.assert_called_once_with(workspace.resolve(), 3042)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="Bilzing CMS <cms@example.com>",
)
class BrevoEmailServiceTests(SimpleTestCase):
    def test_invitation_has_plain_text_and_html_bodies(self):
        from .services.brevo_email import send_employee_invitation

        result = send_employee_invitation(
            "admin@example.com",
            "Acme & Sons",
            "https://admin.example.com/invite?token=signed-token",
        )

        self.assertEqual(result, 1)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["admin@example.com"])
        self.assertEqual(message.from_email, "Bilzing CMS <cms@example.com>")
        self.assertIn("Acme & Sons", message.subject)
        self.assertIn("Accept invitation:", message.body)
        self.assertIn("expires in 7 days", message.body)
        self.assertEqual(message.alternatives[0].mimetype, "text/html")
        self.assertIn("Acme &amp; Sons", message.alternatives[0].content)
        self.assertIn("Accept invitation", message.alternatives[0].content)

    def test_password_reset_has_workspace_expiry_and_security_guidance(self):
        from .services.brevo_email import send_password_reset

        result = send_password_reset(
            "admin@example.com",
            "Acme",
            "https://admin.example.com/reset-password?token=signed-token",
        )

        self.assertEqual(result, 1)
        message = mail.outbox[0]
        self.assertEqual(message.subject, "Reset your password for Acme")
        self.assertIn("expires in 1 hour", message.body)
        self.assertIn("did not request", message.body)
        self.assertIn("Reset password", message.alternatives[0].content)

    def test_action_url_must_be_http_or_https(self):
        from .services.brevo_email import send_employee_access

        with self.assertRaisesMessage(
            ValueError, "Email action URLs must use HTTP or HTTPS."
        ):
            send_employee_access("admin@example.com", "Acme", "javascript:alert(1)")

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST_USER="brevo-user",
        EMAIL_HOST_PASSWORD="brevo-key",
        EMAIL_USE_TLS=True,
        DEFAULT_FROM_EMAIL="Bilzing CMS <cms@bilzing.com>",
    )
    @patch("apps.tenants.management.commands.check_brevo_delivery.get_connection")
    def test_brevo_readiness_check_authenticates_and_validates_sender(
        self, get_connection
    ):
        smtp = Mock()
        smtp.mail.return_value = (250, b"Sender accepted")
        connection = get_connection.return_value
        connection.connection = smtp

        call_command("check_brevo_delivery")

        get_connection.assert_called_once_with(fail_silently=False)
        connection.open.assert_called_once_with()
        smtp.mail.assert_called_once_with("cms@bilzing.com")
        smtp.rset.assert_called_once_with()
        connection.close.assert_called_once_with()

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend",
    )
    def test_brevo_readiness_check_rejects_console_backend(self):
        with self.assertRaisesMessage(
            CommandError, "The deployed backend is not configured to use SMTP."
        ):
            call_command("check_brevo_delivery")

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST_USER="",
        EMAIL_HOST_PASSWORD="",
    )
    def test_smtp_delivery_requires_brevo_credentials(self):
        from .services.brevo_email import (
            BrevoConfigurationError,
            send_password_reset,
        )

        with self.assertRaisesMessage(
            BrevoConfigurationError,
            "BREVO_SMTP_USER and BREVO_SMTP_KEY must be configured",
        ):
            send_password_reset(
                "admin@example.com", "Acme", "https://example.com/reset"
            )
