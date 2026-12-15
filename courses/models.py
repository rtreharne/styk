import secrets

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

LICENCE_NAME = "CC BY-NC-SA 4.0"
LICENCE_URL = "https://creativecommons.org/licenses/by-nc-sa/4.0/"
OPEN_LICENCE, CLOSED_LICENCE = "CC-BY-NC-SA-4.0", "ARR"
LICENCES = [(OPEN_LICENCE, f"Open: {LICENCE_NAME} (others may copy and adapt it, with credit)"),
            (CLOSED_LICENCE, "Not openly licensed: all rights reserved")]
# Below this size a group's numbers could point to individuals.
SMALLEST_REPORTED_GROUP = 5


def new_share_token():
    return secrets.token_urlsafe(16)


# How often a written question is asked. It starts at 2 so that two never come in a row.
WRITTEN_EVERY = [(2, "Every other question")] + [(n, f"1 in {n} questions") for n in (3, 4, 5, 6, 8, 10)]


class Course(models.Model):
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="courses")
    title = models.CharField(max_length=200)
    description = models.TextField(max_length=1000, blank=True)
    # Open unless the creator says otherwise, which they can do only while it is unpublished.
    licence = models.CharField(max_length=20, choices=LICENCES, default=OPEN_LICENCE)
    # A title for each group that has one, keyed by the group's number as text. (Groups are
    # stored as Block.week, from when they were always weeks.)
    week_titles = models.JSONField(default=dict, blank=True)
    # What the creator calls a group of blocks: "Week", "Topic", "Unit" and so on.
    group_word = models.CharField(max_length=20, default="Group")
    # Set by whoever runs STYK, for the A level Physics course: drafting then uses UK terms and level.
    a_level_physics = models.BooleanField(default=False, editable=False)
    published_at = models.DateTimeField(null=True, blank=True)
    # Set by whoever runs STYK, after a report. The creator cannot publish while it is set.
    taken_down_at = models.DateTimeField(null=True, blank=True, editable=False)
    # Shown to the creator.
    takedown_reason = models.CharField(max_length=500, blank=True, editable=False)
    # Days for coverage to halve. Empty turns fading off.
    half_life_days = models.PositiveSmallIntegerField(
        null=True, blank=True, default=14,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
    )
    written_answers = models.BooleanField(default=True)
    written_every = models.PositiveSmallIntegerField(choices=WRITTEN_EVERY, default=3)
    # Whether objectives with something to calculate also ask for numerical answers.
    calculations = models.BooleanField(default=False)

    class CalculationKind(models.TextChoices):
        NUMERICAL = "numerical", "Numerical (quantities with units, as in physics)"
        ALGEBRA = "algebra", "Algebra (expressions, as in A level Mathematics)"

    # What the calculations are, which decides who writes them and what they are called to students.
    calculation_kind = models.CharField(max_length=10, choices=CalculationKind, default=CalculationKind.NUMERICAL)
    # How many right answers of each sort an objective asks for, unless it says otherwise.
    conceptual_needed = models.PositiveSmallIntegerField(default=1, validators=[MaxValueValidator(5)])
    numerical_needed = models.PositiveSmallIntegerField(default=1, validators=[MaxValueValidator(5)])
    share_token = models.CharField(max_length=32, unique=True, default=new_share_token)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return self.title

    @property
    def is_published(self):
        return self.published_at is not None

    @property
    def numerical_word(self):
        """What the calculations are called."""
        return "worked" if self.calculation_kind == self.CalculationKind.ALGEBRA else "numerical"

    @property
    def group_word_lower(self):
        return self.group_word.lower()

    @property
    def is_open(self):
        return self.licence == OPEN_LICENCE

    @property
    def licence_name(self):
        return LICENCE_NAME if self.is_open else "All rights reserved"

    @property
    def licence_url(self):
        return LICENCE_URL if self.is_open else ""

    @property
    def rights_wording(self):
        """What the creator confirms about material they put in."""
        start = "I have the right to use this material and to share what is made from it "
        return start + (f"openly under {LICENCE_NAME}" if self.is_open else "with the students of this course")

    @property
    def publish_wording(self):
        if self.is_open:
            return f"I have the right to share this course, and I publish it under {LICENCE_NAME}"
        return "I have the right to share this course with its students. It is not openly licensed"

    @property
    def creator_name(self):
        # Never fall back to the email address: students see this.
        return self.creator.name or "A STYK creator"

    def replace_share_link(self):
        self.share_token = new_share_token()
        self.save(update_fields=["share_token"])

    def students(self):
        """The memberships of real students. The creator's own preview is never one of them.

        Every count, total and scoreboard of the cohort goes through this, so that a creator
        previewing cannot add to a small group and so uncover its members.
        """
        return self.memberships.filter(preview=False)

    def student_count_label(self):
        """A count only, never names; small groups are not counted exactly."""
        count = self.students().count()
        if count == 0:
            return "No students yet"
        if count < SMALLEST_REPORTED_GROUP:
            return f"Fewer than {SMALLEST_REPORTED_GROUP} students"
        return f"{count} students"


