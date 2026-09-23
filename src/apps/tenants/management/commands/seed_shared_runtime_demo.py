import copy
import uuid
from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.cms.media import inspect_media_file
from apps.cms.models import (
    MediaBlock,
    Navigation,
    Page,
    Post,
    TenantMember,
    TenantRole,
)
from apps.cms.resource_models import resource_model
from apps.tenants.capabilities import role_permissions_for
from apps.tenants.context import tenant_context
from apps.tenants.databases import register_tenant_database
from apps.tenants.models import TenantSite
from apps.tenants.tasks import provision_tenant_task
from apps.tenants.theme import default_admin_theme
from apps.users.models import CustomUser

from .school_demo import SCHOOL_TENANT, school_hero

LOCAL_ADMIN_PASSWORD = "local-admin-1234"


TENANTS = (
    {
        "key": "acme-local",
        "name": "Acme Fieldwork",
        "host": "acme-local.demo.localhost",
        "modules": [
            "website_pages", "media_library", "user_management", "settings",
            "service_catalog", "contact_management", "analytics",
        ],
        "theme": {
            "primary_color": "#ff5a1f", "secondary_color": "#17212b",
            "accent_color": "#f7c948", "background_color": "#f4efe6",
            "surface_color": "#fffaf2", "text_color": "#17212b",
            "muted_text_color": "#5e6872", "border_radius": "0.25rem",
            "font_family": "Arial", "heading_font_family": "Georgia",
            "content_width": "100%", "content_gutter": "28px",
            "presentation_style": "services",
        },
        "layout": {
            "pages": {
                "/": {"sections": [
                    {"id": "hero", "type": "custom_hero", "title": "Built for hard jobs and open country", "body": "Acme equips field teams with practical services that keep work moving."},
                    {"id": "services", "type": "services", "resource": "services", "title": "Field services"},
                    {"id": "contact", "type": "contact", "title": "Plan the next job", "body": "Tell us what the site needs and our crew will respond."},
                ]},
                "/about": {"sections": [
                    {"id": "story", "type": "rich_text", "title": "Independent by design", "body": "Acme is a local fieldwork company focused on durable outcomes and clear communication."}
                ]},
            }
        },
        "records": (
            ("site assessment", "A practical survey and written plan for complex sites."),
            ("field installation", "Experienced crews for careful, dependable installation."),
            ("maintenance", "Scheduled checks that prevent expensive interruptions."),
        ),
    },
    {
        "key": "nike-local",
        "name": "Northline Athletics",
        "host": "nike-local.demo.localhost",
        "modules": [
            "website_pages", "media_library", "user_management", "settings",
            "product_catalog", "gallery", "notifications", "analytics",
        ],
        "theme": {
            "primary_color": "#161616", "secondary_color": "#f5f5f2",
            "accent_color": "#ccff00", "background_color": "#0b0b0b",
            "surface_color": "#171717", "text_color": "#f8f8f4",
            "muted_text_color": "#abab9f", "border_radius": "1.5rem",
            "font_family": "Arial", "heading_font_family": "Arial Black",
            "content_width": "100%", "content_gutter": "28px",
            "presentation_style": "catalog",
        },
        "layout": {
            "pages": {
                "/": {"sections": [
                    {"id": "hero", "type": "custom_hero", "title": "Move past ordinary", "body": "Technical essentials for training, recovery, and the street."},
                    {"id": "products", "type": "products", "resource": "products", "title": "New equipment"},
                    {"id": "newsletter", "type": "rich_text", "title": "The Northline dispatch", "body": "Product releases, athlete stories, and local sessions—sent occasionally."},
                ]},
                "/about": {"sections": [
                    {"id": "principle", "type": "rich_text", "title": "Designed around motion", "body": "Northline makes a focused collection for athletes who train every day."}
                ]},
            }
        },
        "records": (
            ("tempo runner", "A lightweight daily trainer with a responsive ride."),
            ("studio shell", "A packable layer for unpredictable sessions."),
            ("recovery slide", "Soft support after long miles and hard efforts."),
        ),
    },
    SCHOOL_TENANT,
)


