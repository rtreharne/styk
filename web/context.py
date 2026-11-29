from django.conf import settings


def legal(request):
    """The legal pages say who runs the site, so they open only once that is set."""
    return {"legal_open": bool(settings.OPERATOR_NAME and settings.CONTACT_EMAIL)}
