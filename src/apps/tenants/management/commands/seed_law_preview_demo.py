"""Create one isolated, fictional Law tenant for local draft-preview QA."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.tenants.databases import register_tenant_database
from apps.tenants.models import TenantSite
from apps.tenants.tasks import provision_tenant_task

from .seed_shared_runtime_demo import Command as SharedDemoCommand


LAW_PREVIEW = {
    "key": "bilzing-law-preview",
    "name": "Example Legal Studio (fictional local demo)",
    "host": "bilzing-law-preview.demo.localhost",
    "modules": [
        "website_pages", "media_library", "user_management", "settings",
        "service_catalog", "team_management", "blog", "contact_management",
        "location_management", "seo_management", "analytics",
    ],
    "theme": {
        "primary_color": "#665342", "secondary_color": "#1d2422",
        "accent_color": "#bd9f74", "background_color": "#f3f0ea",
        "surface_color": "#e8e4dc", "text_color": "#1b211f",
        "muted_text_color": "#555b57", "border_color": "#c9c3b8",
        "border_radius": "0.1rem", "font_family": "Arial",
        "heading_font_family": "Georgia", "content_width": "1280px",
        "content_gutter": "clamp(20px, 4vw, 56px)",
        "presentation_style": "editorial",
    },
    "layout": {
        "pages": {
            "/": {"sections": [
                {"id": "hero", "type": "custom_hero", "title": "Clarity begins with a conversation.", "body": "A fictional firm for local layout and workflow testing."},
                {"id": "practices", "type": "services", "resource": "services", "title": "Practice areas"},
                {"id": "people", "type": "team", "resource": "team-members", "title": "People"},
            ]},
            "/about": {"sections": [
                {"id": "story", "type": "rich_text", "title": "About this test firm", "body": "Example Legal Studio is fictional local demonstration content. It offers no legal services."},
            ]},
        },
        "navigation": {"directory_enabled": False},
    },
    "navigation": [
        {"label": "Home", "href": "/"},
        {"label": "About", "href": "/about"},
        {"label": "Practice areas", "href": "/services"},
        {"label": "People", "href": "/team"},
        {"label": "Insights", "href": "/blog"},
        {"label": "Contact", "href": "/contact"},
    ],
    "records": (
        ("business advice", "Fictional example of a practice-area summary for layout testing."),
        ("dispute resolution", "Fictional example explaining a first conversation and possible next steps."),
        ("estate planning", "Fictional practice-area copy for checking list and detail spacing."),
    ),
    "staff": [
        {"name": "Alex Rivera", "role": "Fictional lawyer profile", "bio": "A sample biography for local layout testing only."},
        {"name": "Sam Chen", "role": "Fictional lawyer profile", "bio": "A second sample biography for testing longer profile text."},
    ],
}


class Command(BaseCommand):
    help = "Seed one fictional Law tenant for local, unreleased draft-preview testing. Never resets an existing tenant."

    def handle(self, *args, **options):
        if not settings.DEBUG or settings.SHARED_FRONTEND_BASE_DOMAIN != "localhost":
            raise CommandError("This fixture is limited to the local localhost runtime.")
        if TenantSite.objects.using("default").filter(tenant_key=LAW_PREVIEW["key"]).exists():
            self.stdout.write("Law preview tenant already exists; left unchanged.")
            return

        seed = SharedDemoCommand()
        tenant = seed._upsert_tenant(LAW_PREVIEW)
        tenant.module_preset = "law_firm"
        tenant.seed_dummy_data = False
        tenant.save(using="default", update_fields=["module_preset", "seed_dummy_data", "updated_at"])
        provision_tenant_task.run(tenant.pk)
        alias = register_tenant_database(tenant.tenant_key)
        media_ids = seed._seed_database(tenant, alias, LAW_PREVIEW)
        seed._publish_composition(tenant, LAW_PREVIEW, media_ids)
        tenant.site_draft_experience = {
            "id": "law_firm", "version": 1, "variant": "default", "settings": {"locale": "en"},
        }
        tenant.save(using="default", update_fields=["site_draft_experience", "updated_at"])
        self.stdout.write(self.style.SUCCESS(
            f"Created fictional draft preview: http://{LAW_PREVIEW['host']}:3000/ (live remains Legacy)."
        ))
