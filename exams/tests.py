from unittest import mock

import pdfplumber
from io import BytesIO

from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from courses.blocks import add_block
from courses.models import Objective
from courses.maths import MathsError
from courses.models import Course
from exams import build, lifecycle, paper, psg, typeset
from exams.models import STALLED_AFTER, Exam, ExamQuestion
from llm import budget, client
from practice import selection
from practice.models import NumericalTemplate, Question
from practice.numerical import bank
from practice.numerical.formula import Bad
from practice.plots.test_plots import RESISTOR, SPEED_UP
from practice.tests import PracticeTestCase

CODE = "```r\nfor (i in 1:3) {\n  print(i)\n}\n```"


def made(n=0):
    options = lambda count, right: [{"text": f"option {i}", "correct": i < right} for i in range(count)]
    return [{"kind": "mcq", "stem": f"Single {n}?", "options": options(4, 1), "explanation": "Why."},
            {"kind": "maq", "stem": f"Several {n}?", "options": options(5, 2), "explanation": "Why."}]


class ExamTestCase(PracticeTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.creator)
        queue = mock.patch("exams.tasks.write_exam.delay")
        self.queue = queue.start()
        self.addCleanup(queue.stop)

    def exam(self, wanted=4, **fields):
        return Exam.objects.create(course=self.course, title="Mid-term", wanted=wanted,
                                   block_ids=[self.block.pk], **fields)

    def write(self, exam, replies=None):
        replies = replies if replies is not None else [made(n) for n in range(50)]
        with mock.patch.object(build, "generate", side_effect=replies) as generate:
            while build.step(exam.pk):
                pass
        exam.refresh_from_db()
        return generate

    def url(self, name, *args):
        return reverse(name, args=[self.course.pk, *args])


