# Fetching job postings

`tailor.py fetch-jd <url> --out <file>` handles these patterns directly:

| ATS | Posting URL pattern | API used |
|---|---|---|
| Greenhouse | `boards.greenhouse.io/<board>/jobs/<id>`, `job-boards.greenhouse.io/…` | `boards-api.greenhouse.io/v1/boards/<board>/jobs/<id>` |
| Lever | `jobs.lever.co/<co>/<uuid>` | `api.lever.co/v0/postings/<co>/<uuid>` |
| Ashby | `jobs.ashbyhq.com/<org>/<uuid>` | `api.ashbyhq.com/posting-api/job-board/<org>` (listed postings only) |
| Workday | `<t>.wd<N>.myworkdayjobs.com/[<lang>/]<site>/job/…` | `…/wday/cxs/<t>/<site>/job/…` |
| SmartRecruiters | `jobs.smartrecruiters.com/<co>/<id>` | `api.smartrecruiters.com/v1/companies/<co>/postings/<id>` |

**Exit codes:**
- `0`: fetched. Check `looks_complete`.
- `3`: not a known ATS.
- `5`: the fetch failed.

**On exit 3:**
1. Try the page with WebFetch (or a web-fetch subagent). Ask it for the posting's full text verbatim, not a summary.
2. Many company career pages embed a Greenhouse, Lever or Ashby board. If the page shows `gh_jid=` or a
   `greenhouse`, `lever` or `ashby` link, retry `fetch-jd` with that URL.
3. Some sites block automated fetches: Meta, Akamai, Canva, and Microsoft (which rate-limits). For these, go straight
   to asking for a paste.

**Completeness rule:** if the text has no qualifications or responsibilities section, is under ~800 characters, or
ends mid-sentence, **stop and ask the user to paste the posting.** Never analyze a partial posting.

**Unlisted Ashby postings** aren't on the public board, so ask for a paste.

**Spoofing:** never spoof a browser User-Agent.
