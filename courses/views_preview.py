"""A creator looking at their own course as a student."""

from django.contrib import messages
from django.shortcuts import redirect
from django.views.decorators.http import require_GET, require_POST

from courses.models import Membership
from courses.views import student_page
from courses.views_creator import creator_only
from practice.models import Progress, Serving, SprintRun


def _preview(course, user):
    return Membership.objects.filter(course=course, user=user, preview=True).first()


@creator_only
@require_POST
def start(request, course, block_pk=None):
    """Join the course as a previewer: the creator, never counted among its students."""
    if course.taken_down_at:
        messages.error(request, "A course that was taken down cannot be viewed as a student.")
        return redirect("course", pk=course.pk)
    Membership.objects.get_or_create(course=course, user=request.user, defaults={"preview": True})
    if block_pk is not None:
        block = course.blocks.filter(pk=block_pk).first()
        if block and block.objectives.exists():
            return redirect("practise", pk=course.pk, block_pk=block.pk)
    return redirect("course_preview", pk=course.pk)


@creator_only
@require_GET
def page(request, course):
    if course.taken_down_at or not _preview(course, request.user):
        return redirect("course", pk=course.pk)
    return student_page(request, course, preview=True)


@creator_only
@require_POST
def reset(request, course):
    """Forget the creator's own practice here, so that they meet the course as a new student would."""
    if _preview(course, request.user):
        mine = {"student": request.user, "block__course": course}
        Serving.objects.filter(**mine).delete()
        SprintRun.objects.filter(**mine).delete()
        Progress.objects.filter(**mine).delete()
        messages.success(request, "Your preview has been reset. Nothing you did in it was ever counted.")
    return redirect("course_preview", pk=course.pk)
