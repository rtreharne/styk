"""The creator reviewing a block's questions and the cohort's progress. No names, ever."""

from collections import Counter

from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from courses.models import SMALLEST_REPORTED_GROUP
from courses.views_creator import creator_only
from practice import engagement, reports, totals
from practice.forms import QuestionForm, WrittenQuestionForm
from practice.models import Question, Report
from practice.numerical import bank


def _question(course, block_pk, question_pk):
    return get_object_or_404(
        Question, pk=question_pk, retired_at=None,
        objective__block_id=block_pk, objective__block__course=course,
    )


@creator_only
def question_list(request, course, block_pk):
    block = get_object_or_404(course.blocks, pk=block_pk)
    questions = list(
        # Calculations come in many versions, so only reported ones are listed here.
        Question.objects.filter(~Q(kind=Question.Kind.NUM) | Q(pk__in=reports.waiting().values("question")),
                                objective__block=block, retired_at=None)
        .select_related("objective")
        .prefetch_related(Prefetch("reports", queryset=reports.waiting(), to_attr="waiting_reports"))
        .order_by("objective__position", "pk")
    )
    labels = dict(Report.Reason.choices)
    for question in questions:
        counts = Counter(r.reason for r in question.waiting_reports)
        question.report_summary = [(labels[reason], n) for reason, n in counts.items()]
    # Reported questions first within the list.
    questions.sort(key=lambda q: not q.report_summary)
    return render(request, "practice/question_list.html", {"course": course, "unit": block, "questions": questions})


@creator_only
@require_http_methods(["GET", "POST"])
def edit_question(request, course, block_pk, question_pk):
    question = _question(course, block_pk, question_pk)
    # An edit could part the answer from the numbers, or from the figure.
    if question.kind == Question.Kind.NUM or question.figure or question.has_option_figures:
        raise Http404
    form_class = WrittenQuestionForm if question.kind == "waq" else QuestionForm
    form = form_class(request.POST or None, question=question)
    if form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            question.retired_at = timezone.now()
            question.save(update_fields=["retired_at"])
            Question.objects.create(
                objective=question.objective, kind=question.kind, stem=data["stem"],
                options=data["options"], explanation=data["explanation"], rubric=data.get("rubric"),
            )
        messages.success(request, "Question saved.")
        return redirect("questions", pk=course.pk, block_pk=block_pk)
    return render(request, "practice/question_form.html", {
        "course": course, "block_pk": block_pk, "form": form, "is_written": question.kind == "waq",
    })


@creator_only
@require_POST
def retire_question(request, course, block_pk, question_pk):
    question = _question(course, block_pk, question_pk)
    if question.template:
        # Every version, since the fault is likely in the template.
        bank.retire(question.template)
    else:
        question.retired_at = timezone.now()
        question.save(update_fields=["retired_at"])
    messages.success(request, "Question retired. Students will not be asked it again.")
    return redirect("questions", pk=course.pk, block_pk=block_pk)


@creator_only
@require_POST
def dismiss_reports(request, course, block_pk, question_pk):
    question = _question(course, block_pk, question_pk)
    reports.waiting().filter(question=question).update(dismissed_at=timezone.now())
    messages.success(request, "Reports dismissed. The question stays in use.")
    return redirect("questions", pk=course.pk, block_pk=block_pk)


@creator_only
def engagement_record(request, course):
    return render(request, "practice/engagement.html", {
        "course": course, "data": engagement.course_engagement(course), "smallest": SMALLEST_REPORTED_GROUP,
    })


@creator_only
def progress(request, course):
    return render(request, "practice/progress.html", {
        "course": course, "blocks": totals.course_totals(course), "smallest": SMALLEST_REPORTED_GROUP,
    })
