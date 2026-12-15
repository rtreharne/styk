"""Keeping a course's blocks in order."""

from itertools import groupby

from django.db import transaction
from django.db.models import Max

from courses.models import Course

UNTITLED = "New block"


def _lock(course):
    Course.objects.select_for_update().get(pk=course.pk)


def week_name(course, number):
    """A group's name, in the creator's word for a group: "Week 3: Enzymes", "Topic 2"."""
    if number is None:
        return f"Not in a {course.group_word_lower}"
    title = course.week_titles.get(str(number), "")
    return f"{course.group_word} {number}: {title}" if title else f"{course.group_word} {number}"


def by_week(course, blocks):
    """Blocks, already in order, as the groups the course pages show.

    Each group also lists its sections: runs of blocks with the same section name (`order_by_week` keeps
    them together). Blocks with no section make a run of their own, with an empty name.
    """
    weeks = []
    for week, group in groupby(blocks, key=lambda block: block.week):
        group = list(group)
        sections = [{"name": name, "blocks": list(run)} for name, run in groupby(group, key=lambda b: b.section)]
        weeks.append({"number": week, "title": course.week_titles.get(str(week), ""),
                      "name": week_name(course, week), "blocks": group, "sections": sections})
    return weeks


@transaction.atomic
def order_by_week(course):
    """Keep each week's blocks together, in week order, with those in no week last, and within a week
    keep each section together, the sections in the order of their first blocks.

    Every list of blocks is ordered by position, so this is all that grouping them needs.
    """
    _lock(course)
    blocks = list(course.blocks.all())
    first = {}
    for b in blocks:
        key = (b.week, b.section)
        first[key] = min(first.get(key, b.position), b.position)
    ordered = sorted(blocks, key=lambda b: (b.week is None, b.week or 0, first[(b.week, b.section)], b.position, b.pk))
    for position, item in enumerate(ordered, start=1):
        item.position = position
    course.blocks.bulk_update(ordered, ["position"])


@transaction.atomic
def add_block(course, title):
    """An empty title waits for drafting to supply one."""
    _lock(course)
    last = course.blocks.aggregate(last=Max("position"))["last"] or 0
    return course.blocks.create(title=title or UNTITLED, untitled=not title, position=last + 1)


@transaction.atomic
def move_block(course, block, step):
    """Swap a block with its neighbour in the same week and section; step is -1 (up) or 1 (down)."""
    _lock(course)
    ordered = list(course.blocks.all())
    index = next(i for i, b in enumerate(ordered) if b.pk == block.pk)
    other = index + step
    if (not 0 <= other < len(ordered) or ordered[other].week != ordered[index].week
            or ordered[other].section != ordered[index].section):
        return
    ordered[index], ordered[other] = ordered[other], ordered[index]
    for position, item in enumerate(ordered, start=1):
        item.position = position
    course.blocks.bulk_update(ordered, ["position"])


@transaction.atomic
def move_objective(block, objective, step):
    """Swap an objective with its neighbour. Only the order changes: questions and scores stand."""
    _lock(block.course)
    ordered = list(block.objectives.all())
    index = next(i for i, o in enumerate(ordered) if o.pk == objective.pk)
    other = index + step
    if not 0 <= other < len(ordered):
        return
    ordered[index], ordered[other] = ordered[other], ordered[index]
    for position, item in enumerate(ordered, start=1):
        item.position = position
    block.objectives.bulk_update(ordered, ["position"])
