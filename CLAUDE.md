# CLAUDE.md

## Project

**STYK** ("Show That You Know") is a web app for formative practice. A creator uploads teaching
material, STYK turns it into learning objectives and notes, and students show what they know by
answering questions generated against those objectives.

The first creators STYK is designed for are **lecturers**. Any signed-in user can create a course.

**Status:** build steps 1 to 5 are done: sign-in; courses and share links; drafting objectives from
uploads within the spending limits; multiple-choice and multiple-answer practice with scoring,
coverage decay and the integrity rules; and written-answer questions with the alignment bar and
their on/off switches. Build one step
at a time, and only when asked.

1. Sign-in and accounts (done)
2. Courses, blocks and share links (done)
3. Spend cap, then upload, drafting, deletion, review and publish (done)
4. MCQ and MAQ practice, scoring, decay and integrity (done)
5. WAQ and the alignment bar (done)
6. Pilot readiness: flags, anonymous totals, takedown, terms and privacy, backups, security and
   accessibility
7. Branding
8. Copying courses

## Running it

- Django project in `config/`; apps `accounts/` (sign-in), `courses/`, `drafting/` (upload to objectives), `practice/` (question
  bank, scoring, eligibility), `llm/` (all model calls and spending limits) and `web/`; PostgreSQL, Celery and Redis.
- Develop on a separate copy at http://localhost:8021:
  `STYK_PORT=8021 docker compose -p styk-dev up -d --build`
- Test: `docker compose -p styk-dev build web && docker compose -p styk-dev run --rm web python manage.py test`
- Deploy to the live site (port 8020): `docker compose up -d --build`. Ask first.
- **https://styk.uniwebdev.co.uk is live** from this machine, so a rebuild publishes changes.
- Tunnel: user service `cloudflared-styk`, config in `~/.config/cloudflared/styk/`.
- The landing image is three burdock burrs: knowledge that sticks.

## Scope of the first version

In:

- Sign-in with Google or GitHub.
- Creating courses, publishing them, and sharing them by link.
- Free, openly licensed courses only.
- Paper exams: a creator prints a question paper and marks it with Print Scan Grade.
- Practice with MCQ, MAQ and WAQ questions, with scores.
- Branding a course with its creator's colours, fonts and logo.
- Copying another creator's course.
- Users aged **18 and over**.

Out for now:

- **Payments** of any kind (see "Later").
- A public course catalogue or search.
- Password accounts, certificates, online exam or validation sessions.

## Domain terms

| Term | Meaning |
|---|---|
| Course | A creator's set of blocks (a "STYK set") |
| Creator | The user who made a course and can edit it |
| Student | A user who joined a course by its link. One user can be both, in different courses |
| Block | A unit of teaching, such as a lecture or workshop |
| Learning objective (LO) | Something a student should be able to do after a block |
| Notes | Factual notes in new words, per LO, from which questions are generated |
| Question bank | The shared pool of generated questions for a block |
| Attempt | One student's answer to one question |

## Accounts and access

- Sign in with **Google** (OpenID Connect) or **GitHub** (OAuth). No passwords.
- Use a maintained library (`django-allauth` is the candidate). Do not hand-roll OAuth.
- Never merge two accounts just because their email addresses match, unless both providers have
  verified it.
- Users must be 18 or over, and confirm this at sign-up. Allowing under-18s would bring the model
  provider's rules for products serving minors and the ICO Children's Code. A tick is self-declared:
  it does not by itself settle whether children are likely to access STYK (Online Safety Act).
- Collect only what is needed to identify a returning user. Users can delete their account, which also deletes
  the courses they created.
- A published course is joined through its share link, after signing in. It is not listed publicly.
  The creator can revoke and replace the link.

## Creator workflow

1. Sign in and create a course.
2. Add a block and upload material (PDF, DOCX, PPTX, TXT or Markdown).
3. Confirm they have the right to use the material and to share the results openly.
4. STYK drafts learning objectives and notes, then **deletes the upload**.
5. The creator reviews and edits the objectives and notes, then publishes the block. Students see
   its objectives, not its notes. Uploading again replaces the block's objectives and notes.
6. Share the course link.

Good objectives are specific, assessable by MCQ, MAQ or WAQ, grounded in the material,
non-overlapping, and few enough for a student to cover (aim for about 4 to 8 per block).

## Copyright and licensing

