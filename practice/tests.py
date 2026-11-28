from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from courses.blocks import add_block
from courses.models import Course, Membership, Objective
from llm import budget, client
from llm.models import LlmCall
from practice import answers, checks, jobs, scoring, selection
from practice.generate import Option, Pair, Verdicts, Written, generate
from practice.generate import Verdict as _Verdict
from practice.models import Generation, Question, Report, Serving

NOW = timezone.now()
DAY = timedelta(days=1)


def make_user(email):
    return User.objects.create_user(email, name=email.split("@")[0], age_confirmed_at=NOW)


class PracticeTestCase(TestCase):
    def setUp(self):
        self.creator, self.student = make_user("cleo@example.org"), make_user("sam@example.org")
        self.course = Course.objects.create(creator=self.creator, title="G", published_at=NOW)
        self.block = add_block(self.course, "B")
        self.block.published_at = NOW
        self.block.save()
        Membership.objects.create(course=self.course, user=self.student)
        self.first = self.objective("First", 1)
        self.second = self.objective("Second", 2)
        self.client.force_login(self.student)
        delay = mock.patch("practice.tasks.write_questions.delay")
        self.delay = delay.start()
        self.addCleanup(delay.stop)

    def objective(self, text, position):
        return Objective.objects.create(block=self.block, text=text, notes=f"Notes {text}", position=position)

    def question(self, objective=None, kind="mcq", stem="Which one?"):
        right = 1 if kind == "mcq" else 2
        options = [{"text": f"choice {i}", "correct": i < right} for i in range(4 if kind == "mcq" else 5)]
        return Question.objects.create(objective=objective or self.first, kind=kind, stem=stem,
                                       options=options, explanation="BECAUSE-SECRET")

    def attempt(self, objective=None, correct=True, ago=timedelta(0), ineligible="", question=None):
        question = question or self.question(objective)
        return Serving.objects.create(
            student=self.student, block=self.block, objective=question.objective, question=question,
            option_order=[0, 1, 2, 3], opened_at=NOW - ago, submitted_at=NOW - ago, chosen=[0],
            correct=correct, ineligible=ineligible,
        )

    def score(self, now=NOW):
        return scoring.block_score(self.student, self.block, now)

    def start(self):
        return self.client.post(reverse("practise_next", args=[self.course.pk, self.block.pk]))

    def positions(self, serving, right=True):
        wanted = {i for i, o in enumerate(serving.question.options) if o["correct"] == right}
        chosen = [p for p, i in enumerate(serving.option_order) if i in wanted]
        return chosen if serving.question.kind == "maq" and right else chosen[:1]


class ScoringTests(PracticeTestCase):
    def test_nothing_attempted_scores_zero(self):
        s = self.score()
        self.assertEqual((s.mastery, s.coverage, s.overall), (0, 0, 0))

    def test_overall_is_the_product_not_the_average(self):
        self.attempt(self.first, correct=True)
        self.attempt(self.first, correct=False)
        s = self.score()
        self.assertEqual((s.mastery, s.coverage, s.overall), (0.5, 0.5, 0.25))

    def test_coverage_halves_each_half_life_and_mastery_does_not(self):
        self.attempt(self.first, ago=timedelta(0))
        for days, expected in ((0, 1), (14, 0.5), (28, 0.25), (7, 0.5 ** 0.5)):
            s = self.score(NOW + days * DAY)
            self.assertAlmostEqual(s.objectives[0].coverage, expected)
            self.assertEqual(s.mastery, 1)

    def test_a_changed_half_life_applies_at_once_and_decay_can_be_off(self):
        self.attempt(self.first, ago=14 * DAY)
        for half_life, expected in ((14, 0.5), (7, 0.25), (None, 1)):
            self.course.half_life_days = half_life
            self.block.course = self.course
            self.assertAlmostEqual(self.score().objectives[0].coverage, expected)

    def test_latest_success_counts_and_a_wrong_answer_does_not_reset_it(self):
        self.attempt(self.first, ago=28 * DAY)
        self.attempt(self.first, ago=14 * DAY)
        self.attempt(self.first, correct=False)
        self.assertAlmostEqual(self.score().objectives[0].coverage, 0.5)

    def test_an_ineligible_answer_counts_towards_mastery_only(self):
        self.attempt(self.first, ago=14 * DAY)
        self.attempt(self.first, ineligible="left")
        s = self.score()
        self.assertAlmostEqual(s.objectives[0].coverage, 0.5)
        self.assertEqual((s.attempts, s.mastery), (2, 1))

    def test_course_score_is_the_mean_of_blocks(self):
        self.attempt(self.first)
        other = add_block(self.course, "Other")
        self.assertEqual(scoring.course_score([self.score(), scoring.block_score(self.student, other, NOW)]), 0.25)

    def test_removed_objectives_drop_out_and_new_ones_start_uncovered(self):
        self.attempt(self.first)
        self.attempt(self.second, correct=False)
        self.second.delete()
        self.objective("Third", 3)
        s = self.score()
        self.assertEqual((s.attempts, s.mastery, s.coverage), (1, 1, 0.5))

    def test_student_is_told_when_objectives_change(self):
        page = reverse("practise", args=[self.course.pk, self.block.pk])
        self.assertNotContains(self.client.get(page), "recalculated")
        self.client.force_login(self.creator)
        self.client.post(reverse("objective_delete", args=[self.course.pk, self.block.pk, self.second.pk]))
        self.client.force_login(self.student)
        self.assertContains(self.client.get(page), "recalculated")
        self.assertNotContains(self.client.get(page), "recalculated")


