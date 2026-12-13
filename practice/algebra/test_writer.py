"""The algebra writer, with the model mocked: what it keeps, what it rejects, and the bank."""

import copy
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from accounts.models import User
from courses.blocks import add_block
from courses.models import Course, Objective
from llm import client
from practice.algebra import writer
from practice.algebra.test_template import DERIVATIVE, EQUIVALENT, EXPAND
from practice.models import NumericalTemplate, Question
from practice.numerical import bank


def as_template(data):
    keep = {k: v for k, v in data.items() if k != "engine"}
    return writer.Template(**keep)


def batch(*datas):
    return writer.Batch(templates=[as_template(d) for d in datas])


def answering(batch_, picks):
    """A fake `client.ask`: the batch for writing, and for the second reading whatever `picks` says."""

    def ask(task, **kwargs):
        if task == "questions":
            return batch_
        return picks(kwargs["user"])

    return ask


class WriterTests(SimpleTestCase):
    payer = None

    def picks_key(self, data):
        """A second reading that always picks the right options, found by asking the engine itself."""
        from practice.algebra import template

        keys = {}
        # The writer renames parameters before it draws, which changes what is drawn.
        for version in template.versions_of(template.tidy_parameters(data)):
            keys[version["question"]] = version

        def picks(user):
            if "<wrong_options>" in user:
                return writer.Matched(working="", unconvincing=[])
            question = user.split("<question>\n")[1].split("\n\n")[0]
            version = keys[question]
            import random
            import string

            order = list(version["options"])
            random.Random(version["question"]).shuffle(order)
            letters = string.ascii_uppercase[: len(order)]
            return writer.Chosen(working="", letters=[l for l, o in zip(letters, order) if o["correct"]])

        return picks

    def run_writer(self, datas, picks, existing=()):
        with mock.patch.object(client, "ask", side_effect=answering(batch(*datas), picks)):
            return writer.write("Expand brackets", "Notes about brackets.", list(existing), self.payer)

    def test_a_good_template_is_kept_with_its_engine_marked(self):
        passed, rejected = self.run_writer([EXPAND], self.picks_key(EXPAND))
        self.assertEqual(rejected, [])
        self.assertEqual(len(passed), 1)
        self.assertEqual(passed[0]["engine"], "algebra")
        self.assertEqual(passed[0]["relation"], "expand")

    def test_a_maq_template_is_read_as_a_maq(self):
        passed, rejected = self.run_writer([EQUIVALENT], self.picks_key(EQUIVALENT))
        self.assertEqual((len(passed), rejected), (1, []))

    def test_a_second_reading_that_disagrees_rejects_it(self):
        passed, rejected = self.run_writer([EXPAND], lambda user: writer.Chosen(working="", letters=["Z"]))
        self.assertEqual(passed, [])
        self.assertEqual(rejected, ["a second reading chose a different answer"])

    def test_a_template_whose_own_answer_is_wrong_never_reaches_the_second_reading(self):
        wrong = copy.deepcopy(DERIVATIVE)
        for slot in wrong["slots"]:
            if slot["name"] == "answer":
                slot["expression"] = "3*a*x^2 - b*cos(x)"
        asked = []
        passed, rejected = self.run_writer([wrong], lambda user: asked.append(user))
        self.assertEqual(passed, [])
        self.assertEqual(len(rejected), 1)
        self.assertEqual(asked, [])

    def test_a_repeat_of_what_is_held_is_rejected(self):
        first, _ = self.run_writer([EXPAND], self.picks_key(EXPAND))
        again = copy.deepcopy(EXPAND)
        again["stem"] = "Multiply out [[given]] completely."
        passed, rejected = self.run_writer([again], self.picks_key(again), existing=first)
        self.assertEqual(passed, [])
        self.assertEqual(rejected, ["asks the same as another"])

    def test_the_second_reading_is_not_shown_which_option_is_right(self):
        seen = []

        def picks(user):
            if "<wrong_options>" not in user:
                seen.append(user)
            return self.picks_key(EXPAND)(user)

        self.run_writer([EXPAND], picks)
        self.assertTrue(seen)
        for user in seen:
            self.assertNotIn("correct", user)
            self.assertNotIn("Squares each term", user)

    def test_a_reason_that_does_not_fit_its_option_is_dropped_but_the_option_stays(self):
        from practice.algebra import template

        def picks(user):
            if "<wrong_options>" in user:
                return writer.Matched(working="", unconvincing=[1])
            return self.picks_key(EXPAND)(user)

        passed, rejected = self.run_writer([EXPAND], picks)
        self.assertEqual(rejected, [])
        blanked = [m for m in passed[0]["mistakes"] if not m["why"]]
        self.assertEqual(len(blanked), 1)
        self.assertEqual(len(passed[0]["mistakes"]), 3)
        self.assertGreaterEqual(len(template.versions_of(passed[0])), 10)

    def test_reasons_are_judged_on_numbers_the_model_has_not_seen_the_key_marked(self):
        seen = []

        def picks(user):
            if "<wrong_options>" in user:
                seen.append(user)
                return writer.Matched(working="", unconvincing=[])
            return self.picks_key(EXPAND)(user)

        self.run_writer([EXPAND], picks)
        self.assertEqual(len(seen), 1)
        self.assertIn("Correct answer", seen[0])

    def test_a_template_of_the_other_engine_among_those_held_is_ignored(self):
        numerical = {"stem": "A wave...", "variables": [], "derived": [], "formula": "1", "answer_kind": "x"}
        passed, rejected = self.run_writer([EXPAND], self.picks_key(EXPAND), existing=[numerical])
        self.assertEqual((len(passed), rejected), (1, []))

    def test_a_crash_in_checking_is_a_rejection_that_names_no_text(self):
        with mock.patch("practice.algebra.writer.engine.sample", side_effect=RecursionError("secret text")):
            passed, rejected = self.run_writer([EXPAND], lambda user: None)
        self.assertEqual((passed, rejected), ([], ["could not be checked"]))


