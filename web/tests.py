from django.test import SimpleTestCase


class LandingPageTests(SimpleTestCase):
    def test_home_renders(self):
        self.assertContains(self.client.get("/"), "Show that you know.")

    def test_health(self):
        self.assertEqual(self.client.get("/health/").json(), {"status": "ok"})