class SelectionTests(PracticeTestCase):
    def choose(self, now=NOW):
        return selection.choose(self.student, self.block, now)

    def test_lowest_coverage_comes_first(self):
        self.attempt(self.first)
        wanted = self.question(self.second)
        self.question(self.first, stem="Another")
        self.assertEqual(self.choose().question, wanted)

    def test_between_equals_a_ready_question_wins_and_the_choice_is_steady(self):
        ready = self.question(self.second)
        self.assertEqual({self.choose().question for _ in range(10)}, {ready})
        ready.delete()
        self.assertEqual({self.choose().objective for _ in range(10)}, {self.first})

    def test_the_following_question_is_written_while_this_one_is_answered(self):
        self.question(self.first)
        self.start()
        self.delay.assert_called_once_with(self.second.pk, self.student.pk)

    def test_unseen_before_seen_and_write_only_to_fill_a_gap(self):
        seen = self.attempt(self.first, correct=False).question
        fresh = self.question(self.first, stem="Fresh")
        self.question(self.second)
        self.assertEqual(self.choose().question.objective, self.second)
        Question.objects.filter(objective=self.second).delete()
        Question.objects.filter(pk__in=[seen.pk, fresh.pk]).update(retired_at=NOW)
        self.assertEqual(self.choose().state, selection.WRITING)

    def test_retired_questions_are_not_asked(self):
        question = self.question(self.first)
        question.retired_at = NOW
        question.save()
        self.assertEqual(self.choose().state, selection.WRITING)

    def test_a_correct_answer_may_come_round_again_once_decayed(self):
        for objective in (self.first, self.second):
            self.attempt(objective)
        self.assertEqual(self.choose(NOW).state, selection.WRITING)
        self.assertEqual(self.choose(NOW + 14 * DAY).state, selection.READY)

    def test_with_no_budget_the_bank_is_still_served(self):
        LlmCall.objects.create(created_at=NOW, task="questions", model="m", cost_microusd=300_000, student=self.student)
        self.assertEqual(self.choose().state, selection.NOTHING)
        old = self.attempt(self.first, correct=False).question
        choice = self.choose()
        self.assertEqual((choice.state, choice.question), (selection.READY, old))

    def test_two_students_do_not_both_trigger_writing(self):
        other = make_user("jo@example.org")
        selection.request_questions(self.student, self.first, NOW)
        selection.request_questions(other, self.first, NOW)
        self.assertEqual(self.delay.call_count, 1)
        selection.request_questions(other, self.first, NOW + selection.GIVE_UP_AFTER)
        self.assertEqual(self.delay.call_count, 2)

    def test_a_failed_write_is_not_retried_at_once(self):
        Generation.objects.create(objective=self.first, started_at=NOW, failed_at=NOW)
        self.assertEqual(self.choose().objective, self.second)

    def test_start_page_waits_when_the_bank_is_empty(self):
        response = self.start()
        self.assertContains(response, "Writing a new question")
        self.delay.assert_called_once()
        status = reverse("practise_status", args=[self.course.pk, self.block.pk])
        self.assertEqual(self.client.get(status).json(), {"waiting": True})