class WritingTests(ExamTestCase):
    def test_the_form_starts_writing(self):
        self.client.post(self.url("exams"), {"title": "Final", "blocks": [self.block.pk], "number": 6})
        exam = Exam.objects.get()
        self.assertEqual((exam.wanted, exam.block_ids, exam.status), (6, [self.block.pk], "writing"))
        self.queue.assert_called_once_with(exam.pk)

    def test_blocks_are_offered_by_week_and_ticks_survive_a_mistake(self):
        self.assertNotContains(self.client.get(self.url("exams")), "data-week")
        self.course.blocks.filter(pk=self.block.pk).update(week=2)
        self.course.week_titles = {"2": "Genes"}
        self.course.group_word = "Week"
        self.course.save()
        page = self.client.post(self.url("exams"), {"title": "Final", "blocks": [self.block.pk], "number": 99})
        self.assertContains(page, "Week 2: Genes")
        self.assertContains(page, f'name="blocks" value="{self.block.pk}" checked')

    def test_more_than_a_sheet_holds_and_other_courses_blocks_are_refused(self):
        other = type(self.course).objects.create(creator=self.student, title="Other")
        theirs = add_block(other, "Theirs")
        Objective.objects.create(block=theirs, text="x", notes="y", position=1)
        for data in ({"blocks": [self.block.pk], "number": 61}, {"blocks": [theirs.pk], "number": 5},
                     {"blocks": [], "number": 5}):
            self.client.post(self.url("exams"), {"title": "x", **data})
        self.assertFalse(Exam.objects.exists())

    def test_questions_spread_over_objectives_and_stay_out_of_practice(self):
        exam = self.exam(wanted=4)
        generate = self.write(exam)
        self.assertEqual((exam.status, exam.message, exam.questions.count()), ("review", "", 4))
        for objective in (self.first, self.second):
            self.assertEqual(exam.questions.filter(objective=objective).count(), 2)
        self.assertFalse(Question.objects.exists())
        self.assertEqual(selection.choose(self.student, self.block).state, selection.WRITING)
        payer = generate.call_args.args[3]
        self.assertEqual((payer.creator, payer.course, payer.student), (self.creator, self.course, None))

    def more_blocks(self, count, objectives=3):
        blocks = [self.block]
        for number in range(count):
            block = add_block(self.course, f"Extra {number}")
            for position in range(1, objectives + 1):
                Objective.objects.create(block=block, text=f"o{number}{position}", notes="n", position=position)
            blocks.append(block)
        return blocks

    def shares(self, exam, blocks):
        return sorted(exam.questions.filter(objective__block=block).count() for block in blocks)

    def test_blocks_get_equal_shares(self):
        blocks = self.more_blocks(2)
        for wanted, expected in ((2, [0, 1, 1]), (4, [1, 1, 2]), (9, [3, 3, 3]), (11, [3, 4, 4])):
            exam = Exam.objects.create(course=self.course, title="E", wanted=wanted,
                                       block_ids=[b.pk for b in blocks])
            self.write(exam)
            self.assertEqual((exam.questions.count(), self.shares(exam, blocks)), (wanted, expected), wanted)

    def test_a_short_paper_takes_a_random_spread_of_objectives(self):
        blocks = self.more_blocks(1, objectives=8)
        asked = set()
        for _ in range(12):
            exam = Exam.objects.create(course=self.course, title="E", wanted=2, block_ids=[blocks[1].pk])
            self.write(exam, [[made(n)[0]] for n in range(10)])
            asked |= set(exam.questions.values_list("objective_id", flat=True))
        self.assertGreater(len(asked), 3)

    def test_other_blocks_make_up_for_one_that_yields_nothing(self):
        blocks = self.more_blocks(1)
        exam = Exam.objects.create(course=self.course, title="E", wanted=4, block_ids=[b.pk for b in blocks])

        def reply(text, *args, **kwargs):
            return [] if text in ("First", "Second") else made(len(exam.questions.all()) + hash(text) % 90)

        with mock.patch.object(build, "generate", side_effect=reply):
            while build.step(exam.pk):
                pass
        self.assertEqual(self.shares(exam, blocks), [0, 4])

    def test_the_creator_sees_which_block_each_question_is_from(self):
        exam = self.exam(wanted=2)
        self.write(exam)
        page = self.client.get(self.url("exam", exam.pk))
        self.assertContains(page, f"<strong>{self.block.title}</strong>", count=2)

    def test_a_course_with_weeks_names_the_week_too(self):
        self.course.blocks.filter(pk=self.block.pk).update(week=2)
        self.course.week_titles = {"2": "Genes"}
        self.course.group_word = "Week"
        self.course.save()
        exam = self.exam(wanted=2)
        self.write(exam)
        page = self.client.get(self.url("exam", exam.pk))
        self.assertContains(page, f"<strong>Week 2: Genes · {self.block.title}</strong>", count=2)

    def test_the_model_is_shown_practice_questions_to_avoid(self):
        self.question(self.first, stem="Practice stem")
        # One question a call, so that both objectives are asked, in whichever order.
        generate = self.write(self.exam(wanted=2), [[made(n)[0]] for n in range(10)])
        self.assertIn("Practice stem", [stem for call in generate.call_args_list for stem in call.args[2]])

    def test_never_more_than_asked_for(self):
        exam = self.exam(wanted=3)
        self.write(exam)
        self.assertEqual(exam.questions.count(), 3)
        self.assertGreaterEqual(exam.questions.filter(kind="maq").count(), 1)

    def test_it_stops_when_nothing_passes(self):
        exam = self.exam(wanted=4)
        generate = self.write(exam, replies=[[]] * 50)
        self.assertEqual(generate.call_count, 8)
        self.assertEqual(exam.status, "review")
        self.assertIn("Only 0 of 4", exam.message)

    def test_budget_and_failures_end_gently(self):
        exam = self.exam()
        with self.assertLogs("exams.build"):
            self.write(exam, replies=[client.ModelError("x"), made(), budget.BudgetExceeded("course")])
        self.assertEqual((exam.status, exam.questions.count()), ("review", 2))
        self.assertIn("allowance", exam.message)

    def test_a_stalled_exam_can_be_carried_on(self):
        exam = self.exam()
        self.client.post(self.url("exam_write", exam.pk))
        self.queue.assert_not_called()
        Exam.objects.filter(pk=exam.pk).update(progressed_at=timezone.now() - 2 * STALLED_AFTER)
        self.client.post(self.url("exam_write", exam.pk))
        self.queue.assert_called_once_with(exam.pk)


