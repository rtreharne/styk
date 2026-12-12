"""Locking a block or a whole week: students still see it, but cannot practise it until it is unlocked."""

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from courses.blocks import week_name
from courses.views_creator import creator_only

# Sent by courses/static/courses/lock.js, which then updates the page where it stands.
IN_PLACE = "X-STYK-Lock"


def _done(request, course, said, anchor):
    if request.headers.get(IN_PLACE):
        return HttpResponse(status=204)
    messages.success(request, said)
    return redirect(reverse("course", args=[course.pk]) + f"#{anchor}")


@creator_only
@require_POST
def lock_block(request, course, block_pk):
    block = get_object_or_404(course.blocks, pk=block_pk)
    locked = request.POST.get("locked") == "1"
    course.blocks.filter(pk=block.pk).update(locked=locked)
    if request.POST.get("back") == "block":
        messages.success(request, "Locked: students see it but cannot practise it." if locked else "Unlocked.")
        return redirect("block", pk=course.pk, block_pk=block.pk)
    return _done(request, course, f"{block.title} is {'locked' if locked else 'unlocked'}.", f"block-{block.pk}")


@creator_only
@require_POST
def lock_week(request, course, week):
    locked = request.POST.get("locked") == "1"
    if not course.blocks.filter(week=week).update(locked=locked):
        raise Http404
    return _done(request, course, f"{week_name(course, week)} is {'locked' if locked else 'unlocked'}.", f"week-{week}")
