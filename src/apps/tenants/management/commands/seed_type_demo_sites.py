"""Provision isolated, fictional public examples for every module preset.

The fixture never upgrades an unreleased public experience, touches an
existing tenant, or creates real customer-facing claims. Run --dry-run first.
"""

import copy
import json
import uuid
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.cms.media import inspect_media_file
from apps.cms.models import MediaBlock, Navigation, Page, Post, TenantMember
from apps.cms.resource_models import resource_model
from apps.tenants.context import tenant_context
from apps.tenants.databases import register_tenant_database
from apps.tenants.domains import runtime_url
from apps.tenants.models import TenantSite
from apps.tenants.modules import PRESETS, resolve_modules
from apps.tenants.tasks import provision_tenant_task
from apps.tenants.theme import default_admin_theme
from apps.users.models import CustomUser

from .type_demo_content import TYPE_DEMOS


DEMO_PREFIX = "bilzing-type-"
ASSET_ROOT = Path(__file__).with_name("assets") / "type-demos"


def _section(section_id, kind, title="", body="", **props):
    section = {"id": section_id, "type": kind}
    if title:
        section["title"] = title
    if body:
        section["body"] = body
    if props:
        section["props"] = props
    return section


def _layout(definition, media_id):
    offering = {
        "id": "offers", "type": "catalog", "module": definition["module"],
        "resource": definition["resource"], "title": definition["offer_label"],
        "body": "Sample records managed in this tenant's CMS, not hard-coded product cards.",
    }
    process = _section(
        "process", "feature_grid", "A straightforward way forward",
        items=[{"title": title, "description": detail} for title, detail in definition["steps"]],
    )
    questions = _section(
        "questions", "faq", "Good to know before you begin",
        items=[{"question": question, "answer": answer} for question, answer in definition["questions"]],
    )
    cta = _section(
        "next-step", "cta", "See how this example works",
        "This is a fictional demonstration site. Explore the content, then use the contact page to test the inquiry journey with non-sensitive sample information.",
        href=definition["action_href"], label=definition["action"],
    )
    return {
        "pages": {
            "/": {"sections": [
                _section("hero", "custom_hero", definition["headline"], definition["intro"]),
                _section("intro", "rich_text", "An example built for this kind of organization", definition["about"], eyebrow=definition["category"]),
                offering, process, questions, cta,
            ]},
            "/about": {"sections": [
                _section("story", "rich_text", "The idea behind this example", definition["about"], eyebrow="About"),
                _section("place", "image", "A sense of place", "Illustrative image generated for this fictional demonstration.", media_id=media_id, preset="editorial_wide", alt=definition["alt"]),
                process, cta,
            ]},
            "/offerings": {"sections": [
                _section("offer-intro", "rich_text", definition["offer_label"], "These are fictional sample offerings. Editors can change each record through the matching CMS module."),
                offering, cta,
            ]},
            "/approach": {"sections": [
                _section("approach-intro", "rich_text", "How it comes together", "The information below is demonstration copy, designed to make the visitor journey understandable."),
                process, questions, cta,
            ]},
            "/journal": {"sections": [
                _section("journal-intro", "rich_text", "Notes from the studio", "A sample editorial area managed as published posts in this tenant's Blog module."),
                {"id": "latest", "type": "news", "module": "blog", "resource": "posts", "title": "Latest notes"},
            ]},
            "/contact": {"sections": [
                _section("contact-intro", "rich_text", "Start a conversation", "This is a fictional demonstration. Please use sample information only; no real booking, purchase or professional service is offered here."),
                {"id": "inquiry", "type": "contact", "module": "contact_management", "resource": "inquiries", "title": "Send a demo inquiry", "body": "A test inquiry goes into this tenant's private CMS inbox."},
            ]},
        },
    }


