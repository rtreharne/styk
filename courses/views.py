"""Dashboard, viewing a course and joining by link."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from courses.models import LICENCE_NAME, LICENCE_URL, Course, Membership
from courses.views_creator import manage_page


@login_required
def dashboard(request):
    joined = Membership.objects.filter(user=request.user).select_related("course__creator")
    return render(
        request,
        "courses/dashboard.html",
        {
            "own": request.user.courses.all(),
            "joined": [m.course for m in joined.order_by("-joined_at")],
        },
    )


@login_required
def course_detail(request, pk):
    """The creator manages it; a member sees it while it is published; others see nothing."""
    course = get_object_or_404(Course.objects.select_related("creator"), pk=pk)
    if course.creator_id == request.user.pk:
        return manage_page(request, course)
    if not course.is_published or not course.memberships.filter(user=request.user).exists():
        raise Http404
    return render(
        request,
        "courses/course.html",
        {
            "course": course,
            "blocks": course.blocks.prefetch_related("objectives"),
            "licence_name": LICENCE_NAME,
            "licence_url": LICENCE_URL,
        },
    )


@require_http_methods(["GET", "POST"])
@login_required
def join(request, token):
    course = (
        Course.objects.select_related("creator")
        .filter(share_token=token, published_at__isnull=False)
        .first()
    )
    if course is None:
        return render(request, "courses/bad_link.html", status=404)
    if course.creator_id == request.user.pk or course.memberships.filter(user=request.user).exists():
        return redirect("course", pk=course.pk)
    if request.method == "POST":
        Membership.objects.get_or_create(course=course, user=request.user)
        messages.success(request, "You have joined the course.")
        return redirect("course", pk=course.pk)
    return render(
        request,
        "courses/join.html",
        {"course": course, "licence_name": LICENCE_NAME, "licence_url": LICENCE_URL},
    )


@login_required
@require_POST
def leave(request, pk):
    deleted, _ = Membership.objects.filter(course_id=pk, user=request.user).delete()
    if not deleted:
        raise Http404
    messages.success(request, "You have left the course.")
    return redirect("dashboard")
