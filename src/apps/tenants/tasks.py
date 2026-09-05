from django.conf import settings
from django.core.management import call_command
from django.db import connections, transaction

from apps.cms.models import Navigation, Page, Post, TenantMember, TenantRole
from apps.cms.permissions import default_permissions
from config.celery import app

from .context import tenant_context
from .databases import register_tenant_database
from .domains import runtime_url
from .models import DeploymentLog, TenantDomain, TenantSite
from .capabilities import role_permissions_for

BUILTIN_ROLE_POLICIES = {
    role: sorted(default_permissions(role))
    for role, _ in TenantRole.ROLE_CHOICES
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


def default_site_layout(tenant):
    sections = [{"id": "hero", "type": "custom_hero", "title": f"Welcome to {tenant.name}"}]
    if tenant.has_module("service_catalog"):
        sections.append({"id": "services", "type": "services", "title": "Services"})
    if tenant.has_module("product_catalog"):
        sections.append({"id": "products", "type": "products", "title": "Products"})
    sections.append({"id": "contact", "type": "contact", "title": "Get in touch", "body": "Tell us how we can help."})
    return {"pages": {"/": {"sections": sections}}}


def _provision_runtime_domain(tenant, kind, hostname):
    """Create the canonical shared-runtime mapping without stealing a hostname."""
    existing = (
        TenantDomain.objects.using("default")
        .filter(hostname=hostname)
        .select_related("tenant")
        .first()
    )
    if existing and existing.tenant_id != tenant.pk:
        raise RuntimeError(
            f"Cannot provision {hostname}: it belongs to "
            f"tenant {existing.tenant.tenant_key}."
        )

    # Demo/admin hostnames are deterministic and singular. Retire aliases from
    # older provisioning implementations; customer domains use CUSTOM and are
    # intentionally unaffected.
    TenantDomain.objects.using("default").filter(
        tenant=tenant, kind=kind
    ).exclude(hostname=hostname).delete()
    domain, _ = TenantDomain.objects.using("default").update_or_create(
        hostname=hostname,
        defaults={
            "tenant": tenant,
            "kind": kind,
            "is_primary": True,
            "is_verified": True,
        },
    )
    return domain


def _provision_custom_domain(tenant, hostname):
    """Register an operator-supplied public hostname without affecting aliases."""
    existing = (
        TenantDomain.objects.using("default")
        .filter(hostname=hostname)
        .select_related("tenant")
        .first()
    )
    if existing and existing.tenant_id != tenant.pk:
        raise RuntimeError(
            f"Cannot provision {hostname}: it belongs to "
            f"tenant {existing.tenant.tenant_key}."
        )
    TenantDomain.objects.using("default").filter(
        tenant=tenant, kind=TenantDomain.CUSTOM, is_primary=True
    ).exclude(hostname=hostname).update(is_primary=False)
    domain, _ = TenantDomain.objects.using("default").update_or_create(
        hostname=hostname,
        defaults={
            "tenant": tenant,
            "kind": TenantDomain.CUSTOM,
            "is_primary": True,
            "is_verified": True,
        },
    )
    return domain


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
            for name, permissions in BUILTIN_ROLE_POLICIES.items():
                TenantRole.objects.using(alias).update_or_create(
                    name=name,
                    defaults={"permissions": role_permissions_for(tenant, name)},
                )
            TenantMember.objects.using(alias).update_or_create(
                email=tenant.admin_email.lower(),
                defaults={"role": TenantRole.SUPER_ADMIN, "is_active": True},
            )
            if tenant.seed_dummy_data:
                seed_starter_content(tenant, alias)
        with transaction.atomic(using="default"):
            site_update_fields = []
            if not tenant.site_layout:
                tenant.site_layout = default_site_layout(tenant)
                site_update_fields.append("site_layout")
            if not tenant.site_draft_layout:
                tenant.site_draft_layout = tenant.site_layout
                site_update_fields.append("site_draft_layout")
            if site_update_fields:
                tenant.save(
                    using="default",
                    update_fields=[*site_update_fields, "updated_at"],
                )
            base_domain = settings.SHARED_FRONTEND_BASE_DOMAIN
            public_domain = _provision_runtime_domain(
                tenant,
                TenantDomain.DEMO,
                f"{tenant.tenant_key}.demo.{base_domain}",
            )
            public_site_domain = public_domain
            if tenant.domain and tenant.domain != public_domain.hostname:
                public_site_domain = _provision_custom_domain(tenant, tenant.domain)
            admin_domain = _provision_runtime_domain(
                tenant,
                TenantDomain.ADMIN,
                f"{tenant.tenant_key}.admin.{base_domain}",
            )
            DeploymentLog.objects.using("default").create(
                tenant=tenant,
                status="ready",
                message=(
                    "Tenant database, owner, modules, starter site, and shared "
                    "public/admin runtime mappings provisioned"
                ),
            )
        return {
            "tenant_key": tenant.tenant_key,
            "site_url": runtime_url(public_site_domain.hostname, local_port=3000),
            "admin_url": runtime_url(admin_domain.hostname, local_port=3002),
        }
    except Exception as exc:
        DeploymentLog.objects.using("default").create(
            tenant=tenant, status="failed", message=str(exc)[:2000]
        )
        raise
