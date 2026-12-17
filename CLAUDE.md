# CLAUDE.md

## Project

**STYK** ("Show That You Know") is a web app for formative practice. A creator uploads teaching
material, STYK turns it into learning objectives and notes, and students show what they know by
answering questions generated against those objectives.

The first creators STYK is designed for are **lecturers**. Any signed-in user can create a course.

**Status:** build steps 1 to 5 are done: sign-in; courses and share links; drafting objectives from
uploads within the spending limits; multiple-choice and multiple-answer practice with scoring,
coverage decay and the integrity rules; and written-answer questions with the alignment bar and
their on/off switches. Physics checkpoints 1 to 5 are done: maths display; equations in uploads and
maths-aware drafting; numerical templates; students answering them as multiple choice; and the
number of right answers each objective needs. Build one step at a time, and only when asked.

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
- Deploy to the live site (port 8020): `docker compose up -d --build`. Ask first, except for the
  physics checkpoints (see "Deploying checkpoints").
- **https://styk.uniwebdev.co.uk is live** from this machine, so a rebuild publishes changes.
- Tunnel: user service `cloudflared-styk`, config in `~/.config/cloudflared/styk/`.
- The landing image is three burdock burrs: knowledge that sticks.

## Scope of the first version

In:

- Sign-in with Google or GitHub.
- Creating courses, publishing them, and sharing them by link.
- Free courses only, openly licensed unless the creator chooses otherwise.
- Importing recorded lectures from their captions, a block each, grouped by week.
- Paper exams: a creator prints a question paper and marks it with Print Scan Grade.
- Practice with MCQ, MAQ and WAQ questions, with scores.
- Branding a course with its creator's colours, fonts and logo.
- Copying another creator's course.
- Users aged **18 and over**.

Out for now:

- **Payments** of any kind (see "Later").
- A public course catalogue or search.
- Password accounts, certificates, online exam or validation sessions. (Practice records are not
  certificates: see "Practice records".)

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
- The course page's Sharing section also gives an **embed code** for another site, such as a Canvas
  page (owner, December 2026). Students **practise inside the frame** (`/embed/<token>/`). The code
  carries a link under the frame that opens STYK in a new tab; there is no such button inside it.
- A published block has **its own embed code** on the block's page (owner, December 2026):
  `/embed/<token>/blocks/<pk>/` shows that block alone, and its questions lead back to it ("Back to
  the block") until the course's frame is opened in the same session.
- Each block's row on the creator's course page has a **Share** icon (owner, December 2026): Copy
  link and Copy embed code (the readable width; the block page offers full width).
- Sign-in is in a pop-up window, which hands the frame a short-lived pass. The frame then has its
  **own session** (`web/frame.py`): a partitioned cookie, honoured only on the practice pages of the
  courses it was started for. Only those requests may be framed. Keep account, creator and
  destructive pages out of `web.frame.PAGES`. Sprints, records, sharing and leaving are not offered.
- Browsers without partitioned cookies (Safari before 26.2) cannot stay signed in there; the frame
  says so and points to the link.
- **Anything shown in an iframe always offers a way to open it in a new tab** (owner, December 2026).
- Each published block also has a link, built on the course's token. After sign-in it joins the
  course without a join page and opens a question; the first question carries the notices. Members
  can share it too, from the practice page (owner: no setting to switch this off). A creator who
  follows one is sent to their own block page: they view as a student by the button instead.

## Creator workflow

1. Sign in and create a course.
2. Add a block from the course page: upload material (PDF, DOCX, PPTX, TXT or Markdown) or give a
   web address. An empty title takes the document's own title where it plainly has one (never the file
   name), and otherwise is written by drafting. A web address and its page are treated like
   an upload: https and public addresses only, redirects re-checked, robots.txt respected, nothing
   kept (`drafting/fetch.py`).
3. Confirm they have the right to use the material and to share the results openly.
4. STYK drafts learning objectives and notes, then **deletes the upload**.
5. The creator reviews and edits the objectives and notes, then publishes the block. Students see
   its objectives, not its notes. Uploading again replaces the block's objectives and notes.
6. Share the course link.

Every creator page under a course has a "Back to <course>" button that stays at the top while
scrolling (owner, December 2026). `creator_only` supplies it, so use that decorator for new pages.

Good objectives are specific, assessable by MCQ, MAQ or WAQ, grounded in the material,
non-overlapping, and few enough for a student to cover (aim for about 4 to 8 per block).

## Weeks and recorded lectures

Owner, December 2026. Code: `drafting/captions.py`, `courses/views_import.py`.

- A block may belong to a numbered **group** (0 to 60), and a group may have a title. The creator
  says what a group is called (`Course.group_word`: Week, Topic, Unit; default Group), and every
  page, button and exam paper uses that word (`courses.blocks.week_name`); never write "week" in
  the interface for a group (owner, December 2026). In code groups are still `week`. Importing
  lectures sets the word to Week. Positions are kept in
  week order (`courses/blocks.py`), so use `order_by_week` after changing a week. Moving up or down
  stays within the week.
- A block may also have a **section** name (`Block.section`, owner, December 2026), so that a group with
  many blocks reads as a few folded headings: Module 5 has seven (Thermal physics, Circular motion, and so on).
  Blocks of one group with the same section name sit together, the sections in the order of their first
  blocks (`courses.blocks.order_by_week`), and moving a block up or down stays within its section. Both course
  pages nest a collapsible, closed-by-default section inside its group; the student's page gives each its
  own **Practise** (`practice/group.py`, `?section=` on the group's address, kept in the session so that
  Next stays in it) and pooled figures; a section's heading on the creator's page says what needs
  attention. The creator sets it on the block's Rename form. Outlines say where sections start
  (`SECTIONS` in `courses/physics_outline.py`). Not built: locking a section, a section's own exam tick,
  and sections for blocks in no group.
