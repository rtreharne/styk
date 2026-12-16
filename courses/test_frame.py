"""Practising inside another site's page: the sign-in window, the frame's own session, its limits."""

import re

from django.core.signing import TimestampSigner
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from courses.models import Course, Membership, Objective
from practice.models import Question, Serving

ORIGIN = "http://testserver"


class FrameTestCase(TestCase):
    def setUp(self):
        now = timezone.now()
        self.creator = User.objects.create(email="c@example.org", name="Cee", age_confirmed_at=now)
        self.student = User.objects.create(email="s@example.org", age_confirmed_at=now)
        self.course = Course.objects.create(creator=self.creator, title='Cells "and" <genes>', published_at=now)
        self.block = self.course.blocks.create(title="Lecture 1", position=1, published_at=now)
        objective = Objective.objects.create(block=self.block, text="Explain", notes="n", position=1)
        self.question = Question.objects.create(
            objective=objective, kind="mcq", stem="Why?", explanation="Because.",
            options=[{"text": "a", "correct": True}, {"text": "b", "correct": False}])
        self.card = reverse("embed_card", args=[self.course.share_token])
        self.connect = reverse("embed_connect", args=[self.course.share_token])
        self.trade = reverse("embed_session", args=[self.course.share_token])

    def handed_over(self, user):
        """The pass the sign-in window gives, for someone already a member."""
        window = Client()
        window.force_login(user)
        return re.search(r'data-send="([^"]+)"', window.get(self.connect).content.decode()).group(1)

    def framed(self, user=None):
        """A browser inside the frame: only the frame's own cookies, with forgery checks on."""
        user = user or self.student
        Membership.objects.get_or_create(course=self.course, user=user,
                                         defaults={"preview": user == self.creator})
        frame = Client(enforce_csrf_checks=True)
        frame.post(self.trade, {"pass": self.handed_over(user)}, headers={"origin": ORIGIN})
        return frame

    def post(self, frame, page, url, **data):
        token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.content.decode()).group(1)
        return frame.post(url, {"csrfmiddlewaretoken": token, **data}, headers={"origin": ORIGIN})


class NoCreditInTheFrameTests(FrameTestCase):
    def test_the_frame_shows_no_author_or_licence_but_the_course_page_does(self):
        for page in (self.client.get(self.card), self.framed().get(self.card)):
            self.assertNotContains(page, "by Cee")
            self.assertNotContains(page, "CC BY")
            self.assertNotContains(page, 'rel="license"')
        ordinary = Client()
        ordinary.force_login(self.student)
        self.assertContains(ordinary.get(reverse("course", args=[self.course.pk])), "by Cee")


class ScoreWordingTests(FrameTestCase):
    def test_the_score_is_called_the_styk_score_in_the_frame_only(self):
        """Canvas has courses of its own, so "course score" could be taken for a grade there."""
        frame = self.framed()
        page = frame.get(self.card)
        opened = self.post(frame, page, reverse("practise_next", args=[self.course.pk, self.block.pk]))
        serving = Serving.objects.get(student=self.student)
        right = next(i for i, n in enumerate(serving.option_order) if serving.question.options[n]["correct"])
        page = frame.get(opened.url)
        self.post(frame, page, opened.url, option=str(right))
        framed = frame.get(self.card)
        self.assertContains(framed, "Your STYK score: ")
        self.assertNotContains(framed, "course score")
        ordinary = Client()
        ordinary.force_login(self.student)
        tab = ordinary.get(reverse("course", args=[self.course.pk]))
        self.assertContains(tab, "Your course score: ")
        self.assertNotContains(tab, "STYK score")