@override_settings(PSG_API_URL="http://psg.test", PSG_API_TOKEN="t" * 40)
class FinalisingTests(ExamTestCase):
    def setUp(self):
        super().setUp()
        self.item = self.exam(wanted=4)
        self.write(self.item)
        sheet = mock.patch.object(psg, "create_sheet", return_value=("abc123", "https://psg.test/standalone/abc123"))
        self.create_sheet = sheet.start()
        self.addCleanup(sheet.stop)

    def finalise(self, **data):
        response = self.client.post(self.url("exam_finalise", self.item.pk), data)
        self.item.refresh_from_db()
        return response

    def test_it_needs_the_creator_to_say_they_have_checked(self):
        self.assertContains(self.finalise(), "Tick the box")
        self.assertEqual(self.item.status, "review")
        self.create_sheet.assert_not_called()

    def test_maths_the_paper_can_set_does_not_stop_it_being_made_final(self):
        question = self.item.questions.first()
        question.stem = "Find $\\lambda$."
        question.save()
        self.finalise(checked="on")
        self.assertEqual(self.item.status, "final")

    def test_maths_the_paper_cannot_set_is_found_before_anything_is_printed(self):
        question = self.item.questions.first()
        question.stem = "Find $\\lambda$."
        question.save()
        with mock.patch.object(lifecycle.typeset, "problem", return_value="Cannot print the maths."):
            response = self.client.post(self.url("exam_finalise", self.item.pk), {"checked": "on"}, follow=True)
        self.assertContains(response, "cannot print the maths in question(s) 1")
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, "review")
        self.create_sheet.assert_not_called()

    def test_the_sheet_and_key_follow_the_paper(self):
        self.finalise(checked="on")
        questions = lifecycle.in_paper_order(self.item)
        self.assertEqual([q.position for q in questions], [1, 2, 3, 4])
        self.assertEqual([q.objective for q in questions], [self.first] * 2 + [self.second] * 2)
        self.assertEqual(self.create_sheet.call_args.args[1], [len(q.options) for q in questions])
        with mock.patch.object(psg, "answer_key", return_value=b"%PDF-key") as key:
            self.assertEqual(self.client.get(self.url("exam_key", self.item.pk)).content, b"%PDF-key")
        slug, answers = key.call_args.args
        self.assertEqual(slug, "abc123")
        for question, chosen in zip(questions, answers):
            self.assertEqual(chosen, [i for i, o in enumerate(question.options) if o["correct"]])

    def test_a_final_exam_is_locked_until_reopened(self):
        question = self.item.questions.first()
        self.finalise(checked="on")
        for name in ("exam_question_edit", "exam_question_remove"):
            self.assertEqual(self.client.post(self.url(name, self.item.pk, question.pk)).status_code, 404)
        self.client.post(self.url("exam_reopen", self.item.pk))
        self.item.refresh_from_db()
        self.assertEqual((self.item.status, self.item.sheet_slug, self.item.workspace_url), ("review", "", ""))
        self.assertEqual(self.client.get(self.url("exam_paper", self.item.pk)).status_code, 404)

    def test_editing_removing_and_replacing(self):
        first, second = self.item.questions.all()[:2]
        data = {"stem": "Changed?", "explanation": "", **{f"text_{i}": f"new {i}" for i in range(len(first.options))},
                "correct_1": "on"}
        if first.kind == "maq":
            data["correct_2"] = "on"
        self.client.post(self.url("exam_question_edit", self.item.pk, first.pk), data)
        first.refresh_from_db()
        self.assertEqual(first.stem, "Changed?")
        self.client.post(self.url("exam_question_remove", self.item.pk, first.pk))
        self.item.refresh_from_db()
        self.assertEqual((self.item.wanted, self.item.status), (3, "review"))
        self.client.post(self.url("exam_question_remove", self.item.pk, second.pk), {"replace": "1"})
        self.item.refresh_from_db()
        self.assertEqual((self.item.wanted, self.item.status, self.item.questions.count()), (3, "writing", 2))

    def test_nothing_changes_when_print_scan_grade_fails(self):
        self.create_sheet.side_effect = psg.PsgError(psg.UNAVAILABLE)
        self.finalise(checked="on")
        self.assertEqual((self.item.status, self.item.sheet_slug), ("review", ""))

    def test_the_paper_has_the_questions_and_not_the_answers(self):
        self.item.questions.filter(pk=self.item.questions.first().pk).update(
            stem=f"What does <b>this</b> print, given α → β?\n\n{CODE}", explanation="SECRET-WHY")
        self.finalise(checked="on")
        response = self.client.get(self.url("exam_paper", self.item.pk))
        with pdfplumber.open(BytesIO(response.content)) as document:
            text = "\n".join(page.extract_text() for page in document.pages)
        for expected in ("Question 4", "<b>this</b>", "α → β", "print(i)", "S T Y K", "Choose all that apply"):
            self.assertIn(expected, text)
        for hidden in ("SECRET-WHY", "(correct)"):
            self.assertNotIn(hidden, text)
        self.assertEqual(response["Cache-Control"], "private, no-store")

    def paper_text(self):
        response = self.client.get(self.url("exam_paper", self.item.pk))
        with pdfplumber.open(BytesIO(response.content)) as document:
            return "\n".join(page.extract_text() for page in document.pages)

    def test_the_paper_names_week_and_block_only_where_there_are_weeks(self):
        self.finalise(checked="on")
        block = self.item.questions.first().objective.block
        self.assertNotIn(block.title + "\n", self.paper_text())
        self.course.blocks.filter(pk=block.pk).update(week=2)
        self.course.week_titles = {"2": "Genes & <cells>"}
        self.course.group_word = "Week"
        self.course.save()
        self.assertEqual(self.paper_text().count(f"Week 2: Genes & <cells> · {block.title}"), 4)

    def test_only_the_creator_gets_anywhere(self):
        question = self.item.questions.first()
        self.finalise(checked="on")
        self.client.force_login(self.student)
        urls = [self.url("exams"), *(self.url(n, self.item.pk) for n in (
            "exam", "exam_status", "exam_write", "exam_finalise", "exam_reopen", "exam_delete",
            "exam_paper", "exam_sheet", "exam_key"))]
        urls += [self.url(n, self.item.pk, question.pk) for n in ("exam_question_edit", "exam_question_remove")]
        for url in urls:
            for method in (self.client.get, self.client.post):
                self.assertIn(method(url).status_code, (404, 405), url)
        self.assertTrue(Exam.objects.filter(pk=self.item.pk, status="final").exists())

    def test_another_creator_cannot_reach_it_through_their_own_course(self):
        theirs = type(self.course).objects.create(creator=self.student, title="Mine")
        self.client.force_login(self.student)
        url = reverse("exam", args=[theirs.pk, self.item.pk])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_removing_an_objective_leaves_the_paper_alone(self):
        self.finalise(checked="on")
        self.first.delete()
        self.assertEqual(self.item.questions.count(), 4)