def sandbox_hero(definition, media_ids=None):
    if definition.get("hero_style") == "school":
        hero = school_hero()
        media_id = (media_ids or {}).get("campus-hero")
        if media_id:
            hero["media_slots"] = {
                "hero_primary": {"media_id": media_id, "preset": "hero"},
            }
        return hero
    lead = definition["layout"]["pages"]["/"]["sections"][0]
    background = definition["theme"]["secondary_color"]
    accent = definition["theme"]["accent_color"]
    return {
        "mode": "custom",
        "height": 560,
        "sdk_version": "1",
        "source": f'''const Hero = () => {{
  const [opening, setOpening] = React.useState(false);
  const [cta, setCta] = React.useState({{label:"Contact us",href:"/contact"}});
  React.useEffect(() => {{ bilzing.cta.get().then(setCta).catch(() => undefined); }}, []);
  return <main style={{{{boxSizing:"border-box",minHeight:"100vh",display:"grid",placeItems:"center",padding:"clamp(40px,8vw,110px)",background:"{background}",color:"white",fontFamily:"system-ui,sans-serif"}}}}>
    <div style={{{{width:"min(960px,100%)"}}}}>
      <small style={{{{color:"{accent}",fontWeight:800,letterSpacing:".16em"}}}}>{definition["name"].upper()}</small>
      <h1 style={{{{fontSize:"clamp(3rem,9vw,7rem)",lineHeight:.92,letterSpacing:"-.06em",margin:"16px 0"}}}}>{lead["title"]}</h1>
      <p style={{{{maxWidth:620,fontSize:"1.15rem",lineHeight:1.6,opacity:.75}}}}>{lead["body"]}</p>
      <button id="hero-action" onClick={{() => {{ setOpening(true); bilzing.cta.activate(); }}}} style={{{{marginTop:18,padding:"13px 20px",border:0,borderRadius:999,fontWeight:800,cursor:"pointer"}}}}>{{opening ? "Opening…" : cta.label || "Contact us"}}</button>
    </div>
  </main>;
}};
render(<Hero />);''',
    }


