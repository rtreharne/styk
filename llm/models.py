from django.conf import settings
from django.db import models


class LlmCall(models.Model):
    """One model call and what it cost. Holds no prompt or response text.

    The links are cleared, not cascaded, when a user or course is deleted: the money was
    still spent, so it must still count against the monthly total.
    """

    created_at = models.DateTimeField(db_index=True)
    task = models.CharField(max_length=30)
    model = models.CharField(max_length=60)
    course = models.ForeignKey("courses.Course", models.SET_NULL, null=True, related_name="+")
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, models.SET_NULL, null=True, related_name="+")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, models.SET_NULL, null=True, related_name="+")
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    # Millionths of a US dollar. Starts as the worst case and is lowered when usage is known.
    cost_microusd = models.PositiveBigIntegerField()
    settled = models.BooleanField(default=False)
    outcome = models.CharField(max_length=30, blank=True)
