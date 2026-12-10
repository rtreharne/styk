"""Dashboard, viewing a course and joining by link."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.clickjacking import xframe_options_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from courses.blocks import by_week
from courses.models import Block, Course, Membership
from courses.views_creator import manage_page
from practice.scoring import block_score, course_score
from practice.views_student import open_next
from web.middleware import allow_framing


@login_required
def dashboard(request):
    joined = Membership.objects.filter(user=request.user, preview=False).select_related("course__creator")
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
    if not course.is_published or not course.students().filter(user=request.user).exists():
        raise Http404
    return student_page(request, course)


def student_page(request, course, preview=False):
    """The course as a student sees it. In a preview, drafts show too, marked as such."""
    blocks = list(course.blocks.prefetch_related("objectives"))
    scores = []
    for block in blocks:
        block.course = course
        # A block with nothing to practise is not offered, even in a preview.
        block.open = bool(block.objectives.all()) if preview else block.published_at is not None
        block.score = block_score(request.user, block) if block.open else None
        if block.score:
            scores.append(block.score)
    weeks = by_week(course, blocks)
    # Coming back from a block, its week is already open.
    for week in weeks:
        week["open"] = any(str(block.pk) == request.GET.get("block") for block in week["blocks"])
    return render(
        request,
        "courses/course.html",
        {
            "course": course,
            "preview": preview,
            "weeks": weeks,
            "course_percent": round(course_score(scores) * 100) if scores else None,
        },
    )


@require_GET
@xframe_options_exempt
def embed_card(request, token):
    """A card for a creator to put on another site, such as a page in Canvas.

    It needs no sign-in and sets no cookies, so it works inside a frame. Practising opens STYK in a
    new tab: sign-in does not work inside another site's page.
    """
    course = Course.objects.select_related("creator").filter(share_token=token, published_at__isnull=False).first()
    response = render(request, "courses/embed.html", {
        "course": course,
        "join_url": request.build_absolute_uri(reverse("join", args=[token])) if course else "",
    }, status=200 if course else 404)
    return allow_framing(response)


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
    if course.creator_id == request.user.pk or course.students().filter(user=request.user).exists():
        return redirect("course", pk=course.pk)
    if request.method == "POST":
        Membership.objects.get_or_create(course=course, user=request.user)
        messages.success(request, "You have joined the course.")
        return redirect("course", pk=course.pk)
    return render(request, "courses/join.html", {"course": course})


@require_GET
@login_required
def join_block(request, token, block_pk):
    """A block's share link: join the course if need be, and go straight to a question.

    It carries the course's token, so replacing the course link stops it too. The first question
    says what the join page would have.
    """
    block = (
        Block.objects.select_related("course__creator")
        .filter(pk=block_pk, published_at__isnull=False,
                course__share_token=token, course__published_at__isnull=False)
        .first()
    )
    if block is None:
        return render(request, "courses/bad_link.html", status=404)
    course = block.course
    # Creators view as a student by the button, which keeps their practice out of the cohort.
    if course.creator_id == request.user.pk:
        return redirect("block", pk=course.pk, block_pk=block.pk)
    _, joined = Membership.objects.get_or_create(course=course, user=request.user)
    if joined:
        messages.success(request, f"You have joined {course.title}, by {course.creator_name}.")
    return open_next(request, block)


@login_required
@require_POST
def leave(request, pk):
    deleted, _ = Membership.objects.filter(course_id=pk, user=request.user, preview=False).delete()
    if not deleted:
        raise Http404
    messages.success(request, "You have left the course.")
    return redirect("dashboard")
