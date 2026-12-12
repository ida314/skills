# Finalize checks

`tailor.py check <ws>` produces the mechanical part. The agent adds the judgment calls, then writes
`final-review.md`.

## Mechanical (from `check`)
Its report is self-describing: build, lint, parse/readability, headings vs source, claim trace, skills ↔ bullets,
metrics. Any `ISSUE`, `UNSUPPORTED`, or `CHANGED/REMOVED` heading without a matching applied suggestion blocks
finalize.

## Judgment (agent, reading the tex + extracted text)
- **Dates:** consistent format everywhere (`Jun. 2026` vs `June 2026`, `--` ranges), chronological order inside each
  section, no overlap that implies two full-time jobs unless true.
- **Metrics:** a number that appears twice says the same thing both times (e.g. 133k lines in the summary and the
  bullet).
- **Summary:** agrees with experience. No title or seniority beyond the headings, and no tool absent from the page.
- **Cross-section contradictions:** e.g. "sole engineer" in one bullet and "led a team" in another.
- **Formatting:**
  - same bullet symbol and tense throughout;
  - section headings a parser recognizes (Experience, Education, Projects, Skills);
  - consistent bold usage;
  - no orphan line at the bottom;
  - page density is reasonable, with no section a wall of text and no half-empty page.
- **Placement:** the strongest evidence for the top three requirements appears in the recruiter skim path (see
  readers.md §1).
- **Accuracy as a whole:** read the page once as the candidate's friend who knows their real history. Anything that
  would make them wince?

## `final-review.md` layout

```markdown
# Final review: <company> · <role> · YYYY-MM-DD

Version: <commit> · tag <slug>-final[-n] · source base <key> (<blob short>)

| # | Check | Result | Evidence / note |
|---|---|---|---|
| 1 | Matches the role (top requirements addressed where truthful) | ✓/✗ | R-ids + line-ids |
| 2 | Strongest relevant evidence appears early | | |
| 3 | No unsupported claims (claim trace clean) | | |
| 4 | Titles, companies, dates unchanged or approved | | |
| 5 | Dates consistent | | |
| 6 | Metrics consistent | | |
| 7 | Skills ↔ bullets accurate | | |
| 8 | Summary agrees with experience | | |
| 9 | No cross-section contradictions | | |
| 10 | Human-readable (layout, density, headings) | | |
| 11 | Parser-readable (extraction clean, copy-paste readable) | | |
| 12 | Page limit, no overfull boxes | | |
| 13 | Correct version being submitted (file name, tag) | | |
| 14 | Represents the candidate accurately | | |
| 15 | Remaining gaps identified (below) | | |

## Readers: before → after
<one line per reader>

## Remaining gaps
- R4 (jd L33) "Kubernetes in production": no evidence; not addressed.

## Unresolved questions
- Q5 …

The decision to submit is yours.
```
