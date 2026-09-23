from django.test import SimpleTestCase

from .module_api import MODULE_APIS, canonical_resource_path, resource_fields
from .resource_models import resource_model
from .resource_views import resource_viewsets
from .resource_serializers import (
    ProgramsSerializer,
    PublicProgramsSerializer,
    PublicSchoolNoticesSerializer,
    PublicSchoolPublicationsSerializer,
    PublicTeamMembersSerializer,
    SchoolNoticesSerializer,
    SchoolPublicationsSerializer,
)


class PublicResourceContractTests(SimpleTestCase):
    def test_blog_posts_is_fully_registered(self):
        self.assertIn("posts", MODULE_APIS["blog"].public_read)
        self.assertEqual(resource_model("blog", "posts").__name__, "Post")
        self.assertEqual(canonical_resource_path("blog", "posts"), "posts")
        admin_view, public_view = resource_viewsets("blog", "posts")
        self.assertEqual(admin_view.resource_type, "posts")
        self.assertEqual(public_view.resource_type, "posts")

    def test_internal_documents_stay_private_and_publications_are_separate(self):
        self.assertNotIn("documents", MODULE_APIS["document_management"].public_read)
        self.assertIn("publications", MODULE_APIS["document_management"].public_read)
        self.assertEqual(resource_model("document_management", "documents").__name__, "Documents")
        self.assertEqual(canonical_resource_path("document_management", "documents"), "documents")
        self.assertEqual(resource_model("document_management", "publications").__name__, "SchoolPublications")
        self.assertEqual(resource_model("blog", "notices").__name__, "SchoolNotices")
        self.assertIn("notices", MODULE_APIS["blog"].public_read)
        self.assertIn("attachments", PublicSchoolNoticesSerializer().fields)
        self.assertIn("file_media", PublicSchoolPublicationsSerializer().fields)
        self.assertIn("attachment_media_ids", SchoolNoticesSerializer().fields)
        self.assertIn("file_media_id", SchoolPublicationsSerializer().fields)

    def test_school_notice_and_publication_editors_use_canonical_media_contracts(self):
        notices = {field.key: field for field in resource_fields("blog", "notices")}
        publications = {
            field.key: field
            for field in resource_fields("document_management", "publications")
        }
        self.assertEqual(notices["attachment_media_ids"].type, "media_asset_list")
        self.assertEqual(publications["file_media_id"].type, "media")
        self.assertNotIn("access_level", publications)

    def test_school_programmes_expose_canonical_media_reference(self):
        fields = ProgramsSerializer().fields
        self.assertIn("featured_media_id", fields)
        self.assertIn("featured_media", fields)
        self.assertIn("curriculum_stages", fields)

    def test_public_programme_contract_is_explicit_and_excludes_private_fields(self):
        fields = set(PublicProgramsSerializer().fields)
        self.assertTrue(
            {
                "slug", "title", "name", "description", "programme_type", "locale", "award",
                "duration_months", "requirements", "competencies", "application_start",
                "application_end", "featured_media_id", "featured_media",
                "curriculum_stages", "price", "sort_order",
            } <= fields
        )
        self.assertFalse({"capacity", "status", "visibility", "curriculum"} & fields)

    def test_programme_editor_contract_uses_canonical_media_and_ordered_curriculum(self):
        fields = {field.key: field for field in resource_fields("admissions", "programs")}
        self.assertEqual(fields["featured_media_id"].type, "media")
        self.assertEqual(fields["curriculum_stages"].type, "ordered_curriculum")
        self.assertNotIn("curriculum", fields)

    def test_public_team_profiles_expose_law_profile_fields(self):
        fields = {item.key for item in resource_fields("team_management", "team-members")}
        self.assertTrue({"credentials", "jurisdictions", "languages"} <= fields)
        self.assertIn("photo_media_id", fields)
        self.assertNotIn("photo_media", fields)
        self.assertNotIn("photo", fields)

    def test_clinic_public_profile_contract_has_structured_specialties_and_location_link(self):
        fields = {item.key: item for item in resource_fields("team_management", "team-members")}
        self.assertIn("specialties", fields)
        self.assertEqual(fields["clinic_location_slugs"].relation_endpoint, "/api/v1/admin/locations/")
        public_fields = set(PublicTeamMembersSerializer().fields)
        self.assertIn("specialties", public_fields)
        self.assertIn("clinic_locations", public_fields)
        self.assertNotIn("clinic_location_slugs", public_fields)
        self.assertFalse({"email", "phone", "availability"} & public_fields)

    def test_public_services_expose_practice_content_fields(self):
        fields = {item.key for item in resource_fields("service_catalog", "services")}
        self.assertTrue({"scope", "process", "related_practitioners"} <= fields)
        self.assertIn("preparation", fields)
        relation = next(
            item for item in resource_fields("service_catalog", "services")
            if item.key == "related_practitioners"
        )
        self.assertEqual(relation.relation_endpoint, "/api/v1/admin/team-members/")

    def test_image_bearing_public_resources_expose_media_fields(self):
        for module, resource, field in (
            ("menu_management", "menu-sections", "media"),
            ("menu_management", "menu-items", "media"),
            ("property_listings", "properties", "featured_media"),
            ("gallery", "albums", "cover_media"),
            ("gallery", "projects", "cover_media"),
            ("location_management", "locations", "media"),
            ("room_management", "rooms", "media"),
            ("room_management", "room-types", "media"),
            ("team_management", "team-members", "photo_media_id"),
            ("blog", "authors", "avatar_media"),
            ("offers", "offers", "media"),
            ("events", "events", "media"),
        ):
            with self.subTest(module=module, resource=resource):
                self.assertIn(field, {item.key for item in resource_fields(module, resource)})