class AnsweringTests(PracticeTestCase):
    def open_one(self, kind="mcq"):
        self.question(self.first, kind=kind)
        self.second.delete()
        response = self.start()
        serving = Serving.objects.get()
        self.assertRedirects(response, reverse("question", args=[serving.pk]), fetch_redirect_response=False)
        return serving, reverse("question", args=[serving.pk])

    def submit(self, url, serving, right=True):
        self.client.post(url, {"option": self.positions(serving, right)})
        serving.refresh_from_db()
        return serving

    def leave(self, serving, reason):
        return self.client.post(reverse("question_left", args=[serving.pk]), {"reason": reason})

    def test_nothing_about_the_answer_is_sent_before_submitting(self):
        serving, url = self.open_one()
        page = self.client.get(url).content.decode()
        for secret in ("BECAUSE-SECRET", "Correct answer", "correct"):
            self.assertNotIn(secret, page)
        self.submit(url, serving)
        self.assertContains(self.client.get(url), "BECAUSE-SECRET")

    def test_marking_right_and_wrong(self):
        serving, url = self.open_one()
        self.assertTrue(self.submit(url, serving).correct)
        self.assertEqual(self.score(timezone.now()).objectives[0].coverage > 0.99, True)

    def test_maq_needs_the_exact_set(self):
        serving, url = self.open_one("maq")
        right = self.positions(serving)
        for chosen, expected in (([right[0]], False), (list(range(5)), False), (right, True)):
            Serving.objects.filter(pk=serving.pk).update(submitted_at=None, correct=None)
            serving.refresh_from_db()
            answers.submit(serving, chosen)
            serving.refresh_from_db()
            self.assertEqual(serving.correct, expected, chosen)

    def test_bad_submissions_record_nothing(self):
        serving, url = self.open_one()
        for chosen in ([], [0, 1], [9], ["x"]):
            self.assertEqual(self.client.post(url, {"option": chosen}).status_code, 200)
        serving.refresh_from_db()
        self.assertIsNone(serving.submitted_at)

    def test_an_answer_cannot_be_changed(self):
        serving, url = self.open_one()
        self.submit(url, serving, right=False)
        self.assertFalse(self.submit(url, serving, right=True).correct)

    def test_only_one_question_is_open_at_a_time(self):
        serving, url = self.open_one()
        self.question(self.first, stem="Another")
        self.assertRedirects(self.start(), url, fetch_redirect_response=False)
        self.assertEqual(Serving.objects.count(), 1)

    def test_leaving_or_clipboard_stops_coverage_for_good(self):
        self.second.delete()
        for reason in ("left", "clipboard"):
            with self.subTest(reason):
                Serving.objects.all().delete()
                Question.objects.all().delete()
                self.question(self.first)
                self.start()
                serving = Serving.objects.get()
                url = reverse("question", args=[serving.pk])
                self.client.get(url)
                self.assertEqual(self.leave(serving, reason).status_code, 204)
                self.leave(serving, "left")  # The first reason stands.
                self.assertContains(self.client.get(url), "can no longer raise coverage")
                self.submit(url, serving)
                self.assertEqual((serving.correct, serving.ineligible), (True, reason))
                self.assertEqual(self.score(timezone.now()).objectives[0].coverage, 0)
                self.assertEqual(self.score(timezone.now()).mastery, 1)

    def test_reopening_counts_as_leaving_without_any_script(self):
        serving, url = self.open_one()
        self.client.get(url)
        serving.refresh_from_db()
        self.assertEqual(serving.ineligible, "")
        self.client.get(url)
        self.assertEqual(self.submit(url, serving).ineligible, "left")

    def test_the_flag_cannot_be_cleared_or_invented_by_the_client(self):
        serving, url = self.open_one()
        self.assertEqual(self.leave(serving, "nonsense").status_code, 404)
        self.client.post(url, {"option": self.positions(serving), "ineligible": "x", "correct": "1"})
        serving.refresh_from_db()
        self.assertEqual(serving.ineligible, "")
        self.leave(serving, "left")  # After submission it changes nothing.
        serving.refresh_from_db()
        self.assertEqual(serving.ineligible, "")

    def test_someone_else_cannot_touch_my_question(self):
        serving, url = self.open_one()
        other = make_user("jo@example.org")
        Membership.objects.create(course=self.course, user=other)
        self.client.force_login(other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {"option": [0]}).status_code, 404)
        self.assertEqual(self.leave(serving, "left").status_code, 404)

    def test_only_members_of_published_blocks_practise(self):
        pages = [reverse(n, args=[self.course.pk, self.block.pk]) for n in ("practise", "practise_status")]
        self.client.force_login(make_user("jo@example.org"))
        for url in pages:
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.start().status_code, 404)
        self.client.force_login(self.student)
        self.block.published_at = None
        self.block.save()
        self.assertEqual(self.client.get(pages[0]).status_code, 404)
        self.assertEqual(self.start().status_code, 404)


