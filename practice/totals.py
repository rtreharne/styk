"""Anonymous cohort progress by objective. Computed when read; no per-student figure leaves here."""

from collections import defaultdict
from dataclasses import dataclass

from django.utils import timezone

from courses.models import SMALLEST_REPORTED_GROUP
from practice.models import Serving
from practice.scoring import coverage_at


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
    answers = defaultdict(lambda: defaultdict(list))  # objective -> student -> [(correct, ineligible, at)]
    rows = Serving.objects.filter(
        block__course=course, student_id__in=students, submitted_at__isnull=False,
    ).values_list("objective_id", "student_id", "correct", "ineligible", "submitted_at")
    for objective_id, student_id, correct, ineligible, at in rows:
        answers[objective_id][student_id].append((correct, ineligible, at))

    def total(objective):
        by_student = answers.get(objective.pk, {})
        if len(by_student) < SMALLEST_REPORTED_GROUP:
            return ObjectiveTotal(objective)
        coverage = mastery = 0.0
        for attempts in by_student.values():
            successes = [at for correct, ineligible, at in attempts if correct and not ineligible]
            coverage += coverage_at(max(successes, default=None), now, course.half_life_days)
            mastery += sum(1 for correct, _, _ in attempts if correct) / len(attempts)
        # Coverage counts every student, as nothing shown is zero. Mastery needs an answer, and
        # each student weighs the same, so one keen student cannot dominate it.
        return ObjectiveTotal(objective, round(100 * coverage / len(students)),
                              round(100 * mastery / len(by_student)))

    return [(block, [total(o) for o in block.objectives.all()])
            for block in course.blocks.prefetch_related("objectives")]
