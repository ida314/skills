# Research file: `research/<company-slug>.md`

One file per company. `H candidates` reads the frontmatter and the `## People` section, so keep these field names. Everything else is for people and Claude to read.

```markdown
---
company: Acme
website: https://acme.dev
checked: 2026-01-31
location: New York City
headcount: ~60 (LinkedIn)
funding: $25M Series A, 2025-11-12, https://…
---

What it makes, size, last funding (date), anything that affects timing. 1-3 lines.

## People

### Ada Lovelace
- title: Software Engineer
- kind: engineer
- does: builds the eval runner (source: her talk)
- description: "Own the eval runner and its judges" (LinkedIn, 2026-01-31)
- status: current (talk, 2026-01-12)
- piece: Why our judge was wrong
- connection: none found
- profile: https://…
- email: ada@acme.dev (published, https://…, 2026-01-31)
- note: tenure, level, anything useful for writing to them

## Pieces

### Why our judge was wrong
- by: Ada Lovelace, 2026-01-10
- url: https://…
- says: the argument in 1-2 sentences
- quote: "one exact quote"
- angle: how it ties to the candidate's work

## Roles

- 2026-01-31: no junior role listed. Closest: Evals Engineer, https://…
```

- `funding` is the latest round: amount as `$25M` or `$1.2B`, series, announcement date, source, in that order. The amount comes first because `H funded` reads the first one. If the amount or date is unknown, write what is known and `H funded` will list the company separately. Add "(search result)" if the page wasn't opened.
- `## People` may be empty for a company that came from the funding search.
- `status` starts with `current`, `unsure` or `left`, then the evidence and its date in brackets. Mark leavers `left` rather than deleting them.
- `title` is their exact title. `description` is their own job description, quoted, with the source; leave it out if none could be read. `kind` is `engineer`, `lead` (manages that work), `founder` or `other` (developer advocate, marketing, sales, solutions, support, recruiting). `does` says what they actually work on: this is what gets matched to the role.
- `connection` needs a source. Use `none found`, not a guess.
- `email` is `published`, `guess` or `not found`, with the source and date. If a guess bounces, write `bounced` so that it isn't used again.
- List people best fit first. Merge, don't append: one entry per person and per piece. Drop pieces older than about 2 years unless they are still the best angle.
- Under Roles keep only the latest check.
- Don't record who was contacted here: that is `outreach.md`'s job.
