"""What was invented, written down so that it can be removed exactly."""

from django.conf import settings
from django.db import models


class DemoCourse(models.Model):
    """A copy of a course filled with invented students."""

    course = models.OneToOneField("courses.Course", models.CASCADE, related_name="demo")
    source = models.ForeignKey("courses.Course", models.SET_NULL, null=True, related_name="demo_copies")
    # What was made, in figures, for the page.
    summary = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class DemoStudent(models.Model):
    demo = models.ForeignKey(DemoCourse, models.CASCADE, related_name="students")
    user = models.OneToOneField(settings.AUTH_USER_MODEL, models.CASCADE, related_name="+")
