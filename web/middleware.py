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


class ContentSecurityPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        return response
