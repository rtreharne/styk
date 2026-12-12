"""What goes into a practice record, and how its activity calendar is laid out."""

from collections import Counter
from datetime import date, timedelta

from django.db.models import Count, Max
from django.utils import timezone

from practice import sprint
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
    # The place is as it stood when the record was made.
    for block in blocks:
        if block.pk in sprints:
            sprints[block.pk]["rank"] = sprint.place(student, block)
    return Record.objects.create(student=student, course=course, created_at=now, data={
        "name": student.name,
        "course": course.title,
        "creator": course.creator_name,
        "as_at": timezone.localdate(now).isoformat(),
        "half_life": course.half_life_days,
        # The course score pools every objective and answer. Records made before that say otherwise.
        "pooled": True,
        # A locked block is left out of the course score, as on the course page.
        "score": round(course_score([s for b, s in zip(blocks, scores) if not b.locked]) * 100),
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


def _shade(count, shades=SHADES):
    return sum(count >= least for least in shades)


def calendar(data, shades=SHADES):
    """The last weeks as columns, Monday first. Days after the record was made are None."""
    end = date.fromisoformat(data["as_at"])
    start = end - timedelta(days=end.weekday(), weeks=WEEKS - 1)
    weeks = []
    for week in range(WEEKS):
        column = []
        for weekday in range(7):
            day = start + timedelta(weeks=week, days=weekday)
            count = data["days"].get(day.isoformat(), 0)
            column.append(None if day > end else {"date": day, "count": count, "shade": _shade(count, shades)})
        weeks.append(column)
    return weeks


def sprint_best(block):
    """"1989 (5)": the best run and its place when the record was made, or a dash."""
    found = block.get("sprint")
    if not found:
        return "–"
    return f"{found['points']} ({found['rank']})" if found.get("rank") else str(found["points"])


def month_labels(weeks):
    """[(column, "Sep"), ...] where each month starts."""
    labels, month = [], None
    for column, week in enumerate(weeks):
        if week[0] and week[0]["date"].month != month:
            # Skip a month that only just shows at the left edge, which would collide with the next.
            if month is not None or week[0]["date"].day <= 14:
                labels.append((column, f"{week[0]['date']:%b}"))
            month = week[0]["date"].month
    return labels


# The online calendar, in the units of its drawing.
CELL, STEP, LEFT, TOP = 11, 13, 28, 14
LEGEND = ("0", "1–4", "5–9", "10–19", "20+")


def drawing(data, shades=SHADES, legend=LEGEND):
    """Where everything goes in the online calendar, laid out as the PDF is."""
    weeks = calendar(data, shades)
    foot = TOP + 7 * STEP + 6
    return {
        "width": LEFT + WEEKS * STEP + 22, "height": foot + CELL + 2, "cell": CELL,
        "days": [(LEFT + column * STEP, TOP + row * STEP, day)
                 for column, week in enumerate(weeks) for row, day in enumerate(week) if day],
        "months": [(LEFT + column * STEP, label) for column, label in month_labels(weeks)],
        "weekdays": [(TOP + row * STEP + CELL - 2, label) for row, label in ((0, "Mon"), (2, "Wed"), (4, "Fri"))],
        "foot": foot, "foot_text": foot + CELL - 2,
        "legend": [(LEFT + 106 + shade * 52, LEFT + 120 + shade * 52, shade, label)
                   for shade, label in enumerate(legend)],
        "legend_title": LEFT,
    }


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
