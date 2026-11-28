from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

CONFIGURED = {"github": {"APPS": [{"client_id": "id", "secret": "secret"}]}}


class LandingPageTests(TestCase):
    def test_home_renders(self):
        self.assertContains(self.client.get("/"), "Show that you know.")

    def test_health(self):
        self.assertEqual(self.client.get("/health/").json(), {"status": "ok"})

    @override_settings(SOCIALACCOUNT_PROVIDERS={"github": {}})
    def test_no_sign_in_offered_until_a_provider_is_configured(self):
        self.assertNotContains(self.client.get("/"), reverse("account_login"))
        self.assertContains(self.client.get(reverse("account_login")), "Sign-in is not open yet")

    @override_settings(SOCIALACCOUNT_PROVIDERS=CONFIGURED)
    def test_sign_in_offered(self):
        self.assertContains(self.client.get("/"), reverse("account_login"))
        self.assertContains(self.client.get(reverse("account_login")), "Continue with GitHub")

    def test_signed_in_visitor_sees_courses(self):
        self.client.force_login(User.objects.create_user("a@example.org", age_confirmed_at=timezone.now()))
        self.assertContains(self.client.get("/"), "Your courses")

    def test_plain_http_through_the_tunnel_is_redirected(self):
        response = self.client.get("/courses/", headers={"x-forwarded-proto": "http", "host": "localhost"})
        self.assertEqual((response.status_code, response["Location"]), (301, "https://localhost/courses/"))