def Verdict(chosen, answerable_without_other_material=True, undefined=False, repeated=False):
    return _Verdict(chosen=chosen, answerable_without_other_material=answerable_without_other_material,
                    calls_a_function_it_does_not_define=undefined, two_options_make_the_same_claim=repeated)


def written(stem="What does a loop do?", correct=(0,), count=4, code="", texts=None):
    texts = texts or [f"it does thing {i}" for i in range(count)]
    return Written(stem=stem, code_language="r" if code else "", code=code, explanation="Why.",
                   options=[Option(text=t, correct=i in correct) for i, t in enumerate(texts)])


PAIR = Pair(mcq=written(), maq=written("Which statements about vectors hold?", (0, 1), 5))
AGREE = Verdicts(verdicts=[Verdict(chosen=[1], answerable_without_other_material=True),
                           Verdict(chosen=[2, 1], answerable_without_other_material=True)])


class GenerationTests(PracticeTestCase):
    def run_generate(self, pair, verdicts=AGREE, existing=()):
        with mock.patch.object(client, "ask", side_effect=[pair, verdicts]) as ask, \
                mock.patch("random.sample", lambda items, k: list(items)):
            return generate("O", "N", list(existing), budget.Payer()), ask

    def test_good_questions_pass_with_code_shown(self):
        pair = Pair(mcq=written("What is printed by this code?", code="x <- 2\nif (x > 1) {\n  print(x)\n}"), maq=PAIR.maq)
        made, ask = self.run_generate(pair)
        self.assertEqual([q["kind"] for q in made], ["mcq", "maq"])
        self.assertIn("```r\nx <- 2\nif (x > 1) {\n  print(x)\n}\n```", made[0]["stem"])
        self.assertNotIn("correct", ask.call_args_list[1].kwargs["user"].lower())

    def test_a_wrong_key_or_unanswerable_question_is_dropped(self):
        verdicts = Verdicts(verdicts=[Verdict(chosen=[3], answerable_without_other_material=True),
                                      Verdict(chosen=[1, 2], answerable_without_other_material=False)])
        self.assertEqual(self.run_generate(PAIR, verdicts)[0], [])

    def test_hidden_functions_and_repeated_options_are_dropped(self):
        verdicts = Verdicts(verdicts=[Verdict(chosen=[1], undefined=True), Verdict(chosen=[1, 2], repeated=True)])
        self.assertEqual(self.run_generate(PAIR, verdicts)[0], [])

    def test_the_checker_is_not_shown_the_written_order(self):
        reversed_order = Verdicts(verdicts=[Verdict(chosen=[4], answerable_without_other_material=True),
                                            Verdict(chosen=[4, 5], answerable_without_other_material=True)])
        with mock.patch.object(client, "ask", side_effect=[PAIR, reversed_order]), \
                mock.patch("random.sample", lambda items, k: list(items)[::-1]):
            self.assertEqual(len(generate("O", "N", [], budget.Payer())), 2)

    def test_rules(self):
        long = ["a very long and carefully qualified correct answer that goes on", "no", "yes", "maybe"]
        bad = {
            "two correct in an MCQ": written(correct=(0, 1)),
            "three options": written(count=3),
            "repeated option": written(texts=["a", "A", "b", "c"]),
            "unseen material": written("According to the notes, what is a loop?"),
            "code not shown": written("What does the following function return?"),
            "catch-all": written(texts=["a", "b", "c", "All of the above"]),
            "length": written(texts=long),
        }
        for name, question in bad.items():
            options = [o.model_dump() for o in question.options]
            self.assertIsNotNone(checks.generated_problem("mcq", question.stem, options, []), name)
        good = [o.model_dump() for o in written().options]
        self.assertIsNone(checks.generated_problem("mcq", "What does a loop do?", good, []))
        self.assertEqual(checks.generated_problem("mcq", "What does a loop do?", good, ["what does a loop do"]), "duplicate")

    def test_job_saves_questions_charged_to_the_student(self):
        selection.request_questions(self.student, self.first)
        with mock.patch.object(client, "ask", side_effect=[PAIR, AGREE]) as ask, \
                mock.patch("random.sample", lambda items, k: list(items)):
            jobs.run(self.first.pk, self.student.pk)
        self.assertEqual(self.first.questions.count(), 2)
        self.assertFalse(Generation.objects.exists())
        payer = ask.call_args_list[0].kwargs["payer"]
        self.assertEqual((payer.student, payer.course, payer.creator), (self.student, self.course, self.creator))

    def test_failures_are_recorded_and_save_nothing(self):
        for failure in (client.Refused("x"), budget.BudgetExceeded("student"), RuntimeError("x")):
            selection.request_questions(self.student, self.first, NOW + DAY)
            with mock.patch.object(client, "ask", side_effect=failure), self.assertLogs("practice.jobs"):
                jobs.run(self.first.pk, self.student.pk)
            self.assertIsNotNone(Generation.objects.get().failed_at)
            self.assertFalse(Question.objects.exists())
            Generation.objects.all().delete()