class PrintScanGradeClientTests(ExamTestCase):
    @override_settings(PSG_API_URL="", PSG_API_TOKEN="")
    def test_switched_off(self):
        with self.assertRaisesMessage(psg.PsgError, "not set up"):
            psg.answer_sheet("abc")

    @override_settings(PSG_API_URL="http://psg.test", PSG_API_TOKEN="secret-token")
    def test_replies_are_checked_and_the_token_is_not_logged(self):
        for reply in (b"<html>", b'{"slug": "../x", "workspace_url": "https://x"}',
                      b'{"slug": "a", "workspace_url": "javascript:1"}'):
            with mock.patch.object(psg, "urlopen") as urlopen:
                urlopen.return_value.__enter__.return_value.read.return_value = reply
                with self.assertRaises(psg.PsgError):
                    psg.create_sheet("t", [4])
        with mock.patch.object(psg, "urlopen", side_effect=OSError("secret-token")), self.assertLogs("exams.psg") as logs:
            with self.assertRaises(psg.PsgError):
                psg.answer_sheet("abc")
        self.assertNotIn("secret-token", "".join(logs.output))


class TypesetTests(SimpleTestCase):
    def test_maths_becomes_a_picture_with_its_size_and_baseline(self):
        picture = typeset.picture(r"\frac{a}{b} = 2\,\mathrm{m\,s^{-1}}")
        self.assertTrue(picture.png.startswith(b"\x89PNG"))
        self.assertGreater(picture.width, 10)
        self.assertGreater(picture.height, picture.below)
        self.assertGreater(picture.below, 0)

    def test_a_fraction_is_taller_than_a_letter_and_display_is_larger_than_inline(self):
        self.assertGreater(typeset.picture(r"\frac{a}{b}").height, typeset.picture("a").height * 1.8)
        self.assertGreater(typeset.picture(r"\frac{a}{b}", True).height, typeset.picture(r"\frac{a}{b}").height)

    def test_everything_the_converter_accepts_can_be_set(self):
        for source in (r"\sqrt[3]{x^2+1}", r"\vec{F} = m\vec{a}", r"\overrightarrow{AB}", r"\binom{n}{r}", r"x_1^2",
                       r"\begin{cases} x + 1 & x > 0 \\ -x & x \le 0 \end{cases}",
                       r"\begin{pmatrix} 1 \\ 2 \end{pmatrix}", r"\sum_{i=1}^{n} i", r"\int_0^1 x\,\mathrm{d}x",
                       r"\left(\frac{a}{b}\right)^2", r"\hat{x}", r"\mathbb{R}", r"\mathbf{v}", r"\Delta v \ne 0"):
            self.assertTrue(typeset.picture(source, True).png, source)

    def test_what_the_converter_refuses_is_refused_here_too(self):
        for source in (r"\unknown{x}", r"\begin{align} a \end{align}", "", "x^"):
            with self.assertRaises(MathsError):
                typeset.picture(source)

    def test_problem_names_the_maths_that_will_not_set_and_ignores_code_and_money(self):
        self.assertIsNone(typeset.problem("Costs $5 and $10, `$\\bad{x}$`", "plain"))
        self.assertIn("Cannot print the maths", typeset.problem("Find $\\bad{x}$ now."))
        self.assertIsNone(typeset.problem("Find $x^2$ and $$\\frac{1}{2}$$"))


