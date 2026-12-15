"""A member practising a published block."""

from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from courses.models import Block, Course
from practice import answers, group, history, marking, scoring, selection, sprint, stock, written
from practice.locked import BlockLocked
from practice.models import Progress, Report, Serving
from practice.needs import needs
from web.middleware import allow_lecture_player


def _member_block(user, course_pk, block_pk):
    """Only a member, only while both course and block are published, and the block is not locked.

    The creator, once they have chosen to view as a student, is let in to any block, drafts
    included, unless the course has been taken down. Their answers are kept apart from the
    cohort's (see Course.students).
    """
    block = get_object_or_404(
        Block.objects.select_related("course__creator"),
        pk=block_pk, course_id=course_pk, course__memberships__user=user,
    )
    course = block.course
    if course.creator_id == user.pk:
        if course.taken_down_at:
            raise Http404
    elif not (block.published_at and course.published_at):
        raise Http404
    if block.locked:
        # Turned away kindly, back to the course (practice/locked.py). The creator viewing as a
        # student too, so that what they see is what students get.
        raise BlockLocked(block)
    return block


def previewing(user, course):
    return course.creator_id == user.pk


def _course_home(request, block, preview):
    if request.framed:
        return reverse("embed_card", args=[block.course.share_token])
    return reverse("course_preview" if preview else "course", args=[block.course_id])


def _own_serving(user, serving_pk):
    serving = get_object_or_404(Serving.objects.select_related("question", "objective"), pk=serving_pk, student=user)
    block = _member_block(user, serving.block.course_id, serving.block_id)
    return serving, block


def _edit_url(block, question):
    """Where the creator can change a question they have just met. A calculation is its template."""
    if question.kind == "num":
        return reverse("numerical", args=[block.course_id, block.pk])
    return reverse("question_edit", args=[block.course_id, block.pk, question.pk])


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
    preview = previewing(request.user, block.course)
    right = sprint.got_right(request.user, block)
    # A preview writes nothing for sprints, which it leaves out.
    if right >= sprint.NEARLY and not preview:
        stock.request(block)
    score = scoring.block_score(request.user, block)
    response = render(request, "practice/overview.html", {
        "course": block.course,
        "preview": preview,
        "course_home": _course_home(request, block, preview),
        "unit": block,
        "score": score,
        "changed": _score_changed(request.user, block),
        "several": any(sum(need) > 1 for need in needs(block, block.objectives.all()).values()),
        "open": selection.open_serving(request.user, block),
        "writing": writing,
        "nothing": nothing,
        # Waiting here on the way through a group, the question that opens is the group's.
        "next_url": _next_url(request, block) if writing or nothing else reverse(
            "practise_next", args=[block.course_id, block.pk]),
        "away_counts": settings.PAGE_AWAY_COUNTS,
        "history": history.chain(request.user, block),
        # Right answers still wanted before a sprint; none while one is under way.
        "sprint_short": 0 if sprint.current(request.user, block) else max(sprint.NEEDED - right, 0),
        # Any member may pass the block on.
        "share_url": request.build_absolute_uri(
            reverse("join_block", args=[block.course.share_token, block.pk])),
    })
    if any(item.objective.watch_url for item in score.objectives):
        allow_lecture_player(response)
    return response


@login_required
@require_POST
def next_question(request, pk, block_pk):
    # A block's own Practise ends practising its group.
    request.session.pop(group.SESSION, None)
    return open_next(request, _member_block(request.user, pk, block_pk))


@login_required
@require_POST
def next_in_group(request, pk, week):
    """A group's Practise: its blocks' objectives pooled, the least covered first (practice/group.py)."""
    course = get_object_or_404(Course, pk=pk, memberships__user=request.user)
    preview = previewing(request.user, course)
    if (course.taken_down_at if preview else not course.published_at):
        raise Http404
    section = " ".join(request.GET.get("section", "").split())[:80]
    blocks = group.blocks_for(request.user, course, week, preview, section)
    if blocks:
        request.session[group.SESSION] = {"course": course.pk, "week": week, "section": section}
        if serving := group.open_serving(request.user, blocks):
            return redirect("question", serving_pk=serving.pk)
        block, choice = group.choose(request.user, blocks)
        if block:
            return _ask(request, block, choice)
    messages.info(request, "Nothing in this group can be practised just now.")
    if request.framed:
        return redirect("embed_card", course.share_token)
    return redirect("course_preview" if preview else "course", course.pk)


def open_next(request, block):
    """Go to a member's open question, or their next one. The caller has checked membership."""
    serving = selection.open_serving(request.user, block)
    if serving is None:
        return _ask(request, block, selection.choose(request.user, block))
    return redirect("question", serving_pk=serving.pk)


def _ask(request, block, choice):
    if choice.state != selection.NOTHING:
        selection.warm_calculations(request.user, block)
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


def _next_url(request, block):
    """Where Next goes: on through the group being practised, or on in this block."""
    held = group.current(request, block)
    if held is not None:
        week, section = held
        url = reverse("practise_group", args=[block.course_id, week])
        return f"{url}?{urlencode({'section': section})}" if section else url
    return reverse("practise_next", args=[block.course_id, block.pk])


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
    preview = previewing(request.user, block.course)
    response = render(request, "practice/question.html", {
        "course": block.course,
        "preview": preview,
        "course_home": _course_home(request, block, preview),
        # Told here too, as practising now starts without passing the block's page.
        "changed": _score_changed(request.user, block),
        "edit_url": _edit_url(block, serving.question) if preview else "",
        "unit": block,
        "serving": serving,
        "question": {
            "stem": serving.question.stem,
            "figure": serving.question.figure,
            "kind": serving.question.kind,
            "get_kind_display": serving.question.get_kind_display(),
            "prompt": serving.question.prompt,
            "multiple": serving.question.multiple,
            "needs_calculator": serving.question.needs_calculator,
            "explanation": serving.question.explanation if serving.submitted_at else "",
        },
        "options": [] if is_written else answers.shown_options(serving),
        "is_written": is_written,
        **_standing(request, serving, block),
        "next_url": _next_url(request, block),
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
    })
    if serving.objective.watch_url:
        allow_lecture_player(response)
    return response


def _standing(request, serving, block):
    """The scores beside a question: the group's while practising it, else the block's."""
    held = group.current(request, block)
    if held is None:
        return {"standing": scoring.standing(request.user, serving, block), "standing_of": "this block",
                "has_open": selection.open_serving(request.user, block) is not None}
    week, section = held
    blocks = group.blocks_for(request.user, block.course, week, previewing(request.user, block.course), section)
    name = group.name(block.course, week, section)
    return {"standing": group.standing(request.user, serving, blocks),
            "standing_of": name, "group_name": name,
            "has_open": group.open_serving(request.user, blocks) is not None}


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
    serving, block = _own_serving(request.user, serving_pk)
    reason = request.POST.get("reason")
    # A creator edits or retires the question instead: their report would be one for themselves.
    # Only once answered: leaving an open question to report it would count against it.
    if serving.submitted_at and reason in Report.Reason.values and not previewing(request.user, block.course):
        Report.objects.get_or_create(question=serving.question, student=request.user, defaults={"reason": reason})
        messages.success(request, "Thank you. The creator will see the report, without your name.")
    return redirect("question", serving_pk=serving.pk)
