from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from courses.blocks import add_block
from courses.models import Course, Membership, Objective


def make_user(email, name="Person"):
    return User.objects.create_user(email, name=name, age_confirmed_at=timezone.now())


class CourseTestCase(TestCase):
    def setUp(self):
        self.creator = make_user("creator@example.org", "Cleo Creator")
        self.student = make_user("student@example.org", "Sam Student")
        self.stranger = make_user("stranger@example.org")
        self.course = Course.objects.create(creator=self.creator, title="Genetics")
        self.block = add_block(self.course, "Lecture 1")

    def publish(self):
        self.course.published_at = timezone.now()
        self.course.save()

    def join_url(self):
        self.course.refresh_from_db()
        return reverse("join", args=[self.course.share_token])

    def page(self, name="course", *args):
        return reverse(name, args=[self.course.pk, *args])


class CreatingTests(CourseTestCase):
    def test_any_signed_in_user_can_create_a_course(self):
        self.client.force_login(self.stranger)
        response = self.client.post(reverse("course_new"), {"title": "New", "description": ""})
        course = Course.objects.get(title="New")
        self.assertRedirects(response, reverse("course", args=[course.pk]))
        self.assertEqual((course.creator, course.is_published), (self.stranger, False))
        self.assertEqual(course.licence, "CC-BY-NC-SA-4.0")

    def test_creator_and_made_up_licences_cannot_be_posted(self):
        self.client.force_login(self.creator)
        token = self.course.share_token
        # Only the two listed licences are accepted.
        self.assertContains(self.client.post(self.page("course_edit"), {"title": "Mine", "licence": "mine"}),
                            "Select a valid choice")
        self.client.post(
            self.page("course_edit"),
            {"title": "Renamed", "creator": self.stranger.pk, "share_token": "x"},
        )
        self.course.refresh_from_db()
        self.assertEqual(
            (self.course.title, self.course.licence, self.course.creator, self.course.share_token),
            ("Renamed", "CC-BY-NC-SA-4.0", self.creator, token),
        )

    def test_blocks_are_added_renamed_reordered_and_deleted(self):
        self.client.force_login(self.creator)
        self.client.post(self.page("block_new"), {"title": "Lecture 2"})
        second = self.course.blocks.get(title="Lecture 2")
        titles = lambda: list(self.course.blocks.values_list("title", flat=True))
        self.client.post(self.page("block_move", second.pk), {"direction": "up"})
        self.assertEqual(titles(), ["Lecture 2", "Lecture 1"])
        self.client.post(self.page("block_move", second.pk), {"direction": "up"})
        self.assertEqual(titles(), ["Lecture 2", "Lecture 1"])
        self.client.post(self.page("block_edit", second.pk), {"title": "Workshop"})
        self.assertEqual(titles(), ["Workshop", "Lecture 1"])
        self.client.get(self.page("block_delete", second.pk))
        self.assertEqual(len(titles()), 2)
        self.client.post(self.page("block_delete", second.pk))
        self.assertEqual(titles(), ["Lecture 1"])

    def test_text_is_escaped(self):
        self.client.force_login(self.creator)
        self.client.post(self.page("block_new"), {"title": "<script>alert(1)</script>"})
        response = self.client.get(self.page())
        self.assertNotContains(response, "<script>alert")
        self.assertContains(response, "&lt;script&gt;alert")


class PermissionTests(CourseTestCase):
    def creator_urls(self):
        for name in ("course_edit", "course_delete", "course_publish", "course_unpublish",
                     "course_replace_link", "block_new"):
            yield self.page(name)
        for name in ("block_edit", "block_delete", "block_move"):
            yield self.page(name, self.block.pk)

    def snapshot(self):
        self.course.refresh_from_db()
        return (
            self.course.title, self.course.published_at, self.course.share_token,
            list(self.course.blocks.values_list("title", "position")),
        )

    def test_only_the_creator_can_change_a_course(self):
        self.publish()
        Membership.objects.create(course=self.course, user=self.student)
        before = self.snapshot()
        data = {"title": "Hijacked", "agree": "on", "direction": "down"}
        for user in (self.student, self.stranger):
            self.client.force_login(user)
            for url in self.creator_urls():
                self.assertEqual(self.client.post(url, data).status_code, 404, url)
        self.assertEqual(self.snapshot(), before)

    def test_signed_out_visitors_are_sent_to_sign_in(self):
        urls = [*self.creator_urls(), self.page(), reverse("dashboard"), reverse("course_new"),
                self.join_url()]
        for url in urls:
            response = self.client.post(url, {"title": "x"})
            if response.status_code != 405:
                self.assertRedirects(response, f"/accounts/login/?next={url}", msg_prefix=url,
                                     fetch_redirect_response=False)
        self.assertEqual(Membership.objects.count(), 0)

    def test_a_block_cannot_be_reached_through_someone_elses_course(self):
        theirs = Course.objects.create(creator=self.stranger, title="Mine")
        self.client.force_login(self.stranger)
        url = reverse("block_delete", args=[theirs.pk, self.block.pk])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertTrue(self.course.blocks.exists())

    def test_only_members_see_a_published_course(self):
        self.publish()
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self.page()).status_code, 404)
        Membership.objects.create(course=self.course, user=self.student)
        self.client.force_login(self.student)
        response = self.client.get(self.page())
        self.assertContains(response, "Lecture 1")
        self.assertContains(response, "Cleo Creator")
        self.assertNotContains(response, "creator@example.org")
        self.assertNotContains(response, self.course.share_token)


