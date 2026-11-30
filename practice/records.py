"""What goes into a practice record, and how its activity calendar is laid out."""

from collections import Counter
from datetime import date, timedelta

from django.db.models import Count, Max
from django.utils import timezone

from practice.models import Record, Serving, SprintRun
from practice.scoring import block_score, course_score

WEEKS = 26
MOST_PER_COURSE = 5
# The fewest answers in a day for each shade after "none".
SHADES = (1, 5, 10, 20)


def _answered(student, blocks):
    return Serving.objects.filter(student=student, block__in=blocks, submitted_at__isnull=False)


def published_blocks(course):
    blocks = list(course.blocks.exclude(published_at=None).prefetch_related("objectives"))
    for block in blocks:
        block.course = course
    return blocks


def has_answers(student, course):
    return _answered(student, published_blocks(course)).exists()


def make(student, course, now=None):
    """Freeze the student's figures as they stand."""
    now = now or timezone.now()
    blocks = published_blocks(course)
    scores = [block_score(student, block, now) for block in blocks]
    answered = list(_answered(student, blocks).values_list("block_id", "submitted_at"))
    per_block = Counter(block for block, _ in answered)
    days = Counter(timezone.localdate(at) for _, at in answered)
    # Never the three words: the record carries a real name, and would give away who they are.
    sprints = {
        row["block"]: {"runs": row["runs"], "points": row["points"], "right": row["right"]}
        for row in SprintRun.objects.filter(student=student, block__in=blocks).values("block")
        .annotate(runs=Count("pk"), points=Max("points"), right=Max("right"))
    }
    return Record.objects.create(student=student, course=course, created_at=now, data={
        "name": student.name,
        "course": course.title,
        "creator": course.creator_name,
        "as_at": timezone.localdate(now).isoformat(),
        "half_life": course.half_life_days,
        "score": round(course_score(scores) * 100),
        "blocks": [
            {"title": block.title, "answered": per_block[block.pk], "sprint": sprints.get(block.pk),
             **score.percents}
            for block, score in zip(blocks, scores)
        ],
        "answered": len(answered),
        "sprints": sum(s["runs"] for s in sprints.values()),
        "sprint_best": max((s["points"] for s in sprints.values()), default=0),
        "days": {day.isoformat(): count for day, count in sorted(days.items())},
    })


def _shade(count):
    return sum(count >= least for least in SHADES)


def calendar(data):
    """The last weeks as columns, Monday first. Days after the record was made are None."""
    end = date.fromisoformat(data["as_at"])
    start = end - timedelta(days=end.weekday(), weeks=WEEKS - 1)
    weeks = []
    for week in range(WEEKS):
        column = []
        for weekday in range(7):
            day = start + timedelta(weeks=week, days=weekday)
            count = data["days"].get(day.isoformat(), 0)
            column.append(None if day > end else {"date": day, "count": count, "shade": _shade(count)})
        weeks.append(column)
    return weeks


def summary(data):
    days = [date.fromisoformat(day) for day in data["days"]]
    return {
        "active_days": len(days),
        "first": min(days, default=None),
        "latest": max(days, default=None),
        "as_at": date.fromisoformat(data["as_at"]),
        # Newest first, for the table that says in words what the calendar shows.
        "by_day": [(day, data["days"][day.isoformat()]) for day in sorted(days, reverse=True)],
    }
