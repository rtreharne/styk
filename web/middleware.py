from django.http import HttpResponsePermanentRedirect


class HttpsRedirectMiddleware:
    """Redirect visitors who reached the tunnel over plain http.

    Direct local requests carry no X-Forwarded-Proto header and are left alone.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.headers.get("X-Forwarded-Proto") == "http":
            return HttpResponsePermanentRedirect(
                f"https://{request.get_host()}{request.get_full_path()}"
            )
        return self.get_response(request)


# Everything comes from STYK itself: no inline script or style, no third parties. Sign-in forms
# are redirected on to the provider, which form-action has to allow.
CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'",
    "object-src 'none'",
    "base-uri 'none'",
    "frame-ancestors 'none'",
    "form-action 'self' https://accounts.google.com https://github.com",
])


def allow_lecture_player(response):
    """Let this one page show a recorded lecture in Panopto's player, the one thing from elsewhere."""
    response.headers["Content-Security-Policy"] = (
        CONTENT_SECURITY_POLICY + "; frame-src https://*.panopto.eu https://*.panopto.com"
    )
    # The player signs students in with a window of its own, which has to be able to report back.
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
    return response


def allow_framing(response):
    """Let other https sites show this page in a frame. Only for a page with nothing to act on."""
    response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY.replace(
        "frame-ancestors 'none'", "frame-ancestors https:"
    )
    return response


class ContentSecurityPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        return response