**STYK must not store uploaded material.** Only objectives, notes and questions are kept.

- Uploads are held in memory and a memory-only volume, and the queue carries job numbers only.
  Never log exception messages from extraction or drafting: they can quote the upload.
- Delete the file and its extracted text as soon as drafting succeeds or fails. This includes temp
  files, task queue payloads, logs, error reports and backups. Do not use a model provider's file
  storage.
- Notes must be written in new words. Check them automatically for long verbatim runs from the
  source before the source is deleted. Do not keep figures or images.
- Questions are generated from the notes, so notes must be detailed enough to support them.
- To rebuild a block from its original, the creator uploads again.
- Published courses are licensed **CC BY-NC-SA 4.0**: others may copy and adapt with credit, not
  sell, and must share on the same terms. Record the creator and licence on every course.
- Provide a way to report infringing content, and to take a course down quickly.
- Deleting uploads lowers copyright risk but does not remove it. Do not describe it as a guarantee.

## Copying courses

- Any signed-in user with a course's link can copy it, edit the copy and share it.
- A copy takes the blocks, objectives, notes and questions. It does not take students, attempts,
  scores, flags or branding.
- A copy credits the original and its creator, shows what it was adapted from, and keeps
  CC BY-NC-SA 4.0. The creator cannot remove the credit or change the licence.
- Taking a course down for infringement must also find its copies.

## Branding

Creators can brand a course, in the same way as Aletheia's themes. Use
`/home/robert/aletheia` as a **read-only** reference: `tool/theme.py`, `tool/theme_views.py`,
`tool/sitescan.py`, `tool/safefetch.py` and "Institution themes" in its `CLAUDE.md`.

- A theme belongs to a course and applies to every page inside it. A creator can reuse a saved
  theme on their other courses. Never theme the landing page, sign-in or legal pages.
- **Branding needs a matching email.** A creator may brand from a website only with a verified
  email address on that domain. Public email providers do not count. A creator whose Google or
  GitHub address does not match can verify a work email by a one-time link (this needs an email
  sending service).
- The creator types a website address. STYK reads that public site without AI (a few pages,
  respecting robots.txt) and ranks colours, fonts and logos. The model only picks from those
  candidates, and the scan alone must work if the model is down. Do not use paid web search to
  find the address.
- The creator previews, edits colours, fonts and logo (or uploads or drops the logo), then saves.
  A logo can only be part of a theme for a verified domain. Nothing changes until then. "Use the plain look" resets.
- A tick confirms they may use the logo and any brand font. Self-host only openly licensed fonts;
  otherwise use the closest bundled open font.
- Fetch over https from public addresses only, with size limits and every redirect re-checked.
  Sanitise SVG logos.
- Keep text contrast at WCAG 2.2 AA whatever colours are chosen.
- Show "Powered by STYK" and the creator's name on themed courses. Branding must also be
  reportable and removable.
- Logos and brand fonts are not covered by the course's CC licence. A stored logo is the one
  uploaded file STYK keeps.

## Questions

| Type | Answered by | Correct when |
|---|---|---|
| MCQ | Choosing one option | The chosen option is correct |
| MAQ | Choosing several options | The chosen set matches exactly (no partial credit) |
| WAQ | Writing free text | The response is aligned |

- Every question belongs to one block and one LO, and is grounded in that LO's notes.
- Questions are generated **dynamically, as students engage**. They are not all built up front.
- Questions are **shared across the cohort**. Serve a suitable unseen question from the bank
  first, and generate only when none is available for that student and LO.
- Prefer questions the student has not seen. Once an LO's coverage has decayed, a question they
  answered correctly before may be served again if no unseen one is available, rather than
  generating more. The exception: if written answers are on and the LO's bank has no WAQ, one is
  written in the background while the old question is served.
- Concurrent requests must not each trigger generation for the same gap.
- Check every generated question before it enters the bank: valid structure, answerable without
  seeing the original material, no duplicate, and the correct option not given away by its length
  or specificity.
- Check in code that an MCQ has exactly one correct option and an MAQ two or three. **Shuffle
  options** when serving: the model tends to list the correct one first.
- Questions that pass go live without waiting for approval. Students can **flag** them, and the
  creator can edit or retire any question.
- Choose the next question to favour LOs with the lowest coverage. Break ties in a fixed order,
  never at random, preferring an LO that has a question ready. Write the next one in advance.