def _hero(definition, media_id):
    primary, dark, accent, _paper = definition["colors"]
    # The image and CTA are resolved by the host SDK, not fetched directly by
    # untrusted iframe source. Keep the sandbox contract intact.
    source = """const Hero = () => {
  const [photo, setPhoto] = React.useState(null);
  React.useEffect(() => { bilzing.media.get("hero_primary").then(setPhoto).catch(() => undefined); }, []);
  return <main className="type-demo-hero">
    <div className="type-demo-copy"><p className="type-demo-kicker">__CATEGORY__ · FICTIONAL DEMO</p>
      <h1>__HEADLINE__</h1><p className="type-demo-lede">__INTRO__</p>
      <button onClick={() => bilzing.navigation.go("/offerings")}>__ACTION__ <span aria-hidden="true">↗</span></button>
    </div><div className="type-demo-photo">{photo?.url ? <img src={photo.url} alt={photo.alt || ""} /> : null}</div>
  </main>;
};
const style = document.createElement("style");
style.textContent = `*{box-sizing:border-box}body{margin:0}.type-demo-hero{min-height:660px;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);background:__DARK__;color:#fff;font-family:Arial,sans-serif}.type-demo-copy{display:flex;flex-direction:column;justify-content:center;padding:clamp(38px,6vw,100px)}.type-demo-kicker{margin:0 0 28px;color:__ACCENT__;font-size:12px;font-weight:800;letter-spacing:.14em;text-transform:uppercase}.type-demo-copy h1{max-width:840px;margin:0 0 24px;font:600 clamp(3.3rem,6vw,6.7rem)/.98 Georgia,serif;letter-spacing:-.055em}.type-demo-lede{max-width:610px;margin:0 0 30px;color:#eee;font-size:clamp(1rem,1.6vw,1.25rem);line-height:1.65}.type-demo-copy button{align-self:flex-start;min-height:52px;padding:0 22px;border:0;background:__ACCENT__;color:__DARK__;font-weight:800;cursor:pointer}.type-demo-copy button:focus-visible{outline:3px solid #fff;outline-offset:4px}.type-demo-photo{min-height:520px;background:__PRIMARY__;overflow:hidden}.type-demo-photo img{display:block;width:100%;height:100%;object-fit:cover}@media(max-width:800px){.type-demo-hero{grid-template-columns:1fr}.type-demo-copy{min-height:420px;padding:48px 24px}.type-demo-copy h1{font-size:clamp(3rem,13vw,5rem)}.type-demo-photo{min-height:300px}}`;
document.head.appendChild(style); render(<Hero />);"""
    for key, value in {
        "CATEGORY": definition["category"], "HEADLINE": definition["headline"],
        "INTRO": definition["intro"], "ACTION": definition["action"],
        "PRIMARY": primary, "DARK": dark, "ACCENT": accent,
    }.items():
        # JSON escaping also prevents sample copy from becoming executable JSX.
        safe = json.dumps(value)[1:-1] if key in {"CATEGORY", "HEADLINE", "INTRO", "ACTION"} else value
        source = source.replace(f"__{key}__", safe)
    return {
        "mode": "custom", "sdk_version": "1", "height": 660,
        "cta_label": definition["action"], "cta_href": definition["action_href"],
        "media_slots": {"hero_primary": {"media_id": media_id, "preset": "hero"}},
        "source": source,
    }


