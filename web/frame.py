"""Practising inside another site's page, such as a Canvas page.

A browser does not send STYK's usual cookies to a page framed by another site, so a frame has a
session of its own. Its cookie is partitioned: the browser keeps it for that one surrounding site.
It is only ever honoured on the pages named below, and for the courses it was started for, so it
cannot reach the account, creator pages or anything that cannot be undone.
"""

from http.cookies import Morsel

from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
from django.contrib.sessions.backends.db import SessionStore
from django.urls import Resolver404, resolve, reverse

from practice.models import Serving

COOKIE, CSRF_COOKIE = "styk_frame", "styk_frame_csrf"
# Sent by STYK's own scripts when they run inside a frame (see practice/static/practice/).
HEADER = "X-STYK-Frame"
COURSES = "frame_courses"
# Blocks whose frames hold that block alone, so that their questions lead back to it, not to the course.
ALONE = "frame_alone"
# The pages a frame's session works on, and which argument of each says what course it is.
PAGES = {
    "embed_card": None, "embed_block": None, "embed_signout": None,
    "practise": "pk", "practise_next": "pk", "practise_group": "pk", "practise_status": "pk",
    "question": "serving_pk", "question_check": "serving_pk", "question_left": "serving_pk",
    "question_set_aside": "serving_pk", "question_report": "serving_pk",
}

# Python learns the Partitioned attribute in 3.14. Until then it has to be told.
Morsel._reserved.setdefault("partitioned", "Partitioned")
Morsel._flags.add("partitioned")


def _frame_cookie(response, name, value, max_age):
    response.set_cookie(name, value, max_age=max_age, secure=True, httponly=True, samesite="None")
    response.cookies[name]["partitioned"] = True


def start(request, response, user, course):
    """Give this frame a session for the course, adding to the one it has for the same person."""
    store = SessionStore(request.COOKIES.get(COOKIE))
    if store.get(SESSION_KEY) != str(user.pk):
        store = SessionStore()
    store[SESSION_KEY] = str(user.pk)
    store[BACKEND_SESSION_KEY] = settings.AUTHENTICATION_BACKENDS[0]
    store[HASH_SESSION_KEY] = user.get_session_auth_hash()
    store[COURSES] = sorted(set(store.get(COURSES, [])) | {course.pk})
    store.save()
    _frame_cookie(response, COOKIE, store.session_key, settings.SESSION_COOKIE_AGE)


def show_alone(request, block_pk):
    """A block's own frame is open: keep to it."""
    request.session[ALONE] = sorted(set(request.session.get(ALONE, [])) | {block_pk})
    request.frame_block = block_pk


def show_course(request):
    """The whole course's frame is open: questions lead back to it again."""
    request.session.pop(ALONE, None)


def home(request, block):
    """Where a frame goes back to from a block: the block on its own, or the course."""
    token = block.course.share_token
    if block.pk in request.session.get(ALONE, []):
        # The page's footer keeps to the block as well (web/base.html).
        request.frame_block = block.pk
        return reverse("embed_block", args=[token, block.pk])
    return reverse("embed_card", args=[token])


def _allowed(request, key):
    try:
        match = resolve(request.path_info)
    except Resolver404:
        return False
    if match.url_name not in PAGES:
        return False
    argument = PAGES[match.url_name]
    if argument is None:
        return True
    courses = SessionStore(key).get(COURSES, [])
    if argument == "pk":
        return match.kwargs["pk"] in courses
    return Serving.objects.filter(pk=match.kwargs["serving_pk"], block__course_id__in=courses).exists()


def in_frame(request):
    """Whether the request comes from inside a frame.

    Browsers say so: a page loaded in a frame is marked "iframe", one in a tab "document". Which
    cookies arrive is no guide. A browser may send the ordinary sign-in cookie into a frame as
    well, for instance when the surrounding page is on the same site as STYK, or when it has let
    the frame use STYK's ordinary cookies after the sign-in window.
    """
    dest = request.headers.get("Sec-Fetch-Dest")
    if dest in ("iframe", "frame"):
        return True
    if dest == "document":
        return False
    if request.headers.get(HEADER) == "1":
        return True
    # A script's request without the header, or a browser too old to say: a visit with the
    # ordinary cookie is taken to be in a tab.
    return settings.SESSION_COOKIE_NAME not in request.COOKIES


class FrameSessionMiddleware:
    """First in line, so that sessions, sign-in and forgery protection then work as they always do."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        key = request.COOKIES.get(COOKIE)
        # The names the browser sent, before the frame's are put in place of the usual ones.
        request.cookies_sent = sorted(request.COOKIES)
        request.framed = bool(key and in_frame(request) and _allowed(request, key))
        if request.framed:
            request.COOKIES[settings.SESSION_COOKIE_NAME] = key
            request.COOKIES.pop(settings.CSRF_COOKIE_NAME, None)
            if CSRF_COOKIE in request.COOKIES:
                request.COOKIES[settings.CSRF_COOKIE_NAME] = request.COOKIES[CSRF_COOKIE]
        response = self.get_response(request)
        if request.framed:
            self._keep_in_frame(response)
        if request.path_info.startswith(("/accounts/", "/embed/")):
            # The sign-in window has to be able to answer the frame that opened it.
            response.headers["Cross-Origin-Opener-Policy"] = "unsafe-none"
        return response

    def _keep_in_frame(self, response):
        for usual, ours in ((settings.SESSION_COOKIE_NAME, COOKIE), (settings.CSRF_COOKIE_NAME, CSRF_COOKIE)):
            if usual in response.cookies:
                cookie = response.cookies.pop(usual)
                _frame_cookie(response, ours, cookie.value, cookie["max-age"])
        allow_framing(response)


def allow_framing(response):
    """Let another https site show this page in a frame."""
    policy = response.headers.get("Content-Security-Policy", "")
    response.headers["Content-Security-Policy"] = policy.replace("frame-ancestors 'none'", "frame-ancestors https:")
    if "X-Frame-Options" in response.headers:
        del response.headers["X-Frame-Options"]
    return response