class PromptTests(SimpleTestCase):
    def test_the_example_in_the_prompt_is_itself_a_good_template(self):
        import json

        from practice.algebra import template

        line = next(l for l in writer.EXAMPLE.splitlines() if l.startswith("{"))
        data = {"engine": "algebra", **json.loads(line)}
        writer.Template(**{k: v for k, v in data.items() if k != "engine"})
        self.assertGreaterEqual(len(template.versions_of(data)), 10)

    def test_every_relation_is_described_for_the_model(self):
        from practice.algebra.template import RELATIONS

        for relation in RELATIONS:
            self.assertIn(f"- {relation}:", writer.SYSTEM)


class BankTests(TestCase):
    def setUp(self):
        user = User.objects.create_user("c@example.org", name="N", age_confirmed_at=timezone.now())
        course = Course.objects.create(creator=user, title="Maths")
        block = add_block(course, "Brackets")
        self.objective = Objective.objects.create(block=block, text="Expand brackets", notes="Notes", position=1)

    def stored(self, data):
        bank.store(self.objective, [{"engine": "algebra", **data}])
        return NumericalTemplate.objects.get(objective=self.objective)

    def test_versions_become_questions_linked_to_their_template(self):
        item = self.stored(EXPAND)
        questions = Question.objects.filter(template=item)
        self.assertEqual(questions.count(), bank.VERSIONS)
        for question in questions:
            self.assertEqual(question.kind, Question.Kind.NUM)
            self.assertEqual(sum(o["correct"] for o in question.options), 1)
            self.assertEqual(len(question.options), 4)
            self.assertTrue(question.explanation)

    def test_an_equivalence_template_makes_questions_with_several_right_options(self):
        item = self.stored(EQUIVALENT)
        for question in Question.objects.filter(template=item):
            self.assertEqual(question.kind, Question.Kind.NUM)
            self.assertTrue(question.multiple)
            self.assertIn(sum(o["correct"] for o in question.options), (2, 3))

    def test_a_template_that_no_longer_passes_is_retired(self):
        broken = copy.deepcopy(EXPAND)
        broken["parameters"] = [{"name": "a", "low": 1, "high": 2}, {"name": "b", "low": 1, "high": 2}]
        item = self.stored(broken)
        item.refresh_from_db()
        self.assertIsNotNone(item.retired_at)
        self.assertFalse(Question.objects.filter(template=item).exists())
