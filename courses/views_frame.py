"""The page a creator embeds on another site, and the sign-in window it opens."""

import logging

from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.clickjacking import xframe_options_exempt
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.models import User
from courses.models import Course, Membership
from courses.views import student_page
from web import frame
from web.middleware import CONTENT_SECURITY_POLICY

log = logging.getLogger(__name__)

# How long the sign-in window's pass is good for. It is used within a second or so.
PASS_SECONDS = 120
_passes = signing.TimestampSigner(salt="styk.frame-pass")


def _course(token):
    return Course.objects.select_related("creator").filter(share_token=token, published_at__isnull=False).first()


def _unavailable(request):
    return render(request, "courses/embed.html", {"course": None}, status=404)


@require_GET
@xframe_options_exempt
def card(request, token):
    """The course inside the frame: its blocks once signed in there, and until then a way in."""
    course = _course(token)
    if course is None:
        response = _unavailable(request)
    elif request.framed and course.pk in request.session.get(frame.COURSES, []):
        response = student_page(request, course, preview=course.creator_id == request.user.pk)
    else:
        refused = "signed" in request.GET
        if refused:
            # Names only, never values: enough to see why a browser's frame was not signed in.
            log.warning("Frame sign-in not kept: dest=%s site=%s cookies=%s",
                        request.headers.get("Sec-Fetch-Dest", "-"), request.headers.get("Sec-Fetch-Site", "-"),
                        ",".join(request.cookies_sent) or "-")
        response = render(request, "courses/embed.html", {
            "course": course,
            "join_url": reverse("join", args=[token]),
            # Back from signing in, yet still not signed in: the browser kept no cookie.
            "refused": refused,
        })
    response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    return frame.allow_framing(response)


@login_required
@require_http_methods(["GET", "POST"])
def connect(request, token):
    """The sign-in window, an ordinary page of its own. It joins the course if need be, then hands
    the frame a short-lived pass."""
    course = _course(token)
    if course is None:
        return _unavailable(request)
    own = course.creator_id == request.user.pk
    if own:
        # The creator sees the student view there, and is not counted among the students.
        Membership.objects.get_or_create(course=course, user=request.user, defaults={"preview": True})
    elif request.method == "POST":
        Membership.objects.get_or_create(course=course, user=request.user)
    member = own or course.students().filter(user=request.user).exists()
    return render(request, "courses/connect.html", {
        "course": course,
        "pass": _passes.sign_object([request.user.pk, course.pk]) if member else "",
    })


@require_POST
@xframe_options_exempt
def signout(request, token):
    """Sign out of the frame only. Its session is its own: STYK in a tab stays signed in."""
    if request.framed:
        logout(request)
    response = redirect(reverse("embed_card", args=[token]))
    # The frame's cookies are partitioned, so they have to be ended the same way they were made.
    for name in (frame.COOKIE, frame.CSRF_COOKIE):
        frame._frame_cookie(response, name, "", 0)
    return frame.allow_framing(response)


@csrf_exempt
@require_POST
def session(request, token):
    """Trade the pass for the frame's cookie.

    There is no cookie yet to protect this form with, so it must come from one of STYK's own pages.
    """
    if request.headers.get("Origin") != f"{request.scheme}://{request.get_host()}":
        return HttpResponseForbidden("Not from STYK.")
    response = redirect(reverse("embed_card", args=[token]) + "?signed=1")
    try:
        user_pk, course_pk = _passes.unsign_object(request.POST.get("pass", ""), max_age=PASS_SECONDS)
    except signing.BadSignature:
        return response
    course = _course(token)
    user = User.objects.filter(pk=user_pk, is_active=True).first()
    if course and user and course.pk == course_pk:
        frame.start(request, response, user, course)
    return response
