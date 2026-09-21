import copy
import hashlib
import io
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import ClassVar
from unittest.mock import patch
from urllib.parse import urlsplit

from django.contrib import admin
from django.core import mail, signing
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from PIL import Image
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework_simplejwt.tokens import RefreshToken

from apps.tenants.context import tenant_context
from apps.tenants.databases import register_tenant_database
from apps.tenants.middleware import ADMIN_TENANT_SESSION_KEY
from apps.tenants.models import DeploymentLog, TenantDomain, TenantSite
from apps.tenants.modules import MODULE_CATALOG
from apps.tenants.services.account_email import password_reset_version
from apps.tenants.signals import allow_active_tenant_cors_origin
from apps.tenants.tasks import provision_tenant_task
from apps.users.models import CustomUser

from .hero_validation import hero_source_error
from .media import media_usage, public_media_dto
from .models import (
    CmsRecordActivity,
    CmsRecordNote,
    CmsWorkflowLink,
    MediaBlock,
    Navigation,
    Page,
    Post,
    TenantMember,
    TenantRole,
)
from .module_api import (
    CANONICAL_RESOURCE_PATHS,
    MODULE_APIS,
    PUBLIC_CREATE_FIELDS,
    resource_fields,
)
from .resource_models import RESOURCE_MODELS, resource_model
from .resource_serializers import (
    GalleryItemsSerializer,
    ProductsSerializer,
    ServicesSerializer,
)
from .serializers import MediaBlockSerializer

register_tenant_database("test-tenant")


class HeroSourceValidationTests(SimpleTestCase):
    def test_accepts_react_jsx_and_requires_a_render_call(self):
        self.assertEqual(
            hero_source_error(
                "const Hero = () => <main><h1>Hello</h1></main>; render(<Hero />);"
            ),
            "",
        )
        self.assertIn("render", hero_source_error("const Hero = () => <main />;"))

    def test_rejects_syntax_errors_and_module_statements(self):
        self.assertIn(
            "line 1",
            hero_source_error("const Hero = () => {{ render(<main />);"),
        )
        self.assertIn(
            "import or export",
            hero_source_error('import React from "react"; render(<main />);'),
        )


class CmsCacheInvalidationSignalTests(SimpleTestCase):
    @patch("apps.cms.signals.schedule_current_tenant_cache_invalidation")
    def test_analytics_ingestion_does_not_expire_content_cache(self, invalidate):
        from .resource_models import AnalyticsEvents
        from .signals import invalidate_public_resource_cache

        invalidate_public_resource_cache(
            sender=AnalyticsEvents, instance=AnalyticsEvents(event_name="page_view")
        )

        invalidate.assert_not_called()

    @patch("apps.cms.signals.schedule_current_tenant_cache_invalidation")
    def test_public_resource_change_expires_tenant_cache(self, invalidate):
        from .signals import invalidate_public_resource_cache

        model = resource_model("service_catalog", "services")
        invalidate_public_resource_cache(sender=model, instance=model())

        invalidate.assert_called_once_with()


class TenantAwareAdminTests(SimpleTestCase):
    def test_throttled_response_includes_the_active_policy_and_retry_details(self):
        from .exceptions import cms_exception_handler

        request = APIRequestFactory().get("/api/v1/pages/")
        request.rate_limit_scope = "public_read"
        response = cms_exception_handler(Throttled(wait=42), {"request": request})

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data["code"], "rate_limited")
        self.assertEqual(response.data["rate_limit"]["scope"], "public_read")
        self.assertEqual(response.data["rate_limit"]["rate"], "600/min")
        self.assertEqual(response.data["rate_limit"]["retry_after_seconds"], 42)
        self.assertEqual(response["Retry-After"], "42")
        self.assertEqual(response["X-RateLimit-Scope"], "public_read")

    def test_tenant_database_models_are_registered_but_hidden_without_selection(self):
        tenant_models = (
            *RESOURCE_MODELS.values(),
            MediaBlock,
            Navigation,
            Page,
            Post,
            TenantMember,
            TenantRole,
        )

        self.assertTrue(all(admin.site.is_registered(model) for model in tenant_models))
        self.assertFalse(admin.site._registry[Page].has_module_permission(None))

    def test_visual_resources_and_business_choices_are_exposed_in_contracts(self):
        visual_resources = {
            ("settings", "business-profile"): {"logo", "cover_image"},
            ("service_catalog", "services"): {"media_id"},
            ("product_catalog", "products"): {"media_id", "gallery"},
            ("offers", "offers"): {"image"},
            ("events", "events"): {"image"},
            ("room_management", "rooms"): {"image"},
            ("menu_management", "menu-items"): {"image"},
            ("property_listings", "properties"): {
                "featured_image",
                "gallery",
            },
        }
        for (module_key, resource_key), expected_fields in visual_resources.items():
            with self.subTest(module=module_key, resource=resource_key):
                fields = {
                    field.key: field
                    for field in resource_fields(module_key, resource_key)
                }
                self.assertTrue(expected_fields.issubset(fields))
                for field_name in expected_fields:
                    expected_type = "media_list" if field_name == "gallery" else "media"
                    self.assertEqual(fields[field_name].type, expected_type)

        gallery_fields = {
            field.key: field for field in resource_fields("gallery", "gallery-items")
        }
        self.assertNotIn("url", gallery_fields)
        self.assertEqual(gallery_fields["media_id"].type, "media")

        redirect_fields = {
            field.key: field for field in resource_fields("seo_management", "redirects")
        }
        self.assertEqual(redirect_fields["code"].type, "select")
        self.assertEqual(
            {value for value, _ in redirect_fields["code"].options},
            {301, 302, 307, 308},
        )
        self.assertIn("featured_image", {field.name for field in Page._meta.fields})

    def test_media_presets_are_backend_owned_and_section_aware(self):
        from .media import media_preset

        self.assertEqual(media_preset("hero")["aspect_ratio"], "16 / 9")
        self.assertEqual(
            media_preset("unsupported-client-value", "feature_grid")["key"],
            "card",
        )
        self.assertEqual(media_preset("", "image")["key"], "editorial_wide")

    def test_location_coordinates_preserve_map_pin_precision(self):
        locations = resource_model("location_management", "locations")

        self.assertEqual(locations._meta.get_field("latitude").decimal_places, 6)
        self.assertEqual(locations._meta.get_field("longitude").decimal_places, 6)


