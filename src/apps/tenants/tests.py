import json
from base64 import b64decode
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core import mail, signing
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from rest_framework.exceptions import ValidationError

from apps.users.models import CustomUser
from config.r2 import normalize_r2_endpoint

from .admin import MODULE_GROUPS, TenantSiteAdmin, TenantSiteAdminForm
from .cache_invalidation import notify_shared_consumer_cache
from .context import get_current_tenant_key
from .models import TenantDomain, TenantSite, tenant_branding_upload_path
from .modules import (
    BASE_MODULES,
    MODULE_CATALOG,
    configuration_payload,
    resolve_modules,
)
from .presentation import normalized_sidebar_navigation
from .site_manifest import (
    _configured_feature_pages,
    _navigation_with_feature_pages,
    _section_list,
)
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

    def test_runtime_urls_use_the_shared_local_ports_without_storing_them(self):
        from .domains import runtime_url

        self.assertEqual(
            runtime_url("gaurav.demo.localhost", local_port=3000),
            "http://gaurav.demo.localhost:3000",
        )
        self.assertEqual(
            runtime_url("gaurav.admin.localhost", local_port=3002),
            "http://gaurav.admin.localhost:3002",
        )
        self.assertEqual(
            runtime_url("gaurav.demo.bilzing.com", local_port=3000),
            "https://gaurav.demo.bilzing.com",
        )


class SharedConsumerCacheInvalidationTests(SimpleTestCase):
    @override_settings(
        SHARED_CONSUMER_REVALIDATE_URL="https://consumer.example/api/revalidate",
        SHARED_CONSUMER_REVALIDATE_SECRET="test-secret",
        SHARED_CONSUMER_REVALIDATE_TIMEOUT=1.5,
    )
    @patch("apps.tenants.cache_invalidation.requests.post")
    def test_revalidation_is_tenant_scoped_and_authenticated(self, post):
        post.return_value.raise_for_status.return_value = None

        result = notify_shared_consumer_cache(
            "example", hostnames=["example.demo.bilzing.com"]
        )

        self.assertTrue(result)
        post.assert_called_once_with(
            "https://consumer.example/api/revalidate",
            headers={"Authorization": "Bearer test-secret"},
            json={
                "tenant_key": "example",
                "hostnames": ["example.demo.bilzing.com"],
            },
            timeout=1.5,
        )

    @override_settings(
        SHARED_CONSUMER_REVALIDATE_URL="",
        SHARED_CONSUMER_REVALIDATE_SECRET="",
    )
    @patch("apps.tenants.cache_invalidation.requests.post")
    def test_revalidation_is_optional_when_not_configured(self, post):
        self.assertFalse(notify_shared_consumer_cache("example", hostnames=[]))
        post.assert_not_called()


