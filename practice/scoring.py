"""Mastery, coverage and score. Computed when read, from attempt times; nothing is stored."""

from dataclasses import dataclass

from django.utils import timezone

from practice.models import Serving
from practice.needs import needs

# A right answer that has faded below this is shown to the student as fading.
FADING_BELOW = 0.75
NUMERICAL = "num"


@dataclass(frozen=True)
class Tally:
    """What a student's right answers on one objective add up to."""

    need: tuple  # (conceptual, numerical)
    have: tuple  # Right answers counted, never more than needed.
    parts: tuple  # How much of each sort is covered, 0 to 1.
    coverage: float
    weakest: float  # The most faded answer counted, or 1 with none.


@dataclass(frozen=True)
class ObjectiveScore:
    objective: object
    coverage: float
    attempts: int
    last_attempt: object  # datetime or None
    tally: Tally = None
    last_correct: bool = False

    @property
    def percent(self):
        return round(self.coverage * 100)

    @property
    def fading(self):
        return self.coverage > 0 and self.tally.weakest < FADING_BELOW

    @property
    def partial(self):
        """Some of what is needed has been shown, but not all."""
        return 0 < sum(self.tally.have) < sum(self.tally.need)

    @property
    def progress(self):
        """In words, where more than one right answer is needed."""
        (conceptual, numerical), (done, calculated) = self.tally.need, self.tally.have
        if conceptual + numerical < 2:
            return ""
        parts = []
        if conceptual:
            parts.append(f"{done} of {conceptual} conceptual")
        if numerical:
            parts.append(f"{calculated} of {numerical} numerical")
        return ", ".join(parts)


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


def tally(successes, need, now, half_life_days):
    """`successes` are (question id, kind, time) of right, eligible answers.

    One question counts once, however often it is answered. Each of the answers needed counts
    equally and fades from when it was given.
    """
    latest = {}
    for question_id, kind, at in successes:
        if question_id not in latest or at > latest[question_id][1]:
            latest[question_id] = (kind, at)
    conceptual, numerical = need
    sides = ([], [])
    for kind, at in latest.values():
        # Where nothing numerical is asked, a calculation answered earlier still shows knowledge.
        sides[kind == NUMERICAL and numerical > 0].append(coverage_at(at, now, half_life_days))
    counted = [sorted(side, reverse=True)[:wanted] for side, wanted in zip(sides, need)]
    return Tally(
        need=need,
        have=tuple(len(side) for side in counted),
        parts=tuple(sum(side) / wanted if wanted else 0.0 for side, wanted in zip(counted, need)),
        coverage=sum(map(sum, counted)) / (conceptual + numerical),
        weakest=min((value for side in counted for value in side), default=1.0),
    )


ATTEMPT_FIELDS = ("objective_id", "correct", "ineligible", "submitted_at", "question_id", "question__kind")


def score_attempts(block, objectives, wanted, attempts, now):
    """A block's score from one student's submitted attempts, oldest first, as ATTEMPT_FIELDS."""
    mine = {}
    for attempt in attempts:
        mine.setdefault(attempt[0], []).append(attempt)
    scores = []
    for objective in objectives:
        found_here = mine.get(objective.pk, [])
        successes = [(question, kind, at) for _, correct, ineligible, at, question, kind in found_here
                     if correct and not ineligible]
        found = tally(successes, wanted[objective.pk], now, block.course.half_life_days)
        scores.append(ObjectiveScore(
            objective=objective,
            coverage=found.coverage,
            attempts=len(found_here),
            last_attempt=found_here[-1][3] if found_here else None,
            tally=found,
            last_correct=bool(found_here and found_here[-1][1]),
        ))
    return BlockScore(
        objectives=scores,
        attempts=len(attempts),
        mastery=sum(1 for a in attempts if a[1]) / len(attempts) if attempts else 0.0,
        coverage=sum(s.coverage for s in scores) / len(scores) if scores else 0.0,
    )


def block_score(student, block, now=None, without=None):
    """`without` leaves one attempt out, to show what it changed."""
    now = now or timezone.now()
    objectives = list(block.objectives.all())
    attempts = list(
        Serving.objects.filter(student=student, objective__in=objectives, submitted_at__isnull=False)
        .exclude(pk=without)
        .order_by("submitted_at", "pk")
        .values_list(*ATTEMPT_FIELDS)
    )
    return score_attempts(block, objectives, needs(block, objectives), attempts, now)


def block_scores(student_ids, block, now=None):
    """{student id: BlockScore} for many students at once, in one read of their attempts."""
    now = now or timezone.now()
    objectives = list(block.objectives.all())
    wanted = needs(block, objectives)
    attempts = {student: [] for student in student_ids}
    for student, *attempt in (
        Serving.objects.filter(student_id__in=student_ids, objective__in=objectives, submitted_at__isnull=False)
        .order_by("submitted_at", "pk")
        .values_list("student_id", *ATTEMPT_FIELDS)
    ):
        attempts[student].append(attempt)
    return {student: score_attempts(block, objectives, wanted, found, now) for student, found in attempts.items()}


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


def pool(block_scores):
    """One score for several blocks, as though they were one: mastery over every attempt, coverage
    over every objective, and the score their product. Used for a group and for the course."""
    attempts = sum(score.attempts for score in block_scores)
    correct = sum(round(score.mastery * score.attempts) for score in block_scores)
    objectives = [item for score in block_scores for item in score.objectives]
    return BlockScore(
        objectives=objectives,
        attempts=attempts,
        mastery=correct / attempts if attempts else 0.0,
        coverage=sum(item.coverage for item in objectives) / len(objectives) if objectives else 0.0,
    )


def course_score(block_scores):
    """The course's score, 0 to 1: its blocks pooled."""
    return pool(block_scores).overall