class SharingTests(CourseTestCase):
    def test_publishing_needs_the_licence_tick_a_block_and_a_name(self):
        self.client.force_login(self.creator)
        self.assertContains(self.client.post(self.page("course_publish")), "Tick the box")
        self.block.delete()
        response = self.client.post(self.page("course_publish"), {"agree": "on"})
        self.assertContains(response, "at least one block")
        add_block(self.course, "Back")
        User.objects.filter(pk=self.creator.pk).update(name="")
        response = self.client.post(self.page("course_publish"), {"agree": "on"})
        self.assertContains(response, "Add your name")
        self.course.refresh_from_db()
        self.assertFalse(self.course.is_published)
        User.objects.filter(pk=self.creator.pk).update(name="Cleo")
        self.client.post(self.page("course_publish"), {"agree": "on"})
        self.course.refresh_from_db()
        self.assertTrue(self.course.is_published)

    def test_joining(self):
        self.publish()
        self.client.force_login(self.student)
        self.assertContains(self.client.get(self.join_url()), "Join course")
        self.assertEqual(Membership.objects.count(), 0)  # Looking is not joining.
        self.assertRedirects(self.client.post(self.join_url()), self.page())
        self.assertRedirects(self.client.post(self.join_url()), self.page())
        self.assertEqual(Membership.objects.count(), 1)
        self.assertContains(self.client.get(reverse("dashboard")), "Genetics")

    def test_a_draft_cannot_be_joined(self):
        self.client.force_login(self.student)
        self.assertContains(self.client.post(self.join_url()), "does not work", status_code=404)
        self.assertEqual(Membership.objects.count(), 0)

    def test_unpublishing_stops_access_until_published_again(self):
        self.publish()
        Membership.objects.create(course=self.course, user=self.student)
        self.client.force_login(self.creator)
        self.client.post(self.page("course_unpublish"))
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.page()).status_code, 404)
        self.assertContains(self.client.get(reverse("dashboard")), "not available")
        self.publish()
        self.assertEqual(self.client.get(self.page()).status_code, 200)

    def test_replacing_the_link(self):
        self.publish()
        Membership.objects.create(course=self.course, user=self.student)
        old = self.join_url()
        self.client.force_login(self.creator)
        self.client.post(self.page("course_replace_link"))
        self.assertNotEqual(self.join_url(), old)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.post(old).status_code, 404)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.page()).status_code, 200)

    def test_creator_does_not_join_their_own_course(self):
        self.publish()
        self.client.force_login(self.creator)
        self.assertRedirects(self.client.post(self.join_url()), self.page())
        self.assertEqual(Membership.objects.count(), 0)

    def test_leaving(self):
        self.publish()
        Membership.objects.create(course=self.course, user=self.student)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.post(self.page("course_leave")).status_code, 404)
        self.client.force_login(self.student)
        self.client.post(self.page("course_leave"))
        self.assertEqual(Membership.objects.count(), 0)

    def test_creator_sees_no_names_and_no_small_counts(self):
        self.publish()
        self.client.force_login(self.creator)
        self.assertContains(self.client.get(self.page()), "No students yet")
        Membership.objects.create(course=self.course, user=self.student)
        response = self.client.get(self.page())
        self.assertContains(response, "Fewer than 5 students")
        self.assertNotContains(response, "Sam Student")
        self.assertNotContains(response, "student@example.org")
        for number in range(4):
            Membership.objects.create(course=self.course, user=make_user(f"s{number}@example.org"))
        self.assertContains(self.client.get(self.page()), "5 students")


