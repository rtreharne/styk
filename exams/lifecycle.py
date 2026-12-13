"""Start writing, make an exam final, and reopen it."""

import logging

from django.db import transaction
from django.utils import timezone

from courses.blocks import week_name
from exams import psg, tasks, typeset
from exams.models import Exam

log = logging.getLogger(__name__)


class CannotDo(Exception):
    """The message is shown to the creator."""


def write(exam):
    """Queue writing of whatever the exam is short of."""
    Exam.objects.filter(pk=exam.pk).update(
        status=Exam.Status.WRITING, message="", tries={}, progressed_at=timezone.now())
    try:
        tasks.write_exam.delay(exam.pk)
    except Exception as error:
        log.error("could not queue exam %s: %s", exam.pk, type(error).__name__)
        Exam.objects.filter(pk=exam.pk).update(
            status=Exam.Status.REVIEW, message="Writing could not be started. Try again in a few minutes.")


def in_paper_order(exam):
    """By block and objective; those whose objective has gone come last."""
    questions = list(exam.questions.select_related("objective__block"))
    if exam.status == Exam.Status.FINAL:
        return questions

    def place(question):
        o = question.objective
        return (0, o.block.position, o.block_id, o.position, o.pk, question.pk) if o else (1, question.pk)

    return sorted(questions, key=place)


def name_sources(course, questions):
    """Where each question is from: its week and block. Returns whether any of them is in a week.

    Lectures are numbered within a week, so a block's title alone would not say which is meant.
    """
    grouped = False
    for question in questions:
        block = question.objective.block if question.objective else None
        in_week = block is not None and block.week is not None
        grouped = grouped or in_week
        question.week = week_name(course, block.week) if in_week else ""
        question.source = " · ".join(filter(None, [question.week, block.title])) if block else ""
    return grouped


def answers(questions):
    return [[i for i, option in enumerate(q.options) if option["correct"]] for q in questions]


def finalise(exam):
    """Fix the numbering and make the matching answer sheet design."""
    questions = in_paper_order(exam)
    if exam.status != Exam.Status.REVIEW or not questions:
        raise CannotDo("There is nothing to make final.")
    # Maths is set for print here, so a question that cannot be set is found before anything is printed.
    unprintable = [str(n) for n, q in enumerate(questions, start=1)
                   if typeset.problem(q.stem, *(o["text"] for o in q.options))]
    if unprintable:
        raise CannotDo(f"The paper cannot print the maths in question(s) {', '.join(unprintable)}. "
                       "Edit or remove them.")
    title = f"{exam.course.title}: {exam.title}"[:120]
    try:
        slug, url = psg.create_sheet(title, [len(q.options) for q in questions])
    except psg.PsgError as error:
        raise CannotDo(str(error)) from None
    with transaction.atomic():
        for number, question in enumerate(questions, start=1):
            question.position = number
            question.save(update_fields=["position"])
        Exam.objects.filter(pk=exam.pk).update(
            status=Exam.Status.FINAL, message="", sheet_slug=slug, workspace_url=url,
            finalised_at=timezone.now())


def reopen(exam):
    """Anything printed no longer counts: a new sheet design is made next time."""
    Exam.objects.filter(pk=exam.pk, status=Exam.Status.FINAL).update(
        status=Exam.Status.REVIEW, sheet_slug="", workspace_url="", finalised_at=None)