class Command(BaseCommand):
    help = "Create idempotent local tenants for shared-runtime browser testing."

    def handle(self, *args, **options):
        for definition in TENANTS:
            tenant = self._upsert_tenant(definition)
            provision_tenant_task.run(tenant.pk)
            alias = register_tenant_database(tenant.tenant_key)
            media_ids = self._seed_database(tenant, alias, definition)
            self._publish_composition(tenant, definition, media_ids)
            self.stdout.write(self.style.SUCCESS(
                f"{definition['host']}: {tenant.name} ({tenant.tenant_key}); "
                f"admin: {tenant.admin_url}"
            ))

    def _upsert_tenant(self, definition):
        tenant = TenantSite.objects.using("default").filter(
            tenant_key=definition["key"]
        ).first()
        values = {
            "name": definition["name"],
            "domain": definition["host"],
            "admin_email": f"owner@{definition['key']}.test",
            "enabled_modules": definition["modules"],
            "site_layout": definition["layout"],
            "site_draft_layout": definition["layout"],
            "site_seo": {
                "title": definition["name"],
                "description": definition["layout"]["pages"]["/"]["sections"][0]["body"],
                "robots": "noindex,nofollow",
            },
            "site_footer": {"text": f"Local shared-runtime demo for {definition['name']}"},
            "site_draft_footer": {"text": f"Local shared-runtime demo for {definition['name']}"},
            "site_hero": sandbox_hero(definition),
            "site_draft_hero": sandbox_hero(definition),
            "site_access": "public",
            "is_active": True,
        }
        # Seeded school fixtures exercise the new experience contract while
        # keeping the other compatibility tenants on the legacy renderer.
        if definition["key"] == SCHOOL_TENANT["key"]:
            values["site_experience"] = {"id": "school", "version": 1, "variant": "default", "settings": {}}
            values["site_draft_experience"] = copy.deepcopy(values["site_experience"])
        theme = {**default_admin_theme(), **definition["theme"], "brand_name": definition["name"]}
        values["site_theme"] = theme
        values["site_draft_theme"] = theme
        values["site_draft_seo"] = values["site_seo"]
        if tenant is None:
            tenant = TenantSite(tenant_key=definition["key"], admin_theme=theme, **values)
            # Avoid the normal asynchronous provisioning signal. This command performs
            # the same local-only database setup synchronously below.
            TenantSite.objects.using("default").bulk_create([tenant])
            tenant = TenantSite.objects.using("default").get(tenant_key=definition["key"])
        else:
            for key, value in values.items():
                setattr(tenant, key, value)
            tenant.admin_theme = theme
            tenant.save(using="default")
        owner, _created = CustomUser.objects.using("default").get_or_create(
            email=tenant.admin_email,
            defaults={"is_active": True},
        )
        owner.is_active = True
        owner.set_password(LOCAL_ADMIN_PASSWORD)
        owner.save(using="default", update_fields=["password", "is_active", "updated_at"])
        return tenant

    def _seed_database(self, tenant, alias, definition):
        with tenant_context(tenant.tenant_key):
            media_ids = self._seed_media(tenant, alias, definition)
            for role, _label in TenantRole.ROLE_CHOICES:
                TenantRole.objects.using(alias).update_or_create(
                    name=role,
                    defaults={"permissions": role_permissions_for(tenant, role)},
                )
            TenantMember.objects.using(alias).update_or_create(
                email=tenant.admin_email,
                defaults={"role": TenantRole.SUPER_ADMIN, "is_active": True},
            )
            page_titles = definition.get("page_titles", {"home": "Home", "about": "About"})
            for slug, title in page_titles.items():
                path = "/" if slug == "home" else f"/{slug}"
                page_config = definition.get("layout", {}).get("pages", {}).get(path, {})
                sections = page_config.get("sections", []) if isinstance(page_config, dict) else []
                first_section = sections[0] if sections else {}
                excerpt = first_section.get("body") or f"Learn about {tenant.name}."
                Page.objects.using(alias).update_or_create(
                    slug=slug,
                    defaults={
                        "title": title, "status": Page.STATUS_PUBLISHED,
                        "excerpt": excerpt, "content": {"body": excerpt},
                        "seo": {"title": f"{title} | {tenant.name}", "description": excerpt},
                    },
                )
            legacy_page_slugs = set(definition.get("legacy_page_slugs", []))
            legacy_page_slugs.difference_update(page_titles)
            if legacy_page_slugs:
                Page.objects.using(alias).filter(
                    slug__in=legacy_page_slugs
                ).delete()
            Navigation.objects.using(alias).update_or_create(
                slug="main",
                defaults={"name": "Main navigation", "items": definition.get("navigation", [
                    {"label": "Home", "href": "/"}, {"label": "About", "href": "/about"},
                ])},
            )
            for post in definition.get("posts", []):
                media = MediaBlock.objects.using(alias).get(
                    asset_id=media_ids[post["media_key"]]
                )
                Post.objects.using(alias).update_or_create(
                    slug=post["slug"],
                    defaults={
                        "title": post["title"],
                        "status": Post.STATUS_PUBLISHED,
                        "published_at": timezone.now(),
                        "excerpt": post["excerpt"],
                        "content": {"body": post["body"]},
                        "author_name": post["author"],
                        "featured_media": media,
                        "tags": ["School news"],
                    },
                )
            seeded_post_slugs = {
                post["slug"] for post in definition.get("posts", [])
            }
            legacy_post_slugs = set(definition.get("legacy_post_slugs", []))
            legacy_post_slugs.difference_update(seeded_post_slugs)
            if legacy_post_slugs:
                Post.objects.using(alias).filter(
                    slug__in=legacy_post_slugs
                ).delete()
            for programme in definition.get("programmes", []):
                programs_model = resource_model("admissions", "programs")
                featured_media = MediaBlock.objects.using(alias).filter(
                    asset_id=media_ids.get(programme.get("media_key"))
                ).first()
                programs_model.objects.using(alias).update_or_create(
                    slug=programme["slug"],
                    defaults={
                        "name": programme["name"],
                        "description": programme["description"],
                        "programme_type": programme.get("programme_type", "school_stage"),
                        "award": programme.get("award", ""),
                        "duration_months": programme.get("duration_months"),
                        "requirements": programme.get("requirements", ""),
                        "status": programs_model.STATUS_PUBLISHED,
                        "visibility": programs_model.VISIBILITY_PUBLIC,
                        "featured_media": featured_media,
                    },
                )
            for publication in definition.get("publications", []):
                documents_model = resource_model("document_management", "documents")
                documents_model.objects.using(alias).update_or_create(
                    slug=publication["slug"],
                    defaults={
                        "name": publication["name"],
                        "description": publication.get("description", ""),
                        "file_type": publication.get("file_type", "PDF"),
                        "access_level": "public",
                        "status": documents_model.STATUS_PUBLISHED,
                        "visibility": documents_model.VISIBILITY_PUBLIC,
                    },
                )
            for staff_member in definition.get("staff", []):
                team_model = resource_model("team_management", "team-members")
                photo_media = MediaBlock.objects.using(alias).filter(
                    asset_id=media_ids.get(staff_member.get("media_key"))
                ).first()
                team_model.objects.using(alias).update_or_create(
                    slug=staff_member["name"].lower().replace(" ", "-"),
                    defaults={
                        "name": staff_member["name"],
                        "role": staff_member.get("role", ""),
                        "bio": staff_member.get("bio", ""),
                        "photo_media": photo_media,
                        "operational_status": "active",
                        "status": team_model.STATUS_PUBLISHED,
                        "visibility": team_model.VISIBILITY_PUBLIC,
                    },
                )
            albums_model = resource_model("gallery", "albums")
            gallery_model = resource_model("gallery", "gallery-items")
            for position, album in enumerate(definition.get("albums", [])):
                cover_media = MediaBlock.objects.using(alias).filter(
                    asset_id=media_ids.get(album.get("media_key"))
                ).first()
                album_record, _ = albums_model.objects.using(alias).update_or_create(
                    slug=album["slug"],
                    defaults={
                        "name": album["name"],
                        "description": album.get("description", ""),
                        "cover_media": cover_media,
                        "display_order": position,
                        "status": albums_model.STATUS_PUBLISHED,
                        "visibility": albums_model.VISIBILITY_PUBLIC,
                    },
                )
                gallery_model.objects.using(alias).update_or_create(
                    slug=f'{album["slug"]}-cover',
                    defaults={
                        "name": album["name"],
                        "description": album.get("description", ""),
                        "alt_text": album["name"],
                        "album": album_record,
                        "media": cover_media,
                        "media_type": "image",
                        "status": gallery_model.STATUS_PUBLISHED,
                        "visibility": gallery_model.VISIBILITY_PUBLIC,
                    },
                )
            if not definition.get("records"):
                return media_ids
            module_key, resource_key = (
                ("service_catalog", "services")
                if "service_catalog" in tenant.enabled_modules
                else ("product_catalog", "products")
            )
            model = resource_model(module_key, resource_key)
            for position, (name, description) in enumerate(definition["records"]):
                model.objects.using(alias).update_or_create(
                    slug=name.replace(" ", "-"),
                    defaults={
                        "name": name.title(), "title": name.title(),
                        "description": description, "status": model.STATUS_PUBLISHED,
                        "visibility": model.VISIBILITY_PUBLIC, "sort_order": position,
                    },
                )
            return media_ids

    def _seed_media(self, tenant, alias, definition):
        media_ids = {}
        asset_root = Path(__file__).with_name("assets") / "everest-valley"
        for asset in definition.get("media", []):
            asset_id = uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"bilzing:{tenant.tenant_key}:media:{asset['key']}",
            )
            source_path = asset_root / asset["filename"]
            if not source_path.is_file():
                raise FileNotFoundError(f"Demo media asset is missing: {source_path}")
            with source_path.open("rb") as source:
                inspected_file = File(source, name=asset["filename"])
                metadata = {
                    **inspect_media_file(inspected_file),
                    "seed_key": asset["key"],
                }
                media = (
                    MediaBlock.objects.using(alias)
                    .filter(asset_id=asset_id)
                    .first()
                    or MediaBlock(asset_id=asset_id)
                )
                existing_metadata = (
                    media.metadata if isinstance(media.metadata, dict) else {}
                )
                file_changed = (
                    existing_metadata.get("checksum_sha256")
                    != metadata["checksum_sha256"]
                    or not media.file
                )
                if file_changed:
                    if media.file:
                        media.file.delete(save=False)
                    media.file.save(asset["filename"], inspected_file, save=False)
                media.title = asset["title"]
                media.alt_text = asset["alt"]
                media.status = MediaBlock.STATUS_ACTIVE
                media.metadata = metadata
                media.save(using=alias)
            media_ids[asset["key"]] = str(asset_id)
        return media_ids

    def _publish_composition(self, tenant, definition, media_ids):
        def materialize(value):
            if isinstance(value, list):
                return [materialize(item) for item in value]
            if not isinstance(value, dict):
                return value
            output = {
                key: materialize(item)
                for key, item in value.items()
                if key != "media_key"
            }
            media_key = value.get("media_key")
            if media_key:
                output["media_id"] = media_ids[media_key]
            return output

        layout = materialize(copy.deepcopy(definition["layout"]))
        hero = sandbox_hero(definition, media_ids)
        tenant.site_layout = layout
        tenant.site_draft_layout = copy.deepcopy(layout)
        tenant.site_hero = hero
        tenant.site_draft_hero = copy.deepcopy(hero)
        tenant.save(
            using="default",
            update_fields=[
                "site_layout",
                "site_draft_layout",
                "site_hero",
                "site_draft_hero",
                "updated_at",
            ],
        )
