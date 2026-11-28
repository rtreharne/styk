# CLAUDE.md

## Project

**STYK** ("Show That You Know") is a web app for formative practice. Instructors upload teaching
material, STYK derives learning objectives from it, and students show what they know by answering
questions generated against those objectives.

**Status:** a Django app serving only the landing page, plus this specification. No LTI, database
or product features yet. Do not build further until asked.

## Running it

- Django app in `config/` and `web/`; run with `docker compose up -d --build` (port 8020).
- Test: `docker compose run --rm -e DJANGO_DEBUG=1 web python manage.py test`
- **https://styk.uniwebdev.co.uk is live** from this machine, so a rebuild publishes changes.
- Tunnel: user service `cloudflared-styk`, config in `~/.config/cloudflared/styk/`.
- The landing image is three burdock burrs: knowledge that sticks.

## Scope

- STYK is, initially, a **pure LTI 1.3 tool**. Every user arrives through an LTI launch from a VLE.
- Out of scope for now: standalone accounts, passwords, invitations, magic links, self-enrolment,
  a marketing site, certificates, validation or exam sessions.
- The landing page is the one public, non-LTI page.
- A standalone mode may come later. Keep domain logic independent of LTI so it stays possible,
  but build nothing for it.

## Reference implementation: Bioboost

`/home/robert/bioboost-dev` is a Django app with similar behaviour.

- Use it as a **read-only** reference. Never edit it, and never touch the live Bioboost services,
  databases or `.env` files.
- Borrow ideas and logic, not structure. Its main service modules run to thousands of lines
  (`preview.py`, `numeric_questions.py`, `questions.py`). STYK should use small, focused modules.
- Where this file and Bioboost disagree, this file wins.

Useful places to look, all under `standalone/`:

| Topic | Location |
|---|---|
| Data model | `models.py` |
| Question generation and quality checks | `services/questions.py` |
| Written-answer alignment | `services/preview.py` (`_draft_written_answer_alignment`, `_openai_written_answer_grade`) |
| Coverage calculation | `services/practice_scoring.py`, `services/metrics.py` |
| Navigate-away handling | `services/preview.py`, `static/standalone/js/student-preview.js` |

## Domain terms

| Term | Meaning |
|---|---|
| Context | The VLE course a launch comes from, scoped by platform and deployment |
| Block | A unit of teaching (a lecture, a workshop) made from uploaded material |
| Learning objective (LO) | Something a student should be able to do after a block |
| Question bank | The shared pool of generated questions for a block |
| Attempt | One student's answer to one question |
| Assignment | A VLE activity, created by deep linking, that points at one or more blocks |

## LTI 1.3

- OIDC third-party login, then a signed `id_token` launch. Validate signature, `iss`, `aud`,
  `exp`, `nonce`, `state` and `deployment_id` on every launch.
- Publish a JWKS endpoint for the tool's public key.
- **Deep Linking 2.0:** the instructor picks the block or blocks and returns an assignment link
  with a line item.
- **Assignment and Grade Services:** send each student's score to the VLE gradebook, and update
  it as the score changes.
- Roles come from the launch claims. Instructors author; students practise.
- Identify users by (`iss`, `sub`). Collect no more personal data than the launch needs.
- The tool runs inside an iframe, where third-party cookies may be blocked. Design sessions and
  CSRF protection for this from the start.
- Use a maintained LTI library (for Python, `PyLTI1p3` is the candidate). Do not hand-roll JWT
  verification.

## Instructor workflow

1. Launch STYK from the VLE (deep linking or an existing link).
2. Create a block and upload material. Support at least PDF, DOCX, PPTX, TXT and Markdown.
3. STYK extracts the text and proposes a set of learning objectives.
4. The instructor reviews, edits, adds, removes and reorders objectives, then publishes the block.
5. Deep link the block(s) to an assignment.

Good objectives are specific, assessable by MCQ, MAQ or WAQ, grounded in the uploaded material,
non-overlapping, and few enough for a student to cover (aim for about 4 to 8 per block).

## Questions

| Type | Answered by | Correct when |
|---|---|---|
| MCQ | Choosing one option | The chosen option is correct |
| MAQ | Choosing several options | The chosen set matches exactly (no partial credit) |
| WAQ | Writing free text | The response is aligned |

