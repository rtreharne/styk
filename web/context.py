from django.conf import settings


def legal(request):
    """The legal pages say who runs the site, so they open only once that is set."""
    return {"legal_open": bool(settings.OPERATOR_NAME and settings.CONTACT_EMAIL)}


COLOUR_MODES = ("light", "sepia", "negative")


def colour_mode(request):
    """The reader's chosen colours, from their own cookie. Anything unexpected means light."""
    chosen = request.COOKIES.get("styk_mode")
    return {"colour_mode": chosen if chosen in COLOUR_MODES else COLOUR_MODES[0]}
