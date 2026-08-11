from django.test import TestCase


class UserEndpointTests(TestCase):
    def test_public_global_account_creation_is_not_exposed(self):
        response = self.client.post(
            "/users/create/",
            {"email": "bypass@example.com", "password": "weak1"},
        )

        self.assertEqual(response.status_code, 404)
