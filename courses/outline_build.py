"""Make a course from an outline file (`courses/maths_outline.py`, `courses/physics_outline.py`).

An outline lists modules, each with its blocks in curriculum order. A block with an address is drafted from
it; one with none (`None`) is already there, or is written by hand, and only has its place kept.
"""

import time

from courses.blocks import add_block, order_by_week
from courses.models import Course
from drafting import start
from drafting.models import DraftJob


def build(user, outline, modules, wait=lambda: time.sleep(5), say=print):
    """Make the course if it is not there, and queue drafting for each block that has no objectives.

    Nothing is published: the creator reviews each block first. Run again to add what is missing
    or to try again what failed. Returns the course and the number of blocks queued.
    """
    course, made = Course.objects.get_or_create(
        creator=user, title=outline.TITLE,
        defaults=dict(description=outline.DESCRIPTION, group_word=outline.GROUP_WORD, calculations=True,
                      **outline.DEFAULTS))
    say(f"{'Made' if made else 'Found'} course {course.pk}: {course.title}")
    queued = 0
    for number, title, sections in outline.MODULES:
        if number not in modules:
            continue
        course.week_titles.setdefault(str(number), title)
        course.save(update_fields=["week_titles"])
        section_names = section_names_of(outline, number, [t for t, _ in sections])
        for block_title, address in sections:
            block = course.blocks.filter(week=number, title=block_title).first()
            if block and block.section != section_names[block_title] and section_names[block_title]:
                block.section = section_names[block_title]
                block.save(update_fields=["section"])
            if block and (block.objectives.exists() or DraftJob.active().filter(block=block).exists()):
                continue
            if address is None:
                continue
            if not block:
                block = add_block(course, block_title)
                block.week = number
                block.section = section_names[block_title]
                block.save(update_fields=["week", "section"])
            while DraftJob.active().filter(block__course__creator=user).count() >= start.MOST_AT_ONCE:
                wait()
            start.start(block, "url", address.encode())
            queued += 1
            say(f"Queued {block_title}")
        _in_outline_order(course, number, [t for t, _ in sections])
    return course, queued


def section_names_of(outline, number, titles):
    """Each block title's section in a module: the one that started at or before it, or "" before any."""
    starts = getattr(outline, "SECTIONS", {}).get(number, {})
    current, names = "", {}
    for title in titles:
        current = starts.get(title, current)
        names[title] = current
    return names


def _in_outline_order(course, number, titles):
    """Put the module's blocks in the outline's order; any the outline does not list stay after them."""
    blocks = list(course.blocks.filter(week=number))
    blocks.sort(key=lambda b: (titles.index(b.title) if b.title in titles else len(titles), b.position, b.pk))
    for position, block in enumerate(blocks, start=1):
        block.position = position
    course.blocks.bulk_update(blocks, ["position"])
    order_by_week(course)
