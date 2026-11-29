"""Pages that change a course. Every one is limited to its creator."""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from courses.blocks import add_block, move_block
from courses.forms import BlockForm, CourseForm, PublishForm
from courses.models import LICENCE_NAME, LICENCE_URL, Course
from practice.reports import reported_questions_by_block


def creator_only(view):
    """Look the course up among the user's own; anyone else gets a 404."""

    @login_required
    @wraps(view)
    def wrapped(request, pk, **kwargs):
        course = get_object_or_404(Course, pk=pk, creator=request.user)
        return view(request, course, **kwargs)

    return wrapped


def manage_page(request, course, block_form=None, publish_form=None):
    blocks = list(course.blocks.all())
    reported = reported_questions_by_block(course)
    for block in blocks:
        block.reported = reported.get(block.pk, 0)
    return render(
        request,
        "courses/manage.html",
        {
            "course": course,
            "blocks": blocks,
            "block_form": block_form or BlockForm(),
            "publish_form": publish_form or PublishForm(),
            "share_url": request.build_absolute_uri(reverse("join", args=[course.share_token])),
            "licence_name": LICENCE_NAME,
            "licence_url": LICENCE_URL,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def new_course(request):
    form = CourseForm(request.POST or None)
    if form.is_valid():
        form.instance.creator = request.user
        course = form.save()
        return redirect("course", pk=course.pk)
    return render(request, "courses/form.html", {"form": form, "heading": "New course"})


@creator_only
@require_http_methods(["GET", "POST"])
def edit_course(request, course):
    form = CourseForm(request.POST or None, instance=course)
    if form.is_valid():
        form.save()
        if {"calculations", "conceptual_needed", "numerical_needed"} & set(form.changed_data):
            # Students are told why their scores moved.
            for block in course.blocks.all():
                block.objectives_changed()
        return redirect("course", pk=course.pk)
    return render(request, "courses/form.html", {"form": form, "heading": "Edit course"})


@creator_only
@require_http_methods(["GET", "POST"])
def delete_course(request, course):
    if request.method == "POST":
        course.delete()
        messages.success(request, "Course deleted.")
        return redirect("dashboard")
    return render(
        request,
        "courses/confirm_delete.html",
        {"what": "course", "title": course.title, "back": course.pk},
    )


@creator_only
@require_POST
def publish(request, course):
    # The page itself says why; the publish form is not offered.
    if course.taken_down_at:
        return redirect("course", pk=course.pk)
    form = PublishForm(request.POST)
    valid = form.is_valid()
    if not course.blocks.exists():
        form.add_error(None, "Add at least one block before publishing.")
    elif not request.user.name:
        form.add_error(None, "Add your name on your account page first: courses credit their creator.")
    if not valid or form.errors:
        return manage_page(request, course, publish_form=form)
    course.published_at = timezone.now()
    course.save(update_fields=["published_at"])
    messages.success(request, "Published. Share the link with your students.")
    return redirect("course", pk=course.pk)


@creator_only
@require_POST
def unpublish(request, course):
    course.published_at = None
    course.save(update_fields=["published_at"])
    messages.success(request, "Unpublished. Students cannot open it until you publish again.")
    return redirect("course", pk=course.pk)


@creator_only
@require_POST
def replace_link(request, course):
    course.replace_share_link()
    messages.success(request, "New link made. The old one no longer works.")
    return redirect("course", pk=course.pk)


@creator_only
@require_POST
def create_block(request, course):
    form = BlockForm(request.POST)
    if not form.is_valid():
        return manage_page(request, course, block_form=form)
    add_block(course, form.cleaned_data["title"])
    return redirect("course", pk=course.pk)


@creator_only
@require_http_methods(["GET", "POST"])
def edit_block(request, course, block_pk):
    block = get_object_or_404(course.blocks, pk=block_pk)
    form = BlockForm(request.POST or None, instance=block)
    if form.is_valid():
        form.save()
        return redirect("course", pk=course.pk)
    return render(request, "courses/form.html", {"form": form, "heading": "Rename block"})


@creator_only
@require_http_methods(["GET", "POST"])
def delete_block(request, course, block_pk):
    block = get_object_or_404(course.blocks, pk=block_pk)
    if request.method == "POST":
        block.delete()
        return redirect("course", pk=course.pk)
    return render(
        request,
        "courses/confirm_delete.html",
        {"what": "block", "title": block.title, "back": course.pk},
    )


@creator_only
@require_POST
def reorder_block(request, course, block_pk):
    block = get_object_or_404(course.blocks, pk=block_pk)
    move_block(course, block, -1 if request.POST.get("direction") == "up" else 1)
    return redirect("course", pk=course.pk)
