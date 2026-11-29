"""A student's way back through the questions they have answered in a block."""

from django.urls import reverse

from practice.models import Serving


def chain(student, block, current=None):
    """The links, oldest first, and the ones either side of `current`.

    The open question, if there is one, comes last. Without `current`, nothing is marked and
    there are no neighbours. Set-aside questions are not attempts, so they are left out.
    """
    mine = Serving.objects.filter(student=student, block=block, set_aside_at=None)
    answered = list(mine.exclude(submitted_at=None).order_by("submitted_at", "pk").values_list("pk", "correct"))
    still_open = list(mine.filter(submitted_at=None).values_list("pk", "correct"))
    links = [{
        "url": reverse("question", args=[pk]),
        "number": number,
        "state": "open" if correct is None else "right" if correct else "wrong",
        "current": current is not None and pk == current.pk,
    } for number, (pk, correct) in enumerate(answered + still_open, 1)]
    here = next((i for i, link in enumerate(links) if link["current"]), None)
    return {
        "links": links,
        "previous": links[here - 1] if here else None,
        "next": links[here + 1] if here is not None and here + 1 < len(links) else None,
    }
