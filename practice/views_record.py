"""A student's practice records: making and cancelling them, and the public read-only copy."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from courses.models import Course
from practice import record_pdf, records
from practice.models import Record


def _public_url(request, record):
    return request.build_absolute_uri(reverse("record_public", args=[record.token]))


@login_required
@require_http_methods(["GET", "POST"])
def course_records(request, pk):
    """For members, and for anyone who has since left but still has a record to manage."""
    course = get_object_or_404(Course.objects.select_related("creator"), pk=pk)
    mine = list(Record.objects.filter(course=course, student=request.user))
    member = course.is_published and course.memberships.filter(user=request.user).exists()
    if not member and not mine:
        raise Http404
    can_make = member and len(mine) < records.MOST_PER_COURSE and records.has_answers(request.user, course)
    if request.method == "POST":
        if not request.user.name:
            messages.error(request, "Add your name first: the record shows it.")
            return redirect("account")
        if can_make and request.POST.get("agree"):
            records.make(request.user, course)
            messages.success(request, "Record made.")
        elif can_make:
            messages.error(request, "Tick the box to say you understand who can see it.")
        return redirect("course_records", pk=course.pk)
    for record in mine:
        record.url = _public_url(request, record)
    return render(request, "practice/records.html", {
        "course": course, "records": mine, "member": member, "can_make": can_make,
        "full": len(mine) >= records.MOST_PER_COURSE,
    })


@login_required
@require_GET
def record_download(request, record_pk):
    record = get_object_or_404(Record, pk=record_pk, student=request.user, course__taken_down_at=None)
    response = HttpResponse(
        record_pdf.make_record(record.data, _public_url(request, record)), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="styk-record-{record.data["as_at"]}.pdf"'
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
@require_POST
def record_delete(request, record_pk):
    record = get_object_or_404(Record, pk=record_pk, student=request.user)
    course_pk = record.course_id
    record.delete()
    messages.success(request, "Record deleted. Its link no longer works.")
    if Record.objects.filter(course_id=course_pk, student=request.user).exists():
        return redirect("course_records", pk=course_pk)
    return redirect("dashboard")


@require_GET
def record_public(request, token):
    """Read only, for anyone with the link. Never listed or indexed."""
    record = Record.objects.filter(token=token, course__taken_down_at=None).first()
    if record is None:
        response = render(request, "practice/record_missing.html", status=404)
    else:
        response = render(request, "practice/record_public.html", {
            "data": record.data,
            "about": records.summary(record.data),
            "drawing": records.drawing(record.data),
            "weeks_shown": records.WEEKS,
            "blocks": [block | {"sprint_best": records.sprint_best(block)} for block in record.data["blocks"]],
        })
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Cache-Control"] = "no-store"
    return response
