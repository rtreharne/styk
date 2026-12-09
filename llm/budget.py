"""The monthly spending limits. Money is reserved before a call and corrected after it."""

from dataclasses import dataclass
from datetime import timezone as tz

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Sum
from django.utils import timezone

from llm.models import LlmCall

# Any fixed number: it names the database lock that makes check-and-reserve one step.
_LOCK_KEY = 0x5354594B


class BudgetExceeded(Exception):
    def __init__(self, scope):
        super().__init__(scope)
        self.scope = scope


@dataclass(frozen=True)
class Payer:
    """Whose allowances a call counts against, besides the overall total."""

    course: object = None
    creator: object = None
    student: object = None


def payer_for(course, student):
    """Who pays for a student's practice. A creator previewing is not a student, so has no allowance."""
    return Payer(course=course, creator=course.creator, student=None if student.pk == course.creator_id else student)


def limit_microusd(scope):
    return int(settings.LLM_MONTHLY_LIMITS_GBP[scope] * settings.LLM_USD_PER_GBP * 1_000_000)


def month_start(now):
    return now.astimezone(tz.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def spent_microusd(now=None, **who):
    calls = LlmCall.objects.filter(created_at__gte=month_start(now or timezone.now()), **who)
    return calls.aggregate(total=Sum("cost_microusd"))["total"] or 0


def check(payer, amount, now=None):
    """Raise BudgetExceeded if spending `amount` more would pass any limit."""
    scopes = [("total", {})]
    for scope, who in (("course", payer.course), ("creator", payer.creator), ("student", payer.student)):
        if who is not None:
            scopes.append((scope, {scope: who}))
    for scope, who in scopes:
        if spent_microusd(now, **who) + amount > limit_microusd(scope):
            raise BudgetExceeded(scope)


@transaction.atomic
def reserve(payer, task, model, worst_case, now=None):
    # Without the lock, two calls could each see room for only one of them.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_LOCK_KEY])
    now = now or timezone.now()
    check(payer, worst_case, now)
    return LlmCall.objects.create(
        created_at=now, task=task, model=model, cost_microusd=worst_case,
        course=payer.course, creator=payer.creator, student=payer.student,
    )


def settle(call, cost, input_tokens, output_tokens, outcome):
    LlmCall.objects.filter(pk=call.pk).update(
        cost_microusd=cost, input_tokens=input_tokens, output_tokens=output_tokens,
        settled=True, outcome=outcome[:30],
    )
