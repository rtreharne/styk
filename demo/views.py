"""The operator's page for making and removing demonstration data. Nothing happens on a GET."""

from datetime import date, timedelta
from functools import wraps

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from demo import build
from demo.models import DemoCourse
from practice import sprint


def operator_only(view):
    """Anyone else is told there is no such page."""

    @login_required
    @wraps(view)
    def wrapped(request, **kwargs):
        if not settings.DEMO_OPERATOR_EMAIL or request.user.email.lower() != settings.DEMO_OPERATOR_EMAIL:
            raise Http404
        return view(request, **kwargs)

    return wrapped


class MakeForm(forms.Form):
    students = forms.IntegerField(min_value=10, max_value=1_000, initial=520, label="Students")
    average = forms.IntegerField(min_value=30, max_value=80, initial=65, label="Average course score today (%)")
    spread = forms.IntegerField(
        min_value=3, max_value=30, initial=18,
        label="Spread of scores (standard deviation in points: 8 is bunched, 18 usual, 28 very mixed)")
    start = forms.DateField(label="Activity starts", widget=forms.DateInput(attrs={"type": "date"}))


def _default_start():
    today = timezone.localdate()
    fourth = date(today.year, 10, 4)
    return fourth if fourth < today - timedelta(days=7) else today - timedelta(days=57)


@operator_only
@require_GET
def home(request):
    demos = DemoCourse.objects.filter(course__creator=request.user).select_related("course", "source")
    sources = request.user.courses.filter(demo=None, demo_copies=None).distinct()
    for demo in demos:
        demo.boards = [(block.title, board) for block in demo.course.blocks.order_by("position", "pk")
                       if (board := sprint.scoreboard(request.user, block))]
    return render(request, "demo/home.html", {
        "demos": demos, "sources": sources, "form": MakeForm(initial={"start": _default_start()}),
    })


@operator_only
@require_POST
def make(request, course_pk):
    source = get_object_or_404(request.user.courses, pk=course_pk)
    form = MakeForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Check the numbers and the date.")
        return redirect("demo")
    data = form.cleaned_data
    try:
        build.make(source, request.user, data["students"], data["average"], data["start"], data["spread"])
        messages.success(request, "Demonstration copy made.")
    except build.CannotDo as error:
        messages.error(request, str(error))
    return redirect("demo")


@operator_only
@require_POST
def remove(request, demo_pk):
    demo = get_object_or_404(DemoCourse, pk=demo_pk, course__creator=request.user)
    build.remove(demo, request.user)
    messages.success(request, "Demonstration copy removed.")
    return redirect("demo")
