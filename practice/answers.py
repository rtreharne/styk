"""Record what happens to an open question. The server alone decides correctness and eligibility."""

from django.conf import settings
from django.utils import timezone

from practice.models import Serving
from practice.numerical import answer as number


class BadAnswer(Exception):
    pass


def mark_ineligible(serving, reason):
    """One-way: only an open, still-eligible question changes, and the first reason stands."""
    if reason == Serving.Reason.LEFT and not settings.PAGE_AWAY_COUNTS:
        return
    Serving.objects.filter(pk=serving.pk, submitted_at=None, set_aside_at=None, ineligible="").update(
        ineligible=reason
    )


def submit(serving, positions, now=None):
    """`positions` are the places, as shown, of the chosen options."""
    try:
        positions = {int(p) for p in positions}
    except (TypeError, ValueError):
        raise BadAnswer("Choose from the options shown.") from None
    if not positions:
        raise BadAnswer("Choose an answer first.")
    if not positions <= set(range(len(serving.option_order))):
        raise BadAnswer("Choose from the options shown.")
    if serving.question.kind == "mcq" and len(positions) != 1:
        raise BadAnswer("Choose one answer.")
    chosen = sorted(serving.option_order[p] for p in positions)
    right = [i for i, o in enumerate(serving.question.options) if o["correct"]]
    # Exact match only: no partial credit. A second submission changes nothing.
    Serving.objects.filter(pk=serving.pk, submitted_at=None).update(
        chosen=chosen, correct=chosen == right, submitted_at=now or timezone.now()
    )


def submit_number(serving, text, power="", now=None):
    unit = serving.question.numeric["unit"]
    try:
        typed = number.read(text, power, unit)
    except number.Unreadable as problem:
        raise BadAnswer(str(problem)) from None
    shown = text.strip()[:number.MAX_CHARS]
    if power.strip():
        shown += f" × 10^{power.strip()[:5]}"
    Serving.objects.filter(pk=serving.pk, submitted_at=None).update(
        response=shown, chosen={"value": typed[0]},
        correct=number.is_right(typed, serving.question.numeric["answer"]), submitted_at=now or timezone.now(),
    )


def shown_options(serving):
    """Options in the order served. Correctness is included only after submission."""
    shown = []
    for position, index in enumerate(serving.option_order):
        option = {"position": position, "text": serving.question.options[index]["text"]}
        if serving.submitted_at:
            option["correct"] = serving.question.options[index]["correct"]
            option["chosen"] = index in serving.chosen
        shown.append(option)
    return shown