class PaperMathsTests(ExamTestCase):
    def paper_for(self, stem, options=None, figure=None):
        question = ExamQuestion(exam=self.exam(), kind="mcq", stem=stem, figure=figure,
                                options=options or [{"text": "option 0", "correct": True}, {"text": "option 1", "correct": False}])
        question.source = ""
        return paper.make_paper("Physics", "Mid-term", "A. Creator", [question])

    def images(self, data):
        with pdfplumber.open(BytesIO(data)) as document:
            return sum(len(page.images) for page in document.pages), "".join(p.extract_text() or "" for p in document.pages)

    def test_inline_and_display_maths_are_set_as_pictures_in_the_paper(self):
        count, text = self.images(self.paper_for("A trolley goes at $v = 12\\,\\mathrm{m\\,s^{-1}}$ for $t = 3\\,\\mathrm{s}$. Find"
                                                 " the distance.\n\n$$s = vt$$"))
        self.assertEqual(count, 3)
        self.assertIn("A trolley goes at", text)
        self.assertNotIn("$", text)
        self.assertNotIn("\\mathrm", text)

    def test_maths_in_an_option_is_set_too(self):
        count, text = self.images(self.paper_for("Which is the gradient?", [
            {"text": "$\\frac{\\Delta v}{\\Delta t}$", "correct": True}, {"text": "$\\Delta v$", "correct": False}]))
        self.assertEqual(count, 2)
        self.assertNotIn("\\frac", text)

    def test_the_paper_never_prints_the_latex(self):
        _, text = self.images(self.paper_for("Evaluate $\\sqrt{x^2 + 1}$."))
        self.assertNotIn("sqrt", text)

    def test_a_figure_in_the_stem_is_drawn_as_vectors(self):
        figure = {"x": {"min": 0, "max": 10, "label": "t (s)"}, "y": {"min": 0, "max": 20, "label": "v (m/s)"},
                  "curves": [{"path": [[0, 0], [10, 12]]}]}
        data = self.paper_for("What is the acceleration?", figure=figure)
        count, text = self.images(data)
        self.assertEqual(count, 0)
        self.assertIn("What is the acceleration?", text)
        self.assertIn("v (m/s)", text)
        self.assertIn("t (s)", text)

    def test_graphs_as_options_are_laid_out_under_their_letters(self):
        figure = lambda top: {"x": {"min": 0, "max": 4, "label": "x"}, "y": {"min": 0, "max": 4, "label": "y"},
                              "curves": [{"expr": f"{top}*x/4"}]}
        options = [{"text": "", "correct": i == 0, "figure": figure(i + 1)} for i in range(4)]
        _, text = self.images(self.paper_for("Which graph?", options))
        for letter in "ABCD":
            self.assertRegex(text, rf"\b{letter}\b")