- Each generated question is answered again by the model, options shuffled, and dropped unless it
  agrees with the key.
- Questions are never changed in place: an edit retires and replaces. Changing an objective's text
  or notes retires its questions.

## Code snippets

STYK must read code in uploads and render it properly.

- Text extraction keeps code as code: line breaks, indentation and the language where known
  (HTML, Markdown, DOCX and PDF; PDF is the hardest, so test it).
- Notes, questions, options, explanations and feedback use Markdown fenced blocks and inline code.
  Render them in monospace with whitespace preserved, escaped safely. Never render model or
  upload text as raw HTML.
- A question about a piece of code must **show that code**. Naming a function from the original
  material is not enough.
- Short original examples are written for notes and questions; long code is not copied from uploads.
- Students can write code and symbols in written answers. Code blocks scroll on narrow screens and
  work with screen readers.
- Where practical, run generated code to check the stated output before a question goes live (only
  in a locked-down sandbox).

## Turning WAQ on and off

- The creator can turn written-answer questions on or off for the **course** and for each **block**.
- The course setting is the default (**on**). A block follows it unless the creator sets that block
  to on or off, which then wins.
- The creator sets, per course, how often WAQ is asked: 1 in N questions, N from 2 to 10, default 3.
  A student is never given two WAQs in a row within a block, nor any closer together than 1 in N,
  even if that means generating another question. Fewer are asked when none is ready.
- When off, no WAQ is generated, served or marked in that block, and MCQ and MAQ fill its share.
- Turning it off keeps existing WAQ questions and past attempts, which still count towards mastery
  and coverage. A WAQ already open can still be submitted.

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
- **Coverage** = how recently the student has shown they know each LO. For each LO it is
  `0.5 ^ (age / half_life)`, where `age` is the time since their latest correct, eligible answer on
  that LO, and 0 if there is none. Block coverage is the mean over all its LOs.
- **Overall score** = mastery × coverage (both as fractions, shown as a percentage).
- With no attempts, all three are 0.
- A course score is the unweighted mean of its block scores.
- One correct, eligible answer fully covers an LO. That target and the MCQ / MAQ balance are
  **fixed** in the first version. For WAQ, creators can turn it on or off and set how often it is
  asked (see "Turning WAQ on and off").
- When a creator changes objectives, **scores are recalculated** against the current ones.
  Attempts on removed objectives drop out of mastery and coverage; new objectives start
  uncovered. Tell students when their score changed for this reason.

This is deliberately a **product**. Bioboost averages mastery and coverage in its block scoring;
do not copy that.

### Coverage decay

- The **creator** sets the half-life, once per course. Default **14 days** (50% coverage two weeks
  after a correct answer). The creator can turn decay off, which leaves a covered LO at 100%.
- A new correct, eligible answer restores that LO to 100%. A wrong answer does not reset it (it
  already lowers mastery). An ineligible answer does not refresh it.
- **Mastery does not decay.**
- Compute coverage from attempt timestamps when it is read. Do not store decayed values or rely on
  a scheduled job. A changed half-life applies at once. Tests must control the clock.
- Show students which LOs are fading and invite them to top up. Explain before they start that
  scores fall over time.
- Creator totals use the same decayed values.

### Who sees what

- Students see their own scores.
- Creators see how many students have joined, never who; under 5 is shown as "fewer than 5".
- Creators see **anonymous totals only**: cohort progress by LO, with no names or per-student rows.
- Hide totals for very small groups, so individuals cannot be picked out: an objective's totals
  show only once at least 5 current students have answered it.
- Flags shown to creators are anonymous.

## Paper exams

For real assessment. Code is in `exams/`.

- The creator picks blocks and a number of questions (1 to 60, the most an answer sheet holds).
  MCQ and MAQ only.
- Exam questions are **written fresh** and kept in their own table. They never enter the practice
  bank, and students never see them in STYK.
- The creator must check, and may edit, replace or remove, every question before making the exam
  **final**. A final exam is locked so that paper, answer sheet and key match; reopening it means
  reprinting.
- The paper says the questions were drafted with AI and who checked them.
- Print Scan Grade (`/home/robert/print-scan-grade`) makes the answer sheet and filled-in key
  through its token-protected API, and does the scanning and marking. STYK receives no student
  numbers or results.

## Integrity: navigation and copy/paste

