from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Count, Sum

from llm import budget
from llm.models import LlmCall


class Command(BaseCommand):
    help = "Show this month's model spending against the total limit."

    def handle(self, *args, **options):
        spent = budget.spent_microusd()
        limit = budget.limit_microusd("total")
        self.stdout.write(f"This month: ${spent / 1e6:.4f} of ${limit / 1e6:.2f} "
                          f"(£{settings.LLM_MONTHLY_LIMITS_GBP['total']:.2f})")
        start = budget.month_start(budget.timezone.now())
        rows = (LlmCall.objects.filter(created_at__gte=start).values("task")
                .annotate(calls=Count("pk"), cost=Sum("cost_microusd")).order_by("task"))
        for row in rows:
            self.stdout.write(f"  {row['task']}: {row['calls']} calls, ${row['cost'] / 1e6:.4f}")
