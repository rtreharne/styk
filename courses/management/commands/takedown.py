from django.core.management.base import BaseCommand, CommandError

from courses.models import Course
from courses.takedown import lift, take_down


class Command(BaseCommand):
    help = "Show, take down or restore a course. With neither option it only shows it."

    def add_arguments(self, parser):
        parser.add_argument("course", help="course number, or its share link")
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--reason", help="take it down; the creator sees these words")
        group.add_argument("--lift", action="store_true", help="allow publishing again")

    def handle(self, *args, **options):
        course = self._find(options["course"])
        if options["reason"] is not None:
            reason = options["reason"].strip()
            if not reason or len(reason) > 500:
                raise CommandError("Give a reason of up to 500 characters.")
            take_down(course, reason)
        elif options["lift"]:
            lift(course)
        course.refresh_from_db()
        state = ("taken down" if course.taken_down_at
                 else "published" if course.is_published else "not published")
        self.stdout.write(f"Course {course.pk}: {course.title}\n"
                          f"Creator: {course.creator.name} <{course.creator.email}>\n"
                          f"Students: {course.memberships.count()}\nState: {state}")
        if options["reason"] is not None:
            self.stdout.write("The creator sees the reason on their course page. No email is sent: write to them.")

    def _find(self, text):
        if text.isdecimal():
            course = Course.objects.filter(pk=text).first()
        else:
            course = Course.objects.filter(share_token=text.rstrip("/").rsplit("/", 1)[-1]).first()
        if course is None:
            raise CommandError("No such course.")
        return course