class Block(models.Model):
    course = models.ForeignKey(Course, models.CASCADE, related_name="blocks")
    title = models.CharField(max_length=200)
    # Left for drafting to name. Cleared once it is named, by drafting or the creator.
    untitled = models.BooleanField(default=False)
    # Blocks of the same week sit together. Positions are kept in week order (courses/blocks.py).
    week = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(60)])
    # Blocks of one week with the same section name are shown together under it (courses/blocks.py).
    section = models.CharField(max_length=80, blank=True)
    position = models.PositiveIntegerField()
    # Set by the creator after reviewing the objectives; students see them only then.
    published_at = models.DateTimeField(null=True, blank=True)
    # Locked by the creator: students still see it, but cannot practise it, and it leaves their
    # course score until it is unlocked (courses/views_lock.py).
    locked = models.BooleanField(default=False)
    # None follows the course; True or False wins over it.
    written_answers = models.BooleanField(null=True, blank=True)
    # Raised when objectives are added or removed, which changes students' scores.
    objectives_version = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]

    @property
    def written_on(self):
        return self.course.written_answers if self.written_answers is None else self.written_answers

    def objectives_changed(self):
        Block.objects.filter(pk=self.pk).update(objectives_version=models.F("objectives_version") + 1)

    def __str__(self):
        return self.title


class Objective(models.Model):
    """What a student should be able to do after a block, with notes in new words."""

    block = models.ForeignKey(Block, models.CASCADE, related_name="objectives")
    text = models.CharField(max_length=500)
    # Markdown paragraphs and fenced code. Questions will be written from these.
    notes = models.TextField(max_length=20_000)
    position = models.PositiveIntegerField()
    # Right answers needed, where the creator differs from the course. None follows it.
    conceptual_needed = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(5)])
    numerical_needed = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(5)])
    # Set when writing found nothing to calculate. Cleared when the text or notes change.
    no_calculation = models.BooleanField(default=False)
    # Where a recorded lecture teaches this: a link that opens it at that moment, and the time.
    watch_url = models.CharField(max_length=300, blank=True)
    watch_label = models.CharField(max_length=30, blank=True)

    @property
    def watch_embed_url(self):
        """The same moment in Panopto's own player, for showing inside a page."""
        if not self.watch_url:
            return ""
        return self.watch_url.replace("/Pages/Viewer.aspx?", "/Pages/Embed.aspx?") + "&autoplay=true&offerviewer=true"

    class Meta:
        ordering = ["position", "pk"]

    def __str__(self):
        return self.text


class Membership(models.Model):
    """A student who joined a course by its link."""

    course = models.ForeignKey(Course, models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="memberships")
    joined_at = models.DateTimeField(auto_now_add=True)
    # The creator looking at their own course as a student. It is not a student: see Course.students.
    preview = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["course", "user"], name="one_membership")]