class EmbedTests(CourseTestCase):
    def test_the_card_can_be_framed_and_asks_nothing_of_the_visitor(self):
        Course.objects.filter(pk=self.course.pk).update(published_at=timezone.now(), title='Cells "and" <genes>')
        self.course.refresh_from_db()
        card = reverse("embed_card", args=[self.course.share_token])
        self.client.logout()
        page = self.client.get(card)
        self.assertContains(page, reverse("join", args=[self.course.share_token]))
        self.assertContains(page, 'target="_blank"')
        self.assertContains(page, "&lt;genes&gt;")
        self.assertIn("frame-ancestors https:", page["Content-Security-Policy"])
        self.assertNotIn("X-Frame-Options", page)
        self.assertFalse(page.cookies)

    def test_not_for_a_draft_or_an_old_link(self):
        card = reverse("embed_card", args=[self.course.share_token])
        self.assertContains(self.client.get(card), "not available", status_code=404)
        Course.objects.filter(pk=self.course.pk).update(published_at=timezone.now())
        self.course.replace_share_link()
        self.assertEqual(self.client.get(card).status_code, 404)

    def test_the_creator_is_given_the_code_with_a_link_beside_the_frame(self):
        self.client.force_login(self.course.creator)
        home = reverse("course", args=[self.course.pk])
        self.assertNotContains(self.client.get(home), "embed code")
        Course.objects.filter(pk=self.course.pk).update(published_at=timezone.now())
        page = self.client.get(home)
        # Escaped, so that the box holds the code as text.
        self.assertContains(page, "&lt;iframe src=")
        self.assertContains(page, "/embed/" + self.course.share_token)
        self.assertContains(page, "on STYK in a new tab&lt;/a&gt;")
        self.assertEqual(page["X-Frame-Options"], "DENY")
        self.assertIn("frame-ancestors 'none'", page["Content-Security-Policy"])


class WayBackTests(CourseTestCase):
    def link(self):
        return f'<p class="back"><a href="{self.page()}">'

    def test_pages_under_a_course_lead_straight_back_to_it(self):
        self.client.force_login(self.creator)
        urls = [self.page(name) for name in ("course_edit", "course_delete", "progress", "engagement", "exams")]
        urls += [self.page(name, self.block.pk)
                 for name in ("block", "block_edit", "block_delete", "objective_new", "questions", "numerical")]
        for url in urls:
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), self.link())

    def test_the_course_page_has_no_button_to_itself(self):
        self.client.force_login(self.creator)
        self.assertNotContains(self.client.get(self.page()), 'class="back"')
        # Nor when it is shown again with an error.
        self.assertNotContains(self.client.post(self.page("course_publish")), 'class="back"')


class DeletionTests(CourseTestCase):
    def test_deleting_a_course(self):
        Membership.objects.create(course=self.course, user=self.student)
        self.client.force_login(self.creator)
        self.client.get(self.page("course_delete"))
        self.assertTrue(Course.objects.exists())
        self.client.post(self.page("course_delete"))
        self.assertFalse(Course.objects.exists())
        self.assertFalse(Membership.objects.exists())

    def test_deleting_an_account_deletes_its_courses_after_saying_so(self):
        self.client.force_login(self.creator)
        self.assertContains(self.client.get(reverse("account_delete")), "Your 1 course will be deleted")
        self.client.post(reverse("account_delete"))
        self.assertFalse(Course.objects.exists())

    def test_deleting_a_student_keeps_the_course(self):
        Membership.objects.create(course=self.course, user=self.student)
        self.client.force_login(self.student)
        self.client.post(reverse("account_delete"))
        self.assertTrue(Course.objects.exists())
        self.assertFalse(Membership.objects.exists())

    def test_name_can_be_changed(self):
        self.client.force_login(self.creator)
        self.client.post(reverse("account"), {"name": "Dr Cleo"})
        self.creator.refresh_from_db()
        self.assertEqual(self.creator.name, "Dr Cleo")


