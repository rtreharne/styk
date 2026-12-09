"""Pages for a sprint."""

from math import ceil

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from practice import answers, sprint, stock
from practice.models import SprintRun
from practice.names import name_for
from practice.views_student import _member_block, previewing


def _own_run(user, run_pk):
    run = get_object_or_404(SprintRun, pk=run_pk, student=user)
    return run, _member_block(user, run.block.course_id, run.block_id)


def _no_preview(request, block):
    """Sprints are not part of a preview: their scoreboard is the students'."""
    if previewing(request.user, block.course):
        messages.info(request, "Sprints are not part of the student view.")
        return redirect("practise", pk=block.course_id, block_pk=block.pk)


@login_required
@require_http_methods(["GET", "POST"])
def start(request, pk, block_pk):
    block = _member_block(request.user, pk, block_pk)
    if blocked := _no_preview(request, block):
        return blocked
    if request.method == "POST":
        run = sprint.start(request.user, block)
        if run:
            return redirect("sprint", run_pk=run.pk)
        return redirect("sprint_start", pk=pk, block_pk=block_pk)
    met = sprint.got_right(request.user, block)
    if met >= sprint.NEARLY:
        stock.request(block)
    return render(request, "practice/sprint_start.html", {
        "course": block.course, "unit": block,
        "running": sprint.current(request.user, block),
        "short": max(sprint.NEEDED - met, 0),
        "best": sprint.best(request.user, block),
        "name": name_for(request.user),
        "board": sprint.scoreboard(request.user, block),
        "lives": sprint.LIVES, "first": sprint.FIRST, "last": sprint.LAST,
    })


def _page(request, run, block, error=None):
    asking = None if run.ended_at else run.items.select_related("question").filter(submitted_at=None).first()
    return render(request, "practice/sprint.html", {
        "course": block.course, "unit": block, "run": run, "asking": asking,
        # How the one before went, and nothing about why.
        "previous": run.items.exclude(submitted_at=None).last(),
        # Not yet marked, so these carry no sign of which are right.
        "options": answers.shown_options(asking) if asking else [],
        "remaining": max(ceil((sprint.deadline(asking) - timezone.now()).total_seconds()), 0) if asking else 0,
        "lives": sprint.LIVES - run.wrong,
        "all_lives": range(sprint.LIVES),
        "lost": run.wrong >= sprint.LIVES,
        "best": sprint.best(request.user, block),
        "name": name_for(request.user),
        "board": sprint.scoreboard(request.user, block) if run.ended_at else [],
        "error": error,
    })


@login_required
@require_GET
def run_page(request, run_pk):
    run, block = _own_run(request.user, run_pk)
    sprint.expire(run)
    run.refresh_from_db()
    return _page(request, run, block)


@login_required
@require_POST
def answer(request, run_pk):
    run, block = _own_run(request.user, run_pk)
    item = request.POST.get("item", "")
    if item.isdigit() and not sprint.answer(run, int(item), request.POST.getlist("option")):
        return _page(request, run, block, error="Choose an answer first.")
    return redirect("sprint", run_pk=run.pk)

