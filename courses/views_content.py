"""A block's material: uploading, reviewing, editing and publishing. Creator only."""

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.db.models import Max
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from courses.blocks import move_objective, week_name
from courses.forms import NeedsForm, ObjectiveForm
from courses.views_creator import creator_only, embed_codes, moved_in_place
from drafting.forms import UploadForm
from courses.templatetags.richtext import maths_problem
from drafting.science import looks_mathematical
from drafting.start import CannotStart, start
from practice.needs import needs
from practice.reports import reported_questions_by_block


def _render_block(request, course, block, upload_form=None):
    job = block.jobs.first()
    objectives = list(block.objectives.all())
    block.course = course
    wanted = needs(block, objectives)
    for objective in objectives:
        objective.maths_problem = maths_problem(objective.text, objective.notes)
        objective.needs_conceptual, objective.needs_numerical = wanted[objective.pk]
    # Offered only while it would work.
    share_url, codes = None, {}
    if block.published_at and course.is_published:
        share_url = request.build_absolute_uri(reverse("join_block", args=[course.share_token, block.pk]))
        codes = embed_codes(request, reverse("embed_block", args=[course.share_token, block.pk]), block.title, share_url)
    return render(
        request,
        "courses/block.html",
        {
            "course": course,
            "unit": block,
            "share_url": share_url,
            **codes,
            "objectives": objectives,
            # The numbers an objective can be set to need.
            "choices": range(6),
            "mathematical": course.calculations or any(
                looks_mathematical(f"{o.text}\n{o.notes}") for o in objectives),
            "job": job,
            "drafting": bool(job and job.is_active),
            "upload_form": upload_form or UploadForm(course=course),
            "reported": reported_questions_by_block(course).get(block.pk, 0),
            "group_name": week_name(course, block.week) if block.week is not None else "",
        },
    )


def _block(course, block_pk):
    return get_object_or_404(course.blocks, pk=block_pk)


@creator_only
def block_page(request, course, block_pk):
    return _render_block(request, course, _block(course, block_pk))


@creator_only
@require_POST
def upload(request, course, block_pk):
    block = _block(course, block_pk)
    form = UploadForm(request.POST, request.FILES, course=course)
    # An oversized file is discarded as it arrives, so say why it is missing.
    if int(request.META.get("CONTENT_LENGTH") or 0) > settings.FILE_UPLOAD_MAX_MEMORY_SIZE:
        messages.error(request, "The file is larger than 15 MB.")
        return redirect("block", pk=course.pk, block_pk=block.pk)
    if not form.is_valid():
        return _render_block(request, course, block, upload_form=form)
    try:
        start(block, form.kind, form.cleaned_data["material"].read(), form.cleaned_data["whole_pdf"])
    except CannotStart as error:
        messages.error(request, str(error))
    return redirect("block", pk=course.pk, block_pk=block.pk)


@creator_only
def status(request, course, block_pk):
    job = _block(course, block_pk).jobs.first()
    return JsonResponse({"drafting": bool(job and job.is_active)})


@creator_only
@require_http_methods(["GET", "POST"])
def edit_objective(request, course, block_pk, objective_pk=None):
    block = _block(course, block_pk)
    objective = get_object_or_404(block.objectives, pk=objective_pk) if objective_pk else None
    form = ObjectiveForm(request.POST or None, instance=objective)
    if form.is_valid():
        if objective is None:
            form.instance.block = block
            form.instance.position = (block.objectives.aggregate(last=Max("position"))["last"] or 0) + 1
        with transaction.atomic():
            if {"text", "notes"} & set(form.changed_data):
                form.instance.no_calculation = False
            form.save()
            if objective is None:
                block.objectives_changed()
            elif {"text", "notes"} & set(form.changed_data):
                # Questions written from the old wording are no longer trusted.
                for written in (form.instance.questions, form.instance.numerical_templates):
                    written.filter(retired_at=None).update(retired_at=timezone.now())
        return redirect("block", pk=course.pk, block_pk=block.pk)
    heading = "Edit objective" if objective else "New objective"
    return render(request, "courses/objective_form.html",
                  {"form": form, "heading": heading, "course": course, "unit": block})


@creator_only
@require_http_methods(["GET", "POST"])
def delete_objective(request, course, block_pk, objective_pk):
    block = _block(course, block_pk)
    objective = get_object_or_404(block.objectives, pk=objective_pk)
    if request.method == "POST":
        objective.delete()
        block.objectives_changed()
        if not block.objectives.exists():
            block.published_at = None
            block.save(update_fields=["published_at"])
        return redirect("block", pk=course.pk, block_pk=block.pk)
    return render(request, "courses/objective_delete.html",
                  {"objective": objective, "course": course, "unit": block})


@creator_only
@require_POST
def publish(request, course, block_pk):
    block = _block(course, block_pk)
    if not block.objectives.exists():
        messages.error(request, "Add at least one objective first.")
    elif any(maths_problem(o.text, o.notes) for o in block.objectives.all()):
        messages.error(request, "Fix the maths marked below first.")
    else:
        block.published_at = timezone.now()
        block.save(update_fields=["published_at"])
        messages.success(request, "Block published." if course.is_published
                         else "Block ready. Students will see it once the course is published.")
    return redirect("block", pk=course.pk, block_pk=block.pk)


@creator_only
@require_POST
def written(request, course, block_pk):
    block = _block(course, block_pk)
    choices = {"course": None, "on": True, "off": False}
    if request.POST.get("written") in choices:
        block.written_answers = choices[request.POST["written"]]
        block.save(update_fields=["written_answers"])
        messages.success(request, "Saved.")
    return redirect("block", pk=course.pk, block_pk=block.pk)


@creator_only
@require_POST
def reorder_objective(request, course, block_pk, objective_pk):
    block = _block(course, block_pk)
    block.course = course
    objective = get_object_or_404(block.objectives, pk=objective_pk)
    step = {"up": -1, "down": 1}.get(request.POST.get("direction"))
    if step:
        move_objective(block, objective, step)
    if moved_in_place(request):
        return HttpResponse(status=204)
    return redirect(f"{reverse('block', args=[course.pk, block.pk])}#o{objective.pk}")


@creator_only
@require_POST
def objective_needs(request, course, block_pk, objective_pk):
    block = _block(course, block_pk)
    objective = get_object_or_404(block.objectives, pk=objective_pk)
    form = NeedsForm(request.POST)
    page = redirect(f"{reverse('block', args=[course.pk, block.pk])}#o{objective.pk}")
    if not form.is_valid():
        messages.error(request, "Give whole numbers from 0 to 5, or leave a box empty.")
        return page
    objective.conceptual_needed = form.cleaned_data["conceptual"]
    # The box is only offered with calculations on; off, what was set before is kept.
    if course.calculations:
        objective.numerical_needed = form.cleaned_data["numerical"]
    objective.save(update_fields=["conceptual_needed", "numerical_needed"])
    block.objectives_changed()
    messages.success(request, "Saved. Each objective always needs at least one right answer.")
    return page


@creator_only
@require_POST
def unpublish(request, course, block_pk):
    block = _block(course, block_pk)
    block.published_at = None
    block.save(update_fields=["published_at"])
    messages.success(request, "Students no longer see this block's objectives.")
    return redirect("block", pk=course.pk, block_pk=block.pk)
