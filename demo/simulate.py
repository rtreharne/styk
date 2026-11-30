"""Invent how a cohort might have practised: who answered what, when, and whether rightly.

Nothing here touches the database. Each student is given a course score to reach, from the
distribution asked for, and a history is built that reaches it. Use is lumpy: quiet weekends,
some weekdays far busier than others, and a great rush to a deadline on the last day.
"""

import math
import random
from datetime import datetime, time, timedelta

from django.utils import timezone

from practice.scoring import coverage_at, tally

# The shares of students, from 520: some join and never practise; a few take to sprints.
NEVER_SHARE, SPRINT_SHARE = 50 / 520, 0.08
# Monday to Sunday: two teaching days stand out, and weekends are nearly empty.
WEEKDAYS = (1.0, 2.2, 0.45, 1.8, 0.35, 0.03, 0.06)
LOWEST, HIGHEST = 0.03, 0.97


def day_weights(start, end):
    """[(date, weight), ...]. The same dates always give the same weights."""
    weights = []
    for number in range((end - start).days + 1):
        day = start + timedelta(days=number)
        # Weeks differ from one another.
        busy_week = random.Random(day.isocalendar()[:2].__repr__()).uniform(0.45, 1.6)
        weight = WEEKDAYS[day.weekday()] * busy_week
        weight *= 1 + 3 * math.exp(-number / 3)  # Launch.
        # The rush, which weekends feel far less.
        weight *= 1 + (8 if day.weekday() >= 5 and day != end else 40) * math.exp(-(end - day).days / 2.5)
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


def _clamp(value, low=LOWEST, high=HIGHEST):
    return min(max(value, low), high)


def targets(rng, count, average, spread):
    """Course scores to reach, 0 to 1, with this mean and spread (both in points)."""
    drawn = [rng.gauss(0, spread / 100) for _ in range(count)]
    centre = average / 100
    # Cutting off the ends moves the mean, so shift until it is back.
    for _ in range(8):
        found = [_clamp(centre + value) for value in drawn]
        centre += average / 100 - sum(found) / count
    return [_clamp(centre + value) for value in drawn]


class _Days:
    def __init__(self, start, now):
        self.days, self.weights = zip(*day_weights(start, timezone.localdate(now)))
        self.start, self.now = timezone.make_aware(datetime.combine(start, time(8))), now

    def draw(self, rng):
        """A moment, by how busy each day is."""
        return max(moment(rng, rng.choices(self.days, self.weights)[0], self.now), self.start)

    def late(self, rng):
        """A moment in the last five days."""
        recent = range(len(self.days))[-5:]
        day = self.days[rng.choices(recent, [self.weights[i] for i in recent])[0]]
        return max(moment(rng, day, self.now), self.start)


def _sessions(rng, days, keenness, coverage):
    """The few occasions on which one student sits down to practise, oldest first."""
    sessions = [days.draw(rng) for _ in range(1 + int(keenness * 3 + rng.random() * 2))]
    # Few reach a high score without coming back for the deadline.
    if coverage > 0.45 or rng.random() < keenness:
        sessions.append(days.late(rng))
    return sorted(sessions)


def _covering(rng, days, sessions, count, wanted, half_life):
    """{objective: when it was last got right}, whose coverage adds up to about `wanted` of `count`."""
    def value(at):
        return coverage_at(at, days.now, half_life)

    covered, got = {}, 0.0
    for objective in rng.sample(range(count), count):
        short = wanted - got
        if short <= 0.1:
            break
        at = rng.choice(sessions)
        if value(at) > short + 0.15:
            at = min(sessions, key=lambda session: abs(value(session) - short))
        covered[objective], got = at, got + value(at)
    # Where fading left it short, go over the stalest again at the latest session.
    for objective in sorted(covered, key=covered.get):
        if got >= wanted - 0.1:
            break
        got += value(sessions[-1]) - value(covered[objective])
        covered[objective] = sessions[-1]
    return covered


def student_answers(seed, target, objectives, days, half_life):
    """[(objective index, time, right, eligible), ...] in time order, scoring about `target`.

    `objectives` is [block index, ...], one for each objective.
    """
    rng = random.Random(seed)
    answers = []
    keenness = _clamp(rng.gauss(0.2 + target / 2, 0.15), 0.1, 1)
    sessions = _sessions(rng, days, keenness, target)

    def during(session):
        """A moment within that sitting, never in the future."""
        return min(session + timedelta(seconds=rng.randint(0, 1_500)), days.now)

    for block in sorted(set(objectives)):
        mine = [i for i, b in enumerate(objectives) if b == block]
        score = _clamp(target + rng.gauss(0, 0.04))
        # Score is mastery times coverage, so neither can be less than it.
        mastery = _clamp(math.sqrt(score) + rng.gauss(0.03, 0.04), score + 0.01, 0.99)
        coverage = min(score / mastery, 1)
        covered = _covering(rng, days, sessions, len(mine), coverage * len(mine), half_life)
        counted = {number: during(session) for number, session in covered.items()}
        answers += [(mine[number], at, True, True) for number, at in counted.items()]
        extra = rng.randint(1, 4) + int(keenness * rng.randint(4, 18))
        total = max(len(covered) + extra, round(len(covered) / mastery))
        right = min(max(round(mastery * total), len(covered)), total)
        # More right answers come before the one that counts, so that they change no coverage.
        for _ in range(right - len(covered) if covered else 0):
            number = rng.choice(list(covered))
            before = [s for s in sessions if s < covered[number]]
            at = during(rng.choice(before)) if before and rng.random() < 0.5 else (
                max(counted[number] - timedelta(seconds=rng.randint(30, 600)), days.start))
            answers.append((mine[number], at, True, True))
        for _ in range(total - right):
            answers.append((rng.choice(mine), during(rng.choice(sessions)), False, rng.random() > 0.03))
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


def cohort(seed, count, average, spread, objectives, need, start, now, half_life):
    """(answers of each practising student, mean course score, standard deviation), in points.

    Histories do not land exactly on their targets, so what comes out is measured and the aim
    corrected until it is what was asked for.
    """
    days = _Days(start, now)
    aim, width, best = average, spread, None
    for _ in range(6):
        made = [student_answers(f"{seed}:{n}", target, objectives, days, half_life)
                for n, target in enumerate(targets(random.Random(seed), count, aim, width))]
        scores = [100 * course_score(answers, objectives, need, now, half_life) for answers in made]
        mean = sum(scores) / len(scores)
        found = math.sqrt(sum((score - mean) ** 2 for score in scores) / len(scores))
        miss = abs(mean - average) + abs(found - spread) / 2
        if best is None or miss < best[0]:
            best = (miss, made, mean, found)
        if miss < 1:
            break
        aim = min(max(aim + average - mean, 10), 90)
        width = min(max(width + spread - found, 1), 45)
    return best[1:]
