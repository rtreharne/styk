"""A member practising a published block."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from courses.models import Block
from practice import answers, history, marking, scoring, selection, sprint, stock, written
from practice.models import Progress, Report, Serving
from practice.needs import needs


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
    right = sprint.got_right(request.user, block)
    if right >= sprint.NEARLY:
        stock.request(block)
    return render(request, "practice/overview.html", {
        "course": block.course,
        "unit": block,
        "score": scoring.block_score(request.user, block),
        "changed": _score_changed(request.user, block),
        "several": any(sum(need) > 1 for need in needs(block, block.objectives.all()).values()),
        "open": selection.open_serving(request.user, block),
        "writing": writing,
        "nothing": nothing,
        "away_counts": settings.PAGE_AWAY_COUNTS,
        "history": history.chain(request.user, block),
        # Right answers still wanted before a sprint; none while one is under way.
        "sprint_short": 0 if sprint.current(request.user, block) else max(sprint.NEEDED - right, 0),
        # Any member may pass the block on.
        "share_url": request.build_absolute_uri(
            reverse("join_block", args=[block.course.share_token, block.pk])),
    })


@login_required
@require_POST
def next_question(request, pk, block_pk):
    return open_next(request, _member_block(request.user, pk, block_pk))


def open_next(request, block):
    """Go to a member's open question, or their next one. The caller has checked membership."""
    serving = selection.open_serving(request.user, block)
    if serving is None:
        choice = selection.choose(request.user, block)
        if choice.state == selection.WRITING:
            selection.request_questions(request.user, choice.objective, numerical=choice.numerical)
            return overview(request, block.course_id, block.pk, writing=True)
        if choice.state == selection.NOTHING:
            return overview(request, block.course_id, block.pk, nothing=True)
        if choice.top_up:
            selection.request_questions(request.user, choice.top_up, numerical=choice.numerical)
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
    if serving.set_aside_at:
        return redirect("practise", pk=block.course_id, block_pk=block.pk)
    is_written = serving.question.kind == "waq"
    error, picked, typed = None, [], serving.response
    if request.method == "POST" and not serving.submitted_at:
        picked = request.POST.getlist("option")
        try:
            if is_written:
                typed = marking.tidy(request.POST.get("answer", ""))
                if not typed:
                    raise answers.BadAnswer("Write an answer first.")
                written.submit(serving, typed)
            else:
                answers.submit(serving, picked)
            return redirect("question", serving_pk=serving.pk)
        except answers.BadAnswer as problem:
            error = str(problem)
        except written.CannotMark:
            error = "Your answer could not be marked just now. It has not been marked wrong: it is still here, so try again."
        serving.refresh_from_db()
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
        "question": {
            "stem": serving.question.stem,
            "kind": serving.question.kind,
            "get_kind_display": serving.question.get_kind_display(),
            "explanation": serving.question.explanation if serving.submitted_at else "",
        },
        "options": [] if is_written else answers.shown_options(serving),
        "is_written": is_written,
        "standing": scoring.standing(request.user, serving, block),
        "away_counts": settings.PAGE_AWAY_COUNTS,
        "typed": typed,
        "max_chars": marking.MAX_ANSWER_CHARS,
        # The rubric reaches the page only once the answer is in.
        "model_answer": serving.question.rubric["model_answer"] if is_written and serving.submitted_at else "",
        "picked": [int(p) for p in picked if p.isdigit()],
        "error": error,
        "reasons": Report.Reason.choices,
        "reported": Report.objects.filter(question=serving.question, student=request.user).exists(),
        "history": history.chain(request.user, block, current=serving),
        "has_open": selection.open_serving(request.user, block) is not None,
    })


@login_required
@require_POST
def check(request, serving_pk):
    serving, _ = _own_serving(request.user, serving_pk)
    if serving.question.kind != "waq":
        raise Http404
    return JsonResponse(written.check(serving, request.POST.get("answer", "")))


@login_required
@require_POST
def set_aside(request, serving_pk):
    serving, block = _own_serving(request.user, serving_pk)
    if not written.set_aside(serving):
        raise Http404
    messages.success(request, "Question set aside. It does not count as an attempt.")
    return redirect("practise", pk=block.course_id, block_pk=block.pk)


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
