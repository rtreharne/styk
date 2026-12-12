"""The whole cohort's practice as one record. Computed when read; no per-student figure leaves here.

Nothing is shown until enough students have practised, and any figure that would rest on fewer
than that is left out, as for cohort progress.
"""

from collections import defaultdict
from datetime import timedelta

from django.utils import timezone

from courses.models import SMALLEST_REPORTED_GROUP as SMALLEST
from practice import records
from practice.models import Serving, SprintRun
from practice.scoring import block_scores, course_score

# Course scores are grouped only this coarsely, so that a group is not a handful of people.
BANDS = (("Under 40%", 0), ("40% to 69%", 40), ("70% or more", 70))


def _mean(values):
    return round(100 * sum(values) / len(values))


def _spread(scores):
    """Counts by band, or None if any group is small enough to pick people out."""
    counts = [sum(low <= score < high for score in scores)
              for (_, low), high in zip(BANDS, [b[1] for b in BANDS[1:]] + [101])]
    if any(0 < count < SMALLEST for count in counts):
        return None
    return [(label, count) for (label, _), count in zip(BANDS, counts)]


def _student_shades(daily):
    """(shade thresholds, legend) from the number of students on each day with any.

    A large class is shaded by its own days: the darkest is the busiest sixth, so that lumps and
    quiet days both show. The lightest stays "fewer than 5", whatever the size.
    """
    if max(daily, default=0) < 40:
        return records.SHADES, records.LEGEND
    busier = sorted(count for count in daily if count >= SMALLEST)
    middle = max(round(busier[len(busier) // 2]), SMALLEST + 1)
    high = max(round(busier[len(busier) * 5 // 6]), middle + 1)
    return (1, SMALLEST, middle, high), ("0", "1–4", f"5–{middle - 1}", f"{middle}–{high - 1}", f"{high}+")


def course_engagement(course, now=None):
    """None until enough current students have answered something in a published block."""
    now = now or timezone.now()
    blocks = records.published_blocks(course)
    students = set(course.students().values_list("user_id", flat=True))
    answers = list(Serving.objects.filter(block__in=blocks, student_id__in=students, submitted_at__isnull=False)
                   .values_list("student_id", "block_id", "submitted_at"))
    practised = {student for student, _, _ in answers}
    if len(practised) < SMALLEST:
        return None

    by_block = defaultdict(set)
    for student, block, _ in answers:
        by_block[block].add(student)
    scores = {(student, block.pk): score
              for block in blocks for student, score in block_scores(practised, block, now).items()}
    # Locked blocks are left out of the course score, as students see it; if all are, none is.
    counted = [b for b in blocks if not b.locked] or blocks
    course_scores = [100 * course_score([scores[student, b.pk] for b in counted]) for student in practised]

    # Totals and the calendar count only blocks that are themselves shown, so that nothing about
    # a barely used block can be had by taking one figure from another.
    shown = {pk for pk, who in by_block.items() if len(who) >= SMALLEST}
    sprints = defaultdict(list)
    for block, student in SprintRun.objects.filter(block__in=shown, student_id__in=students).values_list(
            "block_id", "student_id"):
        sprints[block].append(student)

    rows = []
    for block in blocks:
        who = by_block.get(block.pk, set())
        if block.pk not in shown:
            rows.append({"title": block.title, "shown": False})
            continue
        mine = [scores[student, block.pk] for student in who]
        runs = sprints[block.pk]
        rows.append({
            "title": block.title, "shown": True, "students": len(who),
            "answered": sum(1 for _, b, _ in answers if b == block.pk),
            **{name: _mean([getattr(score, name) for score in mine]) for name in ("overall", "mastery", "coverage")},
            "sprints": len(runs) if len(set(runs)) >= SMALLEST else None,
        })

    daily = defaultdict(set)
    counted = [(student, at) for student, block, at in answers if block in shown]
    for student, at in counted:
        daily[timezone.localdate(at)].add(student)
    today = timezone.localdate(now)

    def active(days):
        """Students who answered in the last so many days, or None if too few to say."""
        found = set().union(set(), *(who for day, who in daily.items() if day > today - timedelta(days=days)))
        return len(found) if len(found) >= SMALLEST else None

    return {
        "as_at": today,
        "practised": len(practised),
        "score": round(sum(course_scores) / len(course_scores)),
        "spread": _spread(course_scores),
        "answered": len(counted),
        "week": active(7),
        "month": active(30),
        "blocks": rows,
        "drawing": records.drawing({
            "as_at": today.isoformat(),
            "days": {day.isoformat(): len(who) for day, who in daily.items()},
        }, *_student_shades([len(who) for who in daily.values()])),
        # The same in words. A day with only a few students does not say how few.
        "by_day": [(day, len(who) if len(who) >= SMALLEST else None) for day, who in sorted(daily.items(), reverse=True)],
        "sprint_runs": sum(row["sprints"] or 0 for row in rows if row["shown"]),
    }
