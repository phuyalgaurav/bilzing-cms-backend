from unittest.mock import patch

from django.core import signing
from django.db import connections
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.tenants.context import tenant_context
from apps.tenants.databases import register_tenant_database
from apps.tenants.models import DeploymentLog, TenantSite
from apps.tenants.modules import MODULE_CATALOG
from apps.tenants.signals import allow_active_tenant_cors_origin
from apps.tenants.tasks import provision_tenant_task
from apps.users.models import CustomUser

from .models import ModuleRecord, Navigation, Page, Post, TenantMember, TenantRole
from .module_api import MODULE_APIS

register_tenant_database("test-tenant")


@override_settings(CMS_BASE_DOMAIN="yourcms.test")
class TenantIsolationAPITests(TransactionTestCase):
    databases = {"default", "test-tenant"}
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
        self.assertIn(
            "service_catalog", [module["key"] for module in response.json()]
        )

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

        viewer_token = self.tenant_token(TenantRole.VIEWER)
        response = self.client.get(
            "/api/v1/admin/members/",
            HTTP_X_TENANT_KEY=self.tenant_key,
            HTTP_AUTHORIZATION=f"Bearer {viewer_token}",
        )
        self.assertEqual(response.status_code, 403)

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

    def test_public_site_cannot_read_private_or_draft_module_records(self):
        with tenant_context(self.tenant_key):
            ModuleRecord.objects.create(
                module_key="service_catalog",
                resource_type="services",
                title="Internal",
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

    def test_token_refresh_preserves_tenant_role(self):
        user = CustomUser.objects.create_user(
            "refresh@example.com", "strong-test-password"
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

    def test_database_files_have_disjoint_app_tables(self):
        global_tables = connections["default"].introspection.table_names()
        tenant_tables = connections[self.tenant_key].introspection.table_names()
        self.assertIn("tenants_tenantsite", global_tables)
        self.assertNotIn("cms_page", global_tables)
        self.assertIn("cms_page", tenant_tables)
        self.assertNotIn("tenants_tenantsite", tenant_tables)

    @patch("apps.tenants.tasks.send_admin_invitation")
    @patch("apps.tenants.tasks.deploy_tenant_admin")
    def test_provisioning_seeds_roles_and_records_deployment(self, deploy, send_invite):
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
        send_invite.assert_called_once()

    @patch("apps.tenants.tasks.send_admin_invitation")
    @patch("apps.tenants.tasks.deploy_tenant_admin")
    def test_provisioning_can_skip_admin_frontend(self, deploy, send_invite):
        self.tenant.provision_admin_frontend = False
        self.tenant.save(using="default", update_fields=["provision_admin_frontend"])

        result = provision_tenant_task.run(self.tenant.pk)

        self.assertEqual(result, "")
        deploy.assert_not_called()
        send_invite.assert_not_called()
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
