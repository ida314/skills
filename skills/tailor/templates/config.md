# tailor config

Read by /tailor at the start of every session. Edit freely. `- key: value` lines and tables are machine-read;
keep their shape. Paths are relative to this folder's parent (the root) unless absolute or starting with `~`.

## Candidate
- name: <Full Name>
- output: <Full_Name>_Resume.pdf
- letter_output: <Full_Name>_Cover_Letter.pdf

## Build
- engine: pdflatex
- page_limit: 1
- letter_page_limit: 1
- chars_per_line: 115
- open: xdg-open
- auto_commit: true
- workspaces: applications

## Bases
| key | path | for |
|---|---|---|
| general | resumes/base/resume.tex | default; general SWE |

## Profiles (read-only)
Documents about the candidate that suggestions may cite as `profile:<key>/<file>#<heading>`. Never edited by
/tailor. `tiers` is the legend for any trust markers inside them; a suggestion always shows the tier it relied on.

| key | path | tiers |
|---|---|---|

## Letter template
- path:

## House rules
Rules every suggestion must follow (style, wording habits, LaTeX traps). One per line, with a reason if useful.
- 
