"""Anonymous cohort progress by objective. Computed when read; no per-student figure leaves here."""

from collections import defaultdict
from dataclasses import dataclass

from django.utils import timezone

from courses.models import SMALLEST_REPORTED_GROUP
from practice.models import Serving
from practice.needs import needs
from practice.scoring import tally


@dataclass(frozen=True)
class ObjectiveTotal:
    objective: object
    # Percentages, or None while too few students have answered to report them.
    coverage: object = None
    mastery: object = None


def course_totals(course, now=None):
    """[(block, [ObjectiveTotal, ...]), ...] over the students currently in the course.

    An objective is reported only once enough students have answered it: a large course in which
    one person has answered would otherwise show that person's result.
    """
    now = now or timezone.now()
    students = set(course.memberships.values_list("user_id", flat=True))
    answers = defaultdict(lambda: defaultdict(list))  # objective -> student -> [(correct, ineligible, at, question, kind)]
    rows = Serving.objects.filter(
        block__course=course, student_id__in=students, submitted_at__isnull=False,
    ).values_list("objective_id", "student_id", "correct", "ineligible", "submitted_at",
                  "question_id", "question__kind")
    for objective_id, student_id, *answer in rows:
        answers[objective_id][student_id].append(answer)

    def total(objective, need):
        by_student = answers.get(objective.pk, {})
        if len(by_student) < SMALLEST_REPORTED_GROUP:
            return ObjectiveTotal(objective)
        coverage = mastery = 0.0
        for attempts in by_student.values():
            successes = [(question, kind, at) for correct, ineligible, at, question, kind in attempts
                         if correct and not ineligible]
            coverage += tally(successes, need, now, course.half_life_days).coverage
            mastery += sum(1 for attempt in attempts if attempt[0]) / len(attempts)
        # Coverage counts every student, as nothing shown is zero. Mastery needs an answer, and
        # each student weighs the same, so one keen student cannot dominate it.
        return ObjectiveTotal(objective, round(100 * coverage / len(students)),
                              round(100 * mastery / len(by_student)))

    totals = []
    for block in course.blocks.prefetch_related("objectives"):
        objectives = list(block.objectives.all())
        block.course = course
        wanted = needs(block, objectives)
        totals.append((block, [total(o, wanted[o.pk]) for o in objectives]))
    return totals
