import secrets

from django.conf import settings
from django.db import models


class Question(models.Model):
    """A question in a block's shared bank.

    Never changed once created: an edit retires it and adds a new one, so that an open or
    marked answer always refers to exactly what the student saw.
    """

    class Kind(models.TextChoices):
        MCQ = "mcq", "Choose one"
        MAQ = "maq", "Choose all that apply"
        WAQ = "waq", "Write your answer"
        NUM = "num", "Calculate"

    objective = models.ForeignKey("courses.Objective", models.CASCADE, related_name="questions")
    kind = models.CharField(max_length=3, choices=Kind)
    stem = models.TextField(max_length=6_000)
    # [{"text": str, "correct": bool}, ...] in the order written; shuffled when served.
    options = models.JSONField(default=list, blank=True)
    # Written questions only: {"core": [], "supporting": [], "misconceptions": [], "model_answer": ""}.
    # Never sent to a student before they submit.
    rubric = models.JSONField(null=True, blank=True)
    explanation = models.TextField(max_length=4_000, blank=True)
    # A graph shown with the stem, described as data (practice/figures) and drawn when the page is made.
    # An option may carry one too, under "figure". Never the answer: only what can be seen.
    figure = models.JSONField(null=True, blank=True)
    # Calculations only: one filled-in version of a template, with its options like an MCQ.
    # A wrong option may carry "why", the mistake that leads to it, shown after submission.
    template = models.ForeignKey("NumericalTemplate", models.CASCADE, null=True, blank=True,
                                 related_name="variants")
    created_at = models.DateTimeField(auto_now_add=True)
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["pk"]

    def save(self, *args, **kwargs):
        # A figure that cannot be drawn is never kept (the same rule as for maths that cannot be shown).
        update = kwargs.get("update_fields")
        if (update is None or {"figure", "options"} & set(update)) and (
                self.figure or self.has_option_figures):
            from practice import figures
            figures.check(self)
        super().save(*args, **kwargs)

    @property
    def has_option_figures(self):
        return any(o.get("figure") for o in self.options)

    @property
    def multiple(self):
        """Whether more than one option may be chosen. A calculation can be a choose-all-that-apply question."""
        if self.kind == self.Kind.MAQ:
            return True
        return self.kind == self.Kind.NUM and sum(1 for o in self.options if o.get("correct")) > 1

    @property
    def algebraic(self):
        return self.kind == self.Kind.NUM and bool(self.template_id) and self.template.data.get("engine") in ("algebra", "graph")

    @property
    def prompt(self):
        """The line above the options."""
        if self.algebraic:
            return "Choose all that apply" if self.multiple else "Choose one"
        return self.get_kind_display()

    @property
    def needs_calculator(self):
        """Algebra is worked on paper: the calculator is offered for numbers only."""
        return self.kind == self.Kind.NUM and not self.algebraic


class Serving(models.Model):
    """One question put to one student. Once submitted, it is an attempt."""

    class Reason(models.TextChoices):
        LEFT = "left", "you left the question"
        CLIPBOARD = "clipboard", "something was copied, cut, pasted or dropped"

    student = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="servings")
    block = models.ForeignKey("courses.Block", models.CASCADE, related_name="servings")
    # Removing an objective removes its attempts, so they drop out of the scores.
    objective = models.ForeignKey("courses.Objective", models.CASCADE, related_name="servings")
    question = models.ForeignKey(Question, models.CASCADE, related_name="servings")
    option_order = models.JSONField(default=list, blank=True)
    opened_at = models.DateTimeField()
    viewed_at = models.DateTimeField(null=True, blank=True)
    # Set once, never cleared. Blank means the answer can still raise coverage.
    ineligible = models.CharField(max_length=10, choices=Reason, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    chosen = models.JSONField(null=True, blank=True)
    correct = models.BooleanField(null=True, blank=True)
    # Written answers: the latest text, and the limits on live checking.
    response = models.TextField(blank=True, max_length=2_000)
    checks = models.PositiveSmallIntegerField(default=0)
    last_check_at = models.DateTimeField(null=True, blank=True)
    marking_failed = models.BooleanField(default=False)
    # Set when it could not be marked and the student moved on. Not an attempt.
    set_aside_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "block"],
                condition=models.Q(submitted_at=None, set_aside_at=None),
                name="one_open_question",
            )
        ]


class Grade(models.Model):
    """The judgement of one exact text on one open question."""

    serving = models.ForeignKey(Serving, models.CASCADE, related_name="grades")
    fingerprint = models.CharField(max_length=64)
    level = models.PositiveSmallIntegerField()
    aligned = models.BooleanField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["serving", "fingerprint"], name="one_grade_per_text")]


