# /tailor setup, add-base, migrate

Read this only when SKILL.md §0 sends you here. `H` is the helper (SKILL.md, top).

## 1. Setup (no `.tailor/` found, or `/tailor setup`)

**The root** is the working directory, unless the user names another folder. It should be the folder that holds (or
will hold) their resumes. If it's a git repo, the helper commits there; if not, everything still works without
history.

1. **Inventory, cheaply.**
   - Find every `*.tex` under the root (skip `.git`, `applications/`, build dirs).
   - For each: run `H parse <tex>` (check the bullet count and any LOW-confidence warning) and `H build <tex>` (pages).
   - Note any cover-letter templates (`.tex` with "cover" or "letter" in the path or a `\LetterGreeting`-style macro)
     and folders of past applications.
2. **Draft `.tailor/config.md`** from `templates/config.md`:
   - **Candidate:** the name from the resume's heading. Output filename: `<First>_<Last>_Resume.pdf`, unless their
     existing PDFs show another convention.
   - **Bases:** each `.tex` that looks like a maintained base (in a `base/` folder, recently modified, compiles to ≤ 1
     page). Give each a short key and a one-line "for" (its positioning, read from its own header comments and
     section emphasis).
   - **Profiles:** ask whether a folder of documents about the candidate exists: a career log, story bank, facts
     ledger or portfolio notes. If they use trust markers (✅/📄/⚠️ or similar), copy the legend into the `tiers`
     column.
   - **Letter template:** the path, if found.
   - **House rules:** rules already evident in the files. Examples: comments like `% Cut … (rule: …)`, consistent use
     of `$\sim$`, company descriptions placed in the company slot. Mark each with `(?)` so the user confirms it.
3. **Ask once** (AskUserQuestion where discrete):
   - confirm the bases and their keys;
   - confirm the profile folder(s);
   - confirm the house rules;
   - confirm the output filename;
   - whether to auto-commit.

   Then write `config.md`, an empty `.tailor/facts.md` (header only), and `.tailor/index.md` (header row only;
   `H new` adds rows).
4. **Run `H doctor`.** Fix anything red (a missing tool: tell the user the package; a base over the page limit: tell
   them, but don't edit it).
5. **Check visibility.** If the repo has a remote, check that it's private (`gh repo view --json visibility` when
   `gh` is available). If it's public, warn that `.tailor/facts.md` holds personal facts, and suggest
   `.gitignore`-ing it.
6. **Commit** `.tailor/`, with the message `tailor: setup`.
7. **Offer `migrate`** if past-application folders exist (§3).

## 2. `/tailor add-base <path>`

Parse and build the file. It must compile within the page limit, and the parse must not be LOW confidence. Ask for a
key and a one-line "for", add a row to the Bases table, and commit `.tailor/config.md`.

## 3. `/tailor migrate`

Turns legacy per-application folders into workspaces.

1. **Run `H migrate-plan`.** It proposes one action per subfolder of `resumes/` and `cover-letters/`:
   - `keep (registered base)`: holds a registered base; never moved.
   - `tex-workspace`: has a `.tex` that is not a base → workspace `applications/<slug>/`. The `.tex` becomes
     `resume.tex` (and a frozen `source.tex`), and everything else goes to `legacy/`. State: `active (no JD)`.
   - `archive`: PDF only → `applications/<slug>/legacy/`, state `archived`, read-only, not tailorable.
   - `letters`: a per-company cover-letter folder → `applications/<slug>/legacy/cover-letters/`.
2. **Review the plan with the user.**
   - Show it as a table.
   - Ask which `.tex` folders are really *bases* (register them with add-base, then re-plan), and which are past
     applications.
   - Match letter folders to the right workspace slug: rename a letter item's `slug` to merge it into a resume
     workspace, e.g. `sentry`.
   - Add `company` / `role` to items where known.
   - Loose files at the top of `resumes/` and `cover-letters/` are never moved.
3. **Apply.** Write the approved plan to a scratch JSON (same shape; drop or set `"action": "skip"` for excluded
   items) and run `H migrate-apply <plan.json>`. It uses `git mv` for tracked files and a plain move for untracked
   ones, then makes one commit, `tailor: migrate legacy folders`.
4. **Report** the counts, and remind the user that a `tex-workspace` needs a JD (`/tailor new` can't be reused; paste
   the JD and the agent writes `jd.md` into that workspace, then runs §3–4 of SKILL.md).
