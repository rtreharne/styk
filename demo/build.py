"""Make a demonstration copy of a course, and remove it again. The source is only read."""

import random
import secrets
from datetime import datetime, time, timedelta

from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from courses.models import Block, Course, Membership, Objective
from demo import simulate
from demo.models import DemoCourse, DemoStudent
from practice.models import Question, Serving, SprintName, SprintRun
from practice.names import three_words
from practice.needs import needs

# Reserved by the internet standards: no such address can exist.
DOMAIN = "@demo.invalid"
SPRINT_MCQ = 10


class CannotDo(Exception):
    """The message is shown to the operator."""


def _copy(source, operator, when):
    """The course, its published blocks, objectives and questions. Calculations are left out."""
    course = Course.objects.create(
        creator=operator, title=f"{source.title[:180]} (demo data)",
        description="Demonstration data. The students in this course are invented.",
        half_life_days=source.half_life_days, written_answers=source.written_answers,
        written_every=source.written_every, conceptual_needed=source.conceptual_needed, published_at=when,
    )
    for block in source.blocks.exclude(published_at=None).order_by("position", "pk"):
        copied = Block.objects.create(course=course, title=block.title, position=block.position,
                                      published_at=when, written_answers=block.written_answers)
        for objective in block.objectives.all():
            new = Objective.objects.create(
                block=copied, text=objective.text, notes=objective.notes, position=objective.position,
                conceptual_needed=objective.conceptual_needed)
            Question.objects.bulk_create(
                Question(objective=new, kind=q.kind, stem=q.stem, options=q.options, rubric=q.rubric,
                         explanation=q.explanation)
                for q in objective.questions.filter(retired_at=None).exclude(kind=Question.Kind.NUM))
    return course


def _students(demo, count):
    password = make_password(None)
    tag = secrets.token_hex(4)
    users = User.objects.bulk_create([
        User(email=f"demo-{tag}-{n}{DOMAIN}", name=f"Demo student {n}", password=password,
             # Cannot sign in, whatever happens.
             is_active=False, age_confirmed_at=timezone.now())
        for n in range(1, count + 1)
    ])
    DemoStudent.objects.bulk_create([DemoStudent(demo=demo, user=user) for user in users])
    return users


def _serving(rng, student, objective, question, at, right, eligible):
    chosen, order = None, []
    if question.options:
        order = list(range(len(question.options)))
        rng.shuffle(order)
        correct = [i for i, option in enumerate(question.options) if option["correct"]]
        wrong = [i for i in order if i not in correct]
        chosen = correct if right or not wrong else [rng.choice(wrong)]
    return Serving(
        student=student, block_id=objective.block_id, objective=objective, question=question, option_order=order,
        opened_at=at - timedelta(seconds=rng.randint(8, 60)), viewed_at=at - timedelta(seconds=5),
        submitted_at=at, chosen=chosen, correct=right, ineligible="" if eligible else "clipboard")


def _sprints(rng, course, students, start, now):
    """Only the keenest, a handful of them many times."""
    blocks = [b for b in course.blocks.all()
              if Question.objects.filter(objective__block=b, kind="mcq").count() >= SPRINT_MCQ]
    if not blocks or not students:
        return 0
    days, weights = zip(*simulate.day_weights(start, timezone.localdate(now)))
    taken = set(SprintName.objects.values_list("name", flat=True))
    names, runs = [], []
    for number, student in enumerate(students):
        name = three_words()
        while name in taken:
            name = three_words()
        taken.add(name)
        names.append(SprintName(student=student, name=name))
        keen = number < max(len(students) // 8, 1)
        skill = rng.uniform(5, 18) if keen else rng.uniform(2, 9)
        for _ in range(rng.randint(12, 28) if keen else rng.randint(1, 5)):
            right = min(int(rng.expovariate(1 / skill)), 40)
            at = simulate.moment(rng, rng.choices(days, weights)[0], now)
            runs.append(SprintRun(
                student=student, block=rng.choice(blocks), right=right, wrong=3,
                points=sum(100 + rng.randint(15, 90) for _ in range(right)), started_at=at,
                ended_at=min(at + timedelta(seconds=25 * (right + 3)), now)))
    SprintName.objects.bulk_create(names)
    SprintRun.objects.bulk_create(runs)
    return len(runs)


@transaction.atomic
def make(source, operator, count, average, start, spread=18, now=None, seed=None):
    now = now or timezone.now()
    if source.creator_id != operator.pk or DemoCourse.objects.filter(course=source).exists():
        raise CannotDo("Demonstration copies are made only from your own real courses.")
    # One at a time for each source.
    Course.objects.select_for_update().get(pk=source.pk)
    if DemoCourse.objects.filter(source=source).exists():
        raise CannotDo("This course already has a demonstration copy. Remove it first.")
    if not start < timezone.localdate(now):
        raise CannotDo("The start date must be before today.")
    seed = seed if seed is not None else secrets.randbits(32)
    rng = random.Random(seed)
    began = timezone.make_aware(datetime.combine(start, time(8)))
    course = _copy(source, operator, began)

    objectives, banks, need, block_of = [], [], [], []
    for number, block in enumerate(course.blocks.order_by("position", "pk")):
        block.course = course
        mine = list(block.objectives.all())
        wanted = needs(block, mine)
        for objective in mine:
            bank = list(objective.questions.all())
            if bank:
                objectives.append(objective)
                banks.append(bank)
                need.append(wanted[objective.pk])
                block_of.append(number)
    if not objectives:
        raise CannotDo("The course needs a published block with questions.")

    demo = DemoCourse.objects.create(course=course, source=source)
    users = _students(demo, count)
    Membership.objects.bulk_create([Membership(course=course, user=user) for user in users])
    joined = list(Membership.objects.filter(course=course, user__in=users))
    for membership in joined:
        membership.joined_at = began + timedelta(days=min(rng.expovariate(1 / 4), (now - began).days))
    Membership.objects.bulk_update(joined, ["joined_at"])

    practising = users[: count - round(count * simulate.NEVER_SHARE)]
    answers, reached, varied = simulate.cohort(
        seed, len(practising), average, spread, block_of, need, start, now, course.half_life_days)
    servings = []
    for student, mine in zip(practising, answers):
        asked = {}
        for index, at, right, eligible in mine:
            # Each answer in turn takes the next question, as practice asks unseen ones first.
            asked[index] = asked.get(index, rng.randrange(len(banks[index]))) + 1
            question = banks[index][asked[index] % len(banks[index])]
            servings.append(_serving(rng, student, objectives[index], question, at, right, eligible))
    Serving.objects.bulk_create(servings, batch_size=2_000)
    keen = rng.sample(practising, round(len(practising) * simulate.SPRINT_SHARE))
    runs = _sprints(rng, course, keen, start, now)

    demo.summary = {"students": count, "practised": len(practising), "answers": len(servings),
                    "average": round(reached), "spread": round(varied), "sprinters": len(keen) if runs else 0, "sprints": runs}
    demo.save(update_fields=["summary"])
    return demo


@transaction.atomic
def remove(demo, operator):
    """The invented students and the copy, and nothing else."""
    if demo.course.creator_id != operator.pk:
        raise CannotDo("That is not yours to remove.")
    invented = User.objects.filter(
        pk__in=demo.students.values("user_id"), email__endswith=DOMAIN, is_active=False)
    course = demo.course
    invented.delete()
    course.delete()