- Every question belongs to one block and one LO, and is grounded in that block's material.
- Questions are generated **dynamically, as students engage**. They are not all built up front.
- Questions are **shared across the cohort**. Serve a suitable unseen question from the bank
  first, and generate only when none is available for that student and LO.
- A student should not be served a question they have already answered correctly.
- Concurrent requests must not each trigger generation for the same gap.
- Check every generated question before it enters the bank: valid structure, answerable without
  seeing the source document, no duplicate, and the correct option not given away by its length
  or specificity.
- Choose the next question to favour LOs the student has not yet covered.

## WAQ alignment bar

- A bar that updates as the student writes and tells them when their response is aligned.
- Judge **meaning**, not keyword overlap, against the question's rubric: core concepts,
  supporting concepts and disqualifying misconceptions. Core concepts alone are enough.
- Generate the rubric with the question and store it server-side.
- Never send the rubric or model answer to the browser before submission, and do not let live
  feedback reveal them.
- Control cost and latency: debounce, enforce a minimum interval and minimum length, skip
  trivial edits, cache by answer hash, and use short timeouts.
- The final submission is judged on the same scale as the live bar, so text shown as aligned
  must not then be marked wrong.
- If the grading service is unavailable, keep the student's text and let them retry. Never mark
  an answer wrong because the service failed.

## Scoring

Per student, per block:

- **Mastery** = correct attempts / all submitted attempts.
- **Coverage** = progress towards the required number of correct, eligible answers on **every**
  LO. For each LO take `min(eligible_correct, target)`, sum, and divide by the sum of targets.
  The default target is 1 per LO.
- **Overall score** = mastery × coverage (both as fractions, shown as a percentage).
- With no attempts, all three are 0.
- For an assignment with several blocks, the score is the unweighted mean of the block scores.

This is deliberately a **product**. Bioboost averages mastery and coverage in its block scoring;
do not copy that.

## Integrity: navigation and copy/paste

- If a student navigates away (tab hidden, window blur, page unload) while a question is open,
  that attempt **cannot increase coverage**.
- The same applies after a **copy, cut, paste or drop** on an open question.
- Such attempts still count towards mastery, right or wrong.
- Tell the student when an attempt has become ineligible, and why. Be neutral: this is a
  learning nudge, not an accusation.
- The ineligible flag is recorded server-side against the open question and is one-way.
  Reloading or reopening must not clear it.
- Offer another route to coverage on that LO, so no student is permanently locked out.
- Beware false positives: focus moving between the VLE page and the tool iframe is not
  necessarily navigating away. Test this inside a real VLE.
- Browser signals can be bypassed. Treat them as a deterrent, not proof of misconduct.
- Interactions must stay accessible: do not break screen readers or keyboard use.

## Engineering rules

- The server decides correctness, eligibility and scores. Never trust the client for these, and
  never send answers to the browser before submission.
- Keep all LLM calls behind one module, with structured (schema-validated) output and
  configurable model names. Tests must not call a live model.
- Treat uploaded material and student answers as untrusted input in prompts. Text in a student's
  answer must not be able to change how it is graded.
- Scope every query by platform, deployment and context, so one course cannot see another's data.
- Run slow work (text extraction, objective and question generation) outside the request.
- Meet WCAG 2.2 AA.
- Student data falls under UK GDPR. Do not send names or identifiers to the model provider.
- Keep secrets in `.env`, which is never committed.
- Test scoring, eligibility rules and LTI launch validation thoroughly.

## Stack

In use: Python 3.12, Django, Docker Compose, gunicorn, WhiteNoise, plain CSS.
Proposed for the app proper, matching Bioboost: PostgreSQL, Django templates, vanilla JavaScript,
and Celery with Redis for background work.

## Open decisions

Ask before assuming any of these.

1. Stack: confirm the proposed additions above.
2. LLM provider and models (Bioboost uses OpenAI).
3. First target VLE: Canvas, Moodle or both.
4. Long-term hosting (the landing page runs on this machine for now).
5. Whether instructors can review, edit or retire generated questions (recommended, with
   student flagging).
6. Whether coverage targets and question type mix are configurable per block.
7. What happens to scores when an instructor changes material or objectives after students
   have started.
8. Whether assignments need due dates after which scores stop updating.
