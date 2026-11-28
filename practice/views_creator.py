"""The creator reviewing a block's questions. Reports are shown without names."""

from collections import Counter

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from courses.views_creator import creator_only
from practice.forms import QuestionForm, WrittenQuestionForm
from practice.models import Question, Report


def _question(course, block_pk, question_pk):
    return get_object_or_404(
        Question, pk=question_pk, retired_at=None,
        objective__block_id=block_pk, objective__block__course=course,
    )


@creator_only
def question_list(request, course, block_pk):
    block = get_object_or_404(course.blocks, pk=block_pk)
    questions = list(
        Question.objects.filter(objective__block=block, retired_at=None)
        .select_related("objective").prefetch_related("reports").order_by("objective__position", "pk")
    )
    labels = dict(Report.Reason.choices)
    for question in questions:
        counts = Counter(r.reason for r in question.reports.all())
        question.report_summary = [(labels[reason], n) for reason, n in counts.items()]
    # Reported questions first within the list.
    questions.sort(key=lambda q: not q.report_summary)
    return render(request, "practice/question_list.html", {"course": course, "unit": block, "questions": questions})


@creator_only
@require_http_methods(["GET", "POST"])
def edit_question(request, course, block_pk, question_pk):
    question = _question(course, block_pk, question_pk)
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
    question.retired_at = timezone.now()
    question.save(update_fields=["retired_at"])
    messages.success(request, "Question retired. Students will not be asked it again.")
    return redirect("questions", pk=course.pk, block_pk=block_pk)
