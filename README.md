# skills

[Agent Skills](https://agentskills.io) for Claude Code and other coding agents.

## Install

```sh
npx skills add ida314/skills                 # pick from the list
npx skills add ida314/skills --skill study   # one skill
```

## Skills

| Skill | What it does |
|---|---|
| [study](skills/study/) | Course-aware study judge and tutor. Grades your solutions the way your course grades, with general and course-specific feedback, and quizzes you with spaced, interleaved exam-level questions. Works in any folder of course materials. |
| [tailor](skills/tailor/) | Tailors a LaTeX resume (and optionally a cover letter and form answers) to one job posting through line-level suggestions you approve. Every new claim traces to your resume, a fact you confirmed, or a profile doc; one workspace per application with a page-limit compile gate, git history and a final parser-readability check. |
| [fanmail](skills/fanmail/) | Drafts startup outreach emails from a company name and a type of role: a 7-Point Email and a longer personal one, built on something a person there published and on work you have really done. Adds follow-up to-dos to your daily notes when you say "sent". |

## Layout

Each skill is a folder under `skills/<name>/` with a `SKILL.md` (plus any files it references and a `README.md`).

## License

MIT
