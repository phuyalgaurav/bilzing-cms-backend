from django.test import SimpleTestCase

from .experiences import (
    default_experience,
    public_experience_catalogue,
    validate_experience,
    validate_published_experience,
)


class ExperienceCatalogueTests(SimpleTestCase):
    def test_missing_value_is_legacy(self):
        self.assertEqual(validate_experience({}), default_experience())
        self.assertEqual(validate_experience(None), default_experience())

    def test_legacy_experience_is_normalized(self):
        self.assertEqual(
            validate_experience({"id": "legacy"}),
            default_experience(),
        )

    def test_unknown_version_variant_and_legacy_settings_reject(self):
        with self.assertRaises(ValueError):
            validate_experience({"id": "unknown"})
        with self.assertRaises(ValueError):
            validate_experience({"id": "legacy", "version": 2})
        with self.assertRaises(ValueError):
            validate_experience({"id": "legacy", "variant": "magazine"})
        with self.assertRaises(ValueError):
            validate_experience({"id": "legacy", "settings": {"locale": "ne"}})

    def test_unreleased_experience_cannot_be_selected(self):
        with self.assertRaisesMessage(ValueError, "not released"):
            validate_experience({"id": "school"})
        with self.assertRaisesMessage(ValueError, "not released"):
            validate_experience({"id": "dentist"})
        self.assertEqual(
            validate_experience({"id": "school"}, allow_unshipped=True)["id"],
            "school",
        )
        self.assertEqual(
            validate_experience({"id": "dentist"}, allow_unshipped=True)["id"],
            "dentist",
        )

    def test_existing_unreleased_live_experience_is_preserved_but_not_activated(self):
        school = {
            "id": "school",
            "version": 1,
            "variant": "default",
            "settings": {"locale": "en"},
        }
        edited_school = {**school, "settings": {"locale": "ne"}}
        self.assertEqual(validate_published_experience(edited_school, previous=school), edited_school)
        with self.assertRaisesMessage(ValueError, "not released"):
            validate_published_experience(school, previous=default_experience())
        with self.assertRaisesMessage(ValueError, "not released"):
            validate_published_experience({"id": "law_firm"}, previous=school)

    def test_catalogue_does_not_expose_unreleased_types_as_selectable(self):
        catalogue = {entry["id"]: entry for entry in public_experience_catalogue()}
        self.assertEqual(
            {key for key, entry in catalogue.items() if entry["selectable"]},
            {"legacy"},
        )
        self.assertFalse(catalogue["school"]["selectable"])
        self.assertFalse(catalogue["law_firm"]["selectable"])