@override_settings(PSG_API_URL="http://psg.test", PSG_API_TOKEN="t" * 40)
class DrawnQuestionTests(ExamTestCase):
    """With calculations on, worked questions drawn fresh from a template take turns with ideas."""

    def setUp(self):
        super().setUp()
        Course.objects.filter(pk=self.course.pk).update(calculations=True)
        self.course.refresh_from_db()
        bank.store(self.first, [SPEED_UP, RESISTOR])
        self.practice_bank = Question.objects.count()

    def written(self, wanted=4):
        exam = self.exam(wanted=wanted)
        Objective.objects.filter(block=self.block).exclude(pk=self.first.pk).delete()
        generate = self.write(exam)
        return exam, generate

    def test_worked_questions_and_ideas_take_turns_and_a_worked_one_has_its_figure(self):
        exam, generate = self.written()
        questions = list(exam.questions.order_by("pk"))
        # A worked question first, then a request that brings an MCQ and a MAQ, then another worked one.
        self.assertEqual([q.drawn for q in questions], [True, False, False, True])
        for q in (questions[0], questions[3]):
            self.assertTrue(q.figure)
            self.assertEqual(len(q.options), 4)
            self.assertEqual(sum(o["correct"] for o in q.options), 1)
            self.assertTrue(q.explanation)
            self.assertTrue(all(set(o) <= {"text", "correct", "figure"} for o in q.options))
        # The model was asked only for the ideas.
        self.assertEqual(generate.call_count, 1)

    def test_drawing_costs_nothing_and_never_touches_the_practice_bank(self):
        self.written(6)
        self.assertEqual(Question.objects.count(), self.practice_bank)

    def test_the_numbers_are_fresh_and_no_wording_repeats_in_a_paper(self):
        exam, _ = self.written(8)
        stems = list(exam.questions.values_list("stem", flat=True))
        self.assertEqual(len(stems), len(set(stems)))

    def test_nothing_is_drawn_where_calculations_are_off(self):
        Course.objects.filter(pk=self.course.pk).update(calculations=False)
        exam, _ = self.written()
        self.assertFalse(exam.questions.filter(drawn=True).exists())

    def test_nothing_is_drawn_from_retired_templates(self):
        NumericalTemplate.objects.update(retired_at=timezone.now())
        exam, _ = self.written()
        self.assertFalse(exam.questions.filter(drawn=True).exists())

    def test_the_review_page_shows_the_graph_and_offers_replace_but_not_edit(self):
        exam, _ = self.written()
        page = self.client.get(self.url("exam", exam.pk))
        self.assertContains(page, '<svg class="fig"', count=2)
        drawn = exam.questions.filter(drawn=True).first()
        self.assertContains(page, 'aria-label="Edit question 2"')
        self.assertNotContains(page, 'aria-label="Edit question 1"')
        self.assertContains(page, 'aria-label="Replace question 1"')
        self.assertEqual(self.client.get(reverse("exam_question_edit", args=[self.course.pk, exam.pk, drawn.pk])).status_code, 404)
        idea = exam.questions.filter(drawn=False).first()
        self.assertEqual(self.client.get(reverse("exam_question_edit", args=[self.course.pk, exam.pk, idea.pk])).status_code, 200)

    def test_it_can_be_made_final_and_printed_with_its_graphs_and_maths(self):
        exam, _ = self.written()
        with mock.patch.object(psg, "create_sheet", return_value=("abc123", "https://psg.test/standalone/abc123")):
            self.client.post(self.url("exam_finalise", exam.pk), {"checked": "on"})
        exam.refresh_from_db()
        self.assertEqual(exam.status, "final")
        response = self.client.get(self.url("exam_paper", exam.pk))
        self.assertEqual(response.status_code, 200)
        with pdfplumber.open(BytesIO(response.content)) as document:
            text = "".join(p.extract_text() or "" for p in document.pages)
        self.assertIn("Question 4", text)
        self.assertNotIn("\\mathrm", text)

    def test_a_figure_that_cannot_be_drawn_is_never_kept(self):
        exam = self.exam()
        with self.assertRaises(Bad):
            ExamQuestion.objects.create(exam=exam, kind="mcq", stem="Graph?", figure={"x": {}}, options=[])
