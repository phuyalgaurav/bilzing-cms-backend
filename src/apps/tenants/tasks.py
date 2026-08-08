from django.core import signing
from django.core.management import call_command
from django.db import connections

from apps.cms.models import Navigation, Page, Post, TenantMember, TenantRole
from config.celery import app

from .context import tenant_context
from .databases import register_tenant_database
from .models import DeploymentLog, TenantSite
from .services.admin_frontend import delete_tenant_admin, deploy_tenant_admin
from .services.brevo_email import send_admin_invitation, send_login_link, send_tenant_status_alert

ROLE_PERMISSIONS = {
    TenantRole.SUPER_ADMIN: [
        "view",
        "add",
        "change",
        "delete",
        "publish",
        "manage_users",
    ],
    TenantRole.EDITOR: ["view", "add", "change", "publish"],
    TenantRole.VIEWER: ["view"],
}


def seed_starter_content(tenant, alias):
    """Create useful, editable starter records without overwriting existing work."""
    published = "published"
    pages = (
        (
            "Home",
            "home",
            f"Welcome to {tenant.name}.",
            "Introduce your business, your strongest offer, and the next action visitors should take.",
        ),
        (
            "About",
            "about",
            f"The story behind {tenant.name}.",
            "Share your background, values, experience, and what makes your team different.",
        ),
        (
            "Services",
            "services",
            "What we can help you with.",
            "Replace this starter copy with your main services, packages, or areas of expertise.",
        ),
        (
            "Contact",
            "contact",
            "Start a conversation.",
            f"Contact {tenant.name} to ask a question, request a quote, or arrange a visit.",
        ),
    )
    for title, slug, excerpt, body in pages:
        Page.objects.using(alias).get_or_create(
            slug=slug,
            defaults={
                "title": title,
                "status": published,
                "excerpt": excerpt,
                "content": {"body": body},
                "seo": {
                    "title": f"{title} | {tenant.name}",
                    "description": excerpt,
                },
            },
        )
    Navigation.objects.using(alias).get_or_create(
        slug="main",
        defaults={
            "name": "Main navigation",
            "items": [
                {"label": title, "href": "/" if slug == "home" else f"/{slug}"}
                for title, slug, _, _ in pages
            ],
        },
    )
    Navigation.objects.using(alias).get_or_create(
        slug="footer",
        defaults={
            "name": "Footer",
            "items": [
                {"label": "Privacy", "href": "/privacy"},
                {"label": "Contact", "href": "/contact"},
            ],
        },
    )
    if tenant.has_module("blog"):
        Post.objects.using(alias).get_or_create(
            slug="welcome-to-our-new-website",
            defaults={
                "title": "Welcome to our new website",
                "status": published,
                "excerpt": f"A first update from {tenant.name}.",
                "content": {
                    "body": "Use this space for news, advice, stories, and useful updates for your customers."
                },
                "author_name": tenant.name,
                "tags": ["News"],
            },
        )