- On the course pages each week is **collapsible and closed by default** (owner, December 2026).
  Blocks in no week stay open. A closed week on the creator's page says what needs attention.
- A creator can **lock** a block, or a whole week, in one click on the course page, and unlock it
  the same way (owner, December 2026; `courses/views_lock.py`). Students still see a locked block
  and its objectives, but cannot practise it (`practice/locked.py` turns them back to the course),
  and it leaves their course score until unlocked. Viewing as a student shows the lock exactly as
  students meet it.
- **Practise** on the course page opens a question directly (owner, December 2026). The block page
  (scores, objectives, sprint, sharing) is reached by the block's title. While a first question is
  being written, only the wait is shown.
- Each group on the student's course page has its own **Practise** (owner, December 2026;
  `practice/group.py`). It pools the objectives of the group's open blocks and asks the least
  covered first, across blocks; Next stays in the group until a block's own Practise is pressed.
  Each question still belongs to its block, so retries, decay, integrity and written-answer spacing
  work per block; between blocks, a written question does not follow a written one and the
  objective just answered waits. A group's figures are **pooled**, as the course's are (see
  "Scoring").
- Question and block pages have an **"All blocks"** button that stays at the top while scrolling
  (owner, December 2026). It returns to the course with that block's week open.
- **Import:** `index.csv` (Week, Lecture, Title, Caption file, Panopto link, optional Week title)
  and `.srt` files. Each lecture becomes a block and is drafted. Captions are uploads: memory-only,
  deleted after drafting, never logged. Importing again adds only what is missing.
- The import may **publish blocks without review** (and the course), ticked by default. This is the
  one exception to step 5 above. No questions are written: that still waits for students.
- Drafting names the transcript marker where each objective is taught; code turns it into a Panopto
  link and time (`Objective.watch_url`). Only Panopto viewer links are accepted.
- Questions and the block page offer **"Watch this in the lecture"**. It plays **in the page** in
  Panopto's own player (owner, December 2026), with a link to Panopto in a new tab underneath.
  Looking there is invited, so it does not count as leaving the question. Not offered in sprints or
  exams.
- The player is the only thing loaded from elsewhere, and only when pressed. Only pages that offer it
  get a `frame-src` for Panopto and `Cross-Origin-Opener-Policy: same-origin-allow-popups`
  (`web.middleware.allow_lecture_player`); without the latter, Panopto's sign-in window cannot
  report back.
- Students need their own Panopto permission; STYK does not check it.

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
- Published courses are licensed **CC BY-NC-SA 4.0** by default: others may copy and adapt with
  credit, not sell, and must share on the same terms. A creator may instead mark a course **all
  rights reserved** (owner, December 2026), changeable only while it is unpublished. Such a course
  cannot be copied. Record the creator and licence on every course.
- Provide a way to report infringing content, and to take a course down quickly.
- Deleting uploads lowers copyright risk but does not remove it. Do not describe it as a guarantee.

## Copying courses

