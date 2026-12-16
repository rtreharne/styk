"""A student turned away from a block its creator has locked, kindly and in one place."""

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse

from web import frame


class BlockLocked(Exception):
    def __init__(self, block):
        super().__init__(block.pk)
        self.block = block


def course_home(request, block):
    """The course page with this block's week open: inside another site's frame, the frame's own."""
    course = block.course
    if getattr(request, "framed", False):
        url = frame.home(request, block)
    elif course.creator_id == request.user.pk:
        url = reverse("course_preview", args=[course.pk])
    else:
        url = reverse("course", args=[course.pk])
    return url + f"?block={block.pk}#block-{block.pk}"


def turn_away(request, block):
    messages.info(request, f"{block.title} is locked for now. You can practise it again once it is unlocked.")
    return redirect(course_home(request, block))


class LockedMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if not isinstance(exception, BlockLocked):
            return None
        # A script's request: it is told, and the page it runs on reloads (practice/static/practice/).
        if request.headers.get("Sec-Fetch-Dest") == "empty" or "json" in request.headers.get("Accept", ""):
            return JsonResponse({"locked": True}, status=409)
        return turn_away(request, exception.block)
