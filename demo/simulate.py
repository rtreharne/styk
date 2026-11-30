"""Invent how a cohort might have practised: who answered what, when, and whether rightly.

Nothing here touches the database. The shape is a launch bump, a quiet middle with busier
weekdays, and a steep rise to a deadline on the last day.
"""

import math
import random
from datetime import datetime, time, timedelta

from django.utils import timezone

from practice.scoring import tally

# The shares of students, from 520: some join and never practise; a few take to sprints.
NEVER_SHARE, SPRINT_SHARE = 50 / 520, 0.08


def day_weights(start, end):
    """[(date, weight), ...]."""
    weights = []
    for number in range((end - start).days + 1):
        day = start + timedelta(days=number)
        to_go = (end - day).days
        weight = 0.6 if day.weekday() >= 5 else 1.4
        weight *= 1 + 2.5 * math.exp(-number / 3)  # Launch.
        weight *= 1 + 9 * math.exp(-to_go / 2.5)  # Deadline.
        weights.append((day, weight))
    return weights


def moment(rng, day, now):
    """A time of day, mostly afternoon and evening, never after now."""
    hour = min(max(rng.gauss(16, 4), 7), 23.9)
    at = timezone.make_aware(datetime.combine(day, time())) + timedelta(hours=hour)
    if at > now:
        # Today is not over: spread what would have been later across what there has been.
        midnight = timezone.make_aware(datetime.combine(day, time()))
        at = midnight + (now - midnight) * rng.random()
    return at


def _clamp(value, low, high):
    return min(max(value, low), high)


def student_answers(seed, lift, objectives, days, weights, now):
    """[(objective index, time, right, eligible), ...] in time order.

    `objectives` is [block index, ...], one for each objective. `lift` raises or lowers everyone
    alike, and is what is tuned to reach the wanted average.
    """
    rng = random.Random(seed)
    diligence = _clamp(rng.gauss(0.55, 0.24) + lift, 0.03, 1)
    ability = _clamp(0.42 + 0.48 * diligence + rng.gauss(0, 0.08), 0.25, 0.98)
    blocks = sorted(set(objectives))
    answers = []

    def answer(objective, at):
        right = rng.random() < ability
        answers.append((objective, at, right, rng.random() > 0.03))
        return right

    # Ordinary sessions through the weeks.
    for _ in range(1 + int(diligence * 6 + rng.random() * 2)):
        at = moment(rng, rng.choices(days, weights)[0], now)
        block = rng.choice(blocks)
        mine = [i for i, b in enumerate(objectives) if b == block]
        for _ in range(rng.randint(3, 10)):
            answer(rng.choice(mine), at)
            at = min(at + timedelta(seconds=rng.randint(20, 90)), now)
    # The push before the deadline: work through what is there, trying again after a miss.
    if rng.random() < 0.5 + diligence / 2:
        recent = days[-5:]
        day = rng.choices(recent, [1, 1.5, 2.5, 4, 7][-len(recent):])[0]
        at = moment(rng, day, now)
        for objective in range(len(objectives)):
            if rng.random() < 0.15 + 0.85 * diligence:
                for _ in range(1 + int(diligence * 2)):
                    done = answer(objective, at)
                    at = min(at + timedelta(seconds=rng.randint(20, 90)), now)
                    if done:
                        break
    return sorted(answers, key=lambda a: a[1])


def course_score(answers, objectives, need, now, half_life):
    """The student's course score, 0 to 1, worked out as the app does."""
    totals = []
    for block in sorted(set(objectives)):
        mine = [a for a in answers if objectives[a[0]] == block]
        index = [i for i, b in enumerate(objectives) if b == block]
        # Each answer stands for a different question.
        coverage = sum(
            tally([(n, "mcq", at) for n, (o, at, right, eligible) in enumerate(mine)
                   if o == i and right and eligible], need[i], now, half_life).coverage
            for i in index
        ) / len(index)
        mastery = sum(a[2] for a in mine) / len(mine) if mine else 0
        totals.append(mastery * coverage)
    return sum(totals) / len(totals)


def cohort(seed, count, average, objectives, need, start, now, half_life):
    """[answers of each practising student], tuned so that their mean course score is `average`."""
    days, weights = zip(*day_weights(start, timezone.localdate(now)))

    def make(lift):
        return [student_answers(f"{seed}:{n}", lift, objectives, days, weights, now) for n in range(count)]

    def mean(made):
        return 100 * sum(course_score(a, objectives, need, now, half_life) for a in made) / len(made)

    low, high, best = -0.8, 0.8, None
    for _ in range(9):
        lift = (low + high) / 2
        made = make(lift)
        found = mean(made)
        if best is None or abs(found - average) < abs(best[0] - average):
            best = (found, made)
        if abs(found - average) < 0.5:
            break
        low, high = (lift, high) if found < average else (low, lift)
    return best[1], best[0]
