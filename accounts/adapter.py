from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.shortcuts import redirect, render

from accounts.models import User


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def pre_social_login(self, request, sociallogin):
        # Linking a second provider to an account is not offered.
        if sociallogin.state.get("process") == "connect":
            raise ImmediateHttpResponse(redirect("account"))
        if sociallogin.is_existing:
            return

        verified = [a for a in sociallogin.email_addresses if a.verified]
        if not verified:
            self._refuse(request, sociallogin, "accounts/no_verified_email.html")
        address = next((a for a in verified if a.primary), verified[0])
        address.email = address.email.lower()
        address.primary = True
        # Keep one address, not every address the provider knows.
        sociallogin.email_addresses = [address]
        sociallogin.user.email = address.email

        if User.objects.filter(email__iexact=address.email).exists():
            self._refuse(request, sociallogin, "accounts/email_taken.html")

    def _refuse(self, request, sociallogin, template):
        context = {"provider_name": sociallogin.provider.name}
        raise ImmediateHttpResponse(render(request, template, context, status=403))

    def populate_user(self, request, sociallogin, data):
        user = super().populate_user(request, sociallogin, data)
        full = " ".join(filter(None, [data.get("first_name"), data.get("last_name")]))
        # Google's full name is not among the common fields allauth passes in.
        profile_name = (sociallogin.account.extra_data or {}).get("name")
        name = data.get("name") or profile_name or full or data.get("username") or ""
        user.name = name[: User._meta.get_field("name").max_length]
        return user
