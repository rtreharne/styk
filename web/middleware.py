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
