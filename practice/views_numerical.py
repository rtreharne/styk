"""The creator asking for numerical templates and reviewing them. Students see only filled-in versions."""

import json
import logging
from datetime import timedelta
from functools import lru_cache

from django.contrib import messages
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from courses.models import Course
from courses.views_creator import creator_only
from llm import budget
from practice import tasks
from practice.models import NumericalRun, NumericalTemplate
from practice.numerical import bank, jobs
from practice.numerical.formula import Bad
from practice.numerical.kinds import engine_for, is_algebra, is_graph, is_plot

log = logging.getLogger(__name__)

# A run that has not moved for this long has been lost.
LOST_AFTER = timedelta(minutes=10)
NOT_STARTED = "Writing could not be started. Try again in a few minutes."


def _active(block):
    return block.numerical_runs.filter(finished_at=None, progressed_at__gt=timezone.now() - LOST_AFTER).exists()


@lru_cache(maxsize=256)
def _sample(data, seed):
    """Kept, because checking every set of values takes a noticeable moment for a whole block."""
    loaded = json.loads(data)
    return engine_for(loaded).sample(loaded, count=3, seed=seed)


def _shown(item, seed):
    """The template with versions to read. One that no longer passes the checks says so."""
    item.algebra = is_algebra(item.data)
    item.graph = is_graph(item.data)
    item.plot = is_plot(item.data)
    try:
        item.versions = [dict(v) for v in _sample(json.dumps(item.data, sort_keys=True), seed)]
    except Bad as error:
        item.problem = str(error)
        return item
    for number, version in enumerate(item.versions):
        version["uid"] = f"t{item.pk}v{number}"
    if item.algebra or item.graph:
        # The same fields the page reads for a numerical version: the right options, and the likely mistakes.
        for version in item.versions:
            version["shown_answer"] = ", ".join(o["text"] for o in version["options"] if o["correct"]) or "the first graph"
            version["mistakes"] = [{"answer": o["text"], "why": o["why"]} for o in version["options"]
                                   if not o["correct"] and o.get("why")]
    return item


@creator_only
def templates(request, course, block_pk):
    block = get_object_or_404(course.blocks, pk=block_pk)
    seed = request.GET.get("values", "")
    seed = int(seed) if seed.isdecimal() and len(seed) < 7 else 1
    items = (NumericalTemplate.objects.filter(objective__block=block, retired_at=None)
             .select_related("objective").order_by("objective__position", "pk"))
    run = block.numerical_runs.first()
    writing = _active(block)
    return render(request, "practice/numerical.html", {
        "course": course, "unit": block, "templates": [_shown(item, seed) for item in items],
        "writing": writing, "run": run, "next_seed": seed + 1, "word": course.numerical_word,
        "lost": bool(run and not run.finished_at and not writing),
    })


@creator_only
@require_POST
def write(request, course, block_pk):
    block = get_object_or_404(course.blocks, pk=block_pk)
    page = redirect("numerical", pk=course.pk, block_pk=block.pk)
    try:
        budget.check(budget.Payer(course=course, creator=course.creator), 1)
    except budget.BudgetExceeded:
        messages.error(request, jobs.OUT_OF_MONEY)
        return page
    with transaction.atomic():
        Course.objects.select_for_update().get(pk=course.pk)
        if _active(block):
            return page
        waiting = [
            o.pk for o in block.objectives.all()
            if o.numerical_templates.filter(retired_at=None).count() < jobs.MOST_PER_OBJECTIVE
        ]
        if not waiting:
            messages.error(request, "Every objective already has as many templates as it can. Remove some first.")
            return page
        run = NumericalRun.objects.create(block=block, waiting=waiting, progressed_at=timezone.now())
    try:
        tasks.write_templates.delay(run.pk)
    except Exception as error:
        log.error("could not queue numerical run %s: %s", run.pk, type(error).__name__)
        NumericalRun.objects.filter(pk=run.pk).update(finished_at=timezone.now(), message=NOT_STARTED)
    return page


@creator_only
def status(request, course, block_pk):
    return JsonResponse({"drafting": _active(get_object_or_404(course.blocks, pk=block_pk))})


@creator_only
@require_POST
def retire(request, course, block_pk, template_pk):
    item = get_object_or_404(NumericalTemplate, pk=template_pk, retired_at=None,
                             objective__block_id=block_pk, objective__block__course=course)
    bank.retire(item)
    messages.success(request, "Removed.")
    return redirect("numerical", pk=course.pk, block_pk=block_pk)
