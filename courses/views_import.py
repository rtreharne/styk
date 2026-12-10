"""Importing a folder of lecture captions: a block for each lecture, grouped by week."""

from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from courses.views_creator import creator_only
from drafting import captions
from drafting.forms import ImportForm
from drafting.start import CannotStart, import_lectures

NO_NAME = "Add your name on your account page first: courses credit their creator."


@creator_only
@require_http_methods(["GET", "POST"])
def import_captions(request, course):
    if course.taken_down_at:
        return redirect("course", pk=course.pk)
    if request.method == "POST" and int(request.META.get("CONTENT_LENGTH") or 0) > settings.FILE_UPLOAD_MAX_MEMORY_SIZE:
        # An oversized upload is discarded as it arrives, so say why the files are missing.
        messages.error(request, "The files are larger than 15 MB together. Leave out any that are not index.csv or .srt.")
        return redirect("import_captions", pk=course.pk)
    form = ImportForm(request.POST or None, request.FILES or None, course=course)
    if form.is_valid() and _import(request, course, form):
        return redirect("course", pk=course.pk)
    return render(request, "courses/import.html", {"course": course, "form": form})


def _import(request, course, form):
    publish = form.cleaned_data["publish"]
    if publish and not request.user.name:
        form.add_error(None, NO_NAME)
        return False
    # Anything else in the folder is never read.
    files = {upload.name: upload.read() for upload in form.cleaned_data["files"]
             if upload.name.lower() == captions.INDEX or upload.name.lower().endswith(".srt")}
    try:
        lectures, left_out = captions.read(files)
        queued, already = import_lectures(course, lectures, publish)
    except (captions.CaptionError, CannotStart) as error:
        form.add_error(None, str(error))
        return False
    if course.group_word == "Group":
        # Lectures come grouped by week.
        course.group_word = "Week"
        course.save(update_fields=["group_word"])
    if publish and not course.is_published:
        course.published_at = timezone.now()
        course.save(update_fields=["published_at"])
    if queued:
        messages.success(request, f"Drafting {queued} lecture{'s' if queued != 1 else ''}. This takes a few minutes; "
                                  "you can leave the page.")
    if already:
        messages.info(request, f"{already} already imported, and left as they were.")
    for note in left_out:
        messages.warning(request, f"Left out. {note}")
    return True
