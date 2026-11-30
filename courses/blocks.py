"""Keeping a course's blocks in order."""

from django.db import transaction
from django.db.models import Max

from courses.models import Course

UNTITLED = "New block"


def _lock(course):
    Course.objects.select_for_update().get(pk=course.pk)


@transaction.atomic
def add_block(course, title):
    """An empty title waits for drafting to supply one."""
    _lock(course)
    last = course.blocks.aggregate(last=Max("position"))["last"] or 0
    return course.blocks.create(title=title or UNTITLED, untitled=not title, position=last + 1)


@transaction.atomic
def move_block(course, block, step):
    """Swap a block with its neighbour; step is -1 (up) or 1 (down)."""
    _lock(course)
    ordered = list(course.blocks.all())
    index = next(i for i, b in enumerate(ordered) if b.pk == block.pk)
    other = index + step
    if not 0 <= other < len(ordered):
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
