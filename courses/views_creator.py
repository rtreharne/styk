"""Pages that change a course. Every one is limited to its creator."""

from functools import wraps

from django.contrib import messages
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.views.decorators.http import require_http_methods, require_POST

from courses.blocks import add_block, by_week, move_block, order_by_week
from courses.forms import AddBlockForm, BlockForm, CourseForm, PublishForm
from courses.models import Course
from drafting.start import CannotStart, start
from practice.reports import reported_questions_by_block


def moved_in_place(request):
    """True when the page moved the item itself and needs only to know it was saved."""
    return request.headers.get("X-STYK-Move") == "1"


def creator_only(view):
    """Look the course up among the user's own; anyone else gets a 404."""

    @login_required
    @wraps(view)
    def wrapped(request, pk, **kwargs):
        course = get_object_or_404(Course, pk=pk, creator=request.user)
        # For the "Back to" button, on pages whose own context may not carry the course.
        request.creator_course = course
        return view(request, course, **kwargs)

    return wrapped


def _week_note(blocks):
    """What a closed week says about itself, so that nothing needing the creator is hidden."""
    drafting = sum(block.drafting for block in blocks)
    failed = sum(bool(block.failure) for block in blocks)
    unpublished = sum(not block.published_at and not block.drafting for block in blocks)
    reported = sum(block.reported for block in blocks)
    locked = sum(block.locked for block in blocks)
    parts = [f"{len(blocks)} block{'' if len(blocks) == 1 else 's'}"]
    if locked:
        parts.append("locked" if locked == len(blocks) else f"{locked} locked")
    if drafting:
        parts.append(f"{drafting} being drafted")
    if failed:
        parts.append(f"drafting failed for {failed}")
    if unpublished:
        parts.append(f"{unpublished} not published")
    if reported:
        parts.append(f"{reported} reported question{'' if reported == 1 else 's'}")
    return " · ".join(parts)


EMBED_WIDTHS = {"readable": "max-width: 40rem;", "full": "width: 100%;"}


def _embed_code(request, src, title, share_url, width):
    """To paste into another site's page. The link under the frame is the way to a tab of its own.

    Either way the frame is 100% wide; "readable" stops it at 40rem, "full" follows its page's width.
    """
    return format_html(
        '<iframe src="{}" title="Practise {} on STYK" width="100%" height="720" allow="fullscreen" '
        'style="border: 0; {}"></iframe>\n'
        '<p><a href="{}" target="_blank" rel="noopener">Open {} on STYK in a new tab</a></p>',
        request.build_absolute_uri(src), title, EMBED_WIDTHS[width], share_url, title,
    )


def embed_codes(request, src, title, share_url):
    """Both widths, as courses/embed_code.html wants them."""
    return {
        "embed_code": _embed_code(request, src, title, share_url, "readable"),
        "embed_code_full": _embed_code(request, src, title, share_url, "full"),
    }


# Each is a panel on the course page; with no script they are all shown, one after another.
TABS = (("blocks", "Blocks"), ("add", "Add a block"), ("sharing", "Sharing"), ("settings", "Settings"))


def manage_page(request, course, block_form=None, publish_form=None):
    # Ordered here: a model's default ordering is dropped from a query that groups, as this one does.
    blocks = list(course.blocks.annotate(objective_count=Count("objectives")).order_by("position", "pk"))
    reported = reported_questions_by_block(course)
    for block in blocks:
        block.reported = reported.get(block.pk, 0)
        job = block.jobs.first()
        block.drafting = bool(job and job.is_active)
        block.failure = ""
        if job and (job.status == "failed" or job.is_lost):
            block.failure = job.message or "Drafting stopped unexpectedly. Please try again."
    share_url = request.build_absolute_uri(reverse("join", args=[course.share_token]))
    # What each block's Share button copies, offered only while it would work.
    for block in blocks:
        block.share_url = ""
        if block.published_at and course.is_published and not course.taken_down_at:
            block.share_url = request.build_absolute_uri(reverse("join_block", args=[course.share_token, block.pk]))
            block.embed_code = _embed_code(
                request, reverse("embed_block", args=[course.share_token, block.pk]), block.title, block.share_url,
                "readable")
    weeks = by_week(course, blocks)
    for week in weeks:
        week["note"] = _week_note(week["blocks"])
        week["all_locked"] = all(block.locked for block in week["blocks"])
        for section in week["sections"]:
            section["note"] = _week_note(section["blocks"])
    # The tab to open: the one with a form that needs another look, or the blocks (or, with none, the place to add one).
    tab = "sharing" if publish_form else "add" if block_form or not blocks else "blocks"
    return render(
        request,
        "courses/manage.html",
        {
            "tab": tab,
            "tab_list": TABS,
            "course": course,
            "blocks": blocks,
            "weeks": weeks,
            "block_form": block_form or AddBlockForm(course=course),
            "publish_form": publish_form or PublishForm(course=course),
            "share_url": share_url,
            **embed_codes(request, reverse("embed_card", args=[course.share_token]), course.title, share_url),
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
    return render(request, "courses/course_form.html", {"form": form, "heading": "New course"})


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
    return render(request, "courses/course_form.html", {"form": form, "heading": "Edit course"})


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
    form = PublishForm(request.POST, course=course)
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
    return redirect(reverse("course", args=[course.pk]) + "#sharing")


@creator_only
@require_POST
def unpublish(request, course):
    course.published_at = None
    course.save(update_fields=["published_at"])
    messages.success(request, "Unpublished. Students cannot open it until you publish again.")
    return redirect(reverse("course", args=[course.pk]) + "#sharing")


@creator_only
@require_POST
def replace_link(request, course):
    course.replace_share_link()
    messages.success(request, "New link made. The old one no longer works.")
    return redirect(reverse("course", args=[course.pk]) + "#sharing")


@creator_only
@require_POST
def create_block(request, course):
    # An oversized file is discarded as it arrives, so say why it is missing.
    if int(request.META.get("CONTENT_LENGTH") or 0) > settings.FILE_UPLOAD_MAX_MEMORY_SIZE:
        messages.error(request, "The file is larger than 15 MB.")
        return redirect(reverse("course", args=[course.pk]) + "#add")
    form = AddBlockForm(request.POST, request.FILES, course=course)
    if not form.is_valid():
        return manage_page(request, course, block_form=form)
    given = form.cleaned_data
    block = add_block(course, given["title"])
    block.course = course
    try:
        if given["material"]:
            start(block, form.kind, given["material"].read(), given["whole_pdf"])
        elif given["url"]:
            start(block, "url", given["url"].encode(), given["whole_pdf"])
    except CannotStart as error:
        # Nothing was drafted, so do not leave an empty block behind.
        block.delete()
        messages.error(request, str(error))
        return redirect(reverse("course", args=[course.pk]) + "#add")
    return redirect("course", pk=course.pk)


@creator_only
@require_http_methods(["GET", "POST"])
def edit_block(request, course, block_pk):
    block = get_object_or_404(course.blocks, pk=block_pk)
    block.course = course
    form = BlockForm(request.POST or None, instance=block)
    if form.is_valid():
        # The creator's name for it stands, whatever is drafted next.
        if "title" in form.changed_data:
            form.instance.untitled = False
        form.save()
        form.save_week_title()
        if "week" in form.changed_data or "section" in form.changed_data:
            order_by_week(course)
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
    if moved_in_place(request):
        return HttpResponse(status=204)
    return redirect("course", pk=course.pk)
