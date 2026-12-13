import time

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from courses import outline_build
from courses import physics_outline as outline
from drafting import start


def build(user, modules, wait=lambda: time.sleep(5), say=print):
    """The A level Physics course: see `courses.outline_build.build`."""
    return outline_build.build(user, outline, modules, wait=wait, say=say)


class Command(BaseCommand):
    help = "Make the A level Physics course for one account and draft the blocks of the outline from OpenStax."

    def add_arguments(self, parser):
        parser.add_argument("email", help="the account that owns the course")
        parser.add_argument("--module", type=int, action="append", choices=[m[0] for m in outline.MODULES],
                            help="only this module (repeat for more); the default is all of them")
        parser.add_argument("--block", action="append",
                            help="only the block with this title (repeat for more)")

    def handle(self, *args, **options):
        user = User.objects.filter(email__iexact=options["email"]).first()
        if user is None:
            raise CommandError("No such account.")
        modules = set(options["module"] or [m[0] for m in outline.MODULES])
        if options["block"]:
            # Block by block: narrow the outline to the titles asked for, keeping every place.
            wanted = set(options["block"])
            outline.MODULES = [(n, t, [(b, a if b in wanted else None) for b, a in blocks])
                               for n, t, blocks in outline.MODULES]
            known = {b for _, _, blocks in outline.MODULES for b, a in blocks}
            if wanted - known:
                raise CommandError("No such block in the outline: " + ", ".join(sorted(wanted - known)))
        try:
            course, queued = build(user, modules, say=self.stdout.write)
        except start.CannotStart as error:
            raise CommandError(str(error)) from None
        self.stdout.write(f"{queued} block(s) queued for drafting. Course {course.pk} is not published.")
