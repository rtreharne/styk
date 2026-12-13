import time

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from courses import maths_outline as outline
from courses import outline_build
from drafting import start


def build(user, modules, wait=lambda: time.sleep(5), say=print):
    """The A level Mathematics course: see `courses.outline_build.build`."""
    return outline_build.build(user, outline, modules, wait=wait, say=say)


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
