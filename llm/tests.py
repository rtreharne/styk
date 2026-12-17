from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

import anthropic
import httpx2 as httpx
from django.test import TestCase, override_settings
from django.utils import timezone as djtz
from pydantic import BaseModel

from accounts.models import User
from courses.models import Course
from llm import budget, client, pricing
from llm.models import LlmCall

NOW = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
# £1 = $1 keeps the arithmetic readable: a £10 limit is 10,000,000 millionths.
LIMITS = {"total": 10, "course": 2, "creator": 2, "student": 0.25}


class Answer(BaseModel):
    word: str


def reply(stop="end_turn", text='{"word": "yes"}', input_tokens=1000, output_tokens=200):
    return SimpleNamespace(
        stop_reason=stop,
        content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens,
                              cache_creation_input_tokens=0, cache_read_input_tokens=None),
    )


@override_settings(LLM_MONTHLY_LIMITS_GBP=LIMITS, LLM_USD_PER_GBP=1.0,
                   LLM_MODELS={"draft": "claude-haiku-5-5"})
class BudgetTestCase(TestCase):
    def setUp(self):
        make = lambda e: User.objects.create_user(e, age_confirmed_at=djtz.now())
        self.creator, self.student = make("c@example.org"), make("s@example.org")
        self.course = Course.objects.create(creator=self.creator, title="A")
        self.other = Course.objects.create(creator=self.creator, title="B")

    def spend(self, amount, when=NOW, **who):
        return LlmCall.objects.create(created_at=when, task="draft", model="m", cost_microusd=amount, **who)

    def assert_blocked(self, scope, payer, amount=1, now=NOW):
        with self.assertRaises(budget.BudgetExceeded) as caught:
            budget.reserve(payer, "draft", "claude-haiku-5-5", amount, now)
        self.assertEqual(caught.exception.scope, scope)


class LimitTests(BudgetTestCase):
    def test_agreed_limits_are_the_configured_ones(self):
        from config import settings as real
        # Course and creator are raised for a while: see `config.settings`.
        self.assertEqual(real.LLM_MONTHLY_LIMITS_GBP, {**LIMITS, "course": 5, "creator": 5})

    def test_up_to_the_limit_is_allowed_and_no_further(self):
        payer = budget.Payer(course=self.course, creator=self.creator)
        budget.reserve(payer, "draft", "claude-haiku-5-5", 2_000_000, NOW)
        self.assert_blocked("course", payer)

    def test_total(self):
        self.spend(10_000_000)
        self.assert_blocked("total", budget.Payer())

    def test_one_creator_cannot_pass_their_limit_across_courses(self):
        self.spend(1_200_000, course=self.course, creator=self.creator)
        payer = budget.Payer(course=self.other, creator=self.creator)
        budget.reserve(payer, "draft", "claude-haiku-5-5", 800_000, NOW)
        self.assert_blocked("creator", payer)

    def test_student(self):
        self.spend(250_000, student=self.student)
        self.assert_blocked("student", budget.Payer(student=self.student))

    def test_a_new_month_starts_afresh(self):
        self.spend(10_000_000, when=datetime(2026, 10, 31, 23, 59, tzinfo=timezone.utc))
        budget.reserve(budget.Payer(), "draft", "claude-haiku-5-5", 1, NOW)

    def test_deleting_the_course_or_account_does_not_give_the_money_back(self):
        self.spend(10_000_000, course=self.course, creator=self.creator)
        self.course.delete()
        self.creator.delete()
        self.assert_blocked("total", budget.Payer())

    def test_price(self):
        self.assertEqual(pricing.cost_microusd("claude-haiku-5-5", 20_000, 14_000), 9_000)
        self.assertEqual(pricing.cost_microusd("claude-haiku-5-5", 200_000, 1000), 102_500)
        with self.assertRaises(KeyError):
            pricing.cost_microusd("some-other-model", 1, 1)


class AskTests(BudgetTestCase):
    def ask(self, response=None, error=None):
        fake = mock.Mock()
        fake.messages.create.side_effect = error
        fake.messages.create.return_value = response
        with mock.patch.object(client, "_client", return_value=fake):
            try:
                return client.ask("draft", system="s", user="u", schema=Answer, max_tokens=1000,
                                  payer=budget.Payer(course=self.course, creator=self.creator))
            finally:
                self.create = fake.messages.create

    def test_success_records_the_real_cost(self):
        self.assertEqual(self.ask(reply()).word, "yes")
        call = LlmCall.objects.get()
        self.assertEqual((call.cost_microusd, call.input_tokens, call.output_tokens), (200, 1000, 200))
        self.assertTrue(call.settled)
        sent = self.create.call_args.kwargs
        self.assertEqual((sent["model"], sent["output_config"]["effort"]), ("claude-haiku-5-5", "low"))

    def test_nothing_is_sent_once_the_limit_is_reached(self):
        self.spend(2_000_000, when=djtz.now(), course=self.course)
        with self.assertRaises(budget.BudgetExceeded):
            self.ask(reply())
        self.create.assert_not_called()

    def test_refusal_and_cut_off_replies_are_still_charged(self):
        with self.assertRaises(client.Refused):
            self.ask(reply(stop="refusal", text=""))
        with self.assertRaises(client.ModelError):
            self.ask(reply(stop="max_tokens", text='{"wo'))
        with self.assertRaises(client.ModelError):
            self.ask(reply(text='{"other": 1}'))
        self.assertEqual(list(LlmCall.objects.values_list("cost_microusd", "settled")), [(200, True)] * 3)

    def test_a_rejected_request_costs_nothing_but_a_lost_one_is_assumed_billed(self):
        request = httpx.Request("POST", "https://api.anthropic.com")
        rejected = anthropic.BadRequestError("no", response=httpx.Response(400, request=request), body=None)
        with self.assertRaises(client.Unavailable):
            self.ask(error=rejected)
        self.assertEqual(LlmCall.objects.get().cost_microusd, 0)
        LlmCall.objects.all().delete()
        with self.assertRaises(client.Unavailable):
            self.ask(error=anthropic.APITimeoutError(request=request))
        call = LlmCall.objects.get()
        self.assertGreater(call.cost_microusd, 0)
        self.assertFalse(call.settled)
