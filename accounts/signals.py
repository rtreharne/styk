from allauth.socialaccount.models import SocialAccount
from django.db.models.signals import pre_save
from django.dispatch import receiver


@receiver(pre_save, sender=SocialAccount)
def discard_provider_profile(sender, instance, **kwargs):
    """The provider's ID is enough to recognise someone; drop the rest of the profile."""
    instance.extra_data = {}
