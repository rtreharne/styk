"""Making a paper exam. Every page is for the course's creator only."""

from django.contrib import messages
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_http_methods, require_POST

from courses.views_creator import creator_only
from exams import lifecycle, paper, psg
from exams.forms import CheckedForm, ExamForm
from exams.models import Exam
from practice.forms import QuestionForm


def _exam(course, exam_pk):
    return get_object_or_404(course.exams, pk=exam_pk)


def _back(course, exam):
    return redirect("exam", pk=course.pk, exam_pk=exam.pk)


@creator_only
@require_http_methods(["GET", "POST"])
def exam_list(request, course):
    form = ExamForm(request.POST or None, course=course)
    if request.method == "POST" and course.taken_down_at:
        return redirect("exams", pk=course.pk)
    if form.is_valid():
        data = form.cleaned_data
        exam = Exam.objects.create(course=course, title=data["title"], wanted=data["number"],
                                   block_ids=[int(b) for b in data["blocks"]])
        lifecycle.write(exam)
        return _back(course, exam)
    return render(request, "exams/list.html", {
        "course": course, "exams": course.exams.all(), "form": form,
        "has_blocks": bool(form.fields["blocks"].choices), "available": psg.available(),
    })


def _page(request, course, exam, form=None):
    questions = lifecycle.in_paper_order(exam)
    lifecycle.name_sources(course, questions)
    return render(request, "exams/detail.html", {
        "course": course, "exam": exam, "questions": questions, "short": exam.wanted - len(questions),
        "form": form or CheckedForm(),
    })


@creator_only
def exam_page(request, course, exam_pk):
    return _page(request, course, _exam(course, exam_pk))


@creator_only
def status(request, course, exam_pk):
    exam = _exam(course, exam_pk)
    # The same shape the drafting page polls for.
    return JsonResponse({"drafting": exam.status == Exam.Status.WRITING and not exam.is_stalled})


@creator_only
@require_POST
def write_rest(request, course, exam_pk):
    exam = _exam(course, exam_pk)
    if exam.status == Exam.Status.REVIEW or exam.is_stalled:
        lifecycle.write(exam)
    return _back(course, exam)


@creator_only
@require_POST
def finalise(request, course, exam_pk):
    exam = _exam(course, exam_pk)
    form = CheckedForm(request.POST)
    if not form.is_valid():
        return _page(request, course, exam, form)
    try:
        lifecycle.finalise(exam)
    except lifecycle.CannotDo as error:
        messages.error(request, str(error))
    return _back(course, exam)


@creator_only
@require_POST
def reopen(request, course, exam_pk):
    exam = _exam(course, exam_pk)
    lifecycle.reopen(exam)
    messages.success(request, "Reopened. Print the new paper and sheets once it is final again.")
    return _back(course, exam)


@creator_only
@require_http_methods(["GET", "POST"])
def delete(request, course, exam_pk):
    exam = _exam(course, exam_pk)
    if request.method == "POST":
        exam.delete()
        messages.success(request, "Exam deleted.")
        return redirect("exams", pk=course.pk)
    return render(request, "exams/delete.html", {"course": course, "exam": exam})


def _open_question(course, exam_pk, question_pk):
    exam = get_object_or_404(course.exams, pk=exam_pk, status=Exam.Status.REVIEW)
    return exam, get_object_or_404(exam.questions, pk=question_pk)


@creator_only
@require_http_methods(["GET", "POST"])
def edit_question(request, course, exam_pk, question_pk):
    exam, question = _open_question(course, exam_pk, question_pk)
    if question.drawn:
        # Its numbers and figure belong together: replace it instead.
        raise Http404
    form = QuestionForm(request.POST or None, question=question)
    if form.is_valid():
        for name in ("stem", "options", "explanation"):
            setattr(question, name, form.cleaned_data[name])
        question.save(update_fields=["stem", "options", "explanation"])
        return _back(course, exam)
    return render(request, "exams/question_form.html", {
        "course": course, "exam": exam, "form": form,
        "block": question.objective.block if question.objective else None})


@creator_only
@require_POST
def remove_question(request, course, exam_pk, question_pk):
    """With `replace`, another is written in its place; otherwise the exam gets shorter."""
    exam, question = _open_question(course, exam_pk, question_pk)
    question.delete()
    if request.POST.get("replace"):
        lifecycle.write(exam)
    else:
        Exam.objects.filter(pk=exam.pk).update(wanted=max(exam.questions.count(), 1), message="")
    return _back(course, exam)


def _download(data, name):
    response = HttpResponse(data, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{name}.pdf"'
    # Never kept by a browser or in between: it may be remade, and the key is private.
    response["Cache-Control"] = "private, no-store"
    return response


@creator_only
def download(request, course, exam_pk, what):
    """Only once final, so that paper, sheet and key always match."""
    exam = get_object_or_404(course.exams, pk=exam_pk, status=Exam.Status.FINAL)
    questions = lifecycle.in_paper_order(exam)
    stem = slugify(exam.title) or "exam"
    if what == "paper":
        # A paper names each question's week and block only where the course groups blocks by week.
        if not lifecycle.name_sources(course, questions):
            for question in questions:
                question.source = ""
        return _download(paper.make_paper(course.title, exam.title, course.creator_name, questions),
                         f"{stem}-question-paper")
    try:
        if what == "sheet":
            return _download(psg.answer_sheet(exam.sheet_slug), f"{stem}-answer-sheet")
        return _download(psg.answer_key(exam.sheet_slug, lifecycle.answers(questions)), f"{stem}-ANSWER-KEY")
    except psg.PsgError as error:
        messages.error(request, str(error))
        return _back(course, exam)