@override_settings(CMS_BASE_DOMAIN="yourcms.test")
class TenantIsolationAPITests(TransactionTestCase):
    databases: ClassVar[set[str]] = {"default", "test-tenant"}
    tenant_key = "test-tenant"

    def setUp(self):
        with patch("apps.tenants.tasks.provision_tenant_task.delay"):
            self.tenant = TenantSite.objects.create(
                name="Test Tenant",
                tenant_key=self.tenant_key,
                domain="custom.example",
                admin_email="admin@example.com",
                admin_theme={
                    "brand_name": "Test CMS",
                    "primary_color": "#2563eb",
                },
            )
        TenantDomain.objects.create(
            tenant=self.tenant,
            hostname="custom.example",
            kind=TenantDomain.CUSTOM,
            is_primary=True,
            is_verified=True,
        )
        TenantDomain.objects.create(
            tenant=self.tenant,
            hostname="test-tenant.admin.yourcms.test",
            kind=TenantDomain.ADMIN,
            is_primary=True,
            is_verified=True,
        )
        with tenant_context(self.tenant_key):
            Page.objects.create(
                title="Published", slug="published", status="published", content={}
            )
            Page.objects.create(title="Draft", slug="draft", status="draft", content={})
        self.client = APIClient()

    def tenant_token(self, role=TenantRole.SUPER_ADMIN):
        email = f"{role}@example.com"
        user = CustomUser.objects.create_user(email, "strong-test-password")
        with tenant_context(self.tenant_key):
            TenantMember.objects.create(email=email, role=role, is_active=True)
        refresh = RefreshToken.for_user(user)
        refresh["tenant_key"] = self.tenant_key
        refresh["role"] = role
        return str(refresh.access_token)

    def test_react_renderer_rejects_tenant_owner_and_anonymous_requests(self):
        endpoint = "/api/v1/admin/react-renderer/"
        response = self.client.get(endpoint, HTTP_X_TENANT_KEY=self.tenant_key)
        self.assertIn(response.status_code, (401, 403))
        token = self.tenant_token()
        for path in (endpoint, "/api/v1/admin/site-builder/"):
            for method, body in (
                ("get", None),
                ("patch", {"site_hero": {}}),
                ("post", {"action": "publish"}),
            ):
                response = getattr(self.client, method)(
                    path,
                    body,
                    format="json",
                    HTTP_X_TENANT_KEY=self.tenant_key,
                    HTTP_AUTHORIZATION=f"Bearer {token}",
                )
                self.assertEqual(response.status_code, 403)

    def test_developer_renderer_saves_and_publishes_only_react(self):
        token = self.tenant_token()
        user = CustomUser.objects.get(email="super_admin@example.com")
        user.is_staff = True
        user.save(update_fields=["is_staff"])
        headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {token}",
        }
        endpoint = "/api/v1/admin/react-renderer/"
        self.tenant.site_seo = {"title": "Live title"}
        self.tenant.site_draft_seo = {"title": "Unpublished title"}
        self.tenant.site_layout = {
            "pages": {"/": {"sections": [{"id": "content", "type": "services"}]}}
        }
        self.tenant.site_draft_layout = {"pages": {"/draft-only": {"sections": []}}}
        self.tenant.save()
        # Also cover the legacy GET payload that was never exercised previously.
        self.assertEqual(
            self.client.get("/api/v1/admin/site-builder/", **headers).status_code, 200
        )
        response = self.client.get(endpoint, **headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {"site_hero", "manifest_version"})
        hero = {
            "mode": "custom",
            "source": "render(<h1>Hello React</h1>);",
            "height": 520,
        }
        response = self.client.patch(
            endpoint, {"site_hero": hero}, format="json", **headers
        )
        self.assertEqual(response.status_code, 200)
        self.tenant.refresh_from_db()
        self.assertNotEqual(self.tenant.site_hero, hero)
        for _ in range(2):
            response = self.client.post(
                endpoint, {"action": "publish"}, format="json", **headers
            )
            self.assertEqual(response.status_code, 200)
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.site_hero, hero)
        self.assertEqual(self.tenant.site_seo, {"title": "Live title"})
        self.assertEqual(self.tenant.site_draft_seo, {"title": "Unpublished title"})
        self.assertIn("/draft-only", self.tenant.site_draft_layout["pages"])
        self.assertEqual(len(self.tenant.site_layout["pages"]["/"]["sections"]), 2)
        self.assertEqual(
            self.client.patch(
                endpoint, {"site_seo": {}}, format="json", **headers
            ).status_code,
            400,
        )
        # Revoking platform access must invalidate the same previously issued JWT.
        user.is_staff = False
        user.save(update_fields=["is_staff"])
        self.assertEqual(self.client.get(endpoint, **headers).status_code, 403)

    def test_invalid_react_stays_draft_and_cannot_replace_live_hero(self):
        token = self.tenant_token()
        user = CustomUser.objects.get(email="super_admin@example.com")
        user.is_staff = True
        user.save(update_fields=["is_staff"])
        headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {token}",
        }
        endpoint = "/api/v1/admin/react-renderer/"
        live_hero = {
            "mode": "custom",
            "source": "render(<h1>Last known good</h1>);",
            "height": 520,
        }
        invalid_draft = {
            "mode": "custom",
            "source": "const Hero = () => {{ render(<Hero />);",
            "height": 520,
        }
        self.tenant.site_hero = live_hero
        self.tenant.save(update_fields=["site_hero"])

        response = self.client.patch(
            endpoint, {"site_hero": invalid_draft}, format="json", **headers
        )
        self.assertEqual(response.status_code, 200)
        response = self.client.post(
            endpoint, {"action": "publish"}, format="json", **headers
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("syntax error", str(response.data["site_hero"]))
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.site_draft_hero, invalid_draft)
        self.assertEqual(self.tenant.site_hero, live_hero)

    def test_developer_renderer_creates_real_draft_consumer_preview(self):
        token = self.tenant_token()
        user = CustomUser.objects.get(email="super_admin@example.com")
        user.is_staff = True
        user.save(update_fields=["is_staff"])
        TenantDomain.objects.create(
            tenant=self.tenant,
            hostname="test-tenant.demo.localhost",
            kind=TenantDomain.DEMO,
            is_verified=True,
        )
        response = self.client.post(
            "/api/v1/admin/react-renderer/",
            {"action": "preview"},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

        self.assertEqual(response.status_code, 200)
        preview_url = response.data["preview_url"]
        parsed_preview = urlsplit(preview_url)
        self.assertIn(parsed_preview.scheme, {"http", "https"})
        preview_host = parsed_preview.hostname
        self.assertIn(
            preview_host,
            self.tenant.domains.filter(
                kind=TenantDomain.DEMO, is_verified=True
            ).values_list("hostname", flat=True),
        )
        preview_token = preview_url.split("?preview=", 1)[1]
        self.assertEqual(
            signing.loads(preview_token, salt="site-preview", max_age=3600),
            {"tenant_key": self.tenant_key},
        )

    def enable_modules(self, *module_keys):
        self.tenant.enabled_modules = list(
            dict.fromkeys((*self.tenant.enabled_modules, *module_keys))
        )
        self.tenant.save(using="default", update_fields=["enabled_modules"])

    def test_every_selectable_module_has_an_api_contract(self):
        self.assertEqual(set(MODULE_APIS), set(MODULE_CATALOG))
        self.assertTrue(all(contract.resources for contract in MODULE_APIS.values()))
        self.assertTrue(
            all(
                (module_key, resource) in PUBLIC_CREATE_FIELDS
                for module_key, contract in MODULE_APIS.items()
                for resource in contract.public_create
            )
        )

    def test_tenant_capabilities_exposes_the_complete_public_contract(self):
        response = self.client.get(
            "/api/v1/tenant-capabilities/", HTTP_X_TENANT_KEY=self.tenant_key
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["tenant"]["key"], self.tenant_key)
        self.assertEqual(payload["admin"]["url"], self.tenant.admin_url)
        self.assertEqual(
            payload["endpoints"]["public_modules"], "/api/v1/public/modules/"
        )
        pages = next(
            module for module in payload["modules"] if module["key"] == "website_pages"
        )
        page_resource = next(
            resource for resource in pages["resources"] if resource["key"] == "pages"
        )
        self.assertTrue(page_resource["public_read"])
        self.assertEqual(page_resource["admin_endpoint"], "/api/v1/pages/")

    def test_admin_module_directory_requires_tenant_member(self):
        response = self.client.get(
            "/api/v1/admin/modules/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        self.assertEqual(response.status_code, 401)

        token = self.tenant_token(TenantRole.VIEWER)
        response = self.client.get(
            "/api/v1/admin/modules/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("service_catalog", [module["key"] for module in response.json()])

    def test_action_level_roles_are_exposed_and_enforced(self):
        self.tenant.enabled_modules = list(
            dict.fromkeys((*self.tenant.enabled_modules, "crm", "orders"))
        )
        self.tenant.save(using="default", update_fields=["enabled_modules"])
        editor_token = self.tenant_token(TenantRole.EDITOR)
        sales_token = self.tenant_token(TenantRole.SALES)
        editor_headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {editor_token}",
        }
        sales_headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {sales_token}",
        }
        directory = self.client.get("/api/v1/admin/modules/", **sales_headers)
        self.assertEqual(directory.status_code, 200, directory.json())
        leads = next(
            resource
            for module in directory.json()
            if module["key"] == "crm"
            for resource in module["resources"]
            if resource["canonical_path"] == "leads"
        )
        self.assertIn("create", leads["allowed_actions"])
        self.assertIn("workflow", leads["allowed_actions"])
        self.assertNotIn("delete", leads["allowed_actions"])

        denied = self.client.post(
            "/api/v1/admin/orders/",
            {"title": "Not allowed", "slug": "not-allowed", "customer": "Customer"},
            format="json",
            **editor_headers,
        )
        self.assertEqual(denied.status_code, 403)
        lead = self.client.post(
            "/api/v1/admin/leads/",
            {"title": "Sales lead", "slug": "sales-lead", "name": "Sales lead"},
            format="json",
            **sales_headers,
        )
        self.assertEqual(lead.status_code, 201, lead.json())

    def test_role_policies_are_managed_by_tenant_super_admin(self):
        self.enable_modules("orders")
        token = self.tenant_token(TenantRole.SUPER_ADMIN)
        headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {token}",
        }

        response = self.client.get("/api/v1/admin/role-policies/", **headers)

        self.assertEqual(response.status_code, 200, response.json())
        self.assertNotIn(
            TenantRole.SUPER_ADMIN,
            [role["key"] for role in response.json()["roles"]],
        )
        self.assertEqual(response.json()["protected_role"]["key"], "super_admin")

        roles = response.json()["roles"]
        sales = next(role for role in roles if role["key"] == TenantRole.SALES)
        sales["modules"] = ["orders"]
        sales["actions"] = ["view", "create"]
        updated = self.client.put(
            "/api/v1/admin/role-policies/",
            {"roles": roles},
            format="json",
            **headers,
        )

        self.assertEqual(updated.status_code, 200, updated.json())
        with tenant_context(self.tenant_key):
            permissions = TenantRole.objects.get(name=TenantRole.SALES).permissions
        self.assertIn("orders.view", permissions)
        self.assertIn("orders.create", permissions)
        self.assertNotIn("orders.delete", permissions)
        self.tenant.refresh_from_db(using="default")
        self.assertEqual(self.tenant.role_permissions["sales"], permissions)
        self.assertEqual(self.tenant.role_permissions["super_admin"], ["*"])
        with tenant_context(self.tenant_key):
            role_activity = CmsRecordActivity.objects.filter(
                resource_path="members",
                record_slug=TenantRole.SALES,
                event="permissions_updated",
            ).first()
        self.assertIsNotNone(role_activity)
        self.assertEqual(role_activity.actor_email, "super_admin@example.com")
        self.assertEqual(role_activity.changes["modules"], ["orders"])

    def test_role_policies_reject_non_super_admins(self):
        token = self.tenant_token(TenantRole.MANAGER)
        response = self.client.get(
            "/api/v1/admin/role-policies/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

        self.assertEqual(response.status_code, 403)

    def test_public_directory_omits_private_only_modules(self):
        response = self.client.get(
            "/api/v1/public/modules/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        self.assertEqual(response.status_code, 200)
        module_keys = [module["key"] for module in response.json()]
        self.assertNotIn("user_management", module_keys)

    def test_public_directory_describes_only_public_fields(self):
        self.enable_modules("contact_management", "payments")
        response = self.client.get(
            "/api/v1/public/modules/", HTTP_X_TENANT_KEY=self.tenant_key
        )

        self.assertEqual(response.status_code, 200)
        resources = {
            (module["key"], resource["key"]): resource
            for module in response.json()
            for resource in module["resources"]
        }
        inquiry = resources[("contact_management", "inquiries")]
        payment_method = resources[("payments", "payment-methods")]
        self.assertEqual(inquiry["actions"], ["create"])
        self.assertIsNone(inquiry["support"])
        self.assertIsNone(inquiry["line_items"])
        self.assertEqual(
            inquiry["public_create_fields"],
            ["email", "message", "name", "phone", "reference_image", "source"],
        )
        self.assertNotIn("assigned_to", {field["key"] for field in inquiry["fields"]})
        self.assertNotIn(
            "configuration",
            {field["key"] for field in payment_method["fields"]},
        )

    def test_super_admin_can_manage_tenant_members(self):
        token = self.tenant_token()
        response = self.client.post(
            "/api/v1/admin/members/",
            {"email": "new-editor@example.com", "role": "editor", "is_active": True},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 201, response.json())
        self.assertEqual(response.json()["role"], "editor")
        self.assertEqual(mail.outbox[-1].to, ["new-editor@example.com"])
        self.assertIn("invited to manage", mail.outbox[-1].subject)

        viewer_token = self.tenant_token(TenantRole.VIEWER)
        response = self.client.get(
            "/api/v1/admin/members/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {viewer_token}",
        )
        self.assertEqual(response.status_code, 403)

    def test_primary_tenant_admin_cannot_be_demoted_or_removed(self):
        token = self.tenant_token()
        with tenant_context(self.tenant_key):
            primary = TenantMember.objects.create(
                email=self.tenant.admin_email,
                role=TenantRole.SUPER_ADMIN,
                is_active=True,
            )

        endpoint = f"/api/v1/admin/members/{primary.pk}/"
        response = self.client.patch(
            endpoint,
            {"role": TenantRole.VIEWER},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 400)

        response = self.client.delete(
            endpoint,
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 400)
        with tenant_context(self.tenant_key):
            primary.refresh_from_db()
            self.assertTrue(primary.is_active)
            self.assertEqual(primary.role, TenantRole.SUPER_ADMIN)

    def test_admin_can_publish_module_record_for_public_site(self):
        token = self.tenant_token()
        endpoint = "/api/v1/admin/services/"
        response = self.client.post(
            endpoint,
            {
                "title": "Consulting",
                "slug": "consulting",
                "status": "published",
                "visibility": "public",
                "price": "100.00",
            },
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 201, response.json())
        self.assertIsNotNone(response.json()["published_at"])

        response = self.client.get(
            "/api/v1/services/",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["slug"], "consulting")

    def test_locations_expose_precise_public_map_and_directions_links(self):
        self.enable_modules("location_management")
        token = self.tenant_token()
        response = self.client.post(
            "/api/v1/admin/locations/",
            {
                "title": "Kathmandu office",
                "slug": "kathmandu-office",
                "name": "Kathmandu office",
                "address": "Durbar Marg, Kathmandu",
                "latitude": "27.712345",
                "longitude": "85.323456",
                "directions": "Use the entrance opposite the post office.",
                "parking_info": "Visitor parking is available behind the building.",
                "status": "published",
            },
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 201, response.json())
        self.assertEqual(response.json()["latitude"], "27.712345")
        self.assertIn("27.712345%2C85.323456", response.json()["map_links"]["google"])
        self.assertIn(
            "destination=27.712345%2C85.323456",
            response.json()["directions_links"]["google"],
        )

        response = self.client.get(
            "/api/v1/locations/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(len(response.json()), 1)
        location = response.json()[0]
        self.assertEqual(
            location["directions"], "Use the entrance opposite the post office."
        )
        self.assertEqual(
            set(location["map_links"]), {"google", "apple", "openstreetmap"}
        )
        self.assertEqual(set(location["directions_links"]), {"google", "apple"})

    def test_team_job_postings_are_managed_and_only_open_roles_are_public(self):
        self.enable_modules("team_management")
        token = self.tenant_token()
        headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {token}",
        }
        today = timezone.localdate()
        open_role = self.client.post(
            "/api/v1/admin/job-postings/",
            {
                "title": "Pastry chef",
                "slug": "pastry-chef",
                "position_title": "Pastry chef",
                "image": "https://media.example.com/jobs/pastry-chef.jpg",
                "summary": "Lead the pastry section.",
                "location": "Birtamod",
                "employment_type": "full_time",
                "workplace_type": "onsite",
                "requirements": ["Bakery experience"],
                "application_email": "jobs@example.com",
                "opens_at": str(today - timedelta(days=1)),
                "closes_at": str(today + timedelta(days=7)),
                "operational_status": "open",
                "status": "published",
            },
            format="json",
            **headers,
        )
        self.assertEqual(open_role.status_code, 201, open_role.json())
        closed_role = self.client.post(
            "/api/v1/admin/job-postings/",
            {
                "title": "Barista",
                "slug": "barista",
                "position_title": "Barista",
                "operational_status": "closed",
                "status": "published",
            },
            format="json",
            **headers,
        )
        self.assertEqual(closed_role.status_code, 201, closed_role.json())

        response = self.client.get(
            "/api/v1/job-postings/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual([role["slug"] for role in response.json()], ["pastry-chef"])
        self.assertEqual(response.json()[0]["position_title"], "Pastry chef")
        self.assertEqual(
            response.json()[0]["image"],
            "https://media.example.com/jobs/pastry-chef.jpg",
        )
        self.assertNotIn("application_email", response.json()[0])

        directory = self.client.get("/api/v1/admin/modules/", **headers)
        team = next(
            module for module in directory.json() if module["key"] == "team_management"
        )
        posting = next(
            resource
            for resource in team["resources"]
            if resource["key"] == "job-postings"
        )
        self.assertEqual(posting["admin_endpoint"], "/api/v1/admin/job-postings/")
        self.assertEqual(
            [state["value"] for state in posting["workflow"]],
            ["open", "paused", "closed", "filled"],
        )

    def test_location_coordinates_must_be_complete_and_in_range(self):
        self.enable_modules("location_management")
        token = self.tenant_token()
        headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {token}",
        }
        response = self.client.post(
            "/api/v1/admin/locations/",
            {
                "title": "Incomplete pin",
                "slug": "incomplete-pin",
                "name": "Incomplete pin",
                "latitude": "27.717245",
            },
            format="json",
            **headers,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("longitude", response.json())

        response = self.client.post(
            "/api/v1/admin/locations/",
            {
                "title": "Invalid pin",
                "slug": "invalid-pin",
                "name": "Invalid pin",
                "latitude": "91.000000",
                "longitude": "85.323456",
            },
            format="json",
            **headers,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("latitude", response.json())

    def test_publish_action_makes_a_public_resource_visible_on_the_website(self):
        token = self.tenant_token()
        response = self.client.post(
            "/api/v1/admin/services/",
            {
                "title": "Private consulting",
                "slug": "private-consulting",
                "price": "100.00",
            },
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 201, response.json())
        self.assertEqual(response.json()["visibility"], "private")

        response = self.client.post(
            "/api/v1/admin/services/private-consulting/actions/publish/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()["status"], "published")
        self.assertEqual(response.json()["visibility"], "public")

        response = self.client.patch(
            "/api/v1/admin/services/private-consulting/",
            {"visibility": "private"},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()["visibility"], "public")

        response = self.client.get(
            "/api/v1/services/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["slug"], "private-consulting")

    def test_canonical_module_endpoints_are_stable_and_tenant_scoped(self):
        self.assertEqual(len(CANONICAL_RESOURCE_PATHS), 65)
        token = self.tenant_token()

        response = self.client.get(
            "/api/v1/admin/modules/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        services = next(
            module for module in response.json() if module["key"] == "service_catalog"
        )
        service_resource = next(
            resource
            for resource in services["resources"]
            if resource["key"] == "services"
        )
        self.assertEqual(service_resource["admin_endpoint"], "/api/v1/admin/services/")
        self.assertEqual(service_resource["public_endpoint"], "/api/v1/services/")

        response = self.client.post(
            "/api/v1/admin/services/",
            {
                "title": "Canonical service",
                "slug": "canonical-service",
                "status": "published",
                "visibility": "public",
                "price": "125.00",
            },
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 201, response.json())

        response = self.client.get(
            "/api/v1/services/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["slug"], "canonical-service")

        response = self.client.post(
            "/api/v1/admin/services/canonical-service/actions/archive/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()["status"], "archived")

    def test_admin_contract_supports_relations_lines_and_stock_movements(self):
        self.tenant.enabled_modules = list(
            dict.fromkeys(
                (
                    *self.tenant.enabled_modules,
                    "orders",
                    "customer_management",
                    "inventory",
                    "payments",
                    "delivery",
                    "invoice",
                    "events",
                )
            )
        )
        self.tenant.save(using="default", update_fields=["enabled_modules"])
        token = self.tenant_token()
        headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {token}",
        }

        directory = self.client.get("/api/v1/admin/modules/", **headers).json()
        order_contract = next(
            resource
            for module in directory
            if module["key"] == "orders"
            for resource in module["resources"]
            if resource["key"] == "orders"
        )
        self.assertEqual(order_contract["line_items"]["key"], "line_items")
        self.assertIn(
            "customer_record",
            {field["key"] for field in order_contract["fields"]},
        )
        stock_contract = next(
            resource
            for module in directory
            if module["key"] == "inventory"
            for resource in module["resources"]
            if resource["key"] == "stock-items"
        )
        self.assertEqual(
            stock_contract["support"]["endpoint"],
            "/api/v1/admin/stock-movements/",
        )

        order = self.client.post(
            "/api/v1/admin/orders/",
            {
                "title": "Order 1001",
                "slug": "order-1001",
                "customer": "Customer",
                "shipping_amount": "5.00",
                "line_items": [
                    {
                        "description": "Service",
                        "quantity": 2,
                        "unit_price": "10.00",
                        "tax_rate": "10.00",
                    }
                ],
            },
            format="json",
            **headers,
        )
        self.assertEqual(order.status_code, 201, order.json())
        self.assertEqual(order.json()["amount"], "27.00")
        self.assertRegex(order.json()["order_number"], r"^ORD-[A-F0-9]{12}$")

        confirmed = self.client.post(
            "/api/v1/admin/orders/order-1001/actions/set-confirmed/",
            **headers,
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.json())
        self.assertEqual(confirmed.json()["operational_status"], "confirmed")
        self.assertIsNotNone(confirmed.json()["placed_at"])
        with tenant_context(self.tenant_key):
            payment = resource_model("payments", "payment-requests").objects.get(
                order_record_id=order.json()["id"]
            )
            self.assertTrue(
                CmsWorkflowLink.objects.filter(
                    source_path="orders",
                    source_slug="order-1001",
                    target_path="payment-requests",
                    target_slug=payment.slug,
                ).exists()
            )
        paid = self.client.post(
            f"/api/v1/admin/payment-requests/{payment.slug}/actions/set-paid/",
            **headers,
        )
        self.assertEqual(paid.status_code, 200, paid.json())
        with tenant_context(self.tenant_key):
            self.assertEqual(
                resource_model("orders", "orders")
                .objects.get(slug="order-1001")
                .operational_status,
                "paid",
            )
            self.assertTrue(
                resource_model("delivery", "deliveries")
                .objects.filter(order_record_id=order.json()["id"])
                .exists()
            )

        updated_order = self.client.patch(
            "/api/v1/admin/orders/order-1001/",
            {
                "line_items": [
                    {
                        "description": "Service",
                        "quantity": 3,
                        "unit_price": "10.00",
                        "tax_rate": "0.00",
                    }
                ]
            },
            format="json",
            **headers,
        )
        self.assertEqual(updated_order.status_code, 200, updated_order.json())
        self.assertEqual(updated_order.json()["amount"], "35.00")

        invoice = self.client.post(
            "/api/v1/admin/invoices/",
            {
                "title": "Invoice 1001",
                "slug": "invoice-1001",
                "customer": "Customer",
                "line_items": [
                    {
                        "description": "Service",
                        "quantity": 1,
                        "unit_price": "30.00",
                        "tax_rate": "13.00",
                    }
                ],
            },
            format="json",
            **headers,
        )
        self.assertEqual(invoice.status_code, 201, invoice.json())
        self.assertRegex(invoice.json()["invoice_number"], r"^INV-[A-F0-9]{12}$")
        self.assertEqual(invoice.json()["amount"], "33.90")

        registration = self.client.post(
            "/api/v1/admin/registrations/",
            {
                "title": "Jane's registration",
                "slug": "jane-registration",
                "event": "Launch day",
                "attendee": "Jane",
            },
            format="json",
            **headers,
        )
        self.assertEqual(registration.status_code, 201, registration.json())
        self.assertRegex(registration.json()["ticket_code"], r"^TKT-[A-F0-9]{12}$")
        checked_in = self.client.post(
            "/api/v1/admin/registrations/jane-registration/actions/set-checked_in/",
            **headers,
        )
        self.assertEqual(checked_in.status_code, 200, checked_in.json())
        self.assertIsNotNone(checked_in.json()["checked_in_at"])

        stock = self.client.post(
            "/api/v1/admin/stock-items/",
            {
                "title": "Main stock",
                "slug": "main-stock",
                "name": "Main stock",
                "quantity": "10.00",
            },
            format="json",
            **headers,
        )
        self.assertEqual(stock.status_code, 201, stock.json())
        movement = self.client.post(
            "/api/v1/admin/stock-movements/",
            {
                "stock_item": stock.json()["id"],
                "quantity_delta": -3,
                "reason": "sale",
            },
            format="json",
            **headers,
        )
        self.assertEqual(movement.status_code, 201, movement.json())
        with tenant_context(self.tenant_key):
            stock_model = resource_model("inventory", "stock-items")
            self.assertEqual(stock_model.objects.get(pk=stock.json()["id"]).quantity, 7)
        deleted = self.client.delete(
            f"/api/v1/admin/stock-movements/{movement.json()['id']}/", **headers
        )
        self.assertEqual(deleted.status_code, 204)
        with tenant_context(self.tenant_key):
            self.assertEqual(
                stock_model.objects.get(pk=stock.json()["id"]).quantity, 10
            )

    def test_shared_record_context_keeps_tags_notes_and_activity_tenant_scoped(self):
        token = self.tenant_token()
        headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {token}",
        }
        created = self.client.post(
            "/api/v1/admin/services/",
            {
                "title": "Context service",
                "slug": "context-service",
                "name": "Context service",
            },
            format="json",
            **headers,
        )
        self.assertEqual(created.status_code, 201, created.json())

        tag = self.client.post(
            "/api/v1/admin/services/context-service/tags/",
            {"name": "Priority", "color": "#e11d48"},
            format="json",
            **headers,
        )
        self.assertEqual(tag.status_code, 201, tag.json())
        self.assertEqual(tag.json()["tag"]["slug"], "priority")

        note = self.client.post(
            "/api/v1/admin/services/context-service/notes/",
            {"body": "Follow up before launch.", "assigned_to": "staff@example.com"},
            format="json",
            **headers,
        )
        self.assertEqual(note.status_code, 201, note.json())
        self.assertEqual(note.json()["author_email"], "super_admin@example.com")

        context = self.client.get(
            "/api/v1/admin/services/context-service/context/", **headers
        )
        self.assertEqual(context.status_code, 200, context.json())
        self.assertEqual(context.json()["tags"][0]["tag"]["name"], "Priority")
        self.assertEqual(context.json()["notes"][0]["body"], "Follow up before launch.")
        self.assertEqual(
            [item["event"] for item in context.json()["activity"]],
            ["note_added", "tagged", "created"],
        )

        renamed = self.client.patch(
            "/api/v1/admin/services/context-service/",
            {"slug": "renamed-service"},
            format="json",
            **headers,
        )
        self.assertEqual(renamed.status_code, 200, renamed.json())
        moved_context = self.client.get(
            "/api/v1/admin/services/renamed-service/context/", **headers
        )
        self.assertEqual(moved_context.status_code, 200, moved_context.json())
        self.assertEqual(
            moved_context.json()["notes"][0]["body"], "Follow up before launch."
        )

        deleted = self.client.delete(
            "/api/v1/admin/services/renamed-service/", **headers
        )
        self.assertEqual(deleted.status_code, 204)
        with tenant_context(self.tenant_key):
            self.assertFalse(
                CmsRecordNote.objects.filter(
                    resource_path="services", record_slug="renamed-service"
                ).exists()
            )
            self.assertTrue(
                CmsRecordActivity.objects.filter(
                    resource_path="services", record_slug="renamed-service"
                ).exists()
            )
            self.assertEqual(
                CmsRecordActivity.objects.filter(
                    resource_path="services", record_slug="renamed-service"
                )
                .first()
                .event,
                "deleted",
            )

    def test_admin_activity_lists_actor_and_respects_resource_permissions(self):
        super_admin_token = self.tenant_token()
        super_admin_headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {super_admin_token}",
        }
        created = self.client.post(
            "/api/v1/admin/services/",
            {
                "title": "Audited service",
                "slug": "audited-service",
                "name": "Audited service",
            },
            format="json",
            **super_admin_headers,
        )
        self.assertEqual(created.status_code, 201, created.json())
        updated = self.client.patch(
            "/api/v1/admin/services/audited-service/",
            {"description": "Changed by an administrator."},
            format="json",
            **super_admin_headers,
        )
        self.assertEqual(updated.status_code, 200, updated.json())

        activity = self.client.get(
            "/api/v1/admin/activity/?page=1&page_size=1&search=audited",
            **super_admin_headers,
        )
        self.assertEqual(activity.status_code, 200, activity.json())
        self.assertEqual(activity.json()["count"], 2)
        self.assertEqual(len(activity.json()["results"]), 1)
        latest = activity.json()["results"][0]
        self.assertEqual(latest["resource_path"], "services")
        self.assertEqual(latest["record_slug"], "audited-service")
        self.assertEqual(latest["event"], "updated")
        self.assertEqual(latest["actor_email"], "super_admin@example.com")
        self.assertIn("services", activity.json()["facets"]["resource_paths"])

        sales_token = self.tenant_token(TenantRole.SALES)
        restricted = self.client.get(
            "/api/v1/admin/activity/?resource_path=services",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {sales_token}",
        )
        self.assertEqual(restricted.status_code, 200, restricted.json())
        self.assertEqual(restricted.json()["count"], 0)

        anonymous = self.client.get(
            "/api/v1/admin/activity/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        self.assertEqual(anonymous.status_code, 401)

    def test_shared_admin_list_tools_paginate_bulk_export_and_import(self):
        token = self.tenant_token()
        headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {token}",
        }
        for slug in ("bulk-one", "bulk-two"):
            response = self.client.post(
                "/api/v1/admin/services/",
                {"title": slug, "slug": slug, "name": slug},
                format="json",
                **headers,
            )
            self.assertEqual(response.status_code, 201, response.json())

        page = self.client.get("/api/v1/admin/services/?page=1&page_size=1", **headers)
        self.assertEqual(page.status_code, 200, page.json())
        self.assertEqual(page.json()["count"], 2)
        self.assertEqual(len(page.json()["results"]), 1)

        bulk = self.client.post(
            "/api/v1/admin/services/bulk/",
            {"action": "archive", "slugs": ["bulk-one", "bulk-two"]},
            format="json",
            **headers,
        )
        self.assertEqual(bulk.status_code, 200, bulk.json())
        self.assertTrue(all(item["status"] == "archived" for item in bulk.json()))

        exported = self.client.get("/api/v1/admin/services/export/", **headers)
        self.assertEqual(exported.status_code, 200)
        self.assertEqual(exported["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("bulk-one", exported.content.decode())

        imported = self.client.post(
            "/api/v1/admin/services/import/",
            {
                "file": SimpleUploadedFile(
                    "services.csv",
                    b"title,slug,name,description\nImported service,imported-service,Imported service,From CSV\n",
                    content_type="text/csv",
                )
            },
            **headers,
        )
        self.assertEqual(imported.status_code, 201, imported.json())
        self.assertEqual(imported.json()[0]["slug"], "imported-service")

    def test_edit_import_and_bulk_permissions_cannot_bypass_publish_permission(self):
        self.enable_modules("reviews")
        with tenant_context(self.tenant_key):
            TenantRole.objects.update_or_create(
                name=TenantRole.STAFF,
                defaults={
                    "permissions": [
                        "reviews.view",
                        "reviews.create",
                        "reviews.edit",
                        "reviews.import",
                        "reviews.bulk",
                    ]
                },
            )
        token = self.tenant_token(TenantRole.STAFF)
        headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {token}",
        }

        created = self.client.post(
            "/api/v1/admin/reviews/",
            {
                "title": "Restricted review",
                "slug": "restricted-review",
                "author": "Customer",
            },
            format="json",
            **headers,
        )
        self.assertEqual(created.status_code, 201, created.json())

        published_edit = self.client.patch(
            "/api/v1/admin/reviews/restricted-review/",
            {"status": "published", "visibility": "public"},
            format="json",
            **headers,
        )
        self.assertEqual(published_edit.status_code, 403)

        published_bulk = self.client.post(
            "/api/v1/admin/reviews/bulk/",
            {"action": "publish", "slugs": ["restricted-review"]},
            format="json",
            **headers,
        )
        self.assertEqual(published_bulk.status_code, 403)

        published_import = self.client.post(
            "/api/v1/admin/reviews/import/",
            {
                "file": SimpleUploadedFile(
                    "reviews.csv",
                    b"title,slug,author,status,visibility\nImported,imported,Customer,published,public\n",
                    content_type="text/csv",
                )
            },
            **headers,
        )
        self.assertEqual(published_import.status_code, 403)
        with tenant_context(self.tenant_key):
            reviews = resource_model("reviews", "reviews")
            self.assertEqual(
                reviews.objects.get(slug="restricted-review").status, "draft"
            )
            self.assertFalse(reviews.objects.filter(slug="imported").exists())

    def test_public_site_cannot_read_private_or_draft_module_records(self):
        with tenant_context(self.tenant_key):
            resource_model("service_catalog", "services").objects.create(
                title="Internal",
                name="Internal",
                slug="internal",
                status="draft",
                visibility="private",
            )
        response = self.client.get(
            "/api/v1/services/",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_shared_content_cache_separates_public_and_admin_responses(self):
        public_response = self.client.get(
            "/api/v1/pages/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        token = self.tenant_token(TenantRole.VIEWER)
        admin_response = self.client.get(
            "/api/v1/pages/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

        self.assertEqual(public_response.status_code, 200)
        self.assertIn("Authorization", public_response["Vary"])
        self.assertIn("public", public_response["Cache-Control"])
        self.assertEqual(admin_response.status_code, 200)
        self.assertIn("private", admin_response["Cache-Control"])
        self.assertIn("no-store", admin_response["Cache-Control"])
        self.assertEqual(
            {page["slug"] for page in admin_response.json()},
            {"published", "draft"},
        )

    def test_public_submission_is_private_and_available_to_admin(self):
        response = self.client.post(
            "/api/v1/inquiries/",
            {"name": "Website enquiry", "email": "person@example.com"},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(response.status_code, 201, response.json())

        token = self.tenant_token()
        response = self.client.get(
            "/api/v1/admin/inquiries/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["visibility"], "private")
        self.assertEqual(response.json()[0]["status"], "draft")

    def test_public_order_is_ready_for_admin_fulfillment(self):
        self.enable_modules("orders")
        response = self.client.post(
            "/api/v1/orders/",
            {
                "customer": "Gaurav — 9800000000",
                "items": [
                    {
                        "id": 1,
                        "name": "Chocolate Doughnut",
                        "price": "120",
                        "quantity": 2,
                    },
                    {
                        "id": 2,
                        "name": "Coffee",
                        "price": "180",
                        "quantity": 1,
                    },
                ],
                "shipping_address": "Pickup branch: Birtamod",
            },
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(response.status_code, 201, response.json())

        with tenant_context(self.tenant_key):
            order = resource_model("orders", "orders").objects.get(
                pk=response.json()["id"]
            )
            self.assertEqual(order.operational_status, "draft")
            self.assertEqual(order.subtotal, Decimal("420.00"))
            self.assertEqual(order.amount, Decimal("420.00"))

    def test_analytics_ingestion_and_crm_summary_are_tenant_scoped(self):
        common = {
            "visitor_id": "visitor_test_123",
            "session_id": "session_test_123",
            "path": "/menu",
            "page_title": "Menu",
            "source": "google",
            "utm_source": "google",
            "utm_campaign": "summer-cakes",
            "device_type": "mobile",
        }
        for event_name, metadata in (
            ("page_view", {}),
            ("engagement", {"seconds": 15}),
            ("contact_submitted", {"resource": "inquiries", "record_id": 42}),
        ):
            response = self.client.post(
                "/api/v1/analytics-events/",
                {**common, "event_name": event_name, "metadata": metadata},
                format="json",
                HTTP_X_TENANT_KEY=self.tenant_key,
            )
            self.assertEqual(response.status_code, 201, response.json())

        token = self.tenant_token(TenantRole.VIEWER)
        summary = self.client.get(
            "/api/v1/admin/analytics/summary/?days=30",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

        self.assertEqual(summary.status_code, 200, summary.json())
        self.assertEqual(summary.json()["totals"]["visitors"], 1)
        self.assertEqual(summary.json()["totals"]["sessions"], 1)
        self.assertEqual(summary.json()["totals"]["page_views"], 1)
        self.assertEqual(summary.json()["totals"]["conversions"], 1)
        self.assertEqual(summary.json()["totals"]["conversion_rate"], 100.0)
        self.assertEqual(summary.json()["funnel"][0]["event_name"], "contact_submitted")
        modules = {item["key"]: item for item in summary.json()["modules"]}
        self.assertEqual(modules["website_pages"]["total"], 2)
        self.assertEqual(set(modules), set(self.tenant.enabled_modules) - {"analytics"})
        self.assertEqual(
            summary.json()["module_totals"]["active_modules"], len(modules)
        )
        self.assertIn("module_activity", summary.json()["trend"][-1])
        self.assertIn("no-store", summary["Cache-Control"])

    def test_analytics_rejects_personal_contact_metadata(self):
        response = self.client.post(
            "/api/v1/analytics-events/",
            {
                "visitor_id": "visitor_test_123",
                "session_id": "session_test_123",
                "event_name": "contact_submitted",
                "metadata": {"form": {"email": "person@example.com"}},
            },
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("personal contact fields", str(response.json()))

    def test_analytics_client_event_ids_prevent_double_counting(self):
        payload = {
            "client_event_id": "event_retry_safe_123",
            "visitor_id": "visitor_test_123",
            "session_id": "session_test_123",
            "event_name": "page_view",
            "path": "/",
        }
        first = self.client.post(
            "/api/v1/analytics-events/",
            payload,
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        duplicate = self.client.post(
            "/api/v1/analytics-events/",
            payload,
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )

        self.assertEqual(first.status_code, 201, first.json())
        self.assertEqual(duplicate.status_code, 400, duplicate.json())
        with tenant_context(self.tenant_key):
            self.assertEqual(
                resource_model("analytics", "events")
                .objects.filter(client_event_id="event_retry_safe_123")
                .count(),
                1,
            )

    def test_analytics_reports_comparisons_engagement_and_first_touch_acquisition(self):
        now = timezone.now()
        analytics_event = resource_model("analytics", "events")
        with tenant_context(self.tenant_key):
            analytics_event.objects.create(
                title="Previous visit",
                slug="previous-visit",
                visitor_id="visitor_returning_123",
                session_id="session_previous_123",
                event_name="page_view",
                path="/",
                occurred_at=now - timedelta(days=40),
            )
            analytics_event.objects.create(
                title="Current landing",
                slug="current-landing",
                visitor_id="visitor_returning_123",
                session_id="session_current_123",
                event_name="page_view",
                path="/menu",
                landing_page="/menu",
                utm_source="instagram",
                utm_campaign="summer-cakes",
                device_type="mobile",
                occurred_at=now - timedelta(days=2),
            )
            analytics_event.objects.create(
                title="Current second page",
                slug="current-second-page",
                visitor_id="visitor_returning_123",
                session_id="session_current_123",
                event_name="page_view",
                path="/cakes",
                source="ignored-after-first-touch",
                device_type="mobile",
                occurred_at=now - timedelta(days=2, minutes=-1),
            )
            analytics_event.objects.create(
                title="Current engagement",
                slug="current-engagement",
                visitor_id="visitor_returning_123",
                session_id="session_current_123",
                event_name="engagement",
                path="/cakes",
                duration_ms=30000,
                occurred_at=now - timedelta(days=2, minutes=-2),
            )
            analytics_event.objects.create(
                title="Current conversion",
                slug="current-conversion",
                visitor_id="visitor_returning_123",
                session_id="session_current_123",
                event_name="order_requested",
                path="/cakes",
                value=1500,
                currency="NPR",
                occurred_at=now - timedelta(days=2, minutes=-3),
            )
            analytics_event.objects.create(
                title="Current bounce",
                slug="current-bounce",
                visitor_id="visitor_new_123",
                session_id="session_bounce_123",
                event_name="page_view",
                path="/about",
                referrer="https://www.google.com/search?q=bakery",
                device_type="desktop",
                occurred_at=now - timedelta(days=1),
            )

        token = self.tenant_token(TenantRole.VIEWER)
        response = self.client.get(
            "/api/v1/admin/analytics/summary/?days=30",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

        self.assertEqual(response.status_code, 200, response.json())
        data = response.json()
        self.assertEqual(data["totals"]["visitors"], 2)
        self.assertEqual(data["totals"]["returning_visitors"], 1)
        self.assertEqual(data["totals"]["sessions"], 2)
        self.assertEqual(data["totals"]["pages_per_session"], 1.5)
        self.assertEqual(data["totals"]["converted_visitors"], 1)
        self.assertEqual(data["totals"]["conversion_rate"], 50.0)
        self.assertEqual(data["totals"]["engagement_rate"], 50.0)
        self.assertEqual(data["totals"]["bounce_rate"], 50.0)
        self.assertEqual(data["comparison"]["visitors"]["previous"], 1)
        self.assertEqual(data["comparison"]["visitors"]["change_percent"], 100.0)
        self.assertEqual(data["sources"][0]["source"], "google.com")
        self.assertCountEqual(
            [item["device"] for item in data["devices"]], ["mobile", "desktop"]
        )
        self.assertEqual(data["campaigns"][0]["campaign"], "summer-cakes")
        self.assertEqual(
            {item["path"]: item["sessions"] for item in data["landing_pages"]}["/menu"],
            1,
        )
        self.assertEqual(data["conversion_value"][0]["currency"], "NPR")
        self.assertEqual(float(data["conversion_value"][0]["value"]), 1500.0)

    def test_public_cannot_submit_to_read_only_resource(self):
        self.enable_modules("service_catalog")
        response = self.client.post(
            "/api/v1/services/",
            {"title": "Injected"},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(response.status_code, 405)
        self.assertNotIn("POST", response["Allow"])

    def test_tenant_can_restrict_platform_safe_public_resources(self):
        self.enable_modules("contact_management")
        self.tenant.public_capabilities = {
            "contact_management": {"read": [], "create": []}
        }
        self.tenant.save(using="default", update_fields=["public_capabilities"])

        directory = self.client.get(
            "/api/v1/public/modules/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        submission = self.client.post(
            "/api/v1/inquiries/",
            {"name": "Blocked", "message": "No public intake"},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )

        contact = next(
            (
                module
                for module in directory.json()
                if module["key"] == "contact_management"
            ),
            None,
        )
        self.assertIsNone(contact)
        self.assertEqual(submission.status_code, 404)

    def test_public_routes_only_advertise_contract_methods(self):
        self.enable_modules("menu_management", "contact_management")
        read_only = self.client.options(
            "/api/v1/menu-items/",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        create_only = self.client.options(
            "/api/v1/inquiries/",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )

        self.assertEqual(read_only.status_code, 200)
        self.assertEqual(read_only["Allow"], "GET, HEAD, OPTIONS")
        self.assertEqual(create_only.status_code, 200)
        self.assertEqual(create_only["Allow"], "POST, OPTIONS")
        self.assertEqual(
            self.client.get(
                "/api/v1/inquiries/", HTTP_X_TENANT_KEY=self.tenant_key
            ).status_code,
            405,
        )

    def test_public_submission_rejects_internal_fields(self):
        response = self.client.post(
            "/api/v1/inquiries/",
            {
                "name": "Website enquiry",
                "email": "person@example.com",
                "assigned_to": "attacker@example.com",
                "operational_status": "resolved",
            },
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["fields"],
            [
                "Unsupported public submission field: assigned_to",
                "Unsupported public submission field: operational_status",
            ],
        )
        with tenant_context(self.tenant_key):
            self.assertFalse(
                resource_model("contact_management", "inquiries").objects.exists()
            )

    def test_public_inquiry_accepts_reference_image_for_admin(self):
        image = SimpleUploadedFile(
            "cake-reference.gif",
            (
                b"GIF87a\x01\x00\x01\x00\x80\x01\x00\x00\x00\x00"
                b"\xff\xff\xff,\x00\x00\x00\x00\x01\x00\x01\x00\x00"
                b"\x02\x02D\x01\x00;"
            ),
            content_type="image/gif",
        )
        response = self.client.post(
            "/api/v1/inquiries/",
            {
                "name": "Cake customer",
                "phone": "9800000000",
                "message": "Please use this design.",
                "source": "website-custom-cake",
                "reference_image": image,
            },
            format="multipart",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )

        self.assertEqual(response.status_code, 201, response.json())
        with tenant_context(self.tenant_key):
            inquiry = resource_model("contact_management", "inquiries").objects.get()
            self.assertTrue(inquiry.reference_image.name.startswith("inquiries/"))

    def test_public_responses_hide_internal_commerce_configuration(self):
        self.enable_modules("product_catalog", "payments")
        with tenant_context(self.tenant_key):
            resource_model("product_catalog", "products").objects.create(
                title="Public product",
                name="Public product",
                slug="public-product",
                status="published",
                visibility="public",
                price="20.00",
                cost_price="4.00",
            )
            resource_model("payments", "payment-methods").objects.create(
                title="Card",
                name="Card",
                slug="card",
                status="published",
                visibility="public",
                configuration={"secret_key": "must-not-leak"},
            )

        products = self.client.get(
            "/api/v1/products/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        methods = self.client.get(
            "/api/v1/payment-methods/", HTTP_X_TENANT_KEY=self.tenant_key
        )

        self.assertEqual(products.status_code, 200)
        self.assertNotIn("cost_price", products.json()[0])
        self.assertEqual(methods.status_code, 200)
        self.assertNotIn("configuration", methods.json()[0])

    def test_admin_module_endpoint_rejects_disabled_module(self):
        self.tenant.enabled_modules = [
            "website_pages",
            "media_library",
            "user_management",
            "settings",
        ]
        self.tenant.save(using="default", update_fields=["enabled_modules"])
        token = self.tenant_token()
        response = self.client.get(
            "/api/v1/admin/services/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 404)

    def test_public_pages_are_tenant_scoped_and_hide_drafts(self):
        response = self.client.get("/api/v1/pages/", HTTP_X_TENANT_KEY=self.tenant_key)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([page["slug"] for page in response.json()], ["published"])

    @override_settings(PUBLIC_API_URL="https://api.example.test")
    def test_posts_use_canonical_featured_media_and_guard_its_lifecycle(self):
        image_bytes = io.BytesIO()
        Image.new("RGB", (96, 64), color="#17385d").save(image_bytes, "WEBP")
        with tenant_context(self.tenant_key):
            image_serializer = MediaBlockSerializer(
                data={
                    "title": "Design lab",
                    "alt_text": "Students presenting work in the design lab",
                    "file": SimpleUploadedFile(
                        "design-lab.webp",
                        image_bytes.getvalue(),
                        content_type="image/webp",
                    ),
                }
            )
            self.assertTrue(image_serializer.is_valid(), image_serializer.errors)
            image = image_serializer.save()
            document_serializer = MediaBlockSerializer(
                data={
                    "title": "Prospectus",
                    "file": SimpleUploadedFile(
                        "prospectus.pdf",
                        b"%PDF-1.7\n%%EOF",
                        content_type="application/pdf",
                    ),
                }
            )
            self.assertTrue(
                document_serializer.is_valid(), document_serializer.errors
            )
            document = document_serializer.save()

        token = self.tenant_token()
        headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {token}",
        }
        response = self.client.post(
            "/api/v1/posts/",
            {
                "title": "Design lab opens",
                "slug": "design-lab-opens",
                "status": "published",
                "excerpt": "Students shared their work.",
                "content": {"body": "The full story."},
                "featured_media_id": str(image.asset_id),
                "featured_image": "https://untrusted.example/ignored.webp",
            },
            format="json",
            **headers,
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(
            str(response.data["featured_media_id"]), str(image.asset_id), response.data
        )
        self.assertEqual(response.data["featured_image"], "")
        self.assertEqual(response.data["featured_media"]["kind"], "image")
        self.assertEqual(response.data["featured_media"]["width"], 96)
        self.assertEqual(
            response.data["featured_media"]["url"],
            f"https://api.example.test{image.file.url}",
        )

        public_response = self.client.get(
            "/api/v1/posts/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        self.assertEqual(public_response.status_code, 200)
        self.assertEqual(len(public_response.data), 1)
        self.assertEqual(
            str(public_response.data[0]["featured_media_id"]), str(image.asset_id)
        )

        with tenant_context(self.tenant_key):
            image.rights_status = MediaBlock.RIGHTS_RESTRICTED
            image.save(update_fields=["rights_status", "updated_at"])
        restricted = self.client.patch(
            "/api/v1/posts/design-lab-opens/",
            {"title": "Design lab opens today"},
            format="json",
            **headers,
        )
        self.assertEqual(restricted.status_code, 400)
        self.assertIn("rights-restricted", str(restricted.data))
        restricted_public = self.client.get(
            "/api/v1/posts/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        self.assertIsNone(restricted_public.data[0]["featured_media"])
        with tenant_context(self.tenant_key):
            image.rights_status = MediaBlock.RIGHTS_CLEARED
            image.credit = "Everest Valley School archive"
            image.copyright_owner = "Everest Valley School"
            image.rights_notes = "Internal consent reference 2026-17"
            image.save(
                update_fields=[
                    "rights_status",
                    "credit",
                    "copyright_owner",
                    "rights_notes",
                    "updated_at",
                ]
            )
        dto = public_media_dto(image)
        self.assertEqual(dto["rights_status"], "cleared")
        self.assertEqual(dto["credit"], "Everest Valley School archive")
        self.assertNotIn("rights_notes", dto)

        from .views import MediaBlockViewSet

        view = MediaBlockViewSet()
        view.request = SimpleNamespace(tenant=self.tenant)
        with self.assertRaisesMessage(
            ValidationError, "This media asset is still used by the website."
        ):
            view.perform_destroy(image)

        invalid = self.client.patch(
            "/api/v1/posts/design-lab-opens/",
            {"featured_media_id": str(document.asset_id)},
            format="json",
            **headers,
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("Featured media must be an image", str(invalid.data))

        cleared = self.client.patch(
            "/api/v1/posts/design-lab-opens/",
            {"featured_media_id": None},
            format="json",
            **headers,
        )
        self.assertEqual(cleared.status_code, 200, cleared.data)
        with tenant_context(self.tenant_key):
            view.perform_destroy(image)
            image.refresh_from_db()
        self.assertEqual(image.status, MediaBlock.STATUS_ARCHIVED)
        restored = self.client.post(
            f"/api/v1/media/{image.pk}/restore/", {}, format="json", **headers
        )
        self.assertEqual(restored.status_code, 200, restored.data)
        self.assertEqual(restored.data["status"], MediaBlock.STATUS_ACTIVE)
        with tenant_context(self.tenant_key):
            image.refresh_from_db()
        self.assertEqual(image.status, MediaBlock.STATUS_ACTIVE)

    def test_gallery_items_author_canonical_media_instead_of_urls(self):
        image_bytes = io.BytesIO()
        Image.new("RGB", (120, 80), color="#315f74").save(image_bytes, "WEBP")
        with tenant_context(self.tenant_key):
            media_serializer = MediaBlockSerializer(
                data={
                    "title": "Robotics exhibition",
                    "alt_text": "Students presenting robots at the exhibition",
                    "file": SimpleUploadedFile(
                        "robotics.webp",
                        image_bytes.getvalue(),
                        content_type="image/webp",
                    ),
                    "rights_status": MediaBlock.RIGHTS_CLEARED,
                }
            )
            self.assertTrue(media_serializer.is_valid(), media_serializer.errors)
            media = media_serializer.save()
            serializer = GalleryItemsSerializer(
                data={
                    "title": "Robotics exhibition",
                    "slug": "robotics-exhibition",
                    "name": "Robotics exhibition",
                    "status": "published",
                    "media_type": "image",
                    "media_id": str(media.asset_id),
                    "url": "https://untrusted.example/ignored.webp",
                    "alt_text": "Robotics exhibition",
                }
            )
            self.assertTrue(serializer.is_valid(), serializer.errors)
            item = serializer.save()
            payload = GalleryItemsSerializer(item).data

        self.assertEqual(item.url, None)
        self.assertEqual(str(payload["media_id"]), str(media.asset_id))
        self.assertEqual(payload["media"]["kind"], "image")
        self.assertNotIn("rights_notes", payload["media"])
        self.assertIn(
            "/gallery — Robotics exhibition",
            media_usage(self.tenant, media.asset_id),
        )

    def test_services_and_products_author_canonical_primary_media(self):
        image_bytes = io.BytesIO()
        Image.new("RGB", (120, 80), color="#28475d").save(image_bytes, "WEBP")
        with tenant_context(self.tenant_key):
            media_serializer = MediaBlockSerializer(
                data={
                    "title": "Primary catalogue image",
                    "alt_text": "A tenant-owned catalogue image",
                    "file": SimpleUploadedFile(
                        "catalogue.webp",
                        image_bytes.getvalue(),
                        content_type="image/webp",
                    ),
                    "rights_status": MediaBlock.RIGHTS_CLEARED,
                }
            )
            self.assertTrue(media_serializer.is_valid(), media_serializer.errors)
            media = media_serializer.save()
            for serializer_class, slug, name in (
                (ServicesSerializer, "consultation", "Consultation"),
                (ProductsSerializer, "training-kit", "Training kit"),
            ):
                serializer = serializer_class(
                    data={
                        "title": name,
                        "slug": slug,
                        "name": name,
                        "status": "published",
                        "media_id": str(media.asset_id),
                        "image": "https://untrusted.example/ignored.webp",
                    }
                )
                self.assertTrue(serializer.is_valid(), serializer.errors)
                instance = serializer.save()
                payload = serializer_class(instance).data
                self.assertEqual(instance.image, "")
                self.assertEqual(str(payload["media_id"]), str(media.asset_id))
                self.assertEqual(payload["media"]["kind"], "image")

        usage = media_usage(self.tenant, media.asset_id)
        self.assertIn("Service: Consultation", usage)
        self.assertIn("Product: Training kit", usage)

    def test_admin_frontend_reads_runtime_tenant_branding(self):
        response = self.client.get(
            "/api/v1/tenant-config/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["tenant_key"], self.tenant_key)
        self.assertEqual(response.json()["admin_theme"]["brand_name"], "Test CMS")
        self.assertEqual(response.json()["module_preset"], "general_business")
        self.assertEqual(response.json()["public_site_url"], "https://custom.example")
        self.assertIn("website_pages", response.json()["enabled_modules"])
        self.assertIn("blog", response.json()["enabled_modules"])
        self.assertEqual(
            response.json()["dashboard_widgets"], ["stats", "tools", "recent"]
        )
        self.assertEqual(
            response.json()["sidebar_navigation"][-1],
            {"label": "Settings", "items": ["settings"]},
        )
        self.assertIn("private", response["Cache-Control"])
        self.assertIn("no-store", response["Cache-Control"])

    def test_django_admin_cms_is_bound_to_selected_tenant(self):
        admin_user = CustomUser.objects.create_superuser(
            "control-plane@example.com", "strong-test-password"
        )
        self.client.force_login(admin_user)
        session = self.client.session
        session[ADMIN_TENANT_SESSION_KEY] = self.tenant_key
        session.save()

        response = self.client.get(reverse("admin:cms_page_changelist"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Managing CMS content for")
        self.assertContains(response, self.tenant.name)
        self.assertContains(response, "Published")
        self.assertContains(response, "Draft")

    def test_manage_cms_action_selects_tenant_in_admin_session(self):
        admin_user = CustomUser.objects.create_superuser(
            "selector@example.com", "strong-test-password"
        )
        self.client.force_login(admin_user)

        response = self.client.post(
            reverse("admin:tenants_tenantsite_manage_cms", args=(self.tenant.pk,))
        )

        self.assertRedirects(
            response,
            reverse("admin:tenants_tenantsite_cms_hub", args=(self.tenant.pk,)),
            fetch_redirect_response=False,
        )
        self.assertEqual(self.client.session[ADMIN_TENANT_SESSION_KEY], self.tenant_key)

    def test_django_admin_writes_to_selected_tenant_database(self):
        admin_user = CustomUser.objects.create_superuser(
            "writer@example.com", "strong-test-password"
        )
        self.client.force_login(admin_user)
        session = self.client.session
        session[ADMIN_TENANT_SESSION_KEY] = self.tenant_key
        session.save()

        response = self.client.post(
            reverse("admin:cms_page_add"),
            {
                "title": "Admin-created page",
                "slug": "admin-created-page",
                "status": "draft",
                "published_at": "",
                "excerpt": "Created from the tenant-aware Django admin.",
                "content": "{}",
                "seo": "{}",
                "_save": "Save",
            },
        )

        self.assertEqual(response.status_code, 302)
        with tenant_context(self.tenant_key):
            self.assertTrue(Page.objects.filter(slug="admin-created-page").exists())

    def test_django_admin_handles_every_cms_model_for_selected_tenant(self):
        admin_user = CustomUser.objects.create_superuser(
            "all-models@example.com", "strong-test-password"
        )
        self.client.force_login(admin_user)
        session = self.client.session
        session[ADMIN_TENANT_SESSION_KEY] = self.tenant_key
        session.save()

        model_names = (
            "page",
            "post",
            "navigation",
            "mediablock",
            "services",
            "tenantmember",
            "tenantrole",
        )
        for model_name in model_names:
            with self.subTest(model=model_name):
                response = self.client.get(
                    reverse(f"admin:cms_{model_name}_changelist")
                )
                self.assertEqual(response.status_code, 200)

        response = self.client.post(
            reverse("admin:cms_post_add"),
            {
                "title": "Admin-created post",
                "slug": "admin-created-post",
                "status": "draft",
                "published_at": "",
                "excerpt": "Post excerpt",
                "content": "{}",
                "author_name": "CMS Admin",
                "featured_image": "",
                "tags": "[]",
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 302)

        response = self.client.post(
            reverse("admin:cms_navigation_add"),
            {
                "name": "Admin navigation",
                "slug": "admin-navigation",
                "items": "[]",
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 302)

        response = self.client.post(
            reverse("admin:cms_mediablock_add"),
            {
                "title": "Admin media",
                "alt_text": "A test image",
                "metadata": "{}",
                "file": SimpleUploadedFile("admin.txt", b"cms media"),
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 302)

        response = self.client.post(
            reverse("admin:cms_services_add"),
            {
                "title": "Admin service",
                "slug": "admin-service",
                "status": "draft",
                "visibility": "private",
                "published_at": "",
                "sort_order": "0",
                "name": "Admin service",
                "description": "",
                "price": "100.00",
                "duration": "",
                "operational_status": "",
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 302)

        response = self.client.post(
            reverse("admin:cms_tenantrole_add"),
            {"name": TenantRole.EDITOR, "permissions": "[]", "_save": "Save"},
        )
        self.assertEqual(response.status_code, 302)

        response = self.client.post(
            reverse("admin:cms_tenantmember_add"),
            {
                "email": "admin-added@example.com",
                "role": TenantRole.EDITOR,
                "is_active": "on",
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 302)

        with tenant_context(self.tenant_key):
            self.assertTrue(Post.objects.filter(slug="admin-created-post").exists())
            self.assertTrue(Navigation.objects.filter(slug="admin-navigation").exists())
            self.assertTrue(MediaBlock.objects.filter(title="Admin media").exists())
            self.assertTrue(
                resource_model("service_catalog", "services")
                .objects.filter(slug="admin-service")
                .exists()
            )
            self.assertTrue(TenantRole.objects.filter(name=TenantRole.EDITOR).exists())
            self.assertTrue(
                TenantMember.objects.filter(email="admin-added@example.com").exists()
            )

    def test_disabled_module_is_not_exposed(self):
        self.tenant.enabled_modules = [
            "website_pages",
            "media_library",
            "user_management",
            "settings",
        ]
        self.tenant.save(
            using="default", update_fields=["enabled_modules", "updated_at"]
        )

        response = self.client.get("/api/v1/posts/", HTTP_X_TENANT_KEY=self.tenant_key)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.json()["detail"], "This module is not enabled for the tenant."
        )

    def test_custom_domain_resolves_same_tenant_database(self):
        response = self.client.get("/api/v1/pages/", HTTP_HOST="custom.example")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["title"], "Published")

    def test_cors_origins_are_loaded_from_active_tenant_records(self):
        origins = [
            "https://custom.example",
            "https://test-tenant.admin.yourcms.test",
        ]
        for origin in origins:
            signal_request = type(
                "SignalRequest", (), {"headers": {"Origin": origin}}
            )()
            with self.subTest(origin=origin):
                self.assertTrue(
                    allow_active_tenant_cors_origin(sender=None, request=signal_request)
                )
            response = self.client.get(
                "/api/v1/pages/",
                HTTP_X_TENANT_KEY=self.tenant_key,
                HTTP_ORIGIN=origin,
            )
            self.assertEqual(response.headers["Access-Control-Allow-Origin"], origin)

        response = self.client.get(
            "/api/v1/pages/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_ORIGIN="https://unregistered.example",
        )
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)

    def test_api_without_tenant_is_rejected(self):
        response = self.client.get("/api/v1/pages/", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 404)

    def test_editor_token_writes_and_cannot_unlock_other_tenant_drafts(self):
        user = CustomUser.objects.create_user(
            "editor@example.com", "strong-test-password"
        )
        with tenant_context(self.tenant_key):
            TenantMember.objects.create(
                email=user.email, role=TenantRole.EDITOR, is_active=True
            )
        token_response = self.client.post(
            "/api/v1/auth/token/",
            {"email": user.email, "password": "strong-test-password"},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        token = token_response.json()["access"]
        response = self.client.post(
            "/api/v1/pages/",
            {"title": "New page", "slug": "new-page", "status": "draft", "content": {}},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 201)

        wrong_refresh = RefreshToken.for_user(user)
        wrong_refresh["tenant_key"] = "other-tenant"
        wrong_refresh["role"] = TenantRole.EDITOR
        response = self.client.get(
            "/api/v1/pages/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {wrong_refresh.access_token}",
        )
        self.assertEqual([page["slug"] for page in response.json()], ["published"])

    def test_role_matrix_is_enforced_by_current_tenant_membership(self):
        viewer_token = self.tenant_token(TenantRole.VIEWER)
        viewer_headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {viewer_token}",
        }
        response = self.client.get("/api/v1/pages/", **viewer_headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {page["slug"] for page in response.json()}, {"published", "draft"}
        )
        response = self.client.post(
            "/api/v1/pages/",
            {"title": "Denied", "slug": "viewer-denied", "content": {}},
            format="json",
            **viewer_headers,
        )
        self.assertEqual(response.status_code, 403)
        response = self.client.get("/api/v1/admin/members/", **viewer_headers)
        self.assertEqual(response.status_code, 403)

        editor_token = self.tenant_token(TenantRole.EDITOR)
        editor_headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {editor_token}",
        }
        response = self.client.post(
            "/api/v1/pages/",
            {"title": "Editor page", "slug": "editor-page", "content": {}},
            format="json",
            **editor_headers,
        )
        self.assertEqual(response.status_code, 201, response.json())
        response = self.client.patch(
            "/api/v1/pages/editor-page/",
            {"status": "published"},
            format="json",
            **editor_headers,
        )
        self.assertEqual(response.status_code, 200, response.json())
        response = self.client.delete("/api/v1/pages/editor-page/", **editor_headers)
        self.assertEqual(response.status_code, 403)
        response = self.client.get("/api/v1/admin/members/", **editor_headers)
        self.assertEqual(response.status_code, 403)

        admin_token = self.tenant_token(TenantRole.SUPER_ADMIN)
        admin_headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {admin_token}",
        }
        response = self.client.delete("/api/v1/pages/editor-page/", **admin_headers)
        self.assertEqual(response.status_code, 204)
        response = self.client.get("/api/v1/admin/members/", **admin_headers)
        self.assertEqual(response.status_code, 200)

    def test_role_changes_and_removal_revoke_existing_access_tokens_immediately(self):
        editor_token = self.tenant_token(TenantRole.EDITOR)
        headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {editor_token}",
        }
        with tenant_context(self.tenant_key):
            member = TenantMember.objects.get(email="editor@example.com")
            member.role = TenantRole.VIEWER
            member.save(update_fields=["role", "updated_at"])

        response = self.client.post(
            "/api/v1/pages/",
            {"title": "Denied", "slug": "demoted-denied", "content": {}},
            format="json",
            **headers,
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.client.get("/api/v1/admin/modules/", **headers).status_code,
            200,
        )

        with tenant_context(self.tenant_key):
            member.delete()
        self.assertEqual(
            self.client.get("/api/v1/admin/modules/", **headers).status_code,
            403,
        )

    def test_cross_tenant_claim_cannot_access_admin_endpoints(self):
        user = CustomUser.objects.create_user(
            "cross-tenant@example.com", "strong-test-password"
        )
        with tenant_context(self.tenant_key):
            TenantMember.objects.create(
                email=user.email, role=TenantRole.SUPER_ADMIN, is_active=True
            )
        refresh = RefreshToken.for_user(user)
        refresh["tenant_key"] = "another-tenant"
        refresh["role"] = TenantRole.SUPER_ADMIN
        response = self.client.get(
            "/api/v1/admin/modules/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}",
        )
        self.assertEqual(response.status_code, 403)

    def test_anonymous_navigation_and_media_reads_do_not_require_status_fields(self):
        with tenant_context(self.tenant_key):
            Navigation.objects.create(name="Public menu", slug="public-menu", items=[])
        navigation = self.client.get(
            "/api/v1/navigations/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        media = self.client.get("/api/v1/media/", HTTP_X_TENANT_KEY=self.tenant_key)
        self.assertEqual(navigation.status_code, 200)
        self.assertEqual(navigation.json()[0]["slug"], "public-menu")
        self.assertEqual(media.status_code, 200)

    def test_media_serializer_inspects_images_and_protects_technical_metadata(self):
        image_bytes = io.BytesIO()
        Image.new("RGB", (48, 32), color="#1d4ed8").save(image_bytes, "PNG")
        payload = image_bytes.getvalue()
        serializer = MediaBlockSerializer(
            data={
                "title": "School building",
                "alt_text": "Students outside the school building",
                "file": SimpleUploadedFile(
                    "school-building.png", payload, content_type="image/png"
                ),
                "metadata": {
                    "content_type": "text/plain",
                    "kind": "document",
                    "width": 1,
                    "credit": "School archive",
                },
            }
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        metadata = serializer.validated_data["metadata"]
        self.assertEqual(metadata["kind"], "image")
        self.assertEqual(metadata["content_type"], "image/png")
        self.assertEqual(metadata["width"], 48)
        self.assertEqual(metadata["height"], 32)
        self.assertEqual(metadata["size"], len(payload))
        self.assertEqual(metadata["dominant_color"], "#1d4ed8")
        self.assertEqual(
            metadata["checksum_sha256"], hashlib.sha256(payload).hexdigest()
        )
        self.assertEqual(metadata["credit"], "School archive")

    def test_media_serializer_rejects_fake_images(self):
        serializer = MediaBlockSerializer(
            data={
                "title": "Not an image",
                "file": SimpleUploadedFile(
                    "fake.png", b"plain text", content_type="image/png"
                ),
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("file", serializer.errors)

    @override_settings(PUBLIC_API_URL="https://api.example.test")
    def test_manifest_resolves_referenced_media_and_delete_is_guarded(self):
        from apps.tenants.site_manifest import build_site_manifest

        from .views import MediaBlockViewSet

        image_bytes = io.BytesIO()
        Image.new("RGB", (64, 40), color="#b87916").save(image_bytes, "WEBP")
        with tenant_context(self.tenant_key):
            serializer = MediaBlockSerializer(
                data={
                    "title": "Campus",
                    "alt_text": "Students arriving at the campus",
                    "file": SimpleUploadedFile(
                        "campus.webp",
                        image_bytes.getvalue(),
                        content_type="image/webp",
                    ),
                }
            )
            self.assertTrue(serializer.is_valid(), serializer.errors)
            media = serializer.save()

        media_id = str(media.asset_id)
        self.tenant.site_layout = {
            "pages": {
                "/": {
                    "sections": [
                        {
                            "id": "campus",
                            "type": "image",
                            "props": {"media_id": media_id},
                        }
                    ]
                }
            }
        }
        self.tenant.site_hero = {
            "mode": "custom",
            "media_slots": {"hero_primary": {"media_id": media_id}},
        }
        self.tenant.site_draft_layout = self.tenant.site_layout
        self.tenant.site_draft_hero = self.tenant.site_hero
        self.tenant.save(
            update_fields=[
                "site_layout",
                "site_draft_layout",
                "site_hero",
                "site_draft_hero",
                "updated_at",
            ]
        )

        manifest = build_site_manifest(self.tenant, preview=True)
        asset = manifest["media"][media_id]
        self.assertEqual(asset["url"], f"https://api.example.test{media.file.url}")
        self.assertEqual(asset["kind"], "image")
        self.assertEqual(asset["width"], 64)
        self.assertEqual(asset["height"], 40)

        view = MediaBlockViewSet()
        view.request = SimpleNamespace(tenant=self.tenant)
        with self.assertRaisesMessage(
            ValidationError,
            "This media asset is still used by the website.",
        ):
            view.perform_destroy(media)

        stored_name = media.file.name
        self.tenant.site_layout = {"pages": {}}
        self.tenant.site_draft_layout = self.tenant.site_layout
        self.tenant.site_hero = {}
        self.tenant.site_draft_hero = {}
        self.tenant.save(
            update_fields=[
                "site_layout",
                "site_draft_layout",
                "site_hero",
                "site_draft_hero",
                "updated_at",
            ]
        )
        with tenant_context(self.tenant_key):
            view.perform_destroy(media)
            media.refresh_from_db()
        self.assertEqual(media.status, MediaBlock.STATUS_ARCHIVED)
        self.assertEqual(media.file.name, stored_name)
        self.assertTrue(media.file.storage.exists(stored_name))

    def test_tenant_editor_can_draft_preview_and_publish_only_media_placements(self):
        image_bytes = io.BytesIO()
        Image.new("RGB", (80, 50), color="#17385d").save(image_bytes, "WEBP")
        with tenant_context(self.tenant_key):
            assets = []
            for title in ("First campus", "Second campus"):
                serializer = MediaBlockSerializer(
                    data={
                        "title": title,
                        "alt_text": f"{title} photograph",
                        "file": SimpleUploadedFile(
                            f"{slugify(title)}.webp",
                            image_bytes.getvalue(),
                            content_type="image/webp",
                        ),
                    }
                )
                self.assertTrue(serializer.is_valid(), serializer.errors)
                assets.append(serializer.save())
            document = MediaBlockSerializer(
                data={
                    "title": "Prospectus",
                    "file": SimpleUploadedFile(
                        "prospectus.pdf",
                        b"%PDF-1.7\n%%EOF",
                        content_type="application/pdf",
                    ),
                }
            )
            self.assertTrue(document.is_valid(), document.errors)
            document_asset = document.save()

        first_id, second_id = (str(item.asset_id) for item in assets)
        self.tenant.site_layout = {
            "pages": {
                "/": {
                    "sections": [
                        {
                            "id": "campus",
                            "type": "image",
                            "title": "Campus life",
                            "body": "This copy must not be editable here.",
                            "props": {
                                "media_id": first_id,
                                "preset": "editorial_wide",
                            },
                        }
                    ]
                }
            }
        }
        self.tenant.site_draft_layout = copy.deepcopy(self.tenant.site_layout)
        self.tenant.site_hero = {
            "mode": "custom",
            "source": "render(<Hero />);",
            "media_slots": {
                "hero_primary": {"media_id": first_id, "preset": "hero"}
            },
        }
        self.tenant.site_draft_hero = copy.deepcopy(self.tenant.site_hero)
        self.tenant.save()
        TenantDomain.objects.using("default").get_or_create(
            hostname="test-tenant.demo.bilzing.com",
            defaults={
                "tenant": self.tenant,
                "kind": TenantDomain.DEMO,
                "is_verified": True,
                "is_primary": True,
            },
        )

        editor_token = self.tenant_token(TenantRole.EDITOR)
        headers = {
            "HTTP_X_TENANT_KEY": self.tenant_key,
            "HTTP_AUTHORIZATION": f"Bearer {editor_token}",
        }
        endpoint = "/api/v1/admin/site-media/"
        response = self.client.get(endpoint, **headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["placements"]), 2)
        placement = next(
            item
            for item in response.data["placements"]
            if item["section_id"] == "campus"
        )
        self.assertEqual(placement["preset"]["key"], "editorial_wide")
        self.assertEqual(placement["preset"]["aspect_ratio"], "3 / 2")
        self.assertIn("80×50px", placement["warnings"][0])
        hero_placement = next(
            item
            for item in response.data["placements"]
            if item["section_type"] == "custom_hero"
        )
        self.assertEqual(hero_placement["preset"]["key"], "hero")
        response = self.client.patch(
            endpoint,
            {
                "placement_id": placement["id"],
                "media_id": second_id,
                "alt_mode": "override",
                "alt_text": "Students entering the second campus building",
                "caption": "Arrival at the upper campus",
                "preset": "card",
                "focal_point": {"x": 0.25, "y": 0.7},
            },
            format="json",
            **headers,
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["has_unpublished_changes"])
        self.tenant.refresh_from_db()
        live_section = self.tenant.site_layout["pages"]["/"]["sections"][0]
        draft_section = self.tenant.site_draft_layout["pages"]["/"]["sections"][0]
        self.assertEqual(live_section["props"]["media_id"], first_id)
        self.assertEqual(draft_section["props"]["media_id"], second_id)
        self.assertEqual(draft_section["props"]["preset"], "card")
        self.assertEqual(draft_section["props"]["caption"], "Arrival at the upper campus")
        self.assertEqual(draft_section["props"]["focal_point"], {"x": 0.25, "y": 0.7})
        self.assertEqual(
            draft_section["props"]["alt_text"],
            "Students entering the second campus building",
        )
        self.assertEqual(
            draft_section["body"], "This copy must not be editable here."
        )

        response = self.client.post(
            endpoint, {"action": "preview"}, format="json", **headers
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("preview=", response.data["preview_url"])
        from apps.tenants.site_manifest import build_site_manifest

        version_before_publish = self.tenant.site_manifest_version
        cached_before_publish = build_site_manifest(self.tenant)
        self.assertIn(first_id, cached_before_publish["media"])
        self.assertNotIn(second_id, cached_before_publish["media"])
        response = self.client.post(
            endpoint, {"action": "publish"}, format="json", **headers
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["has_unpublished_changes"])
        self.tenant.refresh_from_db()
        self.assertGreater(self.tenant.site_manifest_version, version_before_publish)
        manifest_after_publish = build_site_manifest(self.tenant)
        self.assertIn(second_id, manifest_after_publish["media"])
        live_section = self.tenant.site_layout["pages"]["/"]["sections"][0]
        self.assertEqual(live_section["props"]["media_id"], second_id)
        self.assertEqual(live_section["props"]["preset"], "card")
        self.assertEqual(live_section["props"]["caption"], "Arrival at the upper campus")
        self.assertEqual(live_section["props"]["focal_point"], {"x": 0.25, "y": 0.7})
        self.assertEqual(live_section["body"], "This copy must not be editable here.")
        self.assertEqual(self.tenant.site_hero["source"], "render(<Hero />);")

        response = self.client.patch(
            endpoint,
            {
                "placement_id": placement["id"],
                "media_id": str(document_asset.asset_id),
                "alt_mode": "inherit",
            },
            format="json",
            **headers,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("requires an image", str(response.data))

        viewer_token = self.tenant_token(TenantRole.VIEWER)
        response = self.client.patch(
            endpoint,
            {
                "placement_id": placement["id"],
                "media_id": first_id,
                "alt_mode": "inherit",
            },
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {viewer_token}",
        )
        self.assertEqual(response.status_code, 403)

    def test_signed_admin_invitation_creates_global_login(self):
        with tenant_context(self.tenant_key):
            TenantMember.objects.create(
                email="invitee@example.com", role=TenantRole.SUPER_ADMIN, is_active=True
            )
        token = signing.dumps(
            {"tenant": self.tenant_key, "email": "invitee@example.com"},
            salt="tenant-admin-invite",
        )
        response = self.client.post(
            "/api/v1/auth/invitations/accept/",
            {"token": token, "password": "Complex-password-293"},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            CustomUser.objects.get(email="invitee@example.com").check_password(
                "Complex-password-293"
            )
        )

        replay = self.client.post(
            "/api/v1/auth/invitations/accept/",
            {"token": token, "password": "Replacement-password-529!"},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(replay.status_code, 400)
        self.assertTrue(
            CustomUser.objects.get(email="invitee@example.com").check_password(
                "Complex-password-293"
            )
        )

    def test_forgot_password_emails_and_confirms_tenant_member_reset(self):
        user = CustomUser.objects.create_user(
            "forgot@example.com", "Original-password-293!"
        )
        with tenant_context(self.tenant_key):
            TenantMember.objects.create(
                email=user.email, role=TenantRole.EDITOR, is_active=True
            )

        response = self.client.post(
            "/api/v1/auth/password-reset/",
            {"email": user.email},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(mail.outbox[-1].to, [user.email])
        self.assertEqual(
            mail.outbox[-1].subject,
            f"Reset your password for {self.tenant.name}",
        )
        refresh = RefreshToken.for_user(user)
        refresh["tenant_key"] = self.tenant_key
        refresh["role"] = TenantRole.EDITOR
        token = signing.dumps(
            {
                "tenant": self.tenant_key,
                "email": user.email,
                "credential_version": password_reset_version(user),
            },
            salt="tenant-password-reset",
        )
        response = self.client.post(
            "/api/v1/auth/password-reset/confirm/",
            {"token": token, "password": "Updated-password-726!"},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )

        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password("Updated-password-726!"))

        replay = self.client.post(
            "/api/v1/auth/password-reset/confirm/",
            {"token": token, "password": "Another-password-952!"},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(replay.status_code, 400)
        user.refresh_from_db()
        self.assertTrue(user.check_password("Updated-password-726!"))

        refreshed = self.client.post(
            "/api/v1/auth/token/refresh/",
            {"refresh": str(refresh)},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(refreshed.status_code, 401)

    def test_forgot_password_does_not_reveal_unknown_accounts(self):
        before = len(mail.outbox)
        response = self.client.post(
            "/api/v1/auth/password-reset/",
            {"email": "unknown@example.com"},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), before)

    def test_token_refresh_preserves_tenant_role(self):
        user = CustomUser.objects.create_user(
            "refresh@example.com", "strong-test-password"
        )
        with tenant_context(self.tenant_key):
            TenantMember.objects.create(
                email=user.email, role=TenantRole.SUPER_ADMIN, is_active=True
            )
        refresh = RefreshToken.for_user(user)
        refresh["tenant_key"] = self.tenant_key
        refresh["role"] = TenantRole.SUPER_ADMIN

        response = self.client.post(
            "/api/v1/auth/token/refresh/",
            {"refresh": str(refresh)},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["tenant_key"], self.tenant_key)
        self.assertEqual(response.json()["role"], TenantRole.SUPER_ADMIN)

    def test_token_refresh_uses_current_membership_and_rejects_removed_member(self):
        user = CustomUser.objects.create_user(
            "changing-role@example.com", "strong-test-password"
        )
        with tenant_context(self.tenant_key):
            member = TenantMember.objects.create(
                email=user.email, role=TenantRole.EDITOR, is_active=True
            )
        refresh = RefreshToken.for_user(user)
        refresh["tenant_key"] = self.tenant_key
        refresh["role"] = TenantRole.EDITOR

        with tenant_context(self.tenant_key):
            member.role = TenantRole.VIEWER
            member.save(update_fields=["role", "updated_at"])
        response = self.client.post(
            "/api/v1/auth/token/refresh/",
            {"refresh": str(refresh)},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["role"], TenantRole.VIEWER)

        with tenant_context(self.tenant_key):
            member.is_active = False
            member.save(update_fields=["is_active", "updated_at"])
        response = self.client.post(
            "/api/v1/auth/token/refresh/",
            {"refresh": str(refresh)},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(response.status_code, 400)

    def test_database_files_have_disjoint_app_tables(self):
        global_tables = connections["default"].introspection.table_names()
        tenant_tables = connections[self.tenant_key].introspection.table_names()
        self.assertIn("tenants_tenantsite", global_tables)
        self.assertNotIn("cms_page", global_tables)
        self.assertIn("cms_page", tenant_tables)
        self.assertNotIn("tenants_tenantsite", tenant_tables)

    @override_settings(SHARED_FRONTEND_BASE_DOMAIN="bilzing.test")
    def test_provisioning_creates_both_shared_sites_and_tenant_content(self):
        self.tenant.domain = "test-tenant.demo.bilzing.test"
        self.tenant.save(using="default", update_fields=["domain"])
        result = provision_tenant_task.run(self.tenant.pk)
        self.assertEqual(
            result,
            {
                "tenant_key": self.tenant_key,
                "site_url": "https://test-tenant.demo.bilzing.test",
                "admin_url": "https://test-tenant.admin.bilzing.test",
            },
        )
        with tenant_context(self.tenant_key):
            self.assertEqual(
                set(TenantRole.objects.values_list("name", flat=True)),
                {choice for choice, _ in TenantRole.ROLE_CHOICES},
            )
            self.assertEqual(
                TenantRole.objects.get(name=TenantRole.SUPER_ADMIN).permissions,
                ["*"],
            )
            self.assertEqual(
                TenantMember.objects.get(email=self.tenant.admin_email).role,
                TenantRole.SUPER_ADMIN,
            )
            self.assertEqual(
                set(Page.objects.values_list("slug", flat=True)),
                {"published", "draft", "home", "about", "services", "contact"},
            )
            self.assertEqual(Navigation.objects.count(), 2)
            self.assertEqual(Post.objects.count(), 1)
        self.assertEqual(
            set(
                TenantDomain.objects.filter(
                    tenant=self.tenant, hostname__endswith=".bilzing.test"
                ).values_list("hostname", "kind", "is_primary", "is_verified")
            ),
            {
                ("test-tenant.demo.bilzing.test", TenantDomain.DEMO, True, True),
                ("test-tenant.admin.bilzing.test", TenantDomain.ADMIN, True, True),
            },
        )
        self.tenant.refresh_from_db()
        self.assertEqual(
            self.tenant.admin_url,
            "https://test-tenant.admin.bilzing.test",
        )
        self.assertTrue(
            DeploymentLog.objects.filter(tenant=self.tenant, status="ready").exists()
        )

    @override_settings(SHARED_FRONTEND_BASE_DOMAIN="bilzing.test")
    def test_provisioning_is_idempotent(self):
        self.tenant.domain = "test-tenant.demo.bilzing.test"
        self.tenant.save(using="default", update_fields=["domain"])
        first = provision_tenant_task.run(self.tenant.pk)
        second = provision_tenant_task.run(self.tenant.pk)

        self.assertEqual(second, first)
        self.assertEqual(
            TenantDomain.objects.filter(
                tenant=self.tenant, hostname__endswith=".bilzing.test"
            ).count(),
            2,
        )

    @override_settings(SHARED_FRONTEND_BASE_DOMAIN="localhost")
    def test_provisioning_uses_http_for_local_shared_runtime_sites(self):
        self.tenant.domain = "test-tenant.demo.localhost"
        self.tenant.save(using="default", update_fields=["domain"])

        result = provision_tenant_task.run(self.tenant.pk)

        self.assertEqual(result["site_url"], "http://test-tenant.demo.localhost:3000")
        self.assertEqual(result["admin_url"], "http://test-tenant.admin.localhost:3002")
        self.tenant.refresh_from_db()
        self.assertEqual(
            self.tenant.admin_url, "http://test-tenant.admin.localhost:3002"
        )

    @override_settings(SHARED_FRONTEND_BASE_DOMAIN="bilzing.test")
    def test_provisioning_keeps_custom_domain_and_creates_both_runtime_domains(self):
        self.tenant.domain = "shop.customer.example"
        self.tenant.save(using="default", update_fields=["domain"])

        result = provision_tenant_task.run(self.tenant.pk)

        self.assertEqual(result["site_url"], "https://shop.customer.example")
        self.assertEqual(
            set(
                TenantDomain.objects.filter(tenant=self.tenant).values_list(
                    "hostname", "kind", "is_verified"
                )
            ),
            {
                ("custom.example", TenantDomain.CUSTOM, True),
                ("shop.customer.example", TenantDomain.CUSTOM, True),
                ("test-tenant.demo.bilzing.test", TenantDomain.DEMO, True),
                ("test-tenant.admin.bilzing.test", TenantDomain.ADMIN, True),
            },
        )
        self.assertEqual(
            list(
                TenantDomain.objects.filter(
                    tenant=self.tenant, kind=TenantDomain.CUSTOM, is_primary=True
                ).values_list("hostname", flat=True)
            ),
            ["shop.customer.example"],
        )
        domain_count = TenantDomain.objects.filter(tenant=self.tenant).count()
        self.assertEqual(provision_tenant_task.run(self.tenant.pk), result)
        self.assertEqual(
            TenantDomain.objects.filter(tenant=self.tenant).count(), domain_count
        )
