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

## Layout

Each skill is a folder under `skills/<name>/` with a `SKILL.md` (plus any files it references and a `README.md`).

## License

MIT
