from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

CONFIGURED = {"github": {"APPS": [{"client_id": "id", "secret": "secret"}]}}


class LandingPageTests(TestCase):
    def test_home_renders(self):
        self.assertContains(self.client.get("/"), "Show that you know.")

    def test_pages_forbid_inline_and_third_party_content(self):
        response = self.client.get("/")
        self.assertIn("default-src 'self'", response["Content-Security-Policy"])
        self.assertNotContains(response, "style=")

    def test_a_missing_page_is_a_whole_page(self):
        self.assertContains(self.client.get("/nothing/"), "<h1>Page not found</h1>", status_code=404)

    def test_pages_use_the_chosen_colours(self):
        for chosen, shown in ((None, "light"), ("sepia", "sepia"), ("negative", "negative"), ("<x>", "light")):
            self.client.cookies.clear()
            if chosen:
                self.client.cookies["styk_mode"] = chosen
            self.assertContains(self.client.get("/"), f'data-mode="{shown}"')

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


@override_settings(OPERATOR_NAME="Pat Operator", CONTACT_EMAIL="help@example.org")
class LegalPageTests(TestCase):
    def test_pages_open_to_anyone_and_say_who_to_contact(self):
        for name in ("privacy", "terms", "takedown"):
            page = self.client.get(reverse(name))
            self.assertContains(page, "help@example.org")
            self.assertNotContains(page, "[")
        self.assertContains(self.client.get(reverse("privacy")), "Pat Operator")
        self.assertContains(self.client.get("/"), reverse("terms"))

    def test_a_report_quotes_only_a_course_number(self):
        self.assertContains(self.client.get(reverse("takedown") + "?course=12"), "course number <strong>12</strong>")
        self.assertNotContains(self.client.get(reverse("takedown") + "?course=call+this"), "call this")

    @override_settings(CONTACT_EMAIL="")
    def test_nothing_is_shown_until_there_is_a_contact(self):
        for name in ("privacy", "terms", "takedown"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 404)
        self.assertNotContains(self.client.get("/"), reverse("terms"))
