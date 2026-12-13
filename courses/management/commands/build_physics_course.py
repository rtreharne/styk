import time
import types

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from courses import outline_build, outline_finish
from courses import physics_outline as outline
from drafting import start, uk_terms


def build(user, modules, wait=lambda: time.sleep(5), say=print, blocks=None):
    """The A level Physics course: see `courses.outline_build.build`.

    `blocks` limits drafting to the blocks with these titles; every block keeps its place in the order.
    """
    return outline_build.build(user, narrowed(blocks), modules, wait=wait, say=say)


def narrowed(titles):
    """The outline, or a copy of it that gives an address only to the blocks with these titles."""
    if titles is None:
        return outline
    wanted = set(titles)
    known = {b for _, _, blocks in outline.MODULES for b, _ in blocks}
    if wanted - known:
        raise CommandError("No such block in the outline: " + ", ".join(sorted(wanted - known)))
    copy = types.SimpleNamespace(**{k: v for k, v in vars(outline).items() if k.isupper()})
    copy.MODULES = [(n, t, [(b, a if b in wanted else None) for b, a in blocks]) for n, t, blocks in outline.MODULES]
    return copy


def blocks_of(course, modules):
    """The course's blocks that the outline drafts from an address, in the modules asked for."""
    titles = {(number, title) for number, _, blocks in outline.MODULES if number in modules
              for title, address in blocks if address}
    return [b for b in course.blocks.all() if (b.week, b.title) in titles]


class Command(BaseCommand):
    help = "Make the A level Physics course for one account and draft the blocks of the outline from OpenStax."

    def add_arguments(self, parser):
        parser.add_argument("email", help="the account that owns the course")
        parser.add_argument("--module", type=int, action="append", choices=[m[0] for m in outline.MODULES],
                            help="only this module (repeat for more); the default is all of them")
        parser.add_argument("--block", action="append",
                            help="only the block with this title (repeat for more)")
        parser.add_argument("--questions", action="store_true",
                            help="then wait for the drafts and write each block's worked questions")
        parser.add_argument("--publish", action="store_true",
                            help="as --questions, then publish the blocks that pass the checks "
                                 "(no review by a person first)")

    def handle(self, *args, **options):
        user = User.objects.filter(email__iexact=options["email"]).first()
        if user is None:
            raise CommandError("No such account.")
        modules = set(options["module"] or [m[0] for m in outline.MODULES])
        try:
            course, queued = build(user, modules, say=self.stdout.write, blocks=options["block"])
        except start.CannotStart as error:
            raise CommandError(str(error)) from None
        self.stdout.write(f"{queued} block(s) queued for drafting.")
        if options["questions"] or options["publish"]:
            blocks = blocks_of(course, modules)
            if options["block"]:
                blocks = [b for b in blocks if b.title in set(options["block"])]
            digest = outline_finish.finish(course, blocks, publish=options["publish"], say=self.stdout.write,
                                           subject=uk_terms.PHYSICS)
            self.stdout.write("\nDIGEST\n" + "\n".join(digest))
