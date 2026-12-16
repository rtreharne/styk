"""Dashboard, viewing a course and joining by link."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from courses.blocks import by_week
from courses.models import Block, Course, Membership
from courses.views_creator import manage_page
from practice.locked import turn_away
from practice.scoring import block_score, pool
from practice.views_student import open_next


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


def stand(user, course, block, preview):
    """What a student is shown of a block: whether it is open or locked, and their score in it."""
    block.course = course
    # A block with nothing to practise is not offered, even in a preview.
    block.open = bool(block.objectives.all()) if preview else block.published_at is not None
    # Locked: shown, but not practised, and left out of the course score. The same for the
    # creator viewing as a student.
    block.shut = block.open and block.locked
    block.score = block_score(user, block) if block.open and not block.shut else None


def student_page(request, course, preview=False):
    """The course as a student sees it. In a preview, drafts show too, marked as such."""
    blocks = list(course.blocks.prefetch_related("objectives"))
    scores = []
    for block in blocks:
        stand(request.user, course, block, preview)
        if block.score and not block.locked:
            scores.append(block.score)
    weeks = by_week(course, blocks)
    asked_for = request.GET.get("block")
    for week in weeks:
        # Coming back from a block, its week and section are already open.
        week["open"] = any(str(block.pk) == asked_for for block in week["blocks"])
        for part in (week, *week["sections"]):
            part["locked"] = sum(block.locked for block in part["blocks"])
            # A group's figures pool its objectives and attempts, as its Practise does.
            open_scores = [block.score for block in part["blocks"] if block.score and not block.locked]
            part["totals"] = pool(open_scores).percents if open_scores else None
            # Its Practise is offered while any of its blocks can be practised.
            part["practisable"] = any(block.score for block in part["blocks"])
            part["open"] = any(str(block.pk) == asked_for for block in part["blocks"])
    return render(
        request,
        "courses/course.html",
        {
            "course": course,
            "preview": preview,
            "weeks": weeks,
            # Pooled, as a group is: every objective and every answer (practice.scoring.pool).
            "course_totals": pool(scores).percents if scores else None,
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
    if block.locked:
        return turn_away(request, block)
    return open_next(request, block)


def _same_words(a, b):
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()


@login_required
@require_http_methods(["GET", "POST"])
def leave(request, pk):
    """Leaving asks for the course's title to be typed, as deleting a repository on GitHub does."""
    membership = get_object_or_404(Membership.objects.select_related("course"), course_id=pk, user=request.user,
                                   preview=False)
    course = membership.course
    typed = request.POST.get("confirm", "")
    if request.method == "POST":
        if _same_words(typed, course.title):
            membership.delete()
            messages.success(request, f"You have left {course.title}.")
            return redirect("dashboard")
        error = "That does not match the title. Capitals and spaces do not matter."
    else:
        error = ""
    return render(request, "courses/leave.html", {"course": course, "typed": typed, "error": error})
