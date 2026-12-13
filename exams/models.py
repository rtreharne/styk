"""Paper exams. Their questions are kept apart from the practice bank, so students never practise them."""

from datetime import timedelta

from django.db import models
from django.utils import timezone

from practice.figures import check as check_figures

# The most an answer sheet holds.
MOST_QUESTIONS = 60
# No progress for this long means the writing has been lost.
STALLED_AFTER = timedelta(minutes=5)


class Exam(models.Model):
    class Status(models.TextChoices):
        WRITING = "writing", "Writing questions"
        REVIEW = "review", "Ready for you to check"
        FINAL = "final", "Final"

    course = models.ForeignKey("courses.Course", models.CASCADE, related_name="exams")
    title = models.CharField(max_length=120)
    wanted = models.PositiveSmallIntegerField()
    block_ids = models.JSONField(default=list)
    status = models.CharField(max_length=7, choices=Status, default=Status.WRITING)
    # Our own wording only, safe to show.
    message = models.TextField(blank=True)
    # {objective id: times asked}, so that one which yields nothing is not asked for ever.
    tries = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    progressed_at = models.DateTimeField(default=timezone.now)
    finalised_at = models.DateTimeField(null=True, blank=True)
    # The matching design in Print Scan Grade. Set only while the exam is final.
    sheet_slug = models.CharField(max_length=64, blank=True)
    workspace_url = models.URLField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return self.title

    @property
    def is_stalled(self):
        return self.status == self.Status.WRITING and timezone.now() - self.progressed_at > STALLED_AFTER


class ExamQuestion(models.Model):
    class Kind(models.TextChoices):
        MCQ = "mcq", "Choose one"
        MAQ = "maq", "Choose all that apply"

    exam = models.ForeignKey(Exam, models.CASCADE, related_name="questions")
    # A paper stays as it was if the objective is later removed.
    objective = models.ForeignKey("courses.Objective", models.SET_NULL, null=True, related_name="+")
    # The number on the paper, fixed when the exam is made final.
    position = models.PositiveSmallIntegerField(default=0)
    kind = models.CharField(max_length=3, choices=Kind)
    stem = models.TextField(max_length=6_000)
    # [{"text": str, "correct": bool, optionally "figure": {...}}, ...] in the order printed.
    options = models.JSONField()
    explanation = models.TextField(max_length=4_000, blank=True)
    # A graph for the stem, described as data (`practice.figures`); an option may carry its own under "figure".
    figure = models.JSONField(null=True, blank=True)
    # Drawn from a worked-question template with fresh numbers: it can be replaced or removed, never edited.
    drawn = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "pk"]

    @property
    def uid(self):
        """Keeps the ids in a page's figures apart."""
        return f"x{self.pk}"

    def save(self, *args, **kwargs):
        # A figure that cannot be drawn is never kept.
        check_figures(self)
        super().save(*args, **kwargs)
