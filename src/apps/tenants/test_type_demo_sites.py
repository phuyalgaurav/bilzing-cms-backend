"""Contract checks for the fictional type-demo gallery fixtures."""

from django.test import SimpleTestCase

from apps.tenants.management.commands.seed_type_demo_sites import (
    ASSET_ROOT,
    _hero,
    _layout,
)
from apps.tenants.management.commands.type_demo_content import TYPE_DEMOS
from apps.tenants.modules import PRESETS


class TypeDemoFixtureTests(SimpleTestCase):
    def test_every_preset_has_a_distinct_local_media_asset(self):
        self.assertEqual(set(TYPE_DEMOS), set(PRESETS))
        self.assertEqual(len({item["image"] for item in TYPE_DEMOS.values()}), len(TYPE_DEMOS))
        for item in TYPE_DEMOS.values():
            self.assertTrue((ASSET_ROOT / item["image"]).is_file())
            self.assertIn("fictional", item["about"].lower())

    def test_every_site_has_six_authored_pages_and_tenant_resource_section(self):
        for kind, definition in TYPE_DEMOS.items():
            with self.subTest(kind=kind):
                layout = _layout(definition, "sample-media-id")
                self.assertEqual(
                    set(layout["pages"]),
                    {"/", "/about", "/offerings", "/approach", "/journal", "/contact"},
                )
                catalog = layout["pages"]["/offerings"]["sections"][1]
                self.assertEqual((catalog["module"], catalog["resource"]), (definition["module"], definition["resource"]))
                self.assertEqual(layout["pages"]["/about"]["sections"][1]["props"]["media_id"], "sample-media-id")

    def test_hero_uses_host_media_and_keeps_sandbox_navigation(self):
        for kind, definition in TYPE_DEMOS.items():
            with self.subTest(kind=kind):
                hero = _hero(definition, "sample-media-id")
                self.assertEqual(hero["mode"], "custom")
                self.assertEqual(hero["media_slots"]["hero_primary"]["media_id"], "sample-media-id")
                self.assertIn('bilzing.media.get("hero_primary")', hero["source"])
                self.assertIn('bilzing.navigation.go("/offerings")', hero["source"])
                self.assertNotIn("https://", hero["source"])