class SigningOutTests(FrameTestCase):
    def test_the_frame_offers_sign_out_on_the_course_and_on_a_question(self):
        frame = self.framed()
        signout = reverse("embed_signout", args=[self.course.share_token])
        self.assertContains(frame.get(self.card), f'action="{signout}"')
        practise = frame.get(reverse("practise", args=[self.course.pk, self.block.pk]))
        self.assertContains(practise, f'action="{signout}"')
        self.assertNotContains(self.client.get(self.card), "Sign out")

    def test_every_page_in_the_frame_says_it_is_powered_by_styk_with_a_link_to_a_new_tab(self):
        frame = self.framed()
        pages = [self.client.get(self.card), frame.get(self.card),
                 frame.get(reverse("practise", args=[self.course.pk, self.block.pk]))]
        for page in pages:
            self.assertContains(page, "Powered by")
            self.assertContains(page, 'href="/" target="_blank" rel="noopener"')

    def test_signing_out_ends_the_frames_session_and_not_one_in_a_tab(self):
        frame = self.framed()
        tab = Client()
        tab.force_login(self.student)
        page = frame.get(self.card)
        signout = reverse("embed_signout", args=[self.course.share_token])
        out = self.post(frame, page, signout)
        self.assertRedirects(out, self.card, fetch_redirect_response=False)
        for name in ("styk_frame", "styk_frame_csrf"):
            self.assertEqual(out.cookies[name]["max-age"], 0)
            self.assertTrue(out.cookies[name]["partitioned"])
        self.assertNotIn("X-Frame-Options", out)
        self.assertContains(frame.get(self.card), "Sign in to practise")
        self.assertEqual(tab.get(reverse("dashboard")).status_code, 200)

    def test_it_needs_the_frames_forgery_token(self):
        frame = self.framed()
        signout = reverse("embed_signout", args=[self.course.share_token])
        self.assertEqual(frame.post(signout, headers={"origin": ORIGIN}).status_code, 403)
        self.assertContains(frame.get(self.card), "Lecture 1")


class SigningInTests(FrameTestCase):
    def test_before_signing_in_the_page_asks_nothing_and_has_no_new_tab_button(self):
        page = self.client.get(self.card)
        self.assertContains(page, "Sign in to practise")
        self.assertContains(page, "&lt;genes&gt;")
        # No button to open the course in a tab: that link is under the frame, in the embed code.
        self.assertNotContains(page, ">Open ")
        self.assertIn("frame-ancestors https:", page["Content-Security-Policy"])
        self.assertNotIn("X-Frame-Options", page)
        self.assertEqual(page["Cross-Origin-Opener-Policy"], "unsafe-none")
        self.assertFalse(page.cookies)

    def test_the_window_signs_in_then_joins_only_when_asked(self):
        self.assertIn(reverse("account_login"), self.client.get(self.connect).url)
        self.client.force_login(self.student)
        asked = self.client.get(self.connect)
        self.assertContains(asked, "Join and practise")
        self.assertNotContains(asked, "data-send")
        self.assertFalse(Membership.objects.exists())
        self.assertContains(self.client.post(self.connect), "data-send")
        self.assertFalse(Membership.objects.get(user=self.student).preview)
        self.assertEqual(asked["X-Frame-Options"], "DENY")
        self.assertEqual(self.client.get(reverse("account_login"))["Cross-Origin-Opener-Policy"], "unsafe-none")

    def test_the_creator_is_not_counted_as_a_student(self):
        self.client.force_login(self.creator)
        self.assertContains(self.client.get(self.connect), "data-send")
        self.assertTrue(Membership.objects.get(user=self.creator).preview)
        self.assertEqual(self.course.students().count(), 0)

    def test_the_pass_becomes_a_cookie_kept_for_the_surrounding_site_only(self):
        Membership.objects.create(course=self.course, user=self.student)
        response = Client().post(self.trade, {"pass": self.handed_over(self.student)}, headers={"origin": ORIGIN})
        header = response.cookies["styk_frame"].output()
        for flag in ("Secure", "HttpOnly", "SameSite=None", "Partitioned"):
            self.assertIn(flag, header)
        self.assertNotIn("sessionid", response.cookies)

    def test_no_cookie_for_a_bad_or_stale_pass_or_a_form_from_elsewhere(self):
        Membership.objects.create(course=self.course, user=self.student)
        good = self.handed_over(self.student)
        stale = TimestampSigner(salt="styk.frame-pass").sign_object([self.student.pk, self.course.pk + 1])
        for pass_ in ("", good + "x", stale):
            response = Client().post(self.trade, {"pass": pass_}, headers={"origin": ORIGIN})
            self.assertNotIn("styk_frame", response.cookies)
        for headers in ({"origin": "https://elsewhere.example"}, {}):
            self.assertEqual(Client().post(self.trade, {"pass": good}, headers=headers).status_code, 403)

    def test_a_browser_that_keeps_no_cookie_is_told(self):
        self.assertContains(Client().get(self.card + "?signed=1"), "would not keep you signed in")


