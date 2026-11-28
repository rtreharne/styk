import time
from unittest import mock
from urllib.parse import parse_qs, urlparse

import jwt
from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount, SocialToken
from django.contrib.sessions.models import Session
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

PROVIDERS = {
    "google": {
        "SCOPE": ["openid", "email", "profile"],
        "OAUTH_PKCE_ENABLED": True,
        "APPS": [{"client_id": "google-id", "secret": "google-secret"}],
    },
    "github": {"SCOPE": ["user:email"], "APPS": [{"client_id": "github-id", "secret": "github-secret"}]},
}


class FakeResponse:
    status_code = 200
    ok = True
    headers = {"content-type": "application/json"}

    def __init__(self, data):
        self.data = data
        self.text = str(data)

    def json(self):
        return self.data

    def raise_for_status(self):
        pass


def github_email(email, verified=True, primary=True):
    return {"email": email, "verified": verified, "primary": primary}


@override_settings(SOCIALACCOUNT_PROVIDERS=PROVIDERS)
class SignInTestCase(TestCase):
    """Drives the real callback views; only the provider's HTTP replies are faked."""

    def provider_sign_in(self, provider, replies, process="login", next_url=""):
        suffix = f"&next={next_url}" if next_url else ""
        start = self.client.post(f"/accounts/{provider}/login/?process={process}{suffix}")
        state = parse_qs(urlparse(start["Location"]).query)["state"][0]

        def request(session, method, url, *args, **kwargs):
            for fragment, data in replies.items():
                if url.endswith(fragment):
                    return FakeResponse(data)
            raise AssertionError(f"unexpected request to {url}")

        with mock.patch("requests.Session.request", request):
            return self.client.get(
                f"/accounts/{provider}/login/callback/", {"code": "c", "state": state}
            )

    def github(self, uid=1, emails=None, name="Ada Lovelace", **kwargs):
        if emails is None:
            emails = [github_email("ada@example.org")]
        replies = {
            "/access_token": {"access_token": "secret-token", "token_type": "bearer"},
            "/user": {"id": uid, "login": "ada", "name": name, "bio": "private bio"},
            "/user/emails": emails,
        }
        return self.provider_sign_in("github", replies, **kwargs)

    def google(self, sub="g-1", email="ada@example.org", verified=True):
        claims = {
            "iss": "https://accounts.google.com",
            "aud": "google-id",
            "sub": sub,
            "email": email,
            "email_verified": verified,
            "name": "Ada Lovelace",
            "picture": "https://example.org/face.png",
            "iat": int(time.time()),
            "exp": int(time.time()) + 600,
        }
        token = jwt.encode(claims, "k" * 32, algorithm="HS256")
        replies = {"/token": {"access_token": "secret-token", "id_token": token}}
        return self.provider_sign_in("google", replies)

    def confirm(self, **data):
        return self.client.post(reverse("socialaccount_signup"), data)

    def signed_in(self):
        return "_auth_user_id" in self.client.session


