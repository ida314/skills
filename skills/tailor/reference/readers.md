# Cold readers

Three independent reads of the compiled resume. Their value is that they are **not anchored** on the analysis or the
suggestions, so each reader gets only:
- the extracted text: `pdftotext -layout <pdf> -`, saved to `<ws>/.extracted.txt` or passed inline;
- the path to `<ws>/jd.md`.

Never give a reader `analysis.md`, `suggestions.md`, the facts, the profile, or your opinion of the resume.

**Default: subagents.** Run the three in parallel, one message with three Agent calls, using a general-purpose type.
**Fallback:** if subagents are unavailable, do the three reads inline, one after the other, *before* writing the
coverage matrix, and write each one down before starting the next.

Save each report verbatim in `analysis.md` under `## Readers (<source|final>, YYYY-MM-DD)`.

## Shared preamble (prepend to each prompt)

> You are reading a candidate's resume exactly as extracted from the PDF they would submit, against one job posting.
> Resume text: <path or inline>. Job posting: <ws>/jd.md (read it).
> Do not predict hiring outcomes, give a score or odds, or rewrite anything. Quote the resume's exact words for
> every observation. Under 250 words.

## 1. Recruiter skim

> Role: a technical recruiter doing a first-pass skim of about 10 seconds. Read only what such a skim takes in:
> - the name line;
> - the first section;
> - each job's title, company and dates;
> - the first bullet of each entry;
> - bolded phrases;
> - the skills line.
>
> Report:
> 1. What you took away in one sentence ("<seniority> <kind of engineer> who has done <X>").
> 2. For the posting's three most important requirements: did the skim surface evidence of each? Answer yes, buried
>    (present but outside the skim path; say where), or no.
> 3. Anything that made you stop or doubt: gaps, mismatched dates, an unclear title, jargon.

## 2. ATS / keyword parse

> Role: an applicant-tracking parser followed by a keyword screen. You cannot see layout, only this text.
>
> Report:
> 1. Sections you can identify, and any you can't name.
> 2. For each job: did title, company and dates come out in order, attached to each other?
> 3. A table of the posting's hard terms (tools, languages, domains, degree and years). For each: present literally
>    (count), present as a variant (quote it), or absent.
> 4. Extraction defects: run-together words, broken characters, stray symbols, or text in the wrong order.

## 3. Hiring-manager read

> Role: an engineer on the team that posted this job, reading closely for depth.
>
> Report:
> 1. The two pieces of evidence that most convince you the candidate can do this job, quoted.
> 2. Where ownership is unclear: "built" vs "contributed", sole vs team.
> 3. Bullets that describe activity without an outcome.
> 4. The one question you would ask first in an interview.
> 5. Claims that read as inflated or unverifiable.
