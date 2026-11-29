"""Mastery, coverage and score. Computed when read, from attempt times; nothing is stored."""

from dataclasses import dataclass

from django.utils import timezone

from practice.models import Serving

# Coverage below this is shown to the student as fading.
FADING_BELOW = 0.75


@dataclass(frozen=True)
class ObjectiveScore:
    objective: object
    coverage: float
    attempts: int
    last_attempt: object  # datetime or None

    @property
    def percent(self):
        return round(self.coverage * 100)

    @property
    def fading(self):
        return 0 < self.coverage < FADING_BELOW


@dataclass(frozen=True)
class BlockScore:
    objectives: list
    attempts: int
    mastery: float
    coverage: float

    @property
    def overall(self):
        return self.mastery * self.coverage

    @property
    def percents(self):
        return {name: round(getattr(self, name) * 100) for name in ("mastery", "coverage", "overall")}


def coverage_at(last_success, now, half_life_days):
    """0.5 ^ (age / half_life); full for ever when decay is off."""
    if last_success is None:
        return 0.0
    if not half_life_days:
        return 1.0
    age_days = max((now - last_success).total_seconds(), 0) / 86_400
    return 0.5 ** (age_days / half_life_days)


def block_score(student, block, now=None, without=None):
    """`without` leaves one attempt out, to show what it changed."""
    now = now or timezone.now()
    objectives = list(block.objectives.all())
    attempts = list(
        Serving.objects.filter(student=student, objective__in=objectives, submitted_at__isnull=False)
        .exclude(pk=without)
        .values_list("objective_id", "correct", "ineligible", "submitted_at")
    )
    scores = []
    for objective in objectives:
        mine = [a for a in attempts if a[0] == objective.pk]
        successes = [at for _, correct, ineligible, at in mine if correct and not ineligible]
        scores.append(ObjectiveScore(
            objective=objective,
            coverage=coverage_at(max(successes, default=None), now, block.course.half_life_days),
            attempts=len(mine),
            last_attempt=max((a[3] for a in mine), default=None),
        ))
    return BlockScore(
        objectives=scores,
        attempts=len(attempts),
        mastery=sum(1 for a in attempts if a[1]) / len(attempts) if attempts else 0.0,
        coverage=sum(s.coverage for s in scores) / len(scores) if scores else 0.0,
    )


def standing(student, serving, block, now=None):
    """[(label, percent, change), ...] to show beside a question.

    `change` is the points this answer moved the figure, both worked out at the same moment so that
    fading does not count. It is None before submitting, and on an answer that is no longer the latest.
    """
    now = now or timezone.now()
    percents = block_score(student, block, now).percents
    before = None
    if serving.submitted_at and not Serving.objects.filter(
        student=student, block=block, submitted_at__gt=serving.submitted_at
    ).exists():
        before = block_score(student, block, now, without=serving.pk).percents
    return [(label, percents[name], None if before is None else percents[name] - before[name])
            for label, name in (("Score", "overall"), ("Mastery", "mastery"), ("Coverage", "coverage"))]


def course_score(block_scores):
    """The unweighted mean of the block scores."""
    return sum(s.overall for s in block_scores) / len(block_scores) if block_scores else 0.0