class SignUpTests(SignInTestCase):
    def assert_sign_up(self, response, provider):
        self.assertRedirects(response, reverse("socialaccount_signup"), fetch_redirect_response=False)
        self.assertEqual(User.objects.count(), 0)
        page = self.client.get(response["Location"])
        for text in ("I am 16 or over", "Ada Lovelace", "ada@example.org", f"an ID from {provider}"):
            self.assertContains(page, text)
        self.assertRedirects(self.confirm(age_confirmed="on"), reverse("dashboard"))
        user = User.objects.get()
        self.assertEqual((user.email, user.name), ("ada@example.org", "Ada Lovelace"))
        self.assertIsNotNone(user.age_confirmed_at)
        self.assertFalse(user.has_usable_password())
        self.assertTrue(self.signed_in())

    def test_github(self):
        self.assert_sign_up(self.github(), "GitHub")

    def test_google(self):
        self.assert_sign_up(self.google(), "Google")

    def test_no_account_without_age_confirmation(self):
        self.github()
        response = self.confirm()
        self.assertContains(response, "You need to be 16 or over")
        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(SocialAccount.objects.count(), 0)
        self.assertFalse(self.signed_in())

    def test_new_user_following_a_share_link_returns_to_it(self):
        login = self.client.get(reverse("account_login"), {"next": "/join/abc123/"})
        self.assertContains(login, "next=%2Fjoin%2Fabc123%2F")
        self.github(next_url="/join/abc123/")
        response = self.confirm(age_confirmed="on")
        self.assertEqual(response["Location"], "/join/abc123/")

    def test_cannot_be_sent_to_another_site_after_signing_in(self):
        self.github(next_url="https://elsewhere.example/")
        self.assertEqual(self.confirm(age_confirmed="on")["Location"], reverse("dashboard"))

    def test_email_cannot_be_changed_on_the_form(self):
        self.github()
        self.confirm(age_confirmed="on", email="someone.else@example.org")
        self.assertEqual(User.objects.get().email, "ada@example.org")
        self.assertEqual(
            list(EmailAddress.objects.values_list("email", "verified")), [("ada@example.org", True)]
        )

    def test_only_one_address_and_no_profile_or_token_are_kept(self):
        self.github(emails=[github_email("old@example.org", primary=False), github_email("Ada@Example.org")])
        self.confirm(age_confirmed="on")
        self.assertEqual(list(EmailAddress.objects.values_list("email", flat=True)), ["ada@example.org"])
        self.assertEqual(SocialAccount.objects.get().extra_data, {})
        self.assertEqual(SocialToken.objects.count(), 0)
        # Signing in again must not start storing the profile either.
        self.client.logout()
        self.github()
        self.assertTrue(self.signed_in())
        self.assertEqual(SocialAccount.objects.get().extra_data, {})

    def test_unverified_email_is_refused(self):
        for response in (
            self.github(emails=[github_email("ada@example.org", verified=False)]),
            self.google(verified=False),
            self.github(emails=[]),
        ):
            self.assertContains(response, "Verify your email first", status_code=403)
        self.assertEqual(User.objects.count(), 0)

    def test_same_email_from_another_provider_is_not_merged(self):
        self.google()
        self.confirm(age_confirmed="on")
        self.client.logout()
        response = self.github(emails=[github_email("ADA@example.org")])
        self.assertContains(response, "You already have an account", status_code=403)
        self.assertEqual((User.objects.count(), SocialAccount.objects.count()), (1, 1))
        self.assertFalse(self.signed_in())

    def test_second_provider_cannot_be_linked(self):
        self.google()
        self.confirm(age_confirmed="on")
        self.github(process="connect")
        self.assertEqual(list(SocialAccount.objects.values_list("provider", flat=True)), ["google"])


class AccountTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ada@example.org", age_confirmed_at=timezone.now())
        SocialAccount.objects.create(user=self.user, provider="github", uid="1")
        EmailAddress.objects.create(user=self.user, email=self.user.email, verified=True)

    def test_pages_need_sign_in(self):
        for name in ("dashboard", "account", "account_delete"):
            response = self.client.get(reverse(name))
            self.assertRedirects(response, f"{reverse('account_login')}?next={reverse(name)}")
        self.client.post(reverse("account_delete"))
        self.assertTrue(User.objects.exists())

    def test_viewing_the_delete_page_does_not_delete(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("account_delete")), "cannot be undone")
        self.assertTrue(User.objects.exists())

    def test_delete_removes_everything_and_signs_out(self):
        other = User.objects.create_user("bo@example.org", age_confirmed_at=timezone.now())
        self.client.force_login(self.user)
        response = self.client.post(reverse("account_delete"))
        self.assertRedirects(response, reverse("account_login"))
        self.assertEqual(list(User.objects.all()), [other])
        self.assertFalse(SocialAccount.objects.exists())
        self.assertFalse(EmailAddress.objects.exists())
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertFalse(any("_auth_user_id" in s.get_decoded() for s in Session.objects.all()))

    def test_delete_needs_a_csrf_token(self):
        client = self.client_class(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(reverse("account_delete")).status_code, 403)
        self.assertTrue(User.objects.exists())

    def test_password_pages_do_not_exist(self):
        for url in ("/accounts/signup/", "/accounts/password/reset/"):
            self.assertEqual(self.client.get(url).status_code, 404)
