#!/usr/bin/env python3
"""Helper for the /fanmail skill: check drafts, list saved people, record outreach, add follow-up reminders."""
import argparse
import datetime as dt
import os
import re
import sys
import tempfile
import tomllib
import unicodedata
from pathlib import Path

CONFIG = Path("~/.config/fanmail/config.toml").expanduser()
LIMITS = {"7pe": 74, "personal": 120, "company": 120}
JOB_WORDS = r"\b(jobs?|hiring|openings?|open roles?|positions?|apply|applied(?! ai\b)|application|resume|résumé|recruit\w*|referral|internship)\b"
FUNDING = r"\b(funding|fundrais\w*|valuation|(?:seed|pre-seed) round|[Ss]eries [A-H])\b"
FILLER = r"hope (?:you|this|all)|i was wondering|passionate|excited to|resonated|leverag|delve|huge fan|love what you|impressive|reaching out because"

# The 7-Point Email is a fixed template: only the captured blanks may differ.
SEVEN_POINT = re.compile(
    r"Hi [^\n,]+,\n\n"
    r"(?:I'm an? (?!reader\b)[^\n]+?"
    r"|I (?:read|watched|listened to|heard) your [^\n]+? on [^\n]+, and found [^\n]+ (?:really )?compelling)"
    r"\. May I chat with you briefly about your (?P<experience>[^\n?]+)\?\n\n"
    r"I am trying to learn more about (?P<category>[^\n.]+), so the chance to hear your story would be greatly appreciated\.\n\n"
    r"Best regards,\n[^\n]+")

# The broad interest names a kind of engineering and a technical space, never a kind of company.
SPACE = re.compile(r"[^\n]*\bengineering in the [^\n]+ space")


def die(msg):
    sys.exit(f"fanmail: {msg}")


def config(path):
    try:
        return tomllib.loads(Path(path).expanduser().read_text())
    except FileNotFoundError:
        die(f"no config at {path}")
    except tomllib.TOMLDecodeError as e:
        die(f"bad config: {e}")


def read_draft(path):
    head, sep, body = Path(path).expanduser().read_text().partition("\n\n")
    if not sep or not head.startswith("Subject: ") or "\n" in head:
        die(f"{path}: expected 'Subject: ...', a blank line, then the body")
    return head.removeprefix("Subject: ").strip(), body.strip()


def core_words(body):
    """Words between the greeting and the sign-off."""
    paras = [p for p in re.split(r"\n\s*\n", body) if p.strip()]
    if paras and re.match(r"(hi|hello|dear)\b", paras[0], re.I) and len(paras[0].split()) < 8:
        paras = paras[1:]
    for i, p in enumerate(paras):
        if re.match(r"(best|thanks|thank you|regards|sincerely)\b[^\n]{0,20}(\n|$)", p, re.I):
            paras = paras[:i]
            break
    return " ".join(paras)


def cmd_check(a):
    subject, body = read_draft(a.file)
    core = core_words(body)
    n, limit = len(core.split()), LIMITS[a.format]
    out = [("FAIL" if n > limit else "ok", f"{n} words (limit {limit})")]
    out.append(("ok", "has a question") if "?" in core else ("FAIL", "no question: the ask must end in '?'"))
    if a.format == "7pe":
        m = SEVEN_POINT.fullmatch(body)
        out.append(("ok", "matches the template") if m else ("FAIL", "text outside the template's blanks was changed"))
        if m and key(subject) != key("Your " + m["experience"]):
            out.append(("FAIL", f"subject should be: Your {m['experience']}"))
        if m and not SPACE.fullmatch(m["category"]):
            out.append(("FAIL", "the interest must read '(X) engineering in the (Y) space'"))
        if m and re.search(r"\bstart-?ups?\b", m["category"], re.I):
            out.append(("FAIL", "'startups' is too vague: name the technical space"))
    if a.format == "7pe" and a.title:
        want = f"{a.title} experience at "
        got = m["experience"] if m else ""
        ok = got.lower().startswith(want.lower())
        out.append(("ok", "uses their job title") if ok else ("FAIL", f"the ask should read: your {want.lower()}..."))
    if a.piece:
        named = key(a.piece) in key(core)
        out.append(("ok", "names the piece") if named else ("FAIL", f"the body doesn't name the piece: {a.piece}"))
    if a.format != "company" and (m := re.findall(JOB_WORDS, f"{subject} {core}", re.I)):
        out.append(("WARN", f"job talk to a named person: {', '.join(sorted(set(m)))}"))
    if m := re.findall(FILLER, core, re.I):
        out.append(("WARN", f"filler: {', '.join(sorted(set(m)))}"))
    if m := re.findall(FUNDING, f"{subject} {core}"):
        out.append(("WARN", f"mentions funding: {', '.join(sorted(set(m)))}"))
    if "—" in subject + body:
        out.append(("WARN", "em dash"))
    if re.search(r"[{}\[\]]", subject + body):
        out.append(("FAIL", "unfilled placeholder or bracket"))
    for level, msg in out:
        print(f"{level}: {msg}")
    return any(level == "FAIL" for level, _ in out)