- Any signed-in user with an openly licensed course's link can copy it, edit the copy and share it.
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
- A question answered wrongly comes round again once at least three others have been answered in the
  block, ahead of new ones, oldest first, but never two such retries in a row (owner, November
  2026), and not once it has been got wrong twice running (owner, December 2026: other questions, or a
  calculation's other templates, come first, and it returns by the ordinary choice when nothing new is left). A right retry counts towards coverage. A calculation returns with new numbers; written
  questions keep their frequency rules; retired or reported questions do not return.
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
- Mark generously (owner, November 2026): loose or implied wording counts, and with three core
  concepts two are enough. Keyword lists and restatements of the question still do not count.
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
- **Coverage** = how recently the student has shown they know each LO. Each right, eligible answer
  is worth `0.5 ^ (age / half_life)`, where `age` is the time since it was given. An LO's coverage
  is the sum of the best answers up to the number it needs, divided by that number. Block coverage is the mean over all its LOs.
- **Overall score** = mastery × coverage (both as fractions, shown as a percentage).
- With no attempts, all three are 0.
- A course score, like a group's, **pools** its blocks (owner, December 2026): mastery over every
  attempt, coverage over every objective, score their product (`practice.scoring.pool`). Practice
  records made before this keep the old mean and say so.
- Each LO needs a number of right, eligible answers, **conceptual** (MCQ, MAQ, WAQ) and
  **numerical** (see "Numbers needed per objective"). By default it is one conceptual answer, which
  then fully covers it. With more, each counts equally and fades by itself, and one question counts
  once. The MCQ / MAQ balance is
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
- A new correct, eligible answer restores its share of that LO. A wrong answer does not reset it (it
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
- The creator's **engagement record** (`practice/engagement.py`) is the cohort as one record
  (owner, November 2026): nothing until 5 students have practised, and no figure resting on fewer.
  No per-student rows, anonymous or not.

## Viewing as a student

The creator practises their own course as a student would (owner, December 2026), drafts included,
to check it before publishing. Code: `courses/views_preview.py`.

- **A "View as student" button** on the course and block pages makes a `Membership` with
  `preview=True` for the creator. It is **not a student**: every count, total, engagement figure,
  scoreboard and record goes through `Course.students()`, which leaves it out. Use that, never
  `course.memberships`, for anything about the cohort, or a creator could make a group of four reach
  five and so pick its members out.
- Student pages work for the creator on any block, published or not, unless the course was taken
  down. The page is `/courses/<pk>/preview/`; practice pages are the students'. A bar pinned to
  the foot of the screen holds just two buttons (owner, December 2026): "Leave student view" (back
  to editing) and "Reset student", which deletes only the creator's own servings, progress and
  sprint runs there.
- Marking, ineligibility, retries and decay are the real ones. Practice is kept until reset.
- The creator is charged to the course and creator allowances, never a student's (`budget.payer_for`).
  Questions written for them join the shared bank.
- Left out: reporting (the creator is offered "Edit or retire this question" instead, so no
  `Report` rows are made), sprints and their scoreboard, practice records, leaving the course.
- Not built: a "pretend N days later" control to show fading coverage.

## Sprints

A timed run a student starts on one block (owner, November 2026). Code is in `practice/sprint.py`.

- Three lives; a wrong answer or running out of time costs one.
- 60 seconds, falling exponentially towards 15 after each right answer:
  `15 + 45 × 0.75^right`, rounded. A wrong answer does not shorten it. The server keeps the time; the clock stops between questions.
- MCQ only, none twice in a run: those the student last got right in practice, and ones not yet met
  there. Never one got wrong or open in practice. Offered once ten have been got right.
- A reserve of 40 MCQ per block is written in the background (`practice/stock.py`) once a student
  has five right, and up to 60 when a run has fewer than ten left. Only MCQs are written for it, and they join the shared bank. They are asked to be short (about 15
  seconds to answer), varied, and without code to trace unless the objective needs it.
  **Paid from the course and creator allowances, not the student's** (owner, November 2026).
- No feedback: only whether the last answer was correct, with the next question shown at once.
- **Does not affect mastery or coverage.** Creators see nothing.
- Points: 100 for a right answer plus up to 100 for the share of time left. A scoreboard per block
  lists current members' best runs under a random three-word name (two adjectives and an animal),
  shown to the student on the sprint and account pages. Never put that name beside a real one: the
  practice record shows sprint results, with the block rank when it was made, but not the name.

## Practice records

A student can make a one-page PDF of their record in a course (owner, November 2026).

- **Frozen** when made: scores, per-day answer counts and the account name. Never the email.
- It carries a link anyone can open, read only, without signing in. Made only on the student's
  explicit tick, never listed or indexed; deleting the record ends the link.
- Call it a **practice record**, never a certificate or transcript. Say that it does not prove who
  answered.

## Demonstration data

`demo/` (owner, November 2026): a page at `/demo/`, only for the account named in
`STYK_DEMO_OPERATOR_EMAIL`, that makes a **copy** of one of their courses titled "(demo data)" and
fills it with invented students, and removes it again.

- Never add invented data to a real course. The source course is only read.
- The operator sets the average and spread of scores. Use is lumpy: quiet weekends and a large rush
  on the day the copy is made.
- Invented students cannot sign in, have `@demo.invalid` addresses and are listed, so that removal
  deletes them and the copy and nothing else. No model calls are made.

## Paper exams

For real assessment. Code is in `exams/`.

- The creator picks blocks and a number of questions (1 to 60, the most an answer sheet holds).
  MCQ and MAQ only. Blocks get equal shares, and objectives within a block are picked at random
  among those least asked.
- Blocks are chosen week by week, indented, with a box that ticks a whole week; each block keeps to
  one line (owner, December 2026).
- Where blocks are grouped by week, **every question shows its week and block**, on the review page
  and on the printed paper (owner, December 2026).
- Exam questions are **written fresh** and kept in their own table. They never enter the practice
  bank, and students never see them in STYK.
- The creator must check, and may edit, replace or remove, every question before making the exam
  **final**. A final exam is locked so that paper, answer sheet and key match; reopening it means
  reprinting.
- **Maths and graphs on the paper** (December 2026). `exams/typeset.py` lays out the MathML that
  `courses.maths` makes (fractions, powers, roots, vectors, tables, big operators) and draws it as a
  600 dpi picture in DejaVu Serif, inline or on its own line for display maths; it refuses what it cannot
  lay out, never prints LaTeX, and `lifecycle.finalise` tests every question first. Figures are drawn as
  vectors from the same description and layout as the web SVG (`practice/figures/pdf.py`; curves clipped
  to the grid); graphs as options sit two to a row under their letters. Questions about maths are written
  in LaTeX like practice questions (the old plain-Unicode mode is gone). The image needs `fonts-dejavu-extra`
  for italics.
- **Worked questions in exams** (December 2026, no model cost). Where the course has calculations on and an
  objective has worked-question templates (numerical, algebra, graph or plot), the writer alternates
  between ideas (written by the model) and a worked question **drawn fresh from a template** by code
  (`exams.build._drawn`): new numbers, never a stored version, never added to the practice bank. It is an
  `ExamQuestion` with `drawn=True` and its `figure`: the creator can replace or remove it but not edit it
  (numbers, figure and key belong together). Worked questions with several right options are MAQ.
- The paper does **not** say how the questions were drafted or who checked them (owner, November
  2026). The creator still ticks that they have checked every question. It is set in Baskerville
  with a "S T Y K" footer
  and a heavy rule above every question.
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
- **Temporary** (owner, 17 December 2026): per course and per creator are **£5** while the whole A level
  Physics course is built. Put both back to £2 when it is finished. The £10 total is unchanged.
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
- **On a phone the footer is one line, always** (owner, December 2026): `.foot` and `.framefoot` never
  wrap. The type shrinks with the screen, and at 480px or less the mark and the year give way to the
  legal links, colour buttons and source link. Add to the footer only if it still fits at 280px.
- Personal data falls under UK GDPR. Do not send names or identifiers to the model provider.
- Keep secrets in `.env`, which is never committed.
- Test scoring, eligibility rules, permissions, usage limits and upload deletion thoroughly.

## Planned: OCR A level Physics (checkpoints 1 to 5 built)

The next direction is a physics course for OCR A level, with **numerical** questions, properly set
maths and generated graphs. This section is a plan. Build nothing more from it until asked, and settle
"Who it is for" before any under-18 uses STYK.

### Who it is for

**Decided: students under 18** (owner, November 2026). Most A level students are 16 to 18. The
live app stays 18+ (see "Accounts and access") until the work below is done and the owner says to
open it. Do not change the sign-up tick or the terms before then.

- Suggested minimum age: 16 (not yet agreed).
- Model provider (support article 9307344, updated 16 March 2026): users **must** be told they are
  interacting with AI. It also says organisations **should** add safety features suited to their
  use (examples: age checks, moderation, reporting), use its child-safety system prompt if one is
  provided, and publish how they comply with child safety and data law. The Usage Policy applies.
  Check the article again before opening.
- UK: the ICO Children's Code, a data protection impact assessment and an Online Safety Act
  assessment (creators' content is shown to other users), then new terms and privacy wording
  written for young people. These need the owner's judgement and possibly legal advice.
- Written answers are the one place a student's own words reach the model. Review that first.

### Course plan (owner, December 2026)

- **First users are the owner and other adults**, practising through the live 18+ app and "View as
  student". Real A level students wait for checkpoint 8.
- **The owner has no material yet.** The bulk is to come from openly licensed textbooks, first
  OpenStax *College Physics 2e* (CC BY-NC-SA 4.0, credited on the course: the current 2e editions
  are NC-SA, only the retired first editions are CC BY), drafted from web addresses; the
  owner writes short outlines in their own words where the level differs or coverage is thin.
  OpenStax pages fetch (robots.txt allows `/books/`) and their MathML converts (December 2026); what
  drafting makes of a physics section is not yet tried. Drafting from a topic title alone is not planned.
- The course: "OCR A Level Physics (H556)", group word "Module", calculations on, the default one
  conceptual and one numerical right answer per objective, CC BY-NC-SA crediting its sources.
- **Pilot one module first, Forces and motion**, with the owner reviewing it as a student: maths on a
  phone, realistic calculations, plausible wrong options, objectives at A level. Then the other
  modules.
- **Graphs (checkpoint 6) come after the pilot**, then paper exams with maths (checkpoint 7) if
  wanted.
- The spending limits are unchanged: the pilot fits within them; the full course will build over
  some weeks unless the owner raises its limit.
- **Built (December 2026): the course follows the six OCR modules** (owner: no paper layer;
  papers are only exam sets across modules; sections inside a module were added in December 2026, see "Weeks"). Groups are Modules 1 to 6 (`week_titles`), blocks are topics
  inside them, built a few at a time in curriculum order (`courses/physics_outline.py`;
  `python manage.py build_physics_course <email> --module 3 --block "Acceleration"`, via the shared
  `courses/outline_build.py`, which keeps the outline's order). Each block's page is confirmed first. The
  course is marked `Course.a_level_physics` (not on the form), so drafting uses `llm.style.UK_PHYSICS` and
  the checks in `drafting/uk_terms.py` (`PHYSICS`: American wording is rewritten once, beyond-A-level
  passages are dropped), as an algebra course does for Mathematics. OpenStax defines "distance" as the size of
  the displacement, the UK does not: the prompt says so. The owner reviews each drafted block (objectives
  often overlap where a section recaps earlier ideas), writes outlines for gaps, then worked questions and
  plot templates are written and the block is published. **College Physics 2e is CC BY-NC-SA 4.0** (the page
  footer says so), not CC BY. Modules 1 and 2.2 (practical skills) wait for the owner's outlines.

### Specification and copyright

- **OCR is withdrawing Physics B (H557)**: last first teaching September 2026, last A level exams
  June 2028. Build for **Physics A (H556)** unless the owner says otherwise.
- Do not copy OCR specification statements, past papers, mark schemes or textbook figures.
  Objectives and questions are written in new words from the creator's own material.
- Do not suggest that OCR endorses STYK or a course.

### Principle

**The model proposes; code computes, draws and checks.** The model never supplies the number that
a student is marked against, and never produces an image.

### Lessons from the earlier engine

In Bioboost (read-only): `standalone/services/numeric_questions.py`, `math_questions.py`,
`structured_maths.py` and `static/standalone/js/math-render.js`.

- Worth borrowing: its formula evaluator, which walks the syntax tree over an allowed list.
- It repaired formatting afterwards: guessing symbols from the wording, per-topic feedback code and
  fixing stray LaTeX. Instead, have the model give each variable's symbol and unit as data, and
  **reject** what does not render. Never patch it up, and never write topic-specific code.
- Its template schema gives one value per variable. Use ranges.
- Do not use SymPy's `parse_expr` on any text: it can execute code.

### Maths and units

- Write maths as LaTeX between delimiters inside the existing Markdown subset, in notes, stems,
  options and explanations.
- **Everything scientific is LaTeX** (owner, November 2026): symbols, values with their units,
  units named on their own, and point labels. Units are upright (`\mathrm{m\,s^{-1}}`). No Unicode
  superscripts, subscripts, Greek letters or unit signs in question text. Code writes values and
  units from its own table, and rejects text that breaks this.
- **Built:** `$...$` and `$$...$$` become **MathML on the server** in `courses/maths.py`, our own
  strict converter for a listed subset. `latex2mathml` was rejected: it passed HTML through
  unescaped and accepted unknown commands. Add commands to the list as they are needed. **Built
  (December 2026, for A level Mathematics):** `\binom`, `cases` and `pmatrix` tables (at most 10 rows
  and 6 columns; a column vector is a one-column `pmatrix`), `\mathbb{R}` and the other number sets,
  and the symbols of sets, implication and `\overrightarrow`. Other matrices and aligned equations
  are not supported. `\$` is a dollar sign. No maths script in the browser:
  KaTeX needs inline styles, which the content security policy blocks. The maths font is served by
  STYK.
- **Built (G4, December 2026):** the paper prints maths: see "Paper exams". An exam whose maths cannot be set is
  refused at "make final", naming the questions.
- Every expression must convert before a question or note is saved; otherwise reject or show the
  creator the error. Never fall back to raw HTML.
- LaTeX backslashes inside JSON are easily corrupted (`\t`, `\f`). Reject control characters in
  model replies and test this.
- Units and physical constants come from tables in code, not from the model.
- **Built:** Word and PowerPoint equations become LaTeX in code (`drafting/extraction/equations.py`).
  A creator may tick to send a whole PDF (20 pages at most), pictures included; it is off by
  default and the privacy page says so. In one 8-page test it cost $0.0034 against $0.0019 for text.
  The model is asked for LaTeX only where there is maths (`drafting/science.py`).
- **Built (December 2026):** web pages that give MathML without LaTeX, as OpenStax does, have it
  converted in code (`drafting/extraction/mathml.py`), over a listed set of elements. A table of
  aligned equations becomes one equation per row. Anything else keeps its bare characters and is
  counted, and the creator is told.
- **Built (December 2026):** drafting from material with maths checks every objective and note for
  maths typed as plain text (`v^2`, `x0`, `F = ma`, Unicode symbols) or LaTeX that will not render
  (`drafting.science.plain_maths`). The model is asked once to rewrite those passages as LaTeX;
  what is still plain is left out, and the creator is told.
- Extraction must keep equations. **Confirmed for DOCX** (before checkpoint 2) (November 2026): the current reader drops every
  typed equation, including inline values. PDF keeps the symbols but scrambles fractions and
  powers. PPTX is probably the same as DOCX, but is untested. Test with real physics material. If extraction is
  not good enough, send the PDF itself to the model in the request (never its file storage) and
  cost that first.

### Numerical questions

- A fourth kind. The model writes a **template**: stem with placeholders, variables with ranges,
  units and sensible steps, the formula for the answer, the answer's unit, a worked solution with
  placeholders, and a few common mistakes as formulae.
- Code draws the values, computes the answer and fills in the text. Each filled-in version is an
  ordinary question that is never changed, linked to its template. Flagging or retiring applies to
  the template.
- Evaluate formulae with our own small parser over an allowed list of operations. **Never `eval`**,
  including indirectly through a library's expression parser.
- Before a template enters the bank: units are dimensionally consistent, every allowed set of
  values gives a finite and physically sensible answer, and a second model call solves a filled-in
  version from the question alone and agrees.
- Marking is code only, with no model cost. They are answered as multiple choice (see "Question
  mix").
- Show the worked solution after submission. Never send the formula or answer before it.
- **Calculator** (owner, December 2026): every unanswered calculation question offers a scientific
  calculator (`practice/templates/practice/calculator.html`, `practice/static/practice/calculator.js`).
  On a phone it fills the screen with no scrolling, the keys sharing the height, and the page behind
  is inert; wider screens get a card in the corner. It evaluates with its own parser (never `eval`),
  works in degrees or radians, and keeps its working for the session in the browser only. It sits
  outside the question's form and keeps clipboard events from reaching the integrity listeners, so
  using it never makes an answer ineligible.
- Common-mistake formulae give the wrong options and targeted feedback.
- One answer per question in the first version. No multi-part questions.

**Built (checkpoint 3):** `practice/numerical/`, with templates kept in their own table and seen
only by the creator, who asks for them per block. Units, constants and plausible sizes by kind of
quantity are tables in `units.py`. Every set of values is checked (a large sample past 5,000), and
a second reading solves three filled-in versions and judges whether the physics is realistic.
The owner approved running checkpoints 2 to 5, **pausing after 3 for their review**.

Claude's reading of two test batches from original waves notes: of 16 kept, 11 good, 3 with wording
faults and 2 beyond A level; after changes to the checks and instructions, 15 kept with no wrong
answers found. Not yet the owner's judgement. About $0.04 and six minutes for an 8-objective block.

**Built (checkpoints 4 and 5, November 2026).** The owner declined to review batches of templates:
numerical questions are **written automatically and go live without approval**, like other
questions. Do not add a review step. The safeguards are the checks, student reports and retiring
(which retires the whole template). Each template is stored with 8 filled-in versions
(`practice/numerical/bank.py`), made in the worker, so choosing a question never computes
anything. What an objective needs is in `practice/needs.py`.

### Question mix

Decided with the owner (November 2026), replacing a percentage share that was built and removed
the same day. **The original system is to be kept**: a course without calculations behaves as
before.

#### Numbers needed per objective

- A course switch, **Include calculations** (off by default), and a course default for conceptual
  and numerical right answers needed (1 and 1). The creator can change either number, 0 to 5, for
  any objective. No block level.
- Numerical is 0 where calculations are off, or where STYK finds nothing to calculate (and the
  creator has not set a number). Every objective needs at least 1.
- **Numerical questions are multiple choice.** Code works out the wrong options from likely
  mistakes and near misses (`options_for`); a chosen mistake is explained after submission, with
  the worked solution. There is no typed numerical answer.
- With calculations on, MCQ, MAQ and WAQ test ideas with **no calculating**.
- Different kinds of calculation (templates) are asked first; new numbers count when there are no
  others, while another template is written.
- Order (owner, December 2026): each objective's idea is followed by its calculation, then the next
  objective starts (1c, 1n, 2c, 2n, 3c, 3n). It was 1c, 2c, 1n, 3c, 2n, 3n, which put the first sum
  too late. After a wrong answer, move on and come back later. Students carry on after 100%.
- **Calculations are written ahead** (`selection.warm_calculations`): when a student asks for a
  question, up to three objectives with none yet are queued, in the order they will be reached. A
  rejected objective is tried again after five minutes, three times, then hourly (`Generation.failures`).
- One score: no numeric rounds and no separate numeric score.
- Written answers keep their 1 in N setting, counted among conceptual questions.
- Changing what is needed tells students why their score changed.

### Figures and graphs

- The model returns a **figure description** as data (kind, axes, units, segments or points); our
  code draws it as SVG, under the current content security policy.
- The answer is computed from that same data (gradient, area, intercept), so figure and answer
  cannot disagree.
- First: line graphs (motion, I-V, decay, straight line with points). Later, one at a time: vector
  and force diagrams, circuits. Ray and field diagrams are not planned.
- Every figure has a text alternative that gives the information needed to answer without giving
  the answer, with a data table where that helps. Check labels do not overlap.
- Figures from uploads are still never kept or copied.
- **Built (G0, December 2026): the drawing code, not yet reachable by any student or creator.**
  `practice/figures/`: `spec.py` reads a figure description (axes with a plain label such as `t (s)`, up to
  4 curves, 8 labelled points, 4 dashed lines) and refuses anything else; curves are expressions read by
  `practice.algebra` and never run. `draw.py` makes the SVG (classes only, coloured in `styk.css`, since
  inline styles are blocked), the text alternative (what can be seen, never a curve's equation) and a table
  of values from the same expressions. Label overlap is refused, not nudged. Curves are solid unless the
  description says dashed, and a curve cannot be labelled yet.
- **Built (G1, December 2026): a figure on a question.** `Question.figure` holds a description (the stem's
  graph) and an option may carry one under `"figure"`. `Question.save` draws every figure first, so one that
  cannot be drawn is never kept. Pages draw it when made (`practice/templatetags/figures.py`): never the
  description, so the equation is not in the page; a stem figure comes with a "Table of values" and an
  option's graph (a `span` inside its label, since a `figure` cannot sit in a label or a `p`) gives its
  values in its spoken description instead. Shown on the question, sprint and creator pages. A question with
  a figure can be retired but not edited, as with calculations. **Nothing writes figure questions yet.**
- **Built (G2, December 2026): maths graph questions** (`practice/graphs/`). All multiple choice, in the
  "worked question" slot, so selection, scoring and "right answers needed" need no change. **The model
  proposes only a function** (`ask`, an expression in x with whole-number parameters and constraints);
  **code writes every word of the question and solution, works out every key from the drawn text, draws
  every graph and writes why each wrong option is wrong**, so there is no model reading of a version (a
  solver cannot see a graph, and nothing is left for it to catch). Asks: `roots`, `y_intercept`,
  `turning_point` (quadratics), `asymptote` (vertical), `match_equation` (options are graphs),
  `match_graph` (options are equations) and `transform` (a shift, stretch or reflection of a shown graph,
  options are graphs). Wrong options are named mistakes (signs reversed, axes swapped, one unit out, the
  other asymptote, the graph of a nearby equation), each with a true explanation; graph options must differ
  visibly (`functions.differ`), share one window, and be drawn in whole-number ticks. Roots and turning
  points must be whole numbers, exact (`practice.algebra.exact`), and a figure never marks the answer.
  `practice.algebra.writer.write` also asks for graph templates when an objective is about graphs
  (`graphs.writer.relevant`, a keyword gate that saves the call). Dev trial (Haiku): 14 objectives, 21
  templates kept and 1 rejected, about $0.014. Not built: horizontal asymptotes, cubic turning points,
  curve labels and sketching.
- **Built (G3, December 2026): physics line graphs** (`practice/plots/`, engine `"plot"`). The model gives
  the setting in plain words (no numbers or symbols), the two axes (name, one or two letters as symbol, unit,
  kind, largest value, which must be a round number with at least five grid lines), the shape (one straight
  line, or two or three joined sections), whether it only rises or falls, whether it starts at the origin, and
  what to find: `gradient`, `inverse_gradient` (the change in x over the change in y, such as resistance from
  an I-V graph) or `area` (under the graph between two stated values), with the result's phrase, unit and kind.
  **Code does the rest**: it picks the corners on grid lines (so the student can read them exactly), draws the
  graph, works out the key exactly with `Fraction` from those corners (refused unless exact to three
  significant figures), writes every word of the stem and solution, and makes the wrong options from named
  mistakes (wrong way up, last value over last value, forgetting the half, rectangle for trapezium, gradient
  for area). The result's unit must be the axes' units combined with **no conversion** (a gradient of
  m s^-1 against s is m s^-2), checked by dimension and factor; plausible sizes come from `units.py`. Wrong
  options are filled to four with near misses. One second model reading answers a filled-in version from the
  question and the written description of the graph (never the key) and must agree. Versions are stored as
  `num` questions with a `figure`, so they are calculations (with the calculator, not `algebraic`), 8 per
  template. `practice.figures` gained a **`path`** curve (two to six corners, x increasing) and axis labels
  with units such as `m/s²`; its text alternative says "a line of 3 straight sections" and the table gives
  the values at the grid lines. `practice.numerical.writer.write` also asks for plot templates for **every**
  objective of a physics (numerical) course, with no keyword gate (physics objectives rarely say "graph"); the
  model returns none where nothing can be read from a graph, at the cost of one small extra call. Dev trial (Haiku): four physics objectives gave 6
  templates kept and 2 rejected. Not built: curves (exponential decay, half-life), non-straight I-V,
  intercepts and graphs for a unit conversion.
- **Built (G4, December 2026): maths and figures on paper exams** (checkpoint 7 code; see "Paper exams").

### Checkpoints

One at a time, each started when the owner asks. Each leaves the live site working and existing
courses unchanged.

| # | Checkpoint | The owner checks |
|---|---|---|
| 0 | Trial: extraction and about 50 templates from one real block. No change to the site | Whether the questions are good physics; which model |
| 1 | Maths displays in notes and questions, including what a creator types | Equations on a phone and a laptop |
| 2 | Uploads keep equations; drafting and MCQ / MAQ suit A level physics | Draft a real block |
| 3 | Numerical templates are generated and checked, visible to the creator only | Review a batch |
| 4 | Students answer numerical questions as multiple choice; worked solutions and scores | Practise calculations |
| 5 | Right answers needed per objective, conceptual and numerical | Practise a physics block |
| 6 | Line graphs with text alternatives | Graphs and the answers read from them |
| 7 | Paper exams with maths and graphs (built, December 2026) | Print one and mark it |
| 8 | Ready for under-18s: assessments, terms, AI disclosure, safeguards | Say yes to opening |

- The assessments in checkpoint 8 take time, so start them early.
- Opening to under-18s needs its own explicit yes. Deploying other checkpoints does not open it.
- Never commit the creator's trial material or text taken from it.

### Deploying checkpoints

The owner has agreed that **each finished checkpoint is committed, deployed and pushed without
asking again**. This covers these checkpoints only. In order:

1. All tests pass. Try the change on the development copy (port 8021).
2. Commit. Check that no secrets or uploaded material are included.
3. Back up the live database (`ops/backup.sh`).
4. Deploy (`docker compose up -d --build`) and check that the live site and worker are healthy.
5. Push `main` to GitHub, then report what changed and what the owner should check.

Stop and ask instead if a test fails, the backup fails, a migration would delete or rewrite
existing data, spending limits would change, or the live site is unhealthy afterwards.

### Trial results (November 2026)

Haiku at low effort wrote 50 templates from original notes on superposition and stationary waves,
for about $0.04. Code rejected 4 and the second solver 2. Of the 44 that passed, Claude's reading
flagged 19. The owner's judgement is still to come. Checkpoint 3 must handle:

- **Check more than one filled-in version.** Four "highest order" templates passed but give wrong
  answers for some values: `floor` of a number that should be whole. Make rounding safe, reject
  values on a boundary, and test every combination (or a large sample) against it.
- **Linked values.** Independent ranges gave impossible data (two resonance lengths). Templates
  need derived values and constraints between variables.
- Reject a unit written after a placeholder that already carries it.
- One question per template; keep to the specification; avoid near-duplicates.

#### Haiku against Sonnet (November 2026)

Same instructions, 50 templates each; graded blind by Claude (Sonnet 5.5), not yet by the owner.

| Writer | Passed checks | Good | Fixable | Wrong |
|---|---|---|---|---|
| `claude-haiku-5-5` | 46 | 33 | 4 | 9 |
| `claude-sonnet-5-5` | 31 | 22 | 3 | 6 |

- **Recommendation: stay on Haiku.** Sonnet was no more accurate and cost at least ten times as
  much. One chapter and one run at low effort, so not conclusive.
- **All 15 wrong questions had impossible physics** (speed of sound 150 m/s, ultraviolet "laser
  light", impossible resonance lengths). Neither check noticed. Code needs plausible limits by
  kind of quantity, and linked values must be derived.
- Let values sit inside maths, with code writing them as LaTeX; guard against `3[[v]]` reading
  as one number.

#### LaTeX rerun (November 2026)

Haiku, 50 templates, with the LaTeX rule above: 37 passed (10 rejected by code, 3 by the second
solver). Of the rejections, 5 were point labels outside maths. Passing questions still included
impossible physics, so plausibility limits remain necessary. Code must also bracket a substituted
quantity that is raised to a power.

## Planned: OCR A level Mathematics (M0 to M5 built December 2026)

Agreed with the owner (December 2026). Build one step at a time. This follows the Physics course and
reuses its machinery: maths display, drafting from web addresses, the numerical template bank, the
calculator, and "right answers needed" per objective.

- **Spec: OCR Mathematics A (H230).** (MEI is a separate spec, thought to be H640: not planned.) The
  pure content is set nationally, so objectives written in new words carry across. Do not copy OCR
  statements, past papers or mark schemes, and do not suggest OCR endorses STYK.
- **Sources: OpenStax, all 2e editions, CC BY-NC-SA 4.0**: Algebra and Trigonometry, Precalculus,
  College Algebra, Calculus 1 and 2, Introductory Statistics, and College Physics for some mechanics.
  So the course stays CC BY-NC-SA with credit and **cannot be all rights reserved or sold** (this
  conflicts with the "paid courses" idea under Later). OpenStax pages use US wording ("slope", "FOIL"):
  drafting must put objectives in UK A level terms. Not covered: proof, graph sketching, the large data
  set and statistical tables. The owner writes outlines for mechanics and proof.
- **Course:** "OCR A Level Mathematics (H230)", group word "Module". **Pilot: Algebra and functions and
  Differentiation**, reviewed by the owner as a student. **Graphs come after the pilot**, as with Physics.
- Same limits as Physics: the live app stays 18+, and the standing permission to deploy checkpoints
  without asking covers the physics checkpoints only, so **ask before each maths deploy**.

### Algebra questions (planned): multiple choice only

**Students never type algebra** (owner, December 2026): algebra is asked as MCQ and MAQ, never as a
typed answer, so there is no new question kind, no input panel, no live preview and no marking of
typed forms. Algebra templates join the numerical-template machinery (`practice/numerical/`), and a
filled-in version is an ordinary MCQ or MAQ. The principle is Physics's: **the model proposes; code
computes or verifies**, never trusting the model's answer.

- **Our own parser and arithmetic. No SymPy, no `eval`** (`practice/algebra/`). It reads the
  expressions a *template* gives, over an allowed list, with caps on length, depth, exponent size and
  time. Polynomials and rational functions use exact `Fraction` arithmetic, so equivalence is exact;
  functions such as sin, ln and e^x are compared at many random points inside both domains. Add nothing
  that executes text.
- A template gives a given expression, an operation from a closed list, ranges, a worked solution and
  common mistakes as expressions. **Code computes the key** for expand, factorise, simplify,
  differentiate, definite integral and solve. **Code verifies** the model's answer by the inverse for
  integrate (differentiate it), make-subject (substitute) and partial fractions (recombine). A second
  model call solves one filled-in version blind, as for numerical questions. Never the model's
  expression as the key.
- **Options:** the key and the mistakes are all printed by code in one form (an expanded polynomial in
  descending powers, say), so form never gives the answer away. Every wrong option must be
  **inequivalent to the key** and to the others. An MAQ ("which of these are equivalent to...") takes
  its right options from code-made equivalent forms. A mistake that turns out equivalent is dropped,
  never shown as a wrong option.
- Scoring: it takes the "numerical" slot per objective, shown as "worked questions". Each objective's
  idea is still followed by its worked question. A chosen mistake is explained after submission.
- **Built (M3, `practice/algebra/template.py`, `writer.py`, `show.py`, `surd.py`).** Relations: expand,
  factorise, simplify, derivative, derivative_at, integral, definite_integral, roots, coefficient,
  evaluate (exact, including surds and fractional powers of perfect powers) and equivalent (the MAQ).
  A template carries `"engine": "algebra"` in `NumericalTemplate.data`; `practice/numerical/bank.py`
  dispatches on it, storing a single answer as `num` and an equivalence question as `maq`, both linked to
  the template. **M3 is not yet reachable by any student or creator**: nothing calls the writer except a
  trial, until M4 and M5 wire it into drafting and selection. (They have: see M4 and M5.)
  - Slots are written `[[given]]`, `[[answer]]` (two or more letters, so they never meet LaTeX braces such
    as `\mathrm{d}`); parameters are whole numbers, `[[a]]`, outside maths only. Code works out the key
    independently and rejects a template whose own answer disagrees. Every option is printed by
    `show.py` in one form. A mistake equal to the key is dropped; code-made near misses fill the gaps.
  - Wording checks: no bare symbols or plain-text maths in prose, no parameter letter as a symbol in the
    solution or reasons, no slot inside the model's own formula, an integrand bracketed once.
  - A second call answers shuffled options blind and must pick the key. Another call checks each
    mistake's **reason** against its option on one filled-in version and drops reasons that do not fit
    (the option stays, unexplained). Reasons are the model's, so they can still be loose.
  - Trial on dev (Haiku, low effort): about a third of the proposed templates pass the checks, most
    rejections being wording rules. Objectives on indices and on exp/ln/trig give the fewest.
- **Built (M4).** `Course.calculation_kind` (Numerical or Algebra, chosen on the course form, default
  Numerical) says which writer fills the calculation slot (`practice/numerical/kinds.py`): the student
  job and the creator's "write" button both use it. Algebra versions are stored as `num` questions
  linked to their template, so selection, order, retries, scoring and the "right answers needed"
  numbers treat them as calculations with no change. A question with several right options is still
  `num`: `Question.multiple` makes it checkboxes ("Choose all that apply"), exact-set marking, and
  `answers.submit` allows several. Algebra gets no calculator. The creator's page is "Worked questions"
  (the word comes from `Course.numerical_word`) and lists an algebra template's kind, parameters and
  expressions.
- **Built (M5).** `python manage.py build_maths_course <email>` (`courses/maths_outline.py`) makes "OCR A Level
  Mathematics (H230)" for that account, unpublished: group word Module, calculations on, kind Algebra, the
  OpenStax credit and licence in its description, and a block for each section of the two pilot modules
  (17 from Algebra and Trigonometry 2e, 8 from Calculus Volume 1), titled in UK terms by us and drafted from
  the section's web address. Run again to add what is missing or retry what failed; it never touches a block
  that has objectives. The creator reviews and publishes each block as usual.
  - An algebra course is drafted in **UK A level terms and level** (`llm.style.UK_MATHS`). The prompt alone
    half-works (a test run left "absolute value", "rational expression", "synthetic division", complex
    roots and Descartes' rule in the notes), so `drafting/uk_terms.py` checks the result: a passage in
    American wording is rewritten once and left out if still American; a passage beyond A level is left
    out; the creator is told how many. Never patched in code. A section that is mostly beyond A level (the
    zeros-of-polynomials section) comes out thin, which is intended.
  - Not converted from the pages: about 3 or 4 equations in each of three differentiation sections.
- Rendering (done, M2): see "Maths and units". OpenStax pages now convert binomial coefficients,
  vectors, matrices and piecewise definitions, and stacks of equations nested in a table. Still not
  converted, and reported to the creator: working with a comment written beside each step (a table
  inside a table cell), about 4 of the 25 equations on the differentiation rules page.

| # | Step | The owner checks |
|---|---|---|
| M0 | Draft two OpenStax sections on the development copy (quadratics; differentiation): done | Objectives at A level depth |
| M1 | Algebra engine: parser, exact arithmetic, equivalence, differentiation, solving, LaTeX printing; tested hard, not yet wired in: done | Nothing to see |
| M2 | Rendering additions (binomials, cases, vectors, set symbols) and page conversion of them: done | Equations on a phone |
| M3 | Algebra templates: writer, key by code, options and checks, bank; about 30 samples on dev (the owner may skip looking): done | Questions |
| M4 | Students answer them as MCQ and MAQ; the scoring slot: done | Practising algebra |
| M5 | Create the course; drafting in UK A level terms; pilot modules: done on dev only | Review as a student |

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
5. Physics: the minimum age (suggested 16), and who carries out the assessments for under-18s.
6. Physics: confirm OCR Physics A (B is being withdrawn).
7. Physics: whether it comes before or after build steps 6 to 8.
