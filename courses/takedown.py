"""Take a course off STYK after a report, or put it back."""

from django.utils import timezone

from courses.models import Course, new_share_token


def take_down(course, reason, now=None):
    """Unpublish and stop republishing. The share link is replaced, so the old one stays dead."""
    Course.objects.filter(pk=course.pk).update(
        published_at=None, taken_down_at=now or timezone.now(), takedown_reason=reason,
        share_token=new_share_token(),
    )


def lift(course):
    """Allow publishing again. The creator chooses whether to."""
    Course.objects.filter(pk=course.pk).update(taken_down_at=None, takedown_reason="")
