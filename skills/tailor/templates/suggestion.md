# suggestions.md block grammar

The helper parses these exactly. One block per suggestion, IDs never reused within a workspace (`S<n>` continues
from the highest ID in suggestions.md and changelog.md).

```markdown
### S7 · rewrite · exp.crossroads-ai.b2 · impact: high
status: pending
original: <verbatim live tex from resume-map.md: the content inside the macro's braces>
proposed: <new tex, same LaTeX conventions as the file>
why: <one sentence tying the change to the role, citing jd.md lines, e.g. R3 (jd L41): "LLM evaluation", 4× in JD>
evidence: resume:exp.crossroads-ai.b2 · fact:F3 · profile:corpus/10-corpus-crossroads.md#metaharness [📄]
mapping: "LLM evaluation" = "evaluation stack"
derived: 71% = (7-2)/7*100
check: (written by `tailor.py vet`; never by hand)
length: (written by `tailor.py vet`)
```

Field rules
- Header: `### S<n> · <kind> · <target line-id or ids> · impact: high|medium|low`.
- `status:` one of `pending` · `accept` · `reject` · `keep` · `alt: <hint>` · `edit` · `info: <fact>`.
  The helper may set `applied`, `blocked: …`, `stale: …`, `check-failed: …`.
- `original:` / `proposed:` are single lines; continue a long value on lines indented by two spaces.
- `file:` (optional) defaults to `resume.tex`; letter blocks use `file: cover-letter.tex`.
- `mapping:` (optional) `"<employer term>" = "<phrase present in the evidence>"`, several separated by ` ; `.
  Only for terminology that means the same thing.
- `derived:` (optional) `<number on the page> = <arithmetic over numbers in the evidence>`, several separated by ` ; `.

Kinds
| kind | use for | needs | effect |
|---|---|---|---|
| rewrite · terminology · surface-skill · summary · fix | clarify or lead with the outcome · the employer's word · an existing skill named where the reader sees it · add/adjust a summary · lint fixes | original, proposed | exact replace (original must occur once in live text) |
| insert · restore | a new line · a parked line brought back (needs a fact or profile citation too) | anchor, proposed | new line(s) after the line containing `anchor:` (exact live text, once) |
| cut | free space; say in `why:` what is lost | original, **or** a heading id as target (the whole entry) | comments the line(s) out: `% tailor-cut S7: …` (restorable, never deleted) |
| reorder | bullets within one entry, or entries within one section | order: id1, id2, … | the listed ids swap into each other's slots in the listed order |

Questions (top of the file, under `## Questions`)

```markdown
### Q3 · unlocks S4, S9
ask: Did you own the database design for mark, or contribute to it?
answer:
recorded:
```
`recorded:` is filled with the fact ID (`F12`) once the answer is in `.tailor/facts.md`.
