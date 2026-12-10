# /study setup: build `.study/` for any course folder

Read this only when SKILL.md §0 or §1 sends you here. Goal: a usable workspace fast. Inventory everything, convert
lazily, ask the user **one** round of questions, then start the session.

## 1. Inventory (cheap, no conversion)

1. List every file under the root (skip `.study/`, `.git/`, `node_modules/`, hidden folders). Group them by kind from
   folder and file names, and by a quick peek where names are unclear (`pdfinfo` page count, the first page's text
   via `pdftotext -f 1 -l 1`, the first lines of `.md`/`.txt`):
   syllabus · slides/lectures · homework (sheet / solutions / my submission) · recitation/section/discussion ·
   textbook (whole PDF or chapters) · exams/quizzes (graded = mine) · notes · practice/AI-made · other.
2. Note existing Markdown conversions: a `.md` with the same basename as a PDF beside it counts as its conversion.
3. Read the syllabus (or whatever states the schedule and grading) in full: it's the one file worth converting now.

## 2. Draft `.study/course.md`

```markdown
# Course: <code + name>

<instructor, section, term, textbook (title, edition, PDF page offset if known)>

## Exams

| Key | Aliases | When | Duration / conditions | Scope (sections = lectures = HW) |
|---|---|---|---|---|

## Materials

- Where each kind lives (folder → kind), how files are named, and where conversions live
  (`.study/materials/` mirror, or beside the originals for courses that already had them).
- Source-key scheme used in sources.md and topics.md (e.g. L3 = lecture 3 slides, R2, HW1, T§10).

## Grading rules (feed "This course:" feedback)

- One line each, with its source: required proof templates or methods, how write-ups are graded, notation and
  definitions that differ from other courses, words/steps graders expect, things graders penalize.

## Homework and AI policy

- What the syllabus says about AI help. Default if silent: no solutions or walk-throughs for homework that isn't past
  due; verdict + location + principle only.

## Question sources priority

## Handwritten notes

- Default notebook for `check` (only if a skill for the user's tablet or notes app is installed): <path or "ask">

## Pending materials

- Things announced but not released yet (remove a line once it's filed).
```

Fill what the inventory shows; mark guesses `(?)`.

## 3. Ask once, then write

Show the user, in one message: the inventory summary (counts per kind, anything unclassified), the exams table, and the
grading rules and policy you extracted. Ask them to correct or confirm, and for anything only they know (which exam is
next, scope changes announced in class, the notebook for `check`). Use AskUserQuestion when the choices are discrete.
Write `course.md` with their answers. Then build the next upcoming exam (§5), not every exam.

## 4. Converting a material (lazy, on demand)

- Output: `.study/materials/<original relative path with extension replaced by .md>`. Keep the original's page
  references as headings: `## [p. 3]` or, for slides, `## <slide title> [pp. a–b]` (one heading per slide; collapse
  incremental builds and check intermediate builds for handwriting).
- Read math, tables and figures from page images, not the text layer (text layers drop superscripts and garble math
  fonts). Flags: `[?: …]` uncertain reading · `[figure: …]` a visual in words · `[handwritten: …]` instructor ink ·
  `[omitted: …]` skipped on purpose.
- Textbooks: convert per section or chapter, only the parts the exam covers, as condensed own-words notes (verbatim
  transcription of long copyrighted text can stall). Record the PDF page offset in course.md.
- Large jobs: one file at a time, saving after each; don't batch dozens of pages into one step.
- Add the new file to the exam's sources.md inventory.

## 5. Add an exam (`add-exam <key>`, or the first build)

Create `.study/<exam>/` with:
- **sources.md:** exam facts (date, duration, conditions, scope); **Exam format** (from graded exams, practice
  exams or the syllabus: parts, question types, points, rubric habits; graded exams are format evidence only); an
  inventory table (source key → file → kind → conversion status); a **Homework** table
  `| HW | Sheet | Solutions | Due | Status |` with Status `past due` / `open` / `unknown`; solutions available; not
  available yet; known errors in official solutions.
- **topics.md:** conventions for this exam (definitions and notation the tutor must use); then topics grouped by area:
  `ID` (`area.short-name`, permanent), title, stars (★★★ certain and central, ★★ likely, ★ minor, `?` uncertain
  scope), prerequisites (earlier exams as `<exam>:<id>`), sources (keys), skills to demonstrate. Build it from the
  syllabus scope, slide titles and headings (text layer is fine for titles), and textbook section headings. Don't
  convert whole decks to build it.
- **progress.md:** the header (SKILL.md §5), one table per area `| ID | Topic | Rel | State | Due | Evidence |` with
  every topic `Unknown | — | —`, empty Misconceptions, a "Habits from graded work" section if graded exams exist, and
  an empty Session log.
- **plans/** only if the user asks for a plan.

## 6. Refresh (`refresh`, or when the user says new files arrived)

List files changed or added since the newest file in `.study/`; classify them (§1); update sources.md inventories and
homework statuses; add sources to existing topics, or new topic IDs; remove the matching "Pending materials" lines.
Convert only if the user is about to use the file.