class PractisingTests(FrameTestCase):
    def test_a_question_is_answered_inside_the_frame(self):
        frame = self.framed()
        page = frame.get(self.card)
        self.assertContains(page, "Lecture 1")
        self.assertNotContains(page, "Leave this course")
        self.assertNotContains(page, "Practice record")
        self.assertNotContains(page, reverse("account_logout"))
        serving = Serving.objects.create(student=self.student, block=self.block, objective=self.question.objective,
                                         question=self.question, opened_at=timezone.now(), option_order=[0, 1])
        opened = self.post(frame, page, reverse("practise_next", args=[self.course.pk, self.block.pk]))
        self.assertEqual(opened.url, reverse("question", args=[serving.pk]))
        shown = frame.get(opened.url)
        self.assertContains(shown, "Why?")
        self.assertContains(shown, f'href="{self.card}?block={self.block.pk}#block-{self.block.pk}"')
        self.assertIn("frame-ancestors https:", shown["Content-Security-Policy"])
        self.assertNotIn("X-Frame-Options", shown)
        self.post(frame, shown, opened.url, option="0")
        serving.refresh_from_db()
        self.assertTrue(serving.correct)
        self.assertNotIn("sessionid", frame.cookies)

    def test_the_frames_session_opens_nothing_else(self):
        frame = self.framed()
        other = Course.objects.create(creator=self.creator, title="Other", published_at=timezone.now())
        block = other.blocks.create(title="B", position=1, published_at=timezone.now())
        Membership.objects.create(course=other, user=self.student)
        elsewhere = [reverse("account"), reverse("dashboard"), reverse("course", args=[self.course.pk]),
                     reverse("practise", args=[other.pk, block.pk]),
                     reverse("sprint_start", args=[self.course.pk, self.block.pk])]
        for url in elsewhere:
            response = frame.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn(reverse("account_login"), response.url)
            self.assertEqual(response["X-Frame-Options"], "DENY")
        leaving = frame.post(reverse("course_leave", args=[self.course.pk]))
        self.assertNotEqual(leaving.status_code, 200)
        self.assertTrue(Membership.objects.filter(course=self.course, user=self.student).exists())

    def test_the_creator_cannot_edit_from_the_frame(self):
        frame = self.framed(self.creator)
        self.assertNotContains(frame.get(self.card), "Leave student view")
        self.assertEqual(frame.get(reverse("course_edit", args=[self.course.pk])).status_code, 302)

    def test_an_ordinary_visit_still_cannot_be_framed(self):
        self.client.force_login(self.student)
        Membership.objects.create(course=self.course, user=self.student)
        page = self.client.get(reverse("practise", args=[self.course.pk, self.block.pk]))
        self.assertEqual(page["X-Frame-Options"], "DENY")
        self.assertIn("frame-ancestors 'none'", page["Content-Security-Policy"])

    def test_the_frame_works_when_the_browser_also_sends_the_ordinary_cookie(self):
        """Firefox does this when the surrounding page is on the same site as STYK."""
        frame = self.framed()
        ordinary = Client()
        ordinary.force_login(self.student)
        frame.cookies["sessionid"] = ordinary.cookies["sessionid"].value
        in_frame = {"sec-fetch-dest": "iframe"}
        page = frame.get(self.card, headers=in_frame)
        self.assertContains(page, "Lecture 1")
        self.assertIn("frame-ancestors https:", page["Content-Security-Policy"])
        practise = reverse("practise", args=[self.course.pk, self.block.pk])
        self.assertNotIn("X-Frame-Options", frame.get(practise, headers=in_frame))
        # A script on a framed page says so itself.
        status = reverse("practise_status", args=[self.course.pk, self.block.pk])
        self.assertNotIn("X-Frame-Options", frame.get(status, headers={"sec-fetch-dest": "empty", "x-styk-frame": "1"}))

    def test_the_same_browser_in_a_tab_uses_its_ordinary_session_and_cannot_be_framed(self):
        frame = self.framed()
        other = User.objects.create(email="o@example.org", age_confirmed_at=timezone.now())
        Membership.objects.create(course=self.course, user=other)
        ordinary = Client()
        ordinary.force_login(other)
        frame.cookies["sessionid"] = ordinary.cookies["sessionid"].value
        practise = reverse("practise", args=[self.course.pk, self.block.pk])
        for headers in ({"sec-fetch-dest": "document"}, {}, {"sec-fetch-dest": "empty"}):
            page = frame.get(practise, headers=headers)
            self.assertEqual(page["X-Frame-Options"], "DENY", headers)
            self.assertEqual(page.wsgi_request.user, other, headers)

    def test_a_browser_that_says_nothing_still_works_in_the_frame(self):
        frame = self.framed()
        self.assertContains(frame.get(self.card), "Lecture 1")

    def test_why_a_frame_was_not_signed_in_is_logged_without_values(self):
        client = Client()
        client.cookies["styk_frame"] = "secret-value"
        with self.assertLogs("courses.views_frame", "WARNING") as logged:
            client.get(self.card + "?signed=1", headers={"sec-fetch-dest": "iframe", "sec-fetch-site": "cross-site"})
        self.assertIn("dest=iframe site=cross-site cookies=styk_frame", logged.output[0])
        self.assertNotIn("secret-value", logged.output[0])

    def test_not_for_a_draft_or_an_old_link(self):
        self.course.replace_share_link()
        self.assertContains(self.client.get(self.card), "not available", status_code=404)

    def test_the_creator_is_given_the_code_with_a_link_beside_the_frame(self):
        self.client.force_login(self.creator)
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(page, "&lt;iframe src=")
        self.assertContains(page, "/embed/" + self.course.share_token)
        self.assertContains(page, "on STYK in a new tab&lt;/a&gt;")

    def test_the_creator_can_choose_a_full_width_frame(self):
        self.client.force_login(self.creator)
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(page, "max-width: 40rem;")
        self.assertContains(page, 'data-full="')
        self.assertContains(page, "border: 0; width: 100%;")
        self.assertContains(page, "courses/embed_width.")


