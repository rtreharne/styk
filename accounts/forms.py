from allauth.socialaccount.forms import SignupForm as SocialSignupForm
from django import forms
from django.utils import timezone

from accounts.models import User


class NameForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["name"]
        labels = {"name": "Your name, as shown on your courses"}


class SignupForm(SocialSignupForm):
    age_confirmed = forms.BooleanField(
        label="I am 18 or over",
        error_messages={"required": "You need to be 18 or over to use STYK."},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The address is the one the provider verified; it cannot be changed here.
        self.fields["email"].required = False
        self.fields["email"].widget = forms.HiddenInput()

    def clean_email(self):
        email = self.sociallogin.user.email
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email address already exists.")
        return email

    def save(self, request):
        self.sociallogin.user.age_confirmed_at = timezone.now()
        return super().save(request)
