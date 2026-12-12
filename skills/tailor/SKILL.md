---
name: tailor
description: Tailor a LaTeX resume (and optionally a cover letter and application-form answers) to one job posting, through line-level suggestions the candidate accepts or rejects, with every new claim traced to evidence (the resume, confirmed facts, or allowed profile documents). One workspace per application, a compile gate that holds the page limit, git history per round, and a final consistency + parser-readability check before export. Use for /tailor, or when the user asks to tailor, customize or target a resume or cover letter for a specific job or posting.
argument-hint: "[new <url|file|pasted JD> | apply | final | letter | answers | setup | migrate | add-base <path>]"
---

# /tailor: evidence-bound resume tailoring

Arguments: $ARGUMENTS

**Helper.** `H` below means `python3 -I <this skill's base directory>/scripts/tailor.py`, using the base directory
printed when the skill loads. Run it from the workspace root or any folder below it. It does the deterministic work:
parsing, compiling, claim checks, applying, git. `H -h` lists every command with its arguments.

Trust its output over your own reading of a file. Never hand-edit what it owns: the `check:` and `length:` fields,
`changelog.md`, `index.md`, `source.tex`.

## 0. Find the root and load

1. **Find the root:** run `H root`. No root (exit 2) → run **setup** (`setup.md`) before anything else.
2. **Read `.tailor/config.md`** every session. Its house rules override this file's defaults where they are more
   specific.
3. **Find the workspace:** the working directory if it is under `<root>/<workspaces>/<slug>/`. Otherwise use the slug
   the user names. Otherwise, at the root, `/tailor` with no argument lists `.tailor/index.md` and asks which.
4. **Open a workspace:** run `H status <ws>`.
   - Open with a single line: `<company> · <role> · round N · k pending · q open questions · base drift?`.
   - If `base_drift` is true, say so: the base changed after the fork, so offer to show the diff. It does not change
     the workspace.
   - If the JD, facts or profile changed since the last round (compare mtimes to the newest changelog entry), say so
     too.
5. **Archived workspaces** (`state` = archived) are read-only history. Say so, and don't tailor them.

Arguments: `new …` §2 · `apply` §5 · `final` §6 · `letter` / `answers` §7 · `setup` / `migrate` / `add-base` →
`setup.md`. No argument in an active workspace → say the next action (review `suggestions.md`, answer questions,
`/tailor apply`, or `/tailor final`) and wait.

## 1. The truth rules (apply to every turn)