class Generation(models.Model):
    """At most one of each sort per objective, so concurrent students do not each pay for the same gap."""

    objective = models.ForeignKey("courses.Objective", models.CASCADE, related_name="generations")
    numerical = models.BooleanField(default=False)
    started_at = models.DateTimeField()
    failed_at = models.DateTimeField(null=True, blank=True)
    # In a row: calculations are tried again soon the first few times, and after an hour then.
    failures = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["objective", "numerical"], name="one_generation")]


class Progress(models.Model):
    """Which set of objectives a student last saw, to explain a score that changed."""

    student = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="+")
    block = models.ForeignKey("courses.Block", models.CASCADE, related_name="+")
    seen_version = models.PositiveIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "block"], name="one_progress")]


class Report(models.Model):
    """A student's concern about a question. The creator never sees who raised it."""

    class Reason(models.TextChoices):
        WRONG = "wrong", "The marked answer seems wrong"
        UNCLEAR = "unclear", "The question is unclear"
        OFF = "off", "It does not fit this course"

    question = models.ForeignKey(Question, models.CASCADE, related_name="reports")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="+")
    reason = models.CharField(max_length=10, choices=Reason)
    created_at = models.DateTimeField(auto_now_add=True)
    # Set when the creator has checked the question and kept it. The row stays, so the same
    # student cannot raise it again.
    dismissed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["question", "student"], name="one_report")]


class NumericalTemplate(models.Model):
    """A numerical question whose numbers code chooses. Checked before it is saved.

    Students see only its filled-in versions. Like a question, it is retired rather than changed.
    """

    objective = models.ForeignKey("courses.Objective", models.CASCADE, related_name="numerical_templates")
    # Stem, variables, derived values, constraints, formula, answer unit and kind, solution, mistakes.
    data = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["pk"]


class NumericalRun(models.Model):
    """The progress of one request to write templates for a block."""

    block = models.ForeignKey("courses.Block", models.CASCADE, related_name="numerical_runs")
    # Ids of the objectives still to write for.
    waiting = models.JSONField(default=list)
    kept = models.PositiveIntegerField(default=0)
    # Our own wording of each reason, with how often it applied.
    rejected = models.JSONField(default=dict)
    message = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    progressed_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-pk"]


def new_record_token():
    return secrets.token_urlsafe(12)


class Record(models.Model):
    """A student's practice record for a course, frozen when they made it.

    Anyone with the token can read it, so only the student makes one, and deleting it ends that.
    It keeps its own copy of everything it shows: later practice and edits do not change it.
    """

    student = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="records")
    course = models.ForeignKey("courses.Course", models.CASCADE, related_name="records")
    token = models.CharField(max_length=24, unique=True, default=new_record_token, editable=False)
    data = models.JSONField()
    created_at = models.DateTimeField()

    class Meta:
        ordering = ["-created_at", "-pk"]


class SprintRun(models.Model):
    """One timed run at questions already met in practice. It never touches scores."""

    student = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="sprints")
    block = models.ForeignKey("courses.Block", models.CASCADE, related_name="sprints")
    right = models.PositiveSmallIntegerField(default=0)
    points = models.PositiveIntegerField(default=0)
    wrong = models.PositiveSmallIntegerField(default=0)
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)


class SprintItem(models.Model):
    """One question within a run, with the time allowed for it."""

    run = models.ForeignKey(SprintRun, models.CASCADE, related_name="items")
    question = models.ForeignKey(Question, models.CASCADE, related_name="+")
    option_order = models.JSONField()
    seconds = models.PositiveSmallIntegerField()
    asked_at = models.DateTimeField()
    submitted_at = models.DateTimeField(null=True, blank=True)
    # Empty when the time ran out.
    chosen = models.JSONField(default=list, blank=True)
    correct = models.BooleanField(null=True, blank=True)
    timed_out = models.BooleanField(default=False)
    points = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(fields=["run"], condition=models.Q(submitted_at=None), name="one_open_sprint_item"),
            models.UniqueConstraint(fields=["run", "question"], name="asked_once_a_run"),
        ]


class SprintName(models.Model):
    """The three words a student appears under on scoreboards, in place of anything about them."""

    student = models.OneToOneField(settings.AUTH_USER_MODEL, models.CASCADE, related_name="sprint_name")
    name = models.CharField(max_length=60, unique=True)


class SprintStock(models.Model):
    """Writing under way to give a block enough questions for sprints. One at a time."""

    block = models.OneToOneField("courses.Block", models.CASCADE, related_name="+")
    target = models.PositiveSmallIntegerField()
    misses = models.PositiveSmallIntegerField(default=0)
    progressed_at = models.DateTimeField()
    # Set when it stopped short; not tried again for a while.
    failed_at = models.DateTimeField(null=True, blank=True)
