"""After an outline has queued its drafts: wait for them, write each block's worked questions, check every
block, and publish those that pass, with a digest of what needs a person.

Publishing without the owner looking first is the owner's choice for the A level courses (December 2026): the
checks here are what stands in for the review. A block that fails one is left unpublished and named.
"""

import re
import time

from django.utils import timezone

from courses.templatetags.richtext import maths_problem
from drafting import uk_terms
from drafting.models import DraftJob
from practice.models import NumericalRun
from practice.needs import needs
from practice.numerical import jobs

FEWEST_OBJECTIVES = 3
# Two objectives that share this much of their meaningful words are probably the same idea.
OVERLAP = 0.6
STOP = set("a an and any as at by each for from given in is it its of on or the then their to using with "
           "between how what when which whether that this these those be are can use from into".split())


def finish(course, blocks, publish, wait=lambda: time.sleep(5), say=print, subject=None, write=None):
    """Write worked questions for each of `blocks`, then check them and publish those that pass if `publish`.

    Returns the digest as a list of lines. Stops early, saying so, when the month's allowance is used up.
    """
    write = write or write_questions
    wait_for_drafts(blocks, wait)
    digest, out_of_money = [], False
    for block in blocks:
        block.refresh_from_db()
        if not block.objectives.exists():
            digest.append(f"{block.title}: NOT DRAFTED. {_failure(block)}")
            continue
        if not out_of_money:
            say(f"Writing worked questions for {block.title}")
            out_of_money = not write(block, say)
        blocking, notes = problems(block, subject)
        status = "left unpublished"
        if block.published_at:
            status = "already published"
        elif publish and not blocking:
            block.published_at = timezone.now()
            block.save(update_fields=["published_at"])
            status = "PUBLISHED"
        digest.append(f"{block.title}: {status}. {block.objectives.count()} objectives, "
                      f"{_live_templates(block)} worked-question templates."
                      + "".join(f"\n    STOPPED: {b}" for b in blocking) + "".join(f"\n    note: {n}" for n in notes))
    if out_of_money:
        digest.append("The month's allowance for writing questions ran out. Run again later to finish.")
    return digest


def wait_for_drafts(blocks, wait, longest=3600):
    waited = 0
    while DraftJob.active().filter(block__in=blocks).exists() and waited < longest:
        wait()
        waited += 5


def write_questions(block, say=print):
    """Write templates for each objective that needs a calculation and has never had any. False if the
    allowance ran out. An objective with nothing to calculate costs no call."""
    objectives = list(block.objectives.all())
    wanted = needs(block, objectives)
    waiting = [o.pk for o in objectives if wanted[o.pk][1] and not o.numerical_templates.exists()]
    if not waiting:
        return True
    run = NumericalRun.objects.create(block=block, waiting=waiting, progressed_at=timezone.now())
    while jobs.step(run.pk):
        pass
    run.refresh_from_db()
    say(f"  kept {run.kept}, rejected {sum(run.rejected.values()) if run.rejected else 0}")
    return run.message != jobs.OUT_OF_MONEY


def problems(block, subject=None):
    """(what stops it being published, what a person might want to look at)."""
    blocking, notes = [], []
    objectives = list(block.objectives.all())
    if len(objectives) < FEWEST_OBJECTIVES:
        blocking.append(f"only {len(objectives)} objective(s)")
    for o in objectives:
        text = f"{o.text}\n{o.notes}"
        if maths_problem(o.text, o.notes):
            blocking.append(f"maths that does not display: {o.text[:60]}")
        if subject:
            word = subject.american_wording(text) or subject.beyond_a_level(text)
            if word:
                blocking.append(f"\"{word}\" in: {o.text[:60]}")
    if not _live_templates(block) and any(n[1] for n in needs(block, objectives).values()):
        notes.append("no worked questions were kept, so students get ideas only")
    wanted = needs(block, objectives)
    for o in objectives:
        if wanted[o.pk][1] and not o.numerical_templates.filter(retired_at=None).exists():
            notes.append(f"no worked questions for: {o.text[:70]}")
    notes += _overlaps(block)
    last = block.jobs.first()
    if last and last.message:
        notes.append(last.message)
    return blocking, notes


def _live_templates(block):
    from practice.models import NumericalTemplate
    return NumericalTemplate.objects.filter(objective__block=block, retired_at=None).count()


def _failure(block):
    last = block.jobs.first()
    return last.message if last and last.message else "No draft was made."


def _words(text):
    return {w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP and len(w) > 2}


def _overlaps(block):
    """Objectives in this block that say much the same as another objective in its module."""
    mine = list(block.objectives.all())
    others = [o for o in type(mine[0]).objects.filter(block__course=block.course, block__week=block.week)
              .exclude(pk__in=[m.pk for m in mine]).select_related("block")] if mine else []
    notes = []
    for i, a in enumerate(mine):
        wa = _words(a.text)
        pool = [(b, "this block") for b in mine[i + 1:]] + [(b, b.block.title) for b in others]
        for b, where in pool:
            wb = _words(b.text)
            if wa and wb and len(wa & wb) / len(wa | wb) >= OVERLAP:
                notes.append(f"overlaps {where}: \"{a.text[:50]}\" and \"{b.text[:50]}\"")
    return notes
