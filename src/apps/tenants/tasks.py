from django.core import signing
from django.core.management import call_command
from django.db import connections

from apps.cms.models import Navigation, Page, Post, TenantMember, TenantRole
from config.celery import app

from .context import tenant_context
from .databases import register_tenant_database
from .models import DeploymentLog, TenantSite
from .services.admin_frontend import deploy_tenant_admin
from .services.brevo_email import send_admin_invitation, send_tenant_status_alert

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
