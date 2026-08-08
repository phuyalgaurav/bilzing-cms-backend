from typing import ClassVar
from unittest.mock import patch

from django.contrib import admin
from django.core import mail, signing
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.tenants.context import tenant_context
from apps.tenants.databases import register_tenant_database
from apps.tenants.middleware import ADMIN_TENANT_SESSION_KEY
from apps.tenants.models import DeploymentLog, TenantSite
from apps.tenants.modules import MODULE_CATALOG
from apps.tenants.signals import allow_active_tenant_cors_origin
from apps.tenants.tasks import provision_tenant_task
from apps.users.models import CustomUser

from .models import (
    MediaBlock,
    Navigation,
    Page,
    Post,
    TenantMember,
    TenantRole,
)
from .module_api import CANONICAL_RESOURCE_PATHS, MODULE_APIS
from .resource_models import RESOURCE_MODELS, resource_model

register_tenant_database("test-tenant")


class TenantAwareAdminTests(SimpleTestCase):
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
                admin_frontend_url="https://cms-test-tenant.vercel.app",
                admin_theme={
                    "brand_name": "Test CMS",
                    "primary_color": "#2563eb",
                },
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

    def test_every_selectable_module_has_an_api_contract(self):
        self.assertEqual(set(MODULE_APIS), set(MODULE_CATALOG))
        self.assertTrue(all(contract.resources for contract in MODULE_APIS.values()))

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

    def test_public_directory_omits_private_only_modules(self):
        response = self.client.get(
            "/api/v1/public/modules/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        self.assertEqual(response.status_code, 200)
        module_keys = [module["key"] for module in response.json()]
        self.assertNotIn("user_management", module_keys)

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
        endpoint = "/api/v1/admin/modules/service_catalog/services/"
        response = self.client.post(
            endpoint,
            {
                "title": "Consulting",
                "slug": "consulting",
                "status": "published",
                "visibility": "public",
                "data": {"price": "100.00", "currency": "USD"},
            },
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 201, response.json())
        self.assertIsNotNone(response.json()["published_at"])

        response = self.client.get(
            "/api/v1/public/modules/service_catalog/services/",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["slug"], "consulting")

    def test_canonical_module_endpoints_are_stable_and_tenant_scoped(self):
        self.assertEqual(len(CANONICAL_RESOURCE_PATHS), 64)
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
                "data": {"price": "125.00"},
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
            "/api/v1/public/modules/service_catalog/services/",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_public_submission_is_private_and_available_to_admin(self):
        response = self.client.post(
            "/api/v1/public/modules/contact_management/inquiries/",
            {"title": "Website enquiry", "data": {"email": "person@example.com"}},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(response.status_code, 201, response.json())

        token = self.tenant_token()
        response = self.client.get(
            "/api/v1/admin/modules/contact_management/inquiries/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["visibility"], "private")
        self.assertEqual(response.json()[0]["status"], "draft")

    def test_public_cannot_submit_to_read_only_resource(self):
        response = self.client.post(
            "/api/v1/public/modules/service_catalog/services/",
            {"title": "Injected", "data": {}},
            format="json",
            HTTP_X_TENANT_KEY=self.tenant_key,
        )
        self.assertEqual(response.status_code, 404)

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
            "/api/v1/admin/modules/service_catalog/services/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, 404)

    def test_public_pages_are_tenant_scoped_and_hide_drafts(self):
        response = self.client.get("/api/v1/pages/", HTTP_X_TENANT_KEY=self.tenant_key)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([page["slug"] for page in response.json()], ["published"])

    def test_admin_frontend_reads_runtime_tenant_branding(self):
        response = self.client.get(
            "/api/v1/tenant-config/", HTTP_X_TENANT_KEY=self.tenant_key
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["tenant_key"], self.tenant_key)
        self.assertEqual(response.json()["admin_theme"]["brand_name"], "Test CMS")
        self.assertEqual(response.json()["module_preset"], "general_business")
        self.assertIn("website_pages", response.json()["enabled_modules"])
        self.assertIn("blog", response.json()["enabled_modules"])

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
            reverse("admin:cms_page_changelist"),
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
            "https://cms-test-tenant.vercel.app",
            "https://test-tenant.yourcms.test",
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
        token = signing.dumps(
            {"tenant": self.tenant_key, "email": user.email},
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

    @patch("apps.tenants.tasks.deploy_tenant_admin")
    def test_provisioning_seeds_roles_and_records_deployment(self, deploy):
        deploy.return_value = {
            "url": "https://test-tenant.vercel.app",
            "id": "deployment-1",
            "provider": "vercel",
        }
        result = provision_tenant_task.run(self.tenant.pk)
        self.assertEqual(result, "https://test-tenant.vercel.app")
        with tenant_context(self.tenant_key):
            self.assertEqual(TenantRole.objects.count(), 3)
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
        self.assertTrue(
            DeploymentLog.objects.filter(tenant=self.tenant, status="ready").exists()
        )

    @patch("apps.tenants.tasks.deploy_tenant_admin")
    def test_provisioning_can_skip_admin_frontend(self, deploy):
        self.tenant.provision_admin_frontend = False
        self.tenant.save(using="default", update_fields=["provision_admin_frontend"])

        result = provision_tenant_task.run(self.tenant.pk)

        self.assertEqual(result, "")
        deploy.assert_not_called()
        self.assertTrue(
            DeploymentLog.objects.filter(
                tenant=self.tenant,
                status="ready",
                message__contains="deployment skipped",
            ).exists()
        )

    @patch("apps.tenants.tasks.deploy_tenant_admin")
    def test_admin_frontend_can_be_redeployed_without_reprovisioning(self, deploy):
        from apps.tenants.tasks import redeploy_tenant_admin_task

        deploy.return_value = {
            "url": "https://updated-tenant.vercel.app",
            "id": "deployment-2",
            "provider": "vercel",
        }

        result = redeploy_tenant_admin_task.run(self.tenant.pk)

        self.assertEqual(result, "https://updated-tenant.vercel.app")
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.admin_frontend_url, result)
        self.assertTrue(
            DeploymentLog.objects.filter(
                tenant=self.tenant,
                status="ready",
                message="Admin frontend redeployment completed",
                external_id="deployment-2",
            ).exists()
        )