**Evidence.** Every proposed claim cites at least one of:
- `resume:<line-id>`: a **live** line of `resume.tex` or `source.tex` (ids from `resume-map.md`);
- `fact:F<n>`: an entry in `.tailor/facts.md` (the candidate's own answers);
- `profile:<key>/<file>#<heading>` or `#L10-L40`: a document listed under Profiles in config, **with its trust tier
  in brackets** when the document marks tiers (`[✅]`, `[📄]`, `[⚠️]`).

Any tier may be used, but the tier is always shown, and a `[⚠️]`-tier citation is named in `why:` so the user
decides.

`jd:` citations justify *relevance* and *wording*, never that the candidate did something.

**Never invent** metrics, tools, responsibilities, titles, dates, employers, outcomes, degrees, projects, or experience
with a technology. This includes rounding up, upgrading "contributed" to "led", or turning "used" into "built".

**Parked lines** are commented-out lines in the resume. They are **not evidence**: they were often cut *because* they
were untrue (unrun benchmarks, tools never used). Restoring one needs a fact or a profile citation as well.

**Missing fact → question.** When a stronger version needs a fact you don't have, ask a **specific** question: one
fact, naming the line it unlocks. Don't write the suggestion with a guess or a placeholder metric. Bad: "Any metrics
for this?" Good: "What did the optimization loop change: accuracy, cost, or run time, and by how much?"

**Terminology mirroring** (use the employer's word) is allowed only when the evidence describes the same thing.
Declare it in `mapping:`.

**Derived numbers** (e.g. a percentage computed from "7 to 2") go in `derived:` with the arithmetic. The helper
verifies the arithmetic and that every operand is in the evidence.

**Never a prediction.** Describe how the resume is likely to be *read* in an initial review. Never "you will/won't get
an interview", never a match score presented as odds.

**Only accepted changes reach the resume.** Bases are never edited except through an approved backport (§6.6).
External profile documents are never edited.

## 2. `/tailor new <url | file | pasted text>`

1. **Get the JD.**
   - A URL: run `H fetch-jd <url> --out <scratch>/jd.txt`. Exit 3 or 5 → follow `reference/ats-endpoints.md`
     (WebFetch next).
   - A file: read it. Pasted text: use it as given.
   - **If `looks_complete` is false, or the text has no qualifications or responsibilities section, stop and ask for
     a paste.** Never analyze a partial posting.
2. **Pick the source.**
   - Run `H bases --jd <jd file>` for a term-overlap hint.
   - Then judge each base's positioning (config's `for` column) against the role.
   - Recommend one, with a one-line reason and the runner-up. **Wait for the user to confirm** (AskUserQuestion;
     recommended option first).
3. **Create the workspace.**
   - Pick a slug, `<company>-<role words>` in kebab case (≤ 5 words). Add `-<req id>` if the slug is taken.
   - Run `H new --slug … --base <key> --company … --role … --url … --req-id … --method <greenhouse-api|paste|…> --jd-file <file>`.
     This copies the base to `resume.tex` and `source.tex`, writes `jd.md`, `source.md` and `resume-map.md`, adds an
     index row, and commits.
4. **Analyze (§3)**, then **draft round 1 (§4)**.

## 3. Analysis → `analysis.md`

Read `jd.md` (cite its line numbers as `jd L<n>`), `resume-map.md`, `.tailor/facts.md` and the profile documents.
Read the profiles via grep or by heading, never whole directories. Write these sections:

1. **Possible dealbreakers.** On-site days and location, sponsorship or work authorization, clearance, minimum years,
   degree.
   - Quote the JD line for each.
   - **Report them and continue.** There is no gate.
   - If an existing fact answers one, cite it. Otherwise it becomes a question.
2. **Requirements.**
   - A table: `R<n> | kind | requirement (short) | jd L<n>`.
   - Kinds: required, preferred, responsibility, technology, education, seniority/years, location/arrangement,
     work authorization.
   - Then a **Repeated terms** line: phrases that appear at least twice, with their counts.
3. **Readers (source).** Run the three cold readers in `reference/readers.md` on the *source* PDF. To get it:
   - `H build <ws>/resume.tex --out <scratch>/source.pdf`
   - `pdftotext -layout <scratch>/source.pdf <ws>/.extracted.txt`

   Use parallel subagents, because the point of these reads is independence. Without subagents, do the reads inline
   per that file. Save the reports verbatim.
4. **Coverage matrix.**
   - One row per important requirement: `R<n> | demonstrated / partial / not mentioned / appears to contradict |
     evidence (line-ids, facts, profile) | note`.
   - Every status points to a line or says "none".
   - Use the readers' findings, e.g. "present but outside the skim path" = partial for placement.
5. **Ranked issues.**
   - At most 10, highest impact first. Each is typed:
     - biggest missing requirement
     - buried relevant experience
     - unnamed skill
     - activity without outcome
     - vague wording
     - metric likely available
     - formatting/parse
     - inconsistency with profile or facts
     - needs confirmation
   - Each issue names its line-ids and R-ids.

   This list is the *summary*. `suggestions.md` holds everything actionable.

## 4. Drafting a round → `suggestions.md`

Grammar: `templates/suggestion.md`. Rules:

- **Everything actionable, ranked by impact.** No cap. Order: high (moves a required qualification or the skim path),
  then medium, then low. One version per suggestion; the user asks for more with `alt`.
- **Kinds** and the fields each needs: the table in `templates/suggestion.md`. Don't rewrite the whole resume. Each
  block changes one line, one entry, or one ordering.
- **`original:`** is copied **verbatim** from `resume-map.md`'s `tex:` (the live text). The helper matches it exactly.
- **`proposed:`** follows the file's LaTeX conventions and the config's house rules (escaping, `$\sim$`, bold usage).
- **`why:`** ties the change to R-ids and jd lines. **`evidence:`** cites every claim (§1).
- **Never re-propose** a change to a line the user marked `keep`, or the same change they rejected (`H status` lists
  kept targets; `changelog.md` has the rejections).
- **Page budget:** the page is usually full. A suggestion that adds a line should say so in `why:`. Proposing a
  matching `cut` alongside it is good practice, but not required: the compile gate catches overflow at apply.
- **Questions.**
  - Collect every fact you'd need for a stronger suggestion. Ask the **top ≤ 4** (most impact unlocked) live, with
    AskUserQuestion, before writing the round. Give concrete options where the answer is discrete; otherwise ask in
    plain text.
  - Park the rest under `## Questions` (`### Q<n> · unlocks S…`, with `ask:`, `answer:` and `recorded:`).
  - Record each answer with `H fact <ws> --q "…" --a "<verbatim answer>" --claim "<one normalized claim>"`, and put
    the returned `F<n>` into `recorded:`. Facts are global: any later application can cite them.
- **Vet before showing.** Run `H vet <ws>`, then read every `check:` line:
  - `UNSUPPORTED …` → fix the evidence, narrow the wording, or turn the block into a question. **Never leave an
    unsupported block for the user to approve.**
  - `PARKED evidence` / `unknown id` → fix the citation.
  - `via mapping` → fine if the mapping is honest.
- **Tell the user** in ≤ 6 lines:
  - how many suggestions there are, and how many questions are parked;
  - the top three by impact;
  - the path `<ws>/suggestions.md`;
  - "set each `status:` (accept · reject · keep · alt: … · edit · info: …), then `/tailor apply`."

  They edit the file in their editor; don't paste the whole file into chat.

## 5. `/tailor apply`

1. **Answered questions.** If `H status` shows answered but unrecorded questions, record them first with `H fact` and
   fill in `recorded:`.
2. **Apply.** Run `H apply <ws>`. It reads the statuses and applies `accept` and `edit` in impact order. For each one:
   - it re-runs the claim check;
   - it applies the change by exact match;
   - it compiles; a change that would push past the page limit is not applied and is marked
     `blocked: overflow +N lines`.

   Then it moves the resolved blocks (applied, reject, keep) into `changelog.md`, re-derives `resume-map.md` and
   commits `tailor(<slug>): round N: …`. It never pushes.
3. **Act on the JSON it prints:**
   - `blocked`: propose `cut` or shorten suggestions that free exactly that much room (cite what is lost). The blocked
     block stays. The user re-accepts it after the cut lands.
   - `check_failed`: the user's own `edit` introduced an unsupported token. Ask one confirm question ("Is 'led a team
     of 3' accurate?"). Yes → record a fact, cite it, and leave the status as `edit` for the next apply.
   - `stale`: the original no longer matches (the file changed). Regenerate the block from the current
     `resume-map.md`.
   - `regenerate` (`alt: <hint>`): write a new version of the same block, same ID, `status: pending`, following the
     hint.
   - `facts_to_record` (`info: <fact>`): record it with `H fact`, then regenerate the block using it.
   - `lint`: fix trap issues as new `fix` suggestions (never silently).
4. **Next round.** Draft new suggestions unlocked by new facts, run `H vet`, and report in ≤ 6 lines (applied,
   rejected, blocked, what's new, the current page count). Then wait.

## 6. `/tailor final`

1. **Run `H check <ws>`.** It covers build, lint, parse/readability, headings vs source, the claim trace, skills ↔
   bullets, and the metrics list. Then do the judgment checks in `reference/checks.md`.
2. **Unsupported or problems found** → the fixes become suggestions. Stop and send the user back to §5. Don't
   finalize over a failing claim trace or an unapproved heading change.
3. **Readers (final).** Re-run the three readers on the tailored PDF. Add `## Readers (final, date)` to
   `analysis.md`.
4. **Write `final-review.md`** using the layout in `reference/checks.md`: all 15 rows, the readers before → after, the
   remaining gaps stated honestly, and the unresolved questions. It ends with "The decision to submit is yours."
5. **Run `H finalize <ws>`.** It compiles the named PDF (config `output`), plus the cover letter if present, into the
   workspace. Then it sets the state to final, commits, tags `<slug>-final` (`-final-2`, … on re-finalize), updates
   the index, and opens the PDF.
6. **Backport offer.**
   - List the applied suggestions that are not role-specific: clarity, typo and grammar fixes, and outcome rewrites
     whose evidence is not this JD.
   - For each one the user approves, apply the same `original → proposed` replacement to the source base file. Use
     Edit; `original` must match exactly once in the base.
   - Compile the base with `H build` (page limit), then commit only the base:
     `tailor: backport <S-ids> from <slug> to <base-key>`. Without approval, change nothing.
7. **Report** the PDF path, the tag, and the remaining gaps in one line each. Then wait.

## 7. Cover letter and form answers

**`/tailor letter`**
1. Copy the config's letter template into `<ws>/cover-letter.tex`, then commit.
2. Draft each placeholder paragraph as an `insert` or `rewrite` block with `file: cover-letter.tex`. These go in a
   `## Letter` section of `suggestions.md`.
3. Same evidence rules, vet, apply and compile gate (`letter_page_limit`).
4. "Why this company" content must cite a jd line or a fact. If there is no specific reason, ask; never write generic
   praise.
5. Follow the template's own paragraph comments.

**`/tailor answers [fields…]`**
- Write `<ws>/answers.md`. One `## <field>` per answer (why us, work authorization/sponsorship, relocation/on-site,
  start date, plus any the JD or the user names), each with an `evidence:` line.
- Check each with `H claimcheck <ws> --text "<answer>" --evidence "<cites>"`.
- Work authorization, sponsorship, relocation and availability come **only** from facts. Ask if there is none; never
  infer.

## 8. Style of every turn

- Short chat. The files are the record: `analysis.md`, `suggestions.md`, `changelog.md`, `final-review.md`. Give
  paths, not dumps.
- Never commit outside the root's workspace and `.tailor/` paths (`apply`, `new` and `finalize` do this
  themselves). Never push.
- The final decision to submit always belongs to the candidate.
