import time

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from courses import maths_outline as outline
from courses.blocks import add_block, order_by_week
from courses.models import Course
from drafting import start
from drafting.models import DraftJob


def build(user, modules, wait=lambda: time.sleep(5), say=print):
    """Make the course if it is not there, and queue drafting for each block that has no objectives.

    Nothing is published: the creator reviews each block first. Run again to add what is missing
    or to try again what failed. Returns the course and the number of blocks queued.
    """
    course, made = Course.objects.get_or_create(
        creator=user, title=outline.TITLE,
        defaults=dict(description=outline.DESCRIPTION, group_word=outline.GROUP_WORD, calculations=True,
                      calculation_kind=Course.CalculationKind.ALGEBRA))
    say(f"{'Made' if made else 'Found'} course {course.pk}: {course.title}")
    queued = 0
    for number, title, sections in outline.MODULES:
        if number not in modules:
            continue
        course.week_titles.setdefault(str(number), title)
        course.save(update_fields=["week_titles"])
        for block_title, address in sections:
            block = course.blocks.filter(week=number, title=block_title).first()
            if block and (block.objectives.exists() or DraftJob.active().filter(block=block).exists()):
                continue
            if not block:
                block = add_block(course, block_title)
                block.week = number
                block.save(update_fields=["week"])
                order_by_week(course)
            while DraftJob.active().filter(block__course__creator=user).count() >= start.MOST_AT_ONCE:
                wait()
            start.start(block, "url", address.encode())
            queued += 1
            say(f"Queued {block_title}")
    return course, queued


class Command(BaseCommand):
    help = "Make the A level Mathematics course for one account and draft its pilot modules from OpenStax."

    def add_arguments(self, parser):
        parser.add_argument("email", help="the account that will own the course")
        parser.add_argument("--module", type=int, action="append", choices=[m[0] for m in outline.MODULES],
                            help="only this module (repeat for more); the default is all of them")

    def handle(self, *args, **options):
        user = User.objects.filter(email__iexact=options["email"]).first()
        if user is None:
            raise CommandError("No such account.")
        modules = set(options["module"] or [m[0] for m in outline.MODULES])
        try:
            course, queued = build(user, modules, say=self.stdout.write)
        except start.CannotStart as error:
            raise CommandError(str(error)) from None
        self.stdout.write(f"{queued} block(s) queued for drafting. Course {course.pk} is not published.")