class Command(BaseCommand):
    help = "Create isolated fictional demo websites for every supported module preset; existing tenants are never overwritten."

    def add_arguments(self, parser):
        parser.add_argument("--only", choices=sorted(TYPE_DEMOS))
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--owner-email", help="Existing active CMS user to own the demo tenants.")
        parser.add_argument("--confirm-production", action="store_true", help="Required outside DEBUG/localhost.")

    def handle(self, *args, **options):
        if not settings.DEBUG and not options["confirm_production"]:
            raise CommandError("Production seeding requires --confirm-production.")
        if set(TYPE_DEMOS) != set(PRESETS):
            raise CommandError("Demo definitions must match the module preset catalogue exactly.")
        owner = self._owner(options["owner_email"])
        selected = [options["only"]] if options["only"] else list(TYPE_DEMOS)
        for kind in selected:
            definition = TYPE_DEMOS[kind]
            key = f"{DEMO_PREFIX}{kind.replace('_', '-')}-2026"
            host = f"{key}.demo.{settings.SHARED_FRONTEND_BASE_DOMAIN}"
            if TenantSite.objects.using("default").filter(tenant_key=key).exists():
                self.stdout.write(f"SKIP {key}: an existing tenant is never overwritten")
                continue
            if TenantSite.objects.using("default").filter(domain=host).exists():
                raise CommandError(f"Demo domain already belongs to another tenant: {host}")
            asset = ASSET_ROOT / definition["image"]
            if not asset.is_file():
                raise CommandError(f"Missing demo asset: {asset}")
            url = runtime_url(host, local_port=3000)
            if options["dry_run"]:
                self.stdout.write(f"CREATE {kind}: {url} ({asset.name}, owner {owner.email})")
                continue
            tenant = self._create_tenant(key, host, owner, definition)
            provision_tenant_task.run(tenant.pk)
            alias = register_tenant_database(key)
            with tenant_context(key):
                media = self._create_media(alias, key, definition, asset)
                self._create_content(alias, tenant, definition, media)
            tenant.site_layout = _layout(definition, str(media.asset_id))
            tenant.site_draft_layout = copy.deepcopy(tenant.site_layout)
            tenant.site_hero = _hero(definition, str(media.asset_id))
            tenant.site_draft_hero = copy.deepcopy(tenant.site_hero)
            update_fields = ["site_layout", "site_draft_layout", "site_hero", "site_draft_hero", "updated_at"]
            if hasattr(tenant, "site_draft_experience"):
                tenant.site_draft_experience = {
                    "id": kind, "version": 1, "variant": "default", "settings": {"locale": "en"},
                }
                update_fields.append("site_draft_experience")
            tenant.save(using="default", update_fields=update_fields)
            self.stdout.write(self.style.SUCCESS(f"CREATED {kind}: {url}"))

    def _owner(self, email):
        users = CustomUser.objects.using("default").filter(is_active=True)
        if email:
            owner = users.filter(email__iexact=email).first()
            if owner is None:
                raise CommandError("--owner-email must identify an existing active CMS user.")
            return owner
        admins = list(users.filter(is_superuser=True).order_by("pk")[:2])
        if len(admins) != 1:
            raise CommandError("Pass --owner-email because there is not exactly one active superuser.")
        return admins[0]

    def _create_tenant(self, key, host, owner, definition):
        primary, dark, accent, paper = definition["colors"]
        theme = {
            **default_admin_theme(), "brand_name": definition["name"],
            "primary_color": primary, "secondary_color": dark,
            "accent_color": accent, "background_color": paper,
            "surface_color": "#ffffff", "text_color": dark,
            "muted_text_color": primary, "border_color": "#d8d2c8",
            "heading_font_family": "Georgia", "font_family": "Arial",
            "content_width": "1240px", "content_gutter": "clamp(20px, 4vw, 56px)",
        }
        kind = key.removeprefix(DEMO_PREFIX).removesuffix("-2026").replace("-", "_")
        modules = list(resolve_modules(kind).enabled_modules)
        for required in ("contact_management", "blog", "faq"):
            if required not in modules:
                modules.append(required)
        modules = list(resolve_modules(kind, modules).enabled_modules)
        seo = {
            "title": definition["name"], "description": definition["intro"],
            "robots": "noindex,nofollow", "demo_seed_id": key,
        }
        tenant = TenantSite(
            tenant_key=key, name=definition["name"], domain=host,
            admin_email=owner.email, module_preset=kind, enabled_modules=modules,
            seed_dummy_data=False, admin_theme=theme,
            # The demo's catalog sections are read-only. Inquiries remain on
            # the dedicated contact page, not embedded in a programme or
            # property listing section by an older consumer runtime.
            public_capabilities={
                {"school": "admissions", "real_estate": "property_listings"}[kind]: {"create": []}
            } if kind in {"school", "real_estate"} else {},
            site_theme=theme, site_draft_theme=theme,
            site_seo=seo, site_draft_seo=seo,
            site_footer={"text": f"Fictional {definition['category'].lower()} example created with Bilzing CMS."},
            site_draft_footer={"text": f"Fictional {definition['category'].lower()} example created with Bilzing CMS."},
            site_access="public", is_active=True,
        )
        # Avoid the automatic async provisioning signal; this command runs it
        # synchronously and can then prove the exact database it populated.
        TenantSite.objects.using("default").bulk_create([tenant])
        return TenantSite.objects.using("default").get(tenant_key=key)

    def _create_media(self, alias, key, definition, asset):
        asset_id = uuid.uuid5(uuid.NAMESPACE_URL, f"bilzing:type-demo:{key}:hero")
        with asset.open("rb") as source:
            file = File(source, name=asset.name)
            metadata = {**inspect_media_file(file), "demo_seed_id": key, "ai_generated": True}
            file.seek(0)
            media = MediaBlock(
                asset_id=asset_id, title=f"{definition['name']} editorial image",
                alt_text=definition["alt"], status=MediaBlock.STATUS_ACTIVE,
                rights_status=MediaBlock.RIGHTS_CLEARED,
                copyright_owner="Bilzing CMS demo asset (AI-generated)",
                metadata=metadata,
            )
            media.file.save(asset.name, file, save=False)
            media.save(using=alias)
        return media

    def _create_content(self, alias, tenant, definition, media):
        pages = (
            ("home", "Home", definition["intro"]),
            ("about", "About", definition["about"]),
            ("offerings", definition["offer_label"], "Explore the sample offerings managed by this tenant."),
            ("approach", "Our approach", "A simple, honest path from first question to next step."),
            ("journal", "Journal", "Editorial notes from this fictional organization."),
            ("contact", "Contact", "Send a demonstration inquiry with sample information only."),
        )
        for slug, title, excerpt in pages:
            Page.objects.using(alias).create(
                slug=slug, title=title, status=Page.STATUS_PUBLISHED,
                published_at=timezone.now(), excerpt=excerpt,
                content={"body": excerpt, "demo_seed_id": tenant.tenant_key},
                seo={"title": f"{title} | {tenant.name}", "description": excerpt, "robots": "noindex,nofollow"},
                featured_media=media if slug in {"home", "about"} else None,
            )
        Navigation.objects.using(alias).create(
            slug="main", name="Main navigation",
            items=[{"label": label, "href": href} for label, href in (
                ("Home", "/"), ("About", "/about"),
                (definition["offer_label"], "/offerings"), ("Approach", "/approach"),
                ("Journal", "/journal"), ("Contact", "/contact"),
            )],
        )
        Post.objects.using(alias).create(
            slug="welcome-to-the-example", title=f"Inside the {definition['category'].lower()} example",
            status=Post.STATUS_PUBLISHED, published_at=timezone.now(),
            excerpt=definition["intro"],
            content={"body": definition["about"] + "\n\nEvery image and offering on this demonstration site is managed in its tenant CMS."},
            author_name=tenant.name, tags=["Demo"],
        )
        model = resource_model(definition["module"], definition["resource"])
        media_field = next((name for name in ("media", "featured_media", "cover_media") if any(field.name == name for field in model._meta.fields)), None)
        for position, (name, description) in enumerate(definition["offers"]):
            slug = f"demo-{position + 1}"
            values = {
                "slug": slug, "title": name, "name": name, "description": description,
                "status": model.STATUS_PUBLISHED, "visibility": model.VISIBILITY_PUBLIC,
                "published_at": timezone.now(), "sort_order": position,
            }
            if media_field and position == 0:
                values[media_field] = media
            if any(field.name == "operational_status" for field in model._meta.fields):
                field = model._meta.get_field("operational_status")
                allowed = {choice for choice, _label in field.choices}
                if "active" in allowed:
                    values["operational_status"] = "active"
            model.objects.using(alias).create(**values)
        TenantMember.objects.using(alias).update_or_create(
            email=tenant.admin_email.lower(),
            defaults={"role": "super_admin", "is_active": True},
        )