class OneBlockTests(FrameTestCase):
    def setUp(self):
        super().setUp()
        self.other = self.course.blocks.create(title="Lecture 2", position=2, published_at=timezone.now())
        self.alone = reverse("embed_block", args=[self.course.share_token, self.block.pk])
        self.practise = reverse("practise_next", args=[self.course.pk, self.block.pk])

    def serving(self):
        return Serving.objects.create(student=self.student, block=self.block, objective=self.question.objective,
                                      question=self.question, opened_at=timezone.now(), option_order=[0, 1])

    def test_before_signing_in_it_names_the_block_and_brings_the_sign_in_back_to_it(self):
        page = self.client.get(self.alone)
        self.assertContains(page, "Lecture 1")
        self.assertContains(page, f'name="block" value="{self.block.pk}"')
        self.assertContains(page, reverse("join_block", args=[self.course.share_token, self.block.pk]))
        self.assertIn("frame-ancestors https:", page["Content-Security-Policy"])
        self.assertNotIn("X-Frame-Options", page)
        Membership.objects.create(course=self.course, user=self.student)
        traded = Client().post(self.trade, {"pass": self.handed_over(self.student), "block": self.block.pk},
                               headers={"origin": ORIGIN})
        self.assertEqual(traded.url, self.alone + "?signed=1")

    def test_signed_in_it_holds_that_block_alone_and_questions_lead_back_to_it(self):
        frame = self.framed()
        page = frame.get(self.alone)
        self.assertContains(page, "Lecture 1")
        self.assertNotContains(page, "Lecture 2")
        serving = self.serving()
        opened = self.post(frame, page, self.practise)
        shown = frame.get(opened.url)
        self.assertContains(shown, f'href="{self.alone}?block={self.block.pk}#block-{self.block.pk}"')
        self.assertContains(shown, "Back to the block")
        self.assertContains(shown, f'name="block" value="{self.block.pk}"')
        self.post(frame, shown, opened.url, option="0")
        serving.refresh_from_db()
        self.assertTrue(serving.correct)

    def test_the_course_frame_leads_back_to_the_course_again(self):
        frame = self.framed()
        frame.get(self.alone)
        page = frame.get(self.card)
        self.serving()
        shown = frame.get(self.post(frame, page, self.practise).url)
        self.assertContains(shown, "All blocks")
        self.assertContains(shown, f'href="{self.card}?block={self.block.pk}#block-{self.block.pk}"')

    def test_signing_out_stays_on_the_block(self):
        frame = self.framed()
        page = frame.get(self.alone)
        out = self.post(frame, page, reverse("embed_signout", args=[self.course.share_token]), block=self.block.pk)
        self.assertRedirects(out, self.alone, fetch_redirect_response=False)

    def test_not_for_a_draft_a_block_of_another_course_or_an_old_link(self):
        draft = self.course.blocks.create(title="Draft", position=3)
        elsewhere = Course.objects.create(creator=self.creator, title="Other", published_at=timezone.now())
        foreign = elsewhere.blocks.create(title="F", position=1, published_at=timezone.now())
        for block in (draft, foreign):
            url = reverse("embed_block", args=[self.course.share_token, block.pk])
            self.assertContains(self.client.get(url), "not available", status_code=404)
        self.course.replace_share_link()
        self.assertContains(self.client.get(self.alone), "not available", status_code=404)

    def test_the_creator_is_given_the_code_on_the_block_page_once_published(self):
        self.client.force_login(self.creator)
        url = reverse("block", args=[self.course.pk, self.block.pk])
        page = self.client.get(url)
        self.assertContains(page, "&lt;iframe src=")
        self.assertContains(page, self.alone)
        self.assertContains(page, 'data-full="')
        self.block.published_at = None
        self.block.save()
        self.assertNotContains(self.client.get(url), "&lt;iframe")

    def test_the_creator_can_copy_a_blocks_link_or_code_from_the_course_page(self):
        draft = self.course.blocks.create(title="Draft", position=3)
        self.client.force_login(self.creator)
        url = reverse("course", args=[self.course.pk])
        page = self.client.get(url)
        link = "http://testserver" + reverse("join_block", args=[self.course.share_token, self.block.pk])
        self.assertContains(page, f'data-copy-text="{link}"')
        self.assertContains(page, "&lt;iframe src=&quot;http://testserver" + self.alone)
        self.assertContains(page, "Publish this block to share it.")
        self.assertNotContains(page, reverse("embed_block", args=[self.course.share_token, draft.pk]))
        self.course.published_at = None
        self.course.save()
        page = self.client.get(url)
        self.assertNotContains(page, "data-copy-text")
        self.assertContains(page, "Publish the course, on the Sharing tab")