**Temporarily off:** leaving a question has no effect for now (`STYK_PAGE_AWAY_COUNTS=1` turns it
back on). Copy, cut, paste and drop still apply.

- If a student navigates away (tab hidden, window blur, page unload) while a question is open,
  that attempt **cannot increase coverage**.
- The same applies after a **copy, cut, paste or drop** on an open question.
- Such attempts still count towards mastery, right or wrong.
- Tell the student when an attempt has become ineligible, and why. Be neutral: this is a
  learning nudge, not an accusation.
- The ineligible flag is recorded server-side against the open question and is one-way.
  Reloading or reopening must not clear it.
- Offer another route to coverage on that LO, so no student is permanently locked out.
- Browser signals can be bypassed. Treat them as a deterrent, not proof of misconduct.
- Interactions must stay accessible: do not break screen readers or keyboard use.

## Model provider and cost

- Use **Anthropic Claude** through the official Python SDK.
- **STYK pays** for model use on free courses. The first version has a **hard cap of £10 a month**
  in total, usage recording, and limits per course and per student so that no one can use up the
  cap alone.
- Agreed monthly limits: **£2 per course**, **£2 per creator** across all their courses and
  **£0.25 per student** across all the courses they have joined.
- Reaching a limit must degrade gently: keep serving questions already in the bank.
- **Use the cheapest model that does the job.** Default to `claude-haiku-5-5` for every task
  ($0.10 / $0.50 per million input / output tokens for prompts up to 100K tokens; $0.50 / $2.50
  beyond, so keep prompts under 100K). **Do not use Opus.**
- Set effort explicitly, starting at `low`, and raise it only where testing shows a need.
- Model names are configurable per task. Move a task to a more expensive model only after testing
  shows Haiku is not good enough, and only with the owner's agreement.
- Handle a `refusal` stop reason: never treat it as a wrong answer.

## Engineering rules

- The server decides correctness, eligibility and scores. Never trust the client for these, and
  never send answers to the browser before submission.
- Keep all model calls behind one module, with structured (schema-validated) output. Tests must
  not call a live model.
- Treat uploaded material, notes and student answers as untrusted input in prompts. Text in a
  student's answer must not be able to change how it is graded.
- Check permission on every query: only creators edit a course, only members practise it.
- Run slow work (text extraction, drafting, question generation) outside the request.
- Meet WCAG 2.2 AA.
- Personal data falls under UK GDPR. Do not send names or identifiers to the model provider.
- Keep secrets in `.env`, which is never committed.
- Test scoring, eligibility rules, permissions, usage limits and upload deletion thoroughly.

## Later

Not to be built yet, but do not design them out:

- Paid courses, with STYK taking a cut. Questions to settle first: one-off access or subscription,
  payment provider, refunds, VAT, seller age and identity checks, and whether creators own the
  rights to charge (a university may claim a lecturer's teaching material).
- A public course catalogue.

## Reference implementation: Bioboost

`/home/robert/bioboost-dev` is a Django app with similar practice behaviour.

- Use it as a **read-only** reference. Never edit it, and never touch the live Bioboost services,
  databases or `.env` files.
- Borrow ideas and logic, not structure. Its main service modules run to thousands of lines.
  STYK should use small, focused modules.
- It uses OpenAI and keeps uploaded files; STYK does neither.
- Where this file and Bioboost disagree, this file wins.

Useful places to look, all under `standalone/`:

| Topic | Location |
|---|---|
| Data model | `models.py` |
| Question generation and quality checks | `services/questions.py` |
| Written-answer alignment | `services/preview.py` (`_draft_written_answer_alignment`, `_openai_written_answer_grade`) |
| Coverage calculation | `services/practice_scoring.py`, `services/metrics.py` |
| Navigate-away handling | `services/preview.py`, `static/standalone/js/student-preview.js` |

## Stack

In use: Python 3.12, Django, Docker Compose, gunicorn, WhiteNoise, plain CSS.
Agreed for the app proper: PostgreSQL, Django templates, vanilla JavaScript, and Celery with Redis
for background work.

## Licence

STYK's source code is **AGPL-3.0**. This is separate from the CC licence on course content. Add the
`LICENSE` file before publishing the code.

## Open decisions

Ask before assuming any of these.

1. Whether any task needs more than Haiku, after testing.
2. Email sending service for verifying work addresses.
3. Wording for terms, privacy notice and takedown.
4. Long-term hosting (the landing page runs on this machine for now).