class CreatorTests(PracticeTestCase):
    def setUp(self):
        super().setUp()
        self.item = self.question()
        self.client.force_login(self.creator)

    def url(self, name, *args):
        return reverse(name, args=[self.course.pk, self.block.pk, *args])

    def test_reports_are_anonymous(self):
        Report.objects.create(question=self.item, student=self.student, reason="wrong")
        page = self.client.get(self.url("questions"))
        self.assertContains(page, "The marked answer seems wrong (1)")
        for private in ("sam@example.org", ">sam<"):
            self.assertNotContains(page, private)

    def test_students_cannot_see_or_change_the_bank(self):
        self.client.force_login(self.student)
        for url in (self.url("questions"), self.url("question_edit", self.item.pk)):
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(self.url("question_retire", self.item.pk)).status_code, 404)

    def test_editing_keeps_past_attempts_as_they_were(self):
        serving = self.attempt(question=self.item)
        data = {"stem": "Better?", "explanation": ""}
        for i in range(4):
            data[f"text_{i}"] = f"new {i}"
        self.assertContains(self.client.post(self.url("question_edit", self.item.pk), data), "exactly one")
        data["correct_2"] = "on"
        self.client.post(self.url("question_edit", self.item.pk), data)
        self.item.refresh_from_db()
        self.assertIsNotNone(self.item.retired_at)
        self.assertEqual(Question.objects.get(retired_at=None).stem, "Better?")
        serving.refresh_from_db()
        self.assertEqual((serving.question.stem, serving.correct), ("Which one?", True))

    def test_correcting_notes_retires_the_questions(self):
        url = self.url("objective_edit", self.first.pk)
        self.client.post(url, {"text": "First", "notes": "Notes First"})
        self.assertTrue(Question.objects.filter(retired_at=None).exists())
        self.client.post(url, {"text": "First", "notes": "Corrected"})
        self.assertFalse(Question.objects.filter(retired_at=None).exists())

    def test_creator_sets_the_half_life(self):
        url = reverse("course_edit", args=[self.course.pk])
        for value, expected in (("3", 3), ("", None)):
            self.client.post(url, {"title": "G", "half_life_days": value})
            self.course.refresh_from_db()
            self.assertEqual(self.course.half_life_days, expected)
        self.assertContains(self.client.post(url, {"title": "G", "half_life_days": "0"}), "greater than or equal to 1")