class TakedownTests(CourseTestCase):
    def setUp(self):
        super().setUp()
        self.publish()
        Membership.objects.create(course=self.course, user=self.student)
        self.old_link = self.join_url()

    def run_command(self, *args):
        out = StringIO()
        call_command("takedown", *args, stdout=out)
        return out.getvalue()

    def test_looking_changes_nothing(self):
        self.assertIn("State: published", self.run_command(str(self.course.pk)))
        self.course.refresh_from_db()
        self.assertIsNone(self.course.taken_down_at)

    def test_a_taken_down_course_is_closed_to_students_and_cannot_be_republished(self):
        self.run_command(self.old_link, "--reason", "Reported as copied.")
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.page()).status_code, 404)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self.old_link).status_code, 404)

        self.client.force_login(self.creator)
        self.assertContains(self.client.get(self.page()), "Reported as copied.")
        self.client.post(self.page("course_publish"), {"agree": "on"})
        self.course.refresh_from_db()
        self.assertFalse(self.course.is_published)
        self.client.post(self.page("course_edit"), {"title": "Renamed"})
        self.course.refresh_from_db()
        self.assertFalse(self.course.is_published)
        self.assertIsNotNone(self.course.taken_down_at)

    def test_lifting_allows_publishing_but_does_not_publish_or_revive_the_link(self):
        self.run_command(str(self.course.pk), "--reason", "Checking.")
        self.run_command(str(self.course.pk), "--lift")
        self.course.refresh_from_db()
        self.assertEqual((self.course.is_published, self.course.taken_down_at), (False, None))
        self.assertNotEqual(self.join_url(), self.old_link)

    def test_a_reason_is_required_and_the_course_must_exist(self):
        for args in ((str(self.course.pk), "--reason", "  "), ("999999",)):
            with self.assertRaises(CommandError):
                self.run_command(*args)


class ObjectiveOrderTests(CourseTestCase):
    def setUp(self):
        super().setUp()
        self.first, self.second = (
            Objective.objects.create(block=self.block, text=text, notes="n", position=position)
            for position, text in enumerate(["First", "Second"], start=1))

    def move(self, objective, direction):
        url = self.page("objective_move", self.block.pk, objective.pk)
        return self.client.post(url, {"direction": direction})

    def order(self):
        return list(self.block.objectives.values_list("text", flat=True))

    def test_the_creator_reorders_without_changing_anyones_score(self):
        self.client.force_login(self.creator)
        version = self.block.objectives_version
        self.move(self.second, "up")
        self.assertEqual(self.order(), ["Second", "First"])
        self.move(self.second, "up")
        self.move(self.first, "sideways")
        self.assertEqual(self.order(), ["Second", "First"])
        self.block.refresh_from_db()
        self.assertEqual(self.block.objectives_version, version)

    def test_nobody_else_can(self):
        self.client.force_login(self.stranger)
        self.assertEqual(self.move(self.second, "up").status_code, 404)
        self.assertEqual(self.order(), ["First", "Second"])

    def test_the_page_moves_it_in_place_and_is_only_told_it_was_saved(self):
        self.client.force_login(self.creator)
        url = self.page("objective_move", self.block.pk, self.second.pk)
        reply = self.client.post(url, {"direction": "up"}, headers={"X-STYK-Move": "1"})
        self.assertEqual(reply.status_code, 204)
        self.assertEqual(self.order(), ["Second", "First"])


class BlockOrderTests(CourseTestCase):
    def test_the_creators_page_lists_blocks_in_their_saved_order(self):
        # The page counts objectives, which groups the query and drops the model's own ordering.
        self.client.force_login(self.creator)
        second = add_block(self.course, "Lecture 2")
        third = add_block(self.course, "Lecture 3")
        self.client.post(self.page("block_move", third.pk), {"direction": "up"})
        self.client.post(self.page("block_move", third.pk), {"direction": "up"})
        page = self.client.get(self.page()).content.decode()
        self.assertEqual(sorted(("Lecture 1", "Lecture 2", "Lecture 3"), key=page.index),
                         ["Lecture 3", "Lecture 1", "Lecture 2"])
        self.assertTrue(second.pk)

    def test_the_page_moves_it_in_place_and_is_only_told_it_was_saved(self):
        self.client.force_login(self.creator)
        second = add_block(self.course, "Lecture 2")
        reply = self.client.post(self.page("block_move", second.pk), {"direction": "up"},
                                 headers={"X-STYK-Move": "1"})
        self.assertEqual(reply.status_code, 204)
        self.assertEqual(list(self.course.blocks.values_list("title", flat=True)), ["Lecture 2", "Lecture 1"])

    def test_without_the_script_it_still_redirects(self):
        self.client.force_login(self.creator)
        second = add_block(self.course, "Lecture 2")
        reply = self.client.post(self.page("block_move", second.pk), {"direction": "up"})
        self.assertRedirects(reply, self.page())
