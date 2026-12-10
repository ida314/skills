# study: a course-aware study judge for coding agents

An [Agent Skill](https://agentskills.io) that turns any folder of course materials into a study workspace. Bring it
your solution to a homework, recitation or practice problem and it grades it **the way your course grades**, with
two kinds of feedback:

- **General:** logic, rigor and clarity that hold in any course.
- **This course:** your instructor's definitions, methods, templates and rubric habits, learned from the syllabus,
  slides, official solutions and graded exams in the folder.

It also asks exam-level questions on demand, picked by your study plan, spaced review and interleaving.

## Install

```sh
npx skills add ida314/study-skill
```

## Use

From a folder of course materials (PDFs, Markdown, anything), start your agent and run:

```
/study            # next upcoming exam
/study final      # a specific exam
```

**First run:** the skill lists your files, drafts `.study/course.md` (exams, grading rules, AI policy), asks you once
to confirm, and builds the next exam's topic list. PDFs are converted to Markdown only when a turn needs them. Your
original files are never moved or changed.

**Then:**

| You do | It does |
|---|---|
| Paste a problem (text or screenshot) and your solution | Verdict, General + This course feedback, the fix, a score estimate for proofs |
| `q` | One exam-level question: ~60% today's plan, ~30% spaced reviews, ~10% untested topics |
| `mock` | A full mixed mock in the exam's format, graded with a total |
| `hint` · `show` · `explain` | One nudge · the full solution · a short lesson |
| `status` | Strong / Shaky / Unknown counts, reviews due today |
| `add-exam <key>` · `refresh` | Build the next exam · pick up new files |
| `check` | Read your latest handwritten page (optional: needs a separate skill for your tablet or notes app) |

## What it creates

```
.study/
  course.md                    course facts, exams, grading rules, AI policy (edit freely)
  materials/                   Markdown mirrors of your PDFs
  <exam>/sources.md            materials inventory, homework due dates, exam format
  <exam>/topics.md             topic list with prerequisites
  <exam>/progress.md           mastery state, misconceptions, log
  <exam>/plans/YYYY-MM-DD.md   optional study plans; the newest one dated today or earlier is used
```

Keep `.study/` out of public repos: it contains your progress and converted course materials.

## Academic integrity

The skill will not write or walk through solutions to homework that isn't past due. For those it gives only a verdict,
the failing step and the principle involved. Follow your course's AI policy; record it in `.study/course.md`.

## License

MIT
