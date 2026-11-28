"""A member practising a published block."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from courses.models import Block
from practice import answers, scoring, selection
from practice.models import Progress, Report, Serving


def _member_block(user, course_pk, block_pk):
    """Only a member, only while both course and block are published."""
    return get_object_or_404(
        Block.objects.select_related("course__creator"),
        pk=block_pk, course_id=course_pk, published_at__isnull=False,
        course__published_at__isnull=False, course__memberships__user=user,
    )


def _own_serving(user, serving_pk):
    serving = get_object_or_404(Serving.objects.select_related("question", "objective"), pk=serving_pk, student=user)
    block = _member_block(user, serving.block.course_id, serving.block_id)
    return serving, block


def _score_changed(user, block):
    progress, created = Progress.objects.get_or_create(
        student=user, block=block, defaults={"seen_version": block.objectives_version})
    if created or progress.seen_version == block.objectives_version:
        return False
    progress.seen_version = block.objectives_version
    progress.save(update_fields=["seen_version"])
    return True


@login_required
def overview(request, pk, block_pk, writing=False, nothing=False):
    block = _member_block(request.user, pk, block_pk)
    return render(request, "practice/overview.html", {
        "course": block.course,
        "unit": block,
        "score": scoring.block_score(request.user, block),
        "changed": _score_changed(request.user, block),
        "open": selection.open_serving(request.user, block),
        "writing": writing,
        "nothing": nothing,
    })


@login_required
@require_POST
def next_question(request, pk, block_pk):
    block = _member_block(request.user, pk, block_pk)
    serving = selection.open_serving(request.user, block)
    if serving is None:
        choice = selection.choose(request.user, block)
        if choice.state == selection.WRITING:
            selection.request_questions(request.user, choice.objective)
            return overview(request, pk, block_pk, writing=True)
        if choice.state == selection.NOTHING:
            return overview(request, pk, block_pk, nothing=True)
        serving = selection.serve(request.user, block, choice.question)
        selection.prepare_next(request.user, block, serving.objective_id)
    return redirect("question", serving_pk=serving.pk)


@login_required
def status(request, pk, block_pk):
    block = _member_block(request.user, pk, block_pk)
    return JsonResponse({"waiting": selection.choose(request.user, block).state == selection.WRITING})


@login_required
@require_http_methods(["GET", "POST"])
def question(request, serving_pk):
    serving, block = _own_serving(request.user, serving_pk)
    error, picked = None, []
    if request.method == "POST" and not serving.submitted_at:
        picked = request.POST.getlist("option")
        try:
            answers.submit(serving, picked)
            return redirect("question", serving_pk=serving.pk)
        except answers.BadAnswer as problem:
            error = str(problem)
    elif request.method == "GET" and not serving.submitted_at:
        # Opening it a second time means it was left, whatever the browser reported.
        if serving.viewed_at:
            answers.mark_ineligible(serving, Serving.Reason.LEFT)
        else:
            Serving.objects.filter(pk=serving.pk).update(viewed_at=timezone.now())
        serving.refresh_from_db()
    return render(request, "practice/question.html", {
        "course": block.course,
        "unit": block,
        "serving": serving,
        "question": serving.question,
        "options": answers.shown_options(serving),
        "picked": [int(p) for p in picked if p.isdigit()],
        "error": error,
        "reasons": Report.Reason.choices,
        "reported": Report.objects.filter(question=serving.question, student=request.user).exists(),
    })


@login_required
@require_POST
def leave(request, serving_pk):
    serving, _ = _own_serving(request.user, serving_pk)
    reason = request.POST.get("reason")
    if reason not in Serving.Reason.values:
        raise Http404
    answers.mark_ineligible(serving, reason)
    return HttpResponse(status=204)


@login_required
@require_POST
def report(request, serving_pk):
    serving, _ = _own_serving(request.user, serving_pk)
    reason = request.POST.get("reason")
    # Only once answered: leaving an open question to report it would count against it.
    if serving.submitted_at and reason in Report.Reason.values:
        Report.objects.get_or_create(question=serving.question, student=request.user, defaults={"reason": reason})
        messages.success(request, "Thank you. The creator will see the report, without your name.")
    return redirect("question", serving_pk=serving.pk)
