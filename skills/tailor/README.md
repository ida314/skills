# tailor

An [Agent Skill](https://agentskills.io) that tailors a **LaTeX resume** to one job posting without making anything
up.

- **Line-level suggestions you approve.** Each suggestion shows the original line, the proposed line, why it matters
  for this role, and the evidence behind it. Nothing changes until you accept it.
- **Evidence or a question.** Every new claim must trace to your resume, a fact you confirmed, or a profile document
  you allowed. A metric, tool, title or outcome the evidence doesn't contain becomes a specific question to you, never
  a guess.
- **One workspace per application.** Each holds the posting, a frozen copy of the source resume, the tailored
  resume, the analysis, the suggestions, a changelog of every decision, and the final PDF. Your base resumes stay
  untouched.
- **Compile gate.** Accepted changes are compiled one at a time. One that pushes past your page limit is held back
  and paired with proposed cuts.
- **Three cold reads.** A recruiter skim, an ATS/keyword parse and a hiring-manager read are done before and after
  tailoring, without seeing the suggestions.
- **Final check.** Dates, titles and metrics are checked against the source, skills against bullets, and every new
  token is traced to evidence. The PDF is checked for text extraction (ligatures, run-together words, fonts). You get
  a 15-point checklist, and the submitted version is tagged in git.
- **Optional:** a cover letter from your LaTeX template, and short answers for application-form fields.

It does not predict hiring outcomes, export Word, or submit anything.

## Install

```sh
npx skills add ida314/skills --skill tailor
```

Needs `python3` (stdlib only), TeX Live (`pdflatex`), poppler (`pdfinfo`, `pdftotext`, `pdffonts`), and optionally
`git`.

## Use

From the folder that holds your resumes:

```
/tailor setup                       # first run: registers your base resumes, profile docs, house rules
/tailor new https://job-boards.greenhouse.io/acme/jobs/123
/tailor apply                       # after setting status: in applications/<slug>/suggestions.md
/tailor final                       # checks, checklist, PDF, git tag
/tailor letter · /tailor answers    # optional
/tailor migrate                     # one-time: wrap old per-job folders into workspaces
```

Review happens in your editor. Each block in `suggestions.md` has a `status:` line:

| status | effect |
|---|---|
| `accept` | apply as proposed |
| `reject` | wrong suggestion; line unchanged |
| `keep` | you prefer your original; won't be re-proposed |
| `alt: <hint>` | write another version |
| `edit` | you edited `proposed:` yourself (it's still claim-checked) |
| `info: <fact>` | here's a fact; regenerate with it |

## What it creates

```
.tailor/
  config.md      bases, profile docs, page limit, house rules (edit freely)
  facts.md       your confirmed answers, cited as fact:F<n> by every application
  index.md       one row per application
applications/<company-role>/
  jd.md  source.md  source.tex  resume.tex  resume-map.md
  analysis.md  suggestions.md  changelog.md  final-review.md
  cover-letter.tex  answers.md  <Name>_Resume.pdf
```

`.tailor/facts.md` contains personal facts. Keep the folder in a private repo, or `.gitignore` it.

LaTeX support targets the common "Jake's resume" macros (`\resumeSubheading`, `\resumeItem`,
`\resumeProjectHeading`, …), plus `\textbf{Label:} …` skills lines and a pre-section summary. Other templates parse
with a low-confidence warning.
