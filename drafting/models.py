from datetime import timedelta

from django.db import models
from django.utils import timezone

# A job still unfinished after this long has been lost. Imported lectures wait in a long queue.
LOST_AFTER = timedelta(minutes=15)
IMPORT_LOST_AFTER = timedelta(minutes=60)
# The kind of an imported lecture's captions.
CAPTIONS = "caps"


class DraftJob(models.Model):
    """The progress of one upload. Never holds the file, its name or its text."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Waiting to start"
        RUNNING = "running", "Drafting"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"

    block = models.ForeignKey("courses.Block", models.CASCADE, related_name="jobs")
    kind = models.CharField(max_length=4)
    # The creator asked for the whole PDF to be sent, pictures included.
    send_pdf = models.BooleanField(default=False)
    # Publish the block if drafting succeeds, without the creator looking first.
    publish = models.BooleanField(default=False)
    status = models.CharField(max_length=7, choices=Status, default=Status.QUEUED)
    # Our own wording only, safe to show.
    message = models.TextField(blank=True)
    rights_confirmed_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    @classmethod
    def active(cls):
        """Unfinished and not given up for lost."""
        now = timezone.now()
        in_time = (models.Q(kind=CAPTIONS, created_at__gt=now - IMPORT_LOST_AFTER)
                   | ~models.Q(kind=CAPTIONS) & models.Q(created_at__gt=now - LOST_AFTER))
        return cls.objects.filter(in_time, status__in=[cls.Status.QUEUED, cls.Status.RUNNING])

    @property
    def is_active(self):
        unfinished = self.status in (self.Status.QUEUED, self.Status.RUNNING)
        allowed = IMPORT_LOST_AFTER if self.kind == CAPTIONS else LOST_AFTER
        return unfinished and timezone.now() - self.created_at < allowed

    @property
    def is_lost(self):
        return self.status in (self.Status.QUEUED, self.Status.RUNNING) and not self.is_active