class PublicSiteFeatureTests(SimpleTestCase):
    def test_every_shared_runtime_demo_has_valid_custom_hero_source(self):
        from apps.cms.hero_validation import hero_source_error
        from apps.tenants.management.commands.seed_shared_runtime_demo import (
            TENANTS,
            sandbox_hero,
        )

        for definition in TENANTS:
            with self.subTest(tenant=definition["key"]):
                self.assertEqual(
                    hero_source_error(sandbox_hero(definition)["source"]), ""
                )

    def test_school_demo_publishes_only_intentional_feature_routes(self):
        from apps.cms.public_site import public_site_feature_payloads
        from apps.tenants.management.commands.school_demo import SCHOOL_TENANT

        tenant = SimpleNamespace(
            enabled_modules=SCHOOL_TENANT["modules"], public_capabilities={}
        )
        features = public_site_feature_payloads(
            tenant, SCHOOL_TENANT["layout"]
        )

        self.assertEqual(
            {feature["path"] for feature in features},
            {"/about", "/admissions", "/contact", "/news", "/notices", "/team", "/publications", "/gallery"},
        )
        about = next(feature for feature in features if feature["path"] == "/about")
        self.assertFalse(about["showRead"])
        news = next(feature for feature in features if feature["path"] == "/news")
        self.assertEqual(news["read"], "posts")
        self.assertTrue(news["detail"])
        notices = next(feature for feature in features if feature["path"] == "/notices")
        self.assertEqual(notices["read"], "notices")
        publications = next(feature for feature in features if feature["path"] == "/publications")
        self.assertEqual(publications["read"], "publications")

    def test_public_theme_does_not_inherit_admin_width_keywords(self):
        from apps.tenants.theme import normalized_site_theme, validate_site_theme

        theme = normalized_site_theme({}, {"content_width": "wide", "primary_color": "#123456"})
        self.assertEqual(theme["content_width"], "100%")
        self.assertEqual(theme["primary_color"], "#123456")
        self.assertEqual(validate_site_theme({}, {"content_width": "wide"})["content_width"], "100%")
        self.assertEqual(
            validate_site_theme({"presentation_style": "catalog"})[
                "presentation_style"
            ],
            "catalog",
        )

    def test_public_theme_enforces_semantic_text_contrast(self):
        from apps.tenants.theme import validate_site_theme

        theme = validate_site_theme({})
        self.assertEqual(theme["muted_text_color"], "#5f6978")
        self.assertEqual(
            validate_site_theme({"content_gutter": "clamp(20px, 4vw, 56px)"})["content_gutter"],
            "clamp(20px, 4vw, 56px)",
        )
        with self.assertRaises(DjangoValidationError) as low_body:
            validate_site_theme({"text_color": "#777777", "background_color": "#888888"})
        self.assertIn("body text on the page background", " ".join(low_body.exception.messages))
        with self.assertRaises(DjangoValidationError) as low_footer:
            validate_site_theme({"surface_color": "#ffffff", "secondary_color": "#f8f8f8"})
        self.assertIn("CTA and footer text", " ".join(low_footer.exception.messages))
        with self.assertRaises(DjangoValidationError) as transparent:
            validate_site_theme({"muted_text_color": "rgba(95, 105, 120, 0.5)"})
        self.assertIn("must be opaque colors", " ".join(transparent.exception.messages))
        with self.assertRaises(DjangoValidationError) as catalog:
            validate_site_theme({
                "presentation_style": "catalog",
                "primary_color": "#eeeeee",
                "accent_color": "#ffffff",
            })
        self.assertIn("catalog actions", " ".join(catalog.exception.messages))

    def test_every_visitor_page_uses_a_real_public_module_capability(self):
        from apps.cms.module_api import MODULE_APIS
        from apps.cms.public_site import PUBLIC_SITE_FEATURES

        self.assertEqual(len(PUBLIC_SITE_FEATURES), 39)
        self.assertEqual(
            len({feature.path for feature in PUBLIC_SITE_FEATURES}),
            len(PUBLIC_SITE_FEATURES),
        )
        for feature in PUBLIC_SITE_FEATURES:
            contract = MODULE_APIS[feature.module]
            if feature.read:
                self.assertIn(feature.read, contract.public_read)
            if feature.create:
                self.assertIn(feature.create, contract.public_create)
            self.assertTrue(feature.read or feature.create)

    def test_feature_catalog_respects_page_visibility_and_copy(self):
        from apps.cms.public_site import public_site_feature_payloads

        tenant = SimpleNamespace(
            enabled_modules=["service_catalog"], public_capabilities={}
        )
        features = public_site_feature_payloads(
            tenant,
            {
                "pages": {
                    "/services": {
                        "title": "What we do",
                        "description": "Choose a service.",
                        "show_read": False,
                        "public_path": "/work",
                    },
                    "/services/categories": {"enabled": False},
                }
            },
            include_unavailable=True,
        )

        services = next(item for item in features if item["path"] == "/work")
        categories = next(
            item for item in features if item["path"] == "/services/categories"
        )
        self.assertEqual(services["title"], "What we do")
        self.assertEqual(services["description"], "Choose a service.")
        self.assertFalse(services["showRead"])
        self.assertFalse(services["showInNavigation"])
        self.assertFalse(categories["enabled"])

    def test_feature_catalog_rejects_unsafe_public_path_override(self):
        from apps.cms.public_site import public_site_feature_payloads

        tenant = SimpleNamespace(
            enabled_modules=["service_catalog"], public_capabilities={}
        )
        for unsafe in (
            "https://example.test/work",
            "//example.test/work",
            "/work?preview=1",
            "/../work",
            "/News",
            "/news story",
        ):
            with self.subTest(public_path=unsafe):
                features = public_site_feature_payloads(
                    tenant,
                    {"pages": {"/services": {"public_path": unsafe}}},
                )
                services = next(item for item in features if item["read"] == "services")
                self.assertEqual(services["path"], "/services")

    def test_nested_feature_configuration_becomes_a_manifest_page(self):
        feature = {
            "path": "/products/categories",
            "title": "Shop by category",
            "description": "Find the right collection.",
        }
        pages = _configured_feature_pages(
            [feature],
            {
                "pages": {
                    "/products/categories": {
                        "sections": [
                            {
                                "id": "category-intro",
                                "type": "rich_text",
                                "body": "A configured introduction.",
                            }
                        ]
                    }
                }
            },
            {},
            set(),
        )

        self.assertEqual(pages[0]["path"], "/products/categories")
        self.assertEqual(pages[0]["title"], "Shop by category")
        self.assertEqual(pages[0]["sections"][0]["id"], "category-intro")

    def test_feature_capabilities_do_not_automatically_expand_navigation(self):
        navigation = _navigation_with_feature_pages(
            {"main": [{"label": "Contact", "href": "/contact"}]},
            [
                {"path": "/newsletter", "title": "Newsletter"},
                {"path": "/offers", "title": "Offers", "read": "offers"},
                {"path": "/menu", "title": "Menu", "read": "menu-items"},
            ],
            {},
        )
        self.assertEqual(
            [item["href"] for item in navigation["main"]],
            ["/contact"],
        )

    def test_feature_pages_require_explicit_navigation_opt_in(self):
        features = [
            {"path": "/services", "title": "What we do"},
            {"path": "/services/categories", "title": "Service categories"},
        ]
        layout = {
            "pages": {
                "/services": {
                    "navigation_label": "Services",
                    "show_in_navigation": True,
                },
                "/services/categories": {"show_in_navigation": False},
            }
        }

        navigation = _navigation_with_feature_pages(
            {"main": [{"label": "Home", "href": "/"}]}, features, layout
        )
        repeated = _navigation_with_feature_pages(navigation, features, layout)

        self.assertEqual(
            navigation["main"][-1], {"label": "Services", "href": "/services"}
        )
        self.assertNotIn(
            "/services/categories", {item["href"] for item in navigation["main"]}
        )
        self.assertEqual(repeated, navigation)

    def test_unconfigured_feature_pages_stay_out_of_navigation(self):
        navigation = _navigation_with_feature_pages(
            {"main": [{"label": "Home", "href": "/"}]},
            [{"path": "/portfolio", "title": "Portfolio", "read": "projects"}],
            {},
        )

        self.assertEqual(navigation["main"], [{"label": "Home", "href": "/"}])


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

    @override_settings(SHARED_FRONTEND_BASE_DOMAIN="localhost")
    @patch("apps.tenants.tasks.provision_tenant_task.delay")
    def test_model_generates_unique_internal_slugs_and_local_domains(self, provision):
        with self.captureOnCommitCallbacks(execute=True):
            first = TenantSite.objects.create(
                name="My New Shop",
                admin_email="first@example.com",
            )
            second = TenantSite.objects.create(
                name="My New Shop",
                admin_email="second@example.com",
            )

        self.assertEqual(first.tenant_key, "my-new-shop")
        self.assertEqual(first.domain, "my-new-shop.demo.localhost")
        self.assertEqual(second.tenant_key, "my-new-shop-2")
        self.assertEqual(second.domain, "my-new-shop-2.demo.localhost")
        self.assertEqual(provision.call_count, 2)

    @override_settings(
        SHARED_CONSUMER_REVALIDATE_URL="https://consumer.example/api/revalidate",
        SHARED_CONSUMER_REVALIDATE_SECRET="test-secret",
    )
    @patch("apps.tenants.cache_invalidation.requests.post")
    def test_deleted_domain_expires_its_previous_hostname(self, post):
        post.return_value.raise_for_status.return_value = None
        tenant = self._tenant("removed-domain")
        domain = TenantDomain.objects.create(
            tenant=tenant,
            hostname="removed.demo.bilzing.com",
            kind=TenantDomain.DEMO,
            is_verified=True,
        )

        with self.captureOnCommitCallbacks(execute=True):
            domain.delete()

        self.assertEqual(
            post.call_args.kwargs["json"]["hostnames"],
            ["removed.demo.bilzing.com"],
        )

    def test_shared_runtime_manifest_resolves_only_verified_public_domains(self):
        tenant = self._tenant("manifest-tenant")
        TenantDomain.objects.create(
            tenant=tenant,
            hostname="Manifest-Tenant.demo.bilzing.com:443.",
            kind=TenantDomain.DEMO,
            is_primary=True,
            is_verified=True,
        )
        with patch(
            "apps.cms.views.build_site_manifest",
            return_value={"site": {"tenant_key": tenant.tenant_key, "canonical_domain": "manifest-tenant.demo.bilzing.com"}},
        ):
            response = self.client.get(
                "/api/v1/public/site-manifest/",
                {"hostname": "manifest-tenant.demo.bilzing.com"},
            )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["site"]["tenant_key"], tenant.tenant_key)
        self.assertEqual(
            response.json()["site"]["canonical_domain"],
            "manifest-tenant.demo.bilzing.com",
        )
        self.assertEqual(
            self.client.get(
                "/api/v1/public/site-manifest/", {"hostname": "unknown.demo.bilzing.com"}
            ).status_code,
            404,
        )

    def test_password_site_requires_and_accepts_a_signed_access_grant(self):
        tenant = self._tenant("password-site")
        tenant.site_access = "password_protected"
        tenant.site_password_hash = make_password("Local-password-91")
        tenant.save(update_fields=["site_access", "site_password_hash"])
        TenantDomain.objects.create(tenant=tenant, hostname="password.localhost", kind=TenantDomain.DEMO, is_verified=True)
        url = "/api/v1/public/site-manifest/?hostname=password.localhost"
        self.assertEqual(self.client.get(url).status_code, 403)
        denied = self.client.post("/api/v1/public/site-access/", {"hostname": "password.localhost", "password": "wrong"}, content_type="application/json")
        self.assertEqual(denied.status_code, 403)
        granted = self.client.post("/api/v1/public/site-access/", {"hostname": "password.localhost", "password": "Local-password-91"}, content_type="application/json")
        self.assertEqual(granted.status_code, 200)
        with patch("apps.cms.views.build_site_manifest", return_value={"site": {"tenant_key": tenant.tenant_key}}):
            response = self.client.get(url, HTTP_X_SITE_ACCESS=granted.json()["access_token"])
        self.assertEqual(response.status_code, 200)
        self.assertIn("private", response["Cache-Control"])
        self.assertIn("no-store", response["Cache-Control"])

    def test_preview_token_can_read_restricted_draft_manifest(self):
        tenant = self._tenant("preview-site")
        tenant.site_access = "invite_only"
        tenant.save(update_fields=["site_access"])
        TenantDomain.objects.create(tenant=tenant, hostname="preview.localhost", kind=TenantDomain.DEMO, is_verified=True)
        token = signing.dumps({"tenant_key": tenant.tenant_key}, salt="site-preview")
        with patch("apps.cms.views.build_site_manifest", return_value={"preview": True}) as build:
            response = self.client.get("/api/v1/public/site-manifest/", {"hostname": "preview.localhost", "preview": token})
        self.assertEqual(response.status_code, 200)
        self.assertIn("private", response["Cache-Control"])
        self.assertIn("no-store", response["Cache-Control"])
        build.assert_called_once_with(tenant, preview=True)

    def test_hero_configuration_is_merged_into_the_home_section(self):
        page = Mock(slug="home", content={})
        source = '<h1>Exact source</h1><script>window.ran = true</script>'
        sections = _section_list(page, {"pages": {"/": {"sections": [{"id": "hero", "type": "hero"}]}}}, {"mode": "custom", "title": "Draft hero", "source": source, "height": 640})
        self.assertEqual(sections[0]["type"], "custom_hero")
        self.assertEqual(sections[0]["title"], "Draft hero")
        self.assertEqual(sections[0]["props"]["source"], source)
        self.assertEqual(sections[0]["props"]["height"], 640)

    def test_hero_configuration_rejects_unsafe_bundle_urls(self):
        from apps.cms.views import SiteBuilderView
        with self.assertRaises(ValidationError):
            SiteBuilderView._validate_hero({"mode": "custom", "bundle_url": "javascript:alert(1)", "height": 520})

    def test_hero_configuration_rejects_source_larger_than_250_kb(self):
        from apps.cms.views import SiteBuilderView
        with self.assertRaises(ValidationError):
            SiteBuilderView._validate_hero({"mode": "custom", "source": "x" * 250_001, "height": 520})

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
            patch(
                "apps.tenants.tasks.provision_tenant_task.run",
                return_value={
                    "site_url": "https://credential-tenant.demo.bilzing.com",
                    "admin_url": "https://credential-tenant.admin.bilzing.com",
                },
            ) as provision,
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self.client.post(
                reverse("admin:tenants_tenantsite_add"),
                {
                    "name": "Credential Tenant",
                    "domain": "",
                    "admin_email": "owner@credential.example.com",
                    "admin_password": "A9!River-Cobalt-Quartz-726",
                    "confirm_admin_password": "A9!River-Cobalt-Quartz-726",
                    "module_preset": "general_business",
                    "enabled_modules": ["blog"],
                    "seed_dummy_data": "on",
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
        self.assertEqual(tenant.tenant_key, "credential-tenant")
        self.assertEqual(
            tenant.domain,
            f"credential-tenant.demo.{settings.SHARED_FRONTEND_BASE_DOMAIN}",
        )
        provision.assert_called_once_with(tenant.pk)
        self.assertEqual(len(mail.outbox), 0)

    def test_tenant_creation_form_has_no_tenant_key_and_domain_is_optional(self):
        form = TenantSiteAdminForm()

        self.assertNotIn("tenant_key", form.fields)
        self.assertFalse(form.fields["domain"].required)

    @patch("apps.tenants.tasks.provision_tenant_task.run")
    def test_provision_repair_button_runs_the_canonical_flow(self, provision):
        provision.return_value = {
            "site_url": "https://managed-tenant.demo.bilzing.com",
            "admin_url": "https://managed-tenant.admin.bilzing.com",
        }
        operator = CustomUser.objects.create_superuser(
            "provisioner@example.com", "Operator-password-726!"
        )
        tenant = self._tenant()
        self.client.force_login(operator)

        response = self.client.post(
            reverse("admin:tenants_tenantsite_provision_sites", args=(tenant.pk,))
        )

        self.assertEqual(response.status_code, 302)
        provision.assert_called_once_with(tenant.pk)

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

        school = payload["presets"]["school"]
        self.assertEqual(school["label"], "School or educational institute")
        self.assertTrue(
            {"admissions", "team_management", "gallery", "blog", "seo_management", "analytics", "faq"}
            <= set(school["modules"])
        )

    def test_humane_admin_groups_cover_every_module_once(self):
        grouped = [module for group in MODULE_GROUPS for module in group["modules"]]

        self.assertEqual(len(grouped), len(set(grouped)))
        self.assertEqual(set(grouped), set(MODULE_CATALOG))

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
        self.assertIn("selector2", str(form.media))
        preset_widget = form.fields["module_preset"].widget
        groups = json.loads(preset_widget.attrs["data-module-groups"])
        descriptions = json.loads(preset_widget.attrs["data-module-descriptions"])
        details = json.loads(preset_widget.attrs["data-preset-details"])
        self.assertEqual(groups[0]["label"], "Website essentials")
        self.assertIn("checkout", descriptions["orders"].lower())
        self.assertEqual(details["restaurant"]["label"], "Restaurant")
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

    def test_theme_is_exposed_only_as_authoritative_json(self):
        form = TenantSiteAdminForm()

        self.assertIn("admin_theme", form.fields)
        for duplicate_field in (
            "brand_name",
            "primary_color",
            "font_family",
            "content_width",
            "show_sidebar_search",
            "login_message",
            "support_url",
        ):
            self.assertNotIn(duplicate_field, form.fields)

    def test_direct_theme_json_edit_is_saved_without_duplicate_controls(self):
        tenant = self._tenant("json-theme")
        theme = default_admin_theme()
        theme["primary_color"] = "#d4ff00"
        theme["brand_name"] = "JSON-controlled admin"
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
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        tenant.refresh_from_db()
        self.assertEqual(tenant.admin_theme["primary_color"], "#d4ff00")
        self.assertEqual(tenant.admin_theme["brand_name"], "JSON-controlled admin")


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
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST_USER="brevo-user",
        EMAIL_HOST_PASSWORD="brevo-key",
        EMAIL_USE_TLS=True,
        DEFAULT_FROM_EMAIL="Bilzing CMS <cms@bilzing.com>",
    )
    @patch("apps.tenants.management.commands.check_brevo_delivery.get_connection")
    def test_brevo_readiness_check_can_allow_network_timeout(self, get_connection):
        connection = get_connection.return_value
        connection.open.side_effect = TimeoutError("timed out")

        call_command("check_brevo_delivery", allow_timeout=True)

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