def business_days(start, n):
    d = start
    while n:
        d += dt.timedelta(days=1)
        n -= d.weekday() < 5
    return d


def write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".fanmail-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(text.encode())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def prepend(path, line, template):
    """Put line at the start of the note (after any frontmatter). Existing text is kept byte for byte."""
    existed = path.exists()
    text = path.read_bytes().decode() if existed else (template.read_text() if template else "")
    if line in text.splitlines():
        return "already there"
    m = re.match(r"---\r?\n.*?\r?\n---[ \t]*(\r?\n|$)", text, re.S)
    cut = m.end() if m else 0
    head = text[:cut] + ("\n" if cut and not text[:cut].endswith("\n") else "")
    write_atomic(path, head + line + "\n" + text[cut:])
    return "added" if existed else "created note"


OUTREACH_HEAD = """# Outreach

Everyone contacted, one row each. Kept by /fanmail; safe to edit by hand.

| Name | Company | Channel | Sent | Result |
|---|---|---|---|---|
"""


def key(s):
    """Compare names ignoring case, accents and punctuation."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode() or s
    return re.sub(r"[\W_]+", " ", s).strip().casefold()


def cell(s):
    return " ".join(s.replace("|", "/").split())


def data_dir(cfg):
    return Path(cfg.get("data") or "~/.local/share/fanmail").expanduser()


def load_outreach(cfg):
    """Return (path, lines, rows); each row is (line index, [name, company, channel, sent, result])."""
    path = data_dir(cfg) / "outreach.md"
    lines = (path.read_text() if path.exists() else OUTREACH_HEAD).splitlines()
    rows = []
    for i, line in enumerate(lines):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.lstrip().startswith("|") or cells[0] == "Name" or set(line) <= set("|-: "):
            continue
        if len(cells) != 5:
            die(f"{path}:{i + 1}: expected 5 cells, found {len(cells)}")
        rows.append((i, cells))
    return path, lines, rows


def find_row(rows, name, company):
    return next((r for r in rows if key(r[1][0]) == key(name) and key(r[1][1]) == key(company)), None)


def save_row(path, lines, row, cells):
    text = "| " + " | ".join(cells) + " |"
    if row:
        lines[row[0]] = text
    else:
        lines.append(text)
    write_atomic(path, "\n".join(lines) + "\n")


def cmd_sent(a):
    cfg = config(a.config)
    path, lines, rows = load_outreach(cfg)
    name, company, channel = cell(a.name), cell(a.company), cell(a.channel)
    row = find_row(rows, name, company)
    if row and row[1][3] != str(a.date):
        # Second message to the same person: note the channel, but start no new follow-up cycle.
        cells = list(row[1])
        if key(channel) not in [key(c) for c in cells[2].split("+")]:
            cells[2] = channel if cells[2] in ("", "-") else f"{cells[2]} + {channel}"
        if not a.dry_run:
            save_row(path, lines, row, cells)
        print(f"follow-up to {cells[0]}, first contacted {cells[3]}: no new reminders{' (dry run)' if a.dry_run else ''}")
        return False
    if row:  # rerun: reuse the saved spelling so that the reminder lines match
        name, company, channel = row[1][:3]
    daily = cfg.get("daily", {})
    root = Path(daily.get("dir") or die("daily.dir is not set")).expanduser()
    if not root.is_dir():
        die(f"daily folder not found: {root}")
    template = Path(daily["template"]).expanduser() if daily.get("template") else None
    if template and not template.is_file():
        die(f"template not found: {template}")
    if not a.dry_run and not row:
        save_row(path, lines, None, [name, company, channel, str(a.date), "sent"])
    for n in (3, 7):
        day = business_days(a.date, n)
        note = root / day.strftime(daily.get("format", "%Y-%m-%d.md"))
        line = f"- [ ] {name}, {company}, {channel}, {n}d"
        status = "dry run" if a.dry_run else prepend(note, line, template)
        print(f"{day:%a %Y-%m-%d}: {line} ({status}) {note}")


def cmd_result(a):
    path, lines, rows = load_outreach(config(a.config))
    row = find_row(rows, a.name, a.company) or die(f"{a.name} at {a.company} is not in {path}")
    cells = [*row[1][:4], cell(a.result)]
    save_row(path, lines, row, cells)
    print("| " + " | ".join(cells) + " |")


def frontmatter(path, text):
    meta = dict(re.findall(r"^(\w+): *(.*)$", text.split("\n---", 1)[0], re.M))
    if not meta.get("company"):
        die(f"{path}: no company in the frontmatter")
    return meta


def months_before(day, n):
    y, m = divmod(day.year * 12 + day.month - 1 - n, 12)
    for d in (day.day, 30, 29, 28):
        try:
            return dt.date(y, m + 1, d)
        except ValueError:
            pass


def parse_funding(s):
    """'$120M Series B, 2026-11-03, https://...' -> (millions of dollars, date), or None if either is missing."""
    amount = re.search(r"\$(\d+(?:\.\d+)?) ?([MB])\b", s)
    date = re.search(r"\b\d{4}-\d\d-\d\d\b", s)
    if not amount or not date:
        return None
    return float(amount[1]) * (1000 if amount[2] == "B" else 1), dt.date.fromisoformat(date[0])


def cmd_funded(a):
    """List saved companies with a big, recent round."""
    cfg = config(a.config)
    defaults = cfg.get("funded", {})
    floor = a.min if a.min is not None else defaults.get("min_millions", 20)
    months = a.months if a.months is not None else defaults.get("months", 6)
    _, _, rows = load_outreach(cfg)
    today = dt.date.today()
    since = months_before(today, months)
    hits, unknown = [], []
    for f in sorted((data_dir(cfg) / "research").glob("*.md")):
        meta = frontmatter(f, f.read_text())
        round_ = parse_funding(meta.get("funding", ""))
        if not round_:
            unknown.append(meta["company"])
        elif round_[0] >= floor and since <= round_[1] <= today:
            hits.append((round_[1], meta, f))
    print(f"at least ${floor:g}M since {since}:")
    for _, meta, f in sorted(hits, key=lambda h: h[0], reverse=True):
        contacted = sum(key(r[1][1]) == key(meta["company"]) for r in rows)
        print(f"  {meta['company']} | {meta['funding']} | {meta.get('location', '?')} | headcount {meta.get('headcount', '?')} | checked {meta.get('checked', '?')} | {contacted} contacted | {f}")
    if not hits:
        print("  none saved")
    if unknown:
        print(f"no usable amount and date: {', '.join(unknown)}")


def cmd_candidates(a):
    """List saved people who are current and not yet contacted."""
    cfg = config(a.config)
    _, _, rows = load_outreach(cfg)
    today = dt.date.today()
    shown = 0
    for f in sorted((data_dir(cfg) / "research").glob("*.md")):
        text = f.read_text()
        meta = frontmatter(f, text)
        company = meta["company"]
        if a.company and key(a.company) not in (key(company), key(f.stem)):
            continue
        dates = [dt.date.fromisoformat(r[1][3]) for r in rows
                 if key(r[1][1]) == key(company) and re.fullmatch(r"\d{4}-\d\d-\d\d", r[1][3])]
        hold = business_days(max(dates), 3) if dates else None
        wait = f"  HOLD until {hold}: someone there was contacted {max(dates)}" if hold and hold > today else ""
        print(f"{company}  checked {meta.get('checked', '?')}  {f}{wait}")
        section = re.search(r"^## People\n(.*?)(?=^## |\Z)", text, re.M | re.S)
        for block in re.split(r"^### ", section[1] if section else "", flags=re.M)[1:]:
            name = block.splitlines()[0].strip()
            info = dict(re.findall(r"^- (\w+): *(.*)$", block, re.M))
            if info.get("status", "").startswith("left") or find_row(rows, name, company):
                continue
            shown += 1
            print(f"  {name} [{info.get('kind', '?')}] {info.get('title', '?')}: {info.get('does', '?')} | {info.get('status', '?')} | piece: {info.get('piece', 'none')} | connection: {info.get('connection', 'none found')}")
    if not shown:
        print("no saved candidates")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", default=CONFIG)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="check a draft's length and wording")
    c.add_argument("file")
    c.add_argument("--format", choices=LIMITS, required=True)
    c.add_argument("--piece", help="title of the post or article, which the body must name")
    c.add_argument("--title", help="their exact job title, which the ask in a 7pe must use")
    c.set_defaults(fn=cmd_check)
    c = sub.add_parser("sent", help="record a contact and add 3 and 7 business-day reminders")
    c.add_argument("--name", required=True)
    c.add_argument("--company", required=True)
    c.add_argument("--channel", default="email")
    c.add_argument("--date", type=dt.date.fromisoformat, default=dt.date.today())
    c.add_argument("--dry-run", action="store_true")
    c.set_defaults(fn=cmd_sent)
    c = sub.add_parser("result", help="record what came of an email")
    c.add_argument("--name", required=True)
    c.add_argument("--company", required=True)
    c.add_argument("result", help="a few words: replied, call booked, call done, declined, bounced")
    c.set_defaults(fn=cmd_result)
    c = sub.add_parser("candidates", help="list saved people not yet contacted")
    c.add_argument("--company", help="default: every saved company")
    c.set_defaults(fn=cmd_candidates)
    c = sub.add_parser("funded", help="list saved companies with a big, recent funding round")
    c.add_argument("--min", type=float, help="smallest round in millions of dollars (default: config, else 20)")
    c.add_argument("--months", type=int, help="how far back to look (default: config, else 6)")
    c.set_defaults(fn=cmd_funded)
    a = p.parse_args()
    sys.exit(1 if a.fn(a) else 0)


if __name__ == "__main__":
    main()
