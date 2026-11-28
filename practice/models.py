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

    objective = models.ForeignKey("courses.Objective", models.CASCADE, related_name="questions")
    kind = models.CharField(max_length=3, choices=Kind)
    stem = models.TextField(max_length=6_000)
    # [{"text": str, "correct": bool}, ...] in the order written; shuffled when served.
    options = models.JSONField()
    explanation = models.TextField(max_length=4_000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["pk"]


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
    option_order = models.JSONField()
    opened_at = models.DateTimeField()
    viewed_at = models.DateTimeField(null=True, blank=True)
    # Set once, never cleared. Blank means the answer can still raise coverage.
    ineligible = models.CharField(max_length=10, choices=Reason, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    chosen = models.JSONField(null=True, blank=True)
    correct = models.BooleanField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "block"], condition=models.Q(submitted_at=None), name="one_open_question"
            )
        ]


class Generation(models.Model):
    """At most one per objective, so concurrent students do not each pay for the same gap."""

    objective = models.OneToOneField("courses.Objective", models.CASCADE, related_name="generation")
    started_at = models.DateTimeField()
    failed_at = models.DateTimeField(null=True, blank=True)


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

    class Meta:
        constraints = [models.UniqueConstraint(fields=["question", "student"], name="one_report")]
