from django.test import TestCase


class BaseAppTests(TestCase):
    def test_health_is_public_but_debug_endpoints_are_not_exposed(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"ok")

        self.assertEqual(self.client.get("/ping/").status_code, 404)
        self.assertEqual(self.client.get("/test-celery/").status_code, 404)