@app.task(bind=True, autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def provision_tenant_task(self, tenant_site_id):
    tenant = TenantSite.objects.using("default").get(pk=tenant_site_id)
    DeploymentLog.objects.using("default").create(
        tenant=tenant, status="provisioning", message="Tenant provisioning started"
    )
    try:
        alias = register_tenant_database(tenant.tenant_key)
        call_command("migrate", database=alias, interactive=False, verbosity=0)
        with connections[alias].cursor() as cursor:
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA busy_timeout=20000;")
        with tenant_context(tenant.tenant_key):
            for name, permissions in ROLE_PERMISSIONS.items():
                TenantRole.objects.using(alias).update_or_create(
                    name=name, defaults={"permissions": permissions}
                )
            TenantMember.objects.using(alias).update_or_create(
                email=tenant.admin_email.lower(),
                defaults={"role": TenantRole.SUPER_ADMIN, "is_active": True},
            )
            if tenant.seed_dummy_data:
                seed_starter_content(tenant, alias)
        if not tenant.provision_admin_frontend:
            DeploymentLog.objects.using("default").create(
                tenant=tenant,
                status="ready",
                message="Database, roles, modules, and starter content created; admin frontend deployment skipped",
            )
            return ""

        deployment = deploy_tenant_admin(tenant)
        tenant.admin_frontend_url = deployment["url"]
        tenant.admin_deployment_provider = deployment["provider"]
        tenant.save(
            using="default",
            update_fields=[
                "admin_frontend_url",
                "admin_deployment_provider",
                "updated_at",
            ],
        )
        invite_token = signing.dumps(
            {"tenant": tenant.tenant_key, "email": tenant.admin_email},
            salt="tenant-admin-invite",
        )
        invite_url = f"{deployment['url'].rstrip('/')}/invite?token={invite_token}"
        send_admin_invitation(tenant.admin_email, tenant.name, invite_url)
        DeploymentLog.objects.using("default").create(
            tenant=tenant,
            status="ready",
            message="Database, roles, modules, starter content, deployment, and invitation completed",
            external_id=deployment.get("id", ""),
        )
        return deployment["url"]
    except Exception as exc:
        DeploymentLog.objects.using("default").create(
            tenant=tenant, status="failed", message=str(exc)[:2000]
        )
        try:
            send_tenant_status_alert(
                tenant.admin_email, tenant.name, "Provisioning failed", str(exc)
            )
        except Exception:
            pass
        raise


@app.task(bind=True, autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def redeploy_tenant_admin_task(self, tenant_site_id):
    """Redeploy a tenant's admin with its current branding and module selection."""
    tenant = TenantSite.objects.using("default").get(pk=tenant_site_id)
    DeploymentLog.objects.using("default").create(
        tenant=tenant, status="redeploying", message="Admin frontend redeployment started"
    )
    try:
        deployment = deploy_tenant_admin(tenant)
        tenant.admin_frontend_url = deployment["url"]
        tenant.admin_deployment_provider = deployment["provider"]
        tenant.save(
            using="default",
            update_fields=[
                "admin_frontend_url",
                "admin_deployment_provider",
                "updated_at",
            ],
        )
        DeploymentLog.objects.using("default").create(
            tenant=tenant,
            status="ready",
            message="Admin frontend redeployment completed",
            external_id=deployment.get("id", ""),
        )
        return deployment["url"]
    except Exception as exc:
        DeploymentLog.objects.using("default").create(
            tenant=tenant,
            status="failed",
            message=f"Admin frontend redeployment failed: {str(exc)[:1900]}",
        )
        raise


@app.task(bind=True, autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def delete_tenant_admin_task(self, tenant_site_id):
    """Delete a tenant's remote admin deployment while retaining its CMS data."""
    tenant = TenantSite.objects.using("default").get(pk=tenant_site_id)
    DeploymentLog.objects.using("default").create(
        tenant=tenant, status="deleting", message="Admin frontend deletion started"
    )
    try:
        delete_tenant_admin(tenant)
        tenant.admin_frontend_url = ""
        tenant.admin_deployment_provider = ""
        tenant.save(
            using="default",
            update_fields=["admin_frontend_url", "admin_deployment_provider", "updated_at"],
        )
        DeploymentLog.objects.using("default").create(
            tenant=tenant, status="deleted", message="Admin frontend deployment deleted"
        )
    except Exception as exc:
        DeploymentLog.objects.using("default").create(
            tenant=tenant, status="failed", message=f"Admin frontend deletion failed: {str(exc)[:1900]}"
        )
        raise


@app.task(bind=True, autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def resend_invitation_task(self, tenant_site_id):
    """Resend the admin invitation email for a tenant."""
    tenant = TenantSite.objects.using("default").get(pk=tenant_site_id)
    try:
        if not tenant.admin_frontend_url:
            raise ValueError("Tenant has no admin frontend deployed")
        invite_token = signing.dumps(
            {"tenant": tenant.tenant_key, "email": tenant.admin_email},
            salt="tenant-admin-invite",
        )
        invite_url = f"{tenant.admin_frontend_url.rstrip('/')}/invite?token={invite_token}"
        send_admin_invitation(tenant.admin_email, tenant.name, invite_url)
        DeploymentLog.objects.using("default").create(
            tenant=tenant,
            status="invitation_sent",
            message=f"Invitation resent to {tenant.admin_email}",
        )
    except Exception as exc:
        DeploymentLog.objects.using("default").create(
            tenant=tenant,
            status="failed",
            message=f"Invitation resend failed: {str(exc)[:1900]}",
        )
        raise


@app.task(bind=True, autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def send_login_link_task(self, tenant_site_id):
    """Send a login link to the tenant admin."""
    tenant = TenantSite.objects.using("default").get(pk=tenant_site_id)
    try:
        if not tenant.admin_frontend_url:
            raise ValueError("Tenant has no admin frontend deployed")
        login_token = signing.dumps(
            {"tenant": tenant.tenant_key, "email": tenant.admin_email},
            salt="tenant-admin-login",
        )
        login_url = f"{tenant.admin_frontend_url.rstrip('/')}/login?token={login_token}"
        send_login_link(tenant.admin_email, tenant.name, login_url)
        DeploymentLog.objects.using("default").create(
            tenant=tenant,
            status="login_link_sent",
            message=f"Login link sent to {tenant.admin_email}",
        )
    except Exception as exc:
        DeploymentLog.objects.using("default").create(
            tenant=tenant,
            status="failed",
            message=f"Login link send failed: {str(exc)[:1900]}",
        )
        raise
