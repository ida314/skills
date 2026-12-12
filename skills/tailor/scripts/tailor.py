#!/usr/bin/env python3
"""Deterministic helper for the /tailor skill. Called by the agent, not by the user.

Stdlib only. Run as:  python3 -I <skill-dir>/scripts/tailor.py <command> [args]

Commands
  root                         print the workspace root (nearest dir with .tailor/)
  doctor                       check tools, config, and test-compile every base
  parse <tex> [--json]         parse a resume .tex into line-ids (markdown or JSON)
  build <tex> [--out PDF]      compile in a temp dir; pages, overflow lines, overfull boxes, errors
  lint <tex>                   LaTeX paste traps (\\+, doubled labels, bare ~ before digits, ...)
  pdfcheck <pdf> [--tex TEX]   text-extraction / parse checks on a compiled PDF
  bases --jd FILE              rank registered bases by JD term overlap (a hint; the agent decides)
  fetch-jd <url> [--out FILE]  fetch a posting from a known ATS JSON API (exit 3 = unsupported)
  new --slug S --base KEY --company C --role R [--url U] --jd-file F
  vet <ws>                     claim-check + length every open suggestion; writes check:/length: lines
  claimcheck <ws> --text T --evidence "resume:x · fact:F1"   ad-hoc check (letters, answers)
  apply <ws> [--no-commit]     apply decisions with the compile gate, log, commit
  fact <ws> --q Q --a A --claim C          append a confirmed fact to .tailor/facts.md
  status <ws>                  state of one workspace (or list all when run on the root)
  check <ws>                   finalize checks (consistency, parse, page-level claim trace)
  finalize <ws> [--no-open]    named PDF, commit, tag <slug>-final[-n], index update, open
  migrate-plan                 propose how legacy folders map to workspaces (JSON + table)
  migrate-apply <plan.json>    execute an approved plan (git mv where tracked), one commit
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import html
import html.parser
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

TODAY = _dt.date.today().isoformat()


def die(msg: str, code: int = 1):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


# ----------------------------------------------------------------------------- root & config

def find_root(start: Path | None = None) -> Path | None:
    p = (start or Path.cwd()).resolve()
    for d in [p, *p.parents]:
        if (d / ".tailor").is_dir():
            return d
    return None


def need_root() -> Path:
    r = find_root()
    if not r:
        die("no .tailor/ found at or above the working directory; run setup first", 2)
    return r


def parse_config(root: Path) -> dict:
    """config.md: '## Section' headings, '- key: value' lines, and markdown tables."""
    path = root / ".tailor" / "config.md"
    if not path.exists():
        die(f"{path} missing; run setup", 2)
    cfg: dict = {"_sections": {}}
    section = None
    table_hdr = None
    for line in path.read_text().splitlines():
        if line.startswith("## "):
            section = line[3:].strip().lower()
            cfg["_sections"].setdefault(section, {"kv": {}, "rows": []})
            table_hdr = None
            continue
        if section is None:
            continue
        sec = cfg["_sections"][section]
        s = line.strip()
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if table_hdr is None:
                table_hdr = [c.lower() for c in cells]
            elif not all(re.fullmatch(r":?-+:?", c) for c in cells if c):
                sec["rows"].append(dict(zip(table_hdr, cells)))
            continue
        table_hdr = None
        m = re.match(r"-\s+([a-z_]+):\s*(.*)$", s)
        if m:
            sec["kv"][m.group(1)] = m.group(2).strip()
    def kv(sec, key, default=None):
        return cfg["_sections"].get(sec, {"kv": {}})["kv"].get(key, default)
    cfg["output"] = kv("candidate", "output", "Resume.pdf")
    cfg["letter_output"] = kv("candidate", "letter_output", "Cover_Letter.pdf")
    cfg["engine"] = kv("build", "engine", "pdflatex")
    cfg["page_limit"] = int(kv("build", "page_limit", "1"))
    cfg["letter_page_limit"] = int(kv("build", "letter_page_limit", "1"))
    cfg["chars_per_line"] = int(kv("build", "chars_per_line", "115"))
    cfg["open"] = kv("build", "open", "xdg-open")
    cfg["auto_commit"] = kv("build", "auto_commit", "true").lower() in ("true", "yes", "1", "on")
    cfg["workspaces"] = kv("build", "workspaces", "applications")
    cfg["letter_template"] = kv("letter template", "path", "")
    cfg["bases"] = cfg["_sections"].get("bases", {"rows": []})["rows"]
    cfg["profiles"] = cfg["_sections"].get("profiles (read-only)", cfg["_sections"].get("profiles", {"rows": []}))["rows"]
    return cfg


def expand(root: Path, p: str) -> Path:
    p = p.strip().strip("`")
    q = Path(os.path.expanduser(p))
    return q if q.is_absolute() else root / q


def ws_path(arg: str) -> Path:
    p = Path(arg).resolve()
    if not p.is_dir():
        root = need_root()
        cfg = parse_config(root)
        q = root / cfg["workspaces"] / arg
        if q.is_dir():
            return q
        die(f"workspace not found: {arg}")
    return p


# ----------------------------------------------------------------------------- LaTeX scanning

def comment_mask(tex: str) -> list[bool]:
    """True for every character that is inside a comment (% to EOL, or comment env)."""
    n = len(tex)
    mask = [False] * n
    i = 0
    begin, end = "\\begin{comment}", "\\end{comment}"
    while i < n:
        if tex.startswith(begin, i):
            j = tex.find(end, i)
            j = n if j < 0 else j + len(end)
            for k in range(i, j):
                mask[k] = True
            i = j
            continue
        c = tex[i]
        if c == "%":
            bs = 0
            k = i - 1
            while k >= 0 and tex[k] == "\\":
                bs += 1
                k -= 1
            if bs % 2 == 0:
                j = tex.find("\n", i)
                j = n if j < 0 else j
                for k in range(i, j):
                    mask[k] = True
                i = j
                continue
        i += 1
    return mask


def view(tex: str, mask: list[bool], parked: bool) -> str:
    """Same-length view: live text (comments blanked) or parked text (live blanked, markers blanked)."""
    out = []
    for ch, m in zip(tex, mask):
        if ch == "\n":
            out.append("\n")
        elif m == parked:
            out.append(ch)
        else:
            out.append(" ")
    s = "".join(out)
    if parked:
        s = s.replace("\\begin{comment}", " " * 15).replace("\\end{comment}", " " * 13)
        s = re.sub(r"(?m)^(\s*)%+", lambda m: m.group(1) + " " * (len(m.group(0)) - len(m.group(1))), s)
    return s


def match_brace(s: str, i: int) -> int:
    """s[i] == '{'; return index just past the matching '}' (or -1)."""
    depth = 0
    k = i
    while k < len(s):
        c = s[k]
        if c == "\\":
            k += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return k + 1
        k += 1
    return -1


def read_args(s: str, i: int, nargs: int):
    args = []
    k = i
    for _ in range(nargs):
        while k < len(s) and s[k] in " \t\r\n":
            k += 1
        if k >= len(s) or s[k] != "{":
            return None, k
        e = match_brace(s, k)
        if e < 0:
            return None, k
        args.append((k + 1, e - 1))
        k = e
    return args, k


def detex(t: str) -> str:
    t = t.replace("$\\sim$", "~").replace("\\textasciitilde", "~").replace("$|$", "|")
    t = re.sub(r"\$\\(to|rightarrow)\$", "→", t)
    t = re.sub(r"\$\\times\$", "×", t)
    t = t.replace("$\\to$", "→")
    t = re.sub(r"\\href\{[^{}]*\}\{", "{", t)
    for a, b in (("\\%", "%"), ("\\&", "&"), ("\\$", "$"), ("\\#", "#"), ("\\_", "_"), ("\\,", " "),
                 ("\\ ", " "), ("---", "—"), ("--", "–"), ("\\\\", " ")):
        t = t.replace(a, b)
    t = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", "", t)
    t = t.replace("{", "").replace("}", "").replace("$", "")
    return re.sub(r"\s+", " ", t).strip()


TITLE_WORDS = re.compile(
    r"\b(intern|engineer|analyst|developer|manager|scientist|researcher|assistant|lead|director|associate|"
    r"consultant|fellow|ta|tutor|founder|co-founder|b\.?a\.?|b\.?s\.?|m\.?s\.?|ph\.?d|bachelor|master|degree|gpa)\b",
    re.I)

SECTION_KEYS = [("experience", "exp"), ("education", "edu"), ("project", "proj"), ("skill", "skills"),
                ("summary", "summary"), ("publication", "pubs"), ("award", "awards"), ("honor", "awards"),
                ("language", "lang"), ("leadership", "lead"), ("certif", "certs")]


def slugify(s: str, words: int = 3) -> str:
    s = detex(s).lower()
    s = re.split(r"\s+[–—|-]\s+|,|\(|\|", s)[0]
    toks = re.findall(r"[a-z0-9+#]+", s)[:words]
    return "-".join(toks) or "x"


def section_id(title: str) -> str:
    t = detex(title).lower()
    for k, v in SECTION_KEYS:
        if k in t:
            return v
    return slugify(t, 2)


MACROS = {"resumeSubheading": 4, "resumeSubSubheading": 2, "resumeProjectHeading": 2,
          "resumeItem": 1, "resumeSubItem": 1, "section": 1}


def scan(s: str):
    """Yield (name, start, end, [arg spans]) for known macros in a view."""
    for m in re.finditer(r"\\(resumeSubheading|resumeSubSubheading|resumeProjectHeading|resumeSubItem|resumeItem|section\*?)(?![A-Za-z])", s):
        name = m.group(1).rstrip("*")
        args, end = read_args(s, m.end(), MACROS[name])
        if args is None:
            continue
        yield name, m.start(), end, args


def line_of(tex: str, off: int) -> int:
    return tex.count("\n", 0, off) + 1


def parse_tex(tex: str) -> dict:
    mask = comment_mask(tex)
    live = view(tex, mask, parked=False)
    parked = view(tex, mask, parked=True)
    bd0 = live.find("\\begin{document}")
    if bd0 > 0:  # never parse the preamble (macro definitions look like calls)
        blank = re.sub(r"[^\n]", " ", tex[:bd0])
        live = blank + live[bd0:]
        parked = blank + parked[bd0:]
    nodes = []
    events = []
    for which, s in (("live", live), ("parked", parked)):
        for name, st, en, args in scan(s):
            events.append((st, which, name, en, args))
    events.sort(key=lambda e: e[0])
    sec = "pre"
    sec_ids: dict[str, int] = {}
    live_entry = None
    any_entry = None
    entry_ids: dict[str, int] = {}
    bullet_n: dict[str, list[int]] = {}
    last_sub: dict[str, str] = {}
    warnings = []
    for st, which, name, en, args in events:
        txt = lambda a: tex[a[0]:a[1]]
        if name == "section":
            if which == "parked":
                continue
            sid = section_id(txt(args[0]))
            sec_ids[sid] = sec_ids.get(sid, 0) + 1
            if sec_ids[sid] > 1:
                sid = f"{sid}{sec_ids[sid]}"
            sec = sid
            live_entry = any_entry = None
            last_sub = {}
            nodes.append(dict(id=sid, kind="section", section=sid, title=detex(txt(args[0])), start=st, end=en,
                              line=line_of(tex, st), parked=False, tex=tex[st:en]))
            continue
        if name in ("resumeSubheading", "resumeSubSubheading", "resumeProjectHeading"):
            fields = [detex(txt(a)) for a in args]
            parent = None
            if name == "resumeSubheading":
                cand = [fields[0], fields[2]]
                org = next((c for c in cand if c and not TITLE_WORDS.search(c)), cand[1] if sec == "exp" else cand[0])
            else:
                parts = [x.strip() for x in fields[0].split("|") if x.strip()]
                if sec != "proj" and len(parts) > 1:  # "Title | Company | blurb" as its own entry
                    org = next((x for x in parts if not TITLE_WORDS.search(x)), parts[0])
                else:
                    org = parts[0] if parts else fields[0]
                    if sec != "proj" and last_sub.get(which):  # a sub-role under the last \resumeSubheading
                        parent = last_sub[which]
            pfx = "parked-" if which == "parked" and not parent else ""
            base = f"{parent}.{slugify(org)}" if parent else f"{sec}.{pfx}{slugify(org)}"
            entry_ids[base] = entry_ids.get(base, 0) + 1
            eid = base if entry_ids[base] == 1 else f"{base}-{entry_ids[base]}"
            node = dict(id=eid, kind="heading", section=sec, fields=fields, start=st, end=en,
                        line=line_of(tex, st), parked=which == "parked", tex=tex[st:en])
            if name == "resumeSubheading":
                last_sub[which] = eid
                if which == "live":
                    last_sub["parked"] = eid
            nodes.append(node)
            any_entry = eid
            if which == "live":
                live_entry = eid
            bullet_n[eid] = [0, 0]
            continue
        # bullets
        owner = live_entry if which == "live" else (any_entry or live_entry)
        owner = owner or f"{sec}"
        bullet_n.setdefault(owner, [0, 0])
        if which == "live":
            bullet_n[owner][0] += 1
            bid = f"{owner}.b{bullet_n[owner][0]}"
        else:
            bullet_n[owner][1] += 1
            bid = f"{owner}.p{bullet_n[owner][1]}"
        a = args[0]
        nodes.append(dict(id=bid, kind="bullet", section=sec, entry=owner, start=st, end=en,
                          line=line_of(tex, st), parked=which == "parked",
                          content=tex[a[0]:a[1]], plain=detex(tex[a[0]:a[1]]), tex=tex[st:en]))
    # contact + summary (before first section)
    first_sec = next((n["start"] for n in nodes if n["kind"] == "section"), len(tex))
    bd = bd0
    if bd >= 0:
        pre = live[bd:first_sec]
        cm = re.search(r"\\begin\{center\}(.*?)\\end\{center\}", pre, re.S)
        if cm:
            s0, e0 = bd + cm.start(), bd + cm.end()
            nodes.append(dict(id="contact", kind="contact", section="pre", start=s0, end=e0, line=line_of(tex, s0),
                              parked=False, tex=tex[s0:e0], plain=detex(tex[s0:e0])))
            rest_off = e0
        else:
            rest_off = bd + len("\\begin{document}")
        rest = live[rest_off:first_sec]
        for pm in re.finditer(r"[^\n]*\S[^\n]*", rest):
            raw = pm.group(0)
            if re.fullmatch(r"\s*(\\vspace\*?\{[^}]*\}|\\(small|medskip|bigskip|noindent))\s*", raw):
                continue
            if detex(raw):
                s0 = rest_off + pm.start()
                nodes.append(dict(id="summary", kind="summary", section="pre", start=s0, end=rest_off + pm.end(),
                                  line=line_of(tex, s0), parked=False, tex=tex[s0:rest_off + pm.end()],
                                  plain=detex(raw)))
                break
    # skills-like lines: \textbf{Label:} content \\  in sections without entries
    sections = [n for n in nodes if n["kind"] == "section"]
    for i, sn in enumerate(sections):
        s_end = sections[i + 1]["start"] if i + 1 < len(sections) else len(tex)
        has_entries = any(n["kind"] in ("heading", "bullet") and not n["parked"] and sn["start"] < n["start"] < s_end
                          for n in nodes)
        if has_entries:
            continue
        seg = live[sn["end"]:s_end]
        for lm in re.finditer(r"\\textbf\{([^{}]*?):?\}\s*:?(.*?)(?:\\\\|\n|$)", seg):
            label = lm.group(1).strip().rstrip(":")
            st = sn["end"] + lm.start()
            line_start = tex.rfind("\n", 0, st) + 1
            line_end = tex.find("\n", st)
            line_end = len(tex) if line_end < 0 else line_end
            nodes.append(dict(id=f"{sn['id']}.{slugify(label, 4)}", kind="line", section=sn["id"], label=label,
                              start=st, end=sn["end"] + lm.end(), line=line_of(tex, st), parked=False,
                              tex=tex[line_start:line_end].strip(), content=lm.group(2).strip(),
                              plain=detex(lm.group(2))))
    nodes.sort(key=lambda n: n["start"])
    if not any(n["kind"] in ("heading", "bullet") and not n["parked"] for n in nodes):
        warnings.append("no \\resumeSubheading/\\resumeItem macros found: unknown template, parse is LOW confidence")
    ids = [n["id"] for n in nodes]
    dup = {i for i in ids if ids.count(i) > 1}
    for d in dup:
        k = 0
        for n in nodes:
            if n["id"] == d:
                k += 1
                if k > 1:
                    n["id"] = f"{d}~{k}"
    return {"nodes": nodes, "warnings": warnings}


def render_map(parsed: dict, path: str) -> str:
    out = [f"# Resume map: {path}", "",
           "Line-ids follow the text and are re-derived after every apply. `original:` fields in suggestions",
           "must be copied verbatim from the `tex` shown here (the content inside the macro's braces for bullets).",
           "PARKED = commented out; not on the page; may have been cut for being untrue. Never evidence by itself.", ""]
    for w in parsed["warnings"]:
        out.append(f"> ⚠ {w}")
    for n in parsed["nodes"]:
        pk = " · PARKED" if n["parked"] else ""
        if n["kind"] == "section":
            out += ["", f"## {n['title']}  `{n['id']}` (L{n['line']})"]
        elif n["kind"] == "heading":
            out += [f"### `{n['id']}` (L{n['line']}){pk}", "fields: " + " · ".join(n["fields"])]
        elif n["kind"] == "bullet":
            out += [f"- `{n['id']}` (L{n['line']}){pk}", f"  tex: {n['content']}"]
        elif n["kind"] in ("line", "summary", "contact"):
            out += [f"- `{n['id']}` (L{n['line']}) {n['kind']}{pk}", f"  tex: {n.get('content') or n['tex']}"]
    return "\n".join(out) + "\n"


def cmd_parse(a):
    tex = Path(a.tex).read_text()
    p = parse_tex(tex)
    if a.json:
        print(json.dumps(p, indent=1, ensure_ascii=False))
    else:
        print(render_map(p, a.tex), end="")


def write_map(ws: Path):
    tex = (ws / "resume.tex").read_text()
    p = parse_tex(tex)
    (ws / "resume-map.md").write_text(render_map(p, "resume.tex"))
    return p


# ----------------------------------------------------------------------------- build / lint / pdfcheck

def run(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def pdf_pages(pdf: Path) -> int:
    r = run(["pdfinfo", str(pdf)])
    m = re.search(r"^Pages:\s+(\d+)", r.stdout, re.M)
    return int(m.group(1)) if m else 0


def pdftext(pdf: Path, first=None, last=None, layout=False) -> str:
    cmd = ["pdftotext", "-enc", "UTF-8"]
    if layout:
        cmd.append("-layout")
    if first:
        cmd += ["-f", str(first)]
    if last:
        cmd += ["-l", str(last)]
    cmd += [str(pdf), "-"]
    return run(cmd).stdout


def build(tex_path: Path, engine="pdflatex", out: Path | None = None, page_limit: int | None = None) -> dict:
    tex_path = tex_path.resolve()
    with tempfile.TemporaryDirectory(prefix="tailor-build-") as td:
        r = run([engine, "-interaction=nonstopmode", "-halt-on-error", f"-output-directory={td}", tex_path.name],
                cwd=tex_path.parent)
        pdf = Path(td) / (tex_path.stem + ".pdf")
        log = (Path(td) / (tex_path.stem + ".log"))
        logtxt = log.read_text(errors="replace") if log.exists() else r.stdout
        res = {"ok": r.returncode == 0 and pdf.exists(), "errors": re.findall(r"^! (.*)$", logtxt, re.M)[:5],
               "pages": 0, "overflow_lines": 0,
               "overfull": re.findall(r"Overfull \\hbox \(([\d.]+pt) too wide\) .*?lines? (\d+)", logtxt)}
        if res["ok"]:
            res["pages"] = pdf_pages(pdf)
            if page_limit and res["pages"] > page_limit:
                extra = pdftext(pdf, first=page_limit + 1, last=res["pages"])
                res["overflow_lines"] = len([l for l in extra.splitlines() if l.strip()])
            if out:
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(pdf, out)
                res["pdf"] = str(out)
    return res


def cmd_build(a):
    lim = a.page_limit
    if lim is None:
        root = find_root(Path(a.tex).resolve().parent)
        lim = parse_config(root)["page_limit"] if root else 1
    res = build(Path(a.tex), out=Path(a.out) if a.out else None, page_limit=lim)
    print(json.dumps(res, indent=1))
    sys.exit(0 if res["ok"] else 1)


def lint_tex(tex: str) -> list[str]:
    mask = comment_mask(tex)
    live = view(tex, mask, parked=False)
    out = []
    for m in re.finditer(r"\\\+", live):
        out.append(f"L{line_of(tex, m.start())}: `\\+` is an undefined control sequence (the + silently disappears); write `+`")
    for m in re.finditer(r"\\textbf\{\s*([^{}:]+):\s*\}\s*\1\s*:", live):
        out.append(f"L{line_of(tex, m.start())}: doubled label `{m.group(1)}: {m.group(1)}:`")
    for m in re.finditer(r"(?<![\\$])~(?=\$?\d)", live):
        out.append(f"L{line_of(tex, m.start())}: bare `~` before a number is a non-breaking space, not 'approximately'; use `$\\sim$`")
    for m in re.finditer(r"(?<!\\)&", live):
        ln = live.rfind("\n", 0, m.start()) + 1
        lend = live.find("\n", m.start())
        line = live[ln:lend]
        if "tabular" not in live[max(0, m.start() - 400):m.start()] and "\\\\" not in line and "&" not in line.replace("&", "", 1):
            out.append(f"L{line_of(tex, m.start())}: unescaped `&` outside a table; write `\\&`")
    for m in re.finditer(r"\b(\d+)\s*\\?%\s*\\?%", live):
        out.append(f"L{line_of(tex, m.start())}: doubled percent sign")
    for m in re.finditer(r"\$\\sim\$\s+(?=\d)", live):
        out.append(f"L{line_of(tex, m.start())}: space after `$\\sim$` renders as '~ 5'; remove it")
    dup_words = re.finditer(r"\b([A-Za-z]{2,})\s+\1\b", live)
    for m in dup_words:
        out.append(f"L{line_of(tex, m.start())}: repeated word `{m.group(1)} {m.group(1)}`")
    return out


def cmd_lint(a):
    issues = lint_tex(Path(a.tex).read_text())
    print("\n".join(issues) if issues else "lint: clean")


LIGS = "ﬀﬁﬂﬃﬄﬅﬆ"


def pdfcheck(pdf: Path, tex_path: Path | None = None) -> dict:
    raw = pdftext(pdf)
    lay = pdftext(pdf, layout=True)
    pages = pdf_pages(pdf)
    rep = {"pages": pages, "issues": [], "info": []}
    if "\ufffd" in raw:
        rep["issues"].append(f"U+FFFD replacement characters: {raw.count(chr(0xFFFD))}")
    lig = [c for c in LIGS if c in raw]
    if lig:
        rep["issues"].append(f"ligature glyphs survive extraction ({''.join(lig)}): search/ATS may miss words like 'ﬁle'")
    long = sorted({w for w in re.findall(r"\S{28,}", raw) if not re.search(r"https?://|www\.|\.com|/|@", w)})
    if long:
        rep["issues"].append("possible run-together words: " + ", ".join(long[:8]))
    joins = sorted({w for w in re.findall(r"\b[a-z]{3,}[A-Z][a-z]{3,}\b", raw)})
    if joins:
        rep["info"].append("lowercase→Uppercase joins (often fine, e.g. product names; check for missing spaces): "
                           + ", ".join(joins[:12]))
    if re.search(r"(?<=\d) ~|~ (?=\d)", raw):
        rep["issues"].append("'~ ' with a space next to a number in extracted text")
    for p in range(1, pages + 1):
        t = pdftext(pdf, p, p)
        if not t.strip():
            rep["issues"].append(f"page {p} extracts as blank")
        rep["info"].append(f"page {p}: {len(t.split())} words, {len([l for l in t.splitlines() if l.strip()])} lines")
    f = run(["pdffonts", str(pdf)]).stdout.splitlines()[2:]
    for line in f:
        if "Type 3" in line:
            rep["issues"].append(f"Type 3 font (bitmap; poor extraction): {line.split()[0]}")
    unemb = [l.split()[0] for l in f if re.search(r"\s(no)\s+(yes|no)\s+(yes|no)\s+\d+\s+\d+\s*$", l)]
    if unemb:
        rep["issues"].append("fonts not embedded: " + ", ".join(unemb))
    dates = re.findall(r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{4}", raw)
    rep["info"].append(f"date tokens extracted: {len(dates)}")
    if tex_path:
        p = parse_tex(tex_path.read_text())
        flat = norm_space(raw)
        missing = []
        for n in p["nodes"]:
            if n["parked"] or n["kind"] not in ("bullet", "line", "summary"):
                continue
            words = re.findall(r"[A-Za-z0-9]{4,}", n["plain"])
            if not words:
                continue
            hit = sum(1 for w in words if w.lower() in flat)
            if hit / len(words) < 0.8:
                missing.append(f"{n['id']} ({hit}/{len(words)} words found)")
        if missing:
            rep["issues"].append("text that does not survive extraction: " + "; ".join(missing))
        else:
            rep["info"].append("every live bullet/line survives text extraction")
    rep["layout_preview"] = "\n".join(lay.splitlines()[:12])
    return rep


def norm_space(s: str) -> str:
    s = s.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff").replace("ﬃ", "ffi").replace("ﬄ", "ffl")
    s = re.sub(r"-\n", "", s)
    return re.sub(r"\s+", " ", s).lower()


def cmd_pdfcheck(a):
    rep = pdfcheck(Path(a.pdf), Path(a.tex) if a.tex else None)
    print(json.dumps(rep, indent=1, ensure_ascii=False))


# ----------------------------------------------------------------------------- claim tokens

OWNERSHIP = ["led", "lead", "owned", "own", "managed", "manage", "architected", "spearheaded", "founded",
             "co-founded", "mentored", "directed", "headed", "sole", "solely", "single-handedly", "oversaw",
             "supervised", "hired", "launched", "drove", "created", "invented", "designed", "proposed"]
LOWER_TECH = {"asyncio", "pytest", "pgvector", "numpy", "pandas", "kubectl", "mdatagen", "vllm", "sglang",
              "pytorch", "tensorflow", "jax", "scikit-learn", "sklearn", "redis", "kafka", "spark", "airflow",
              "terraform", "kubernetes", "docker", "graphql", "grpc", "postgres", "mysql", "mongodb", "sqlite",
              "react", "nextjs", "node", "django", "flask", "fastapi", "rust", "java", "kotlin", "swift",
              "scala", "haskell", "bash", "linux", "aws", "gcp", "azure", "cuda", "triton", "langchain",
              "llamaindex", "huggingface", "transformers", "qdrant", "pinecone", "weaviate", "ollama", "langfuse",
              "prometheus", "grafana", "opentelemetry", "otel", "elasticsearch", "snowflake", "dbt", "bigquery",
              "python", "typescript", "javascript", "sql", "c++", "golang", "ruby", "php", "perl", "matlab",
              "postgresql", "dynamodb", "cassandra", "rabbitmq", "nginx", "ansible", "jenkins", "github",
              "gitlab", "celery", "pydantic", "streamlit", "vue", "angular", "svelte", "nodejs"}
STOP_CAPS = {"I", "A", "An", "The", "And", "Or", "Of", "In", "On", "For", "To", "With", "By", "At", "From",
             "Built", "Led", "Designed", "Developed", "Created", "Wrote", "Ran", "Showed", "Proposed", "Shipped",
             "Supported", "Measured", "Added", "Co", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb",
             "Mar", "Apr", "May", "Present", "Expected", "Summer", "Fall", "Spring", "Winter", "U", "S", "Inc"}


def norm_num(s: str) -> str:
    s = s.replace(",", "").replace("∼", "").replace("~", "").replace("$", "").strip()
    s = re.sub(r"\s+", "", s)
    s = s.replace("×", "x")
    return s.lower()


NUM_RE = re.compile(r"(?<![A-Za-z0-9])\$?\d[\d,]*(?:\.\d+)?\s?(?:%|[kKmMbB](?![a-z])|x(?![a-z])|×|\+)?")


def claim_tokens(plain: str) -> dict:
    toks = {"numbers": [], "tech": [], "ownership": []}
    for m in NUM_RE.finditer(plain):
        n = norm_num(m.group(0))
        if n and n not in toks["numbers"]:
            toks["numbers"].append(n)
    sent_start = True
    for m in re.finditer(r"([A-Za-z][A-Za-z0-9+#.\-/]*[A-Za-z0-9+#]|[A-Za-z])|([.!?:;])", plain):
        if m.group(2):
            sent_start = True
            continue
        w = m.group(1)
        parts = [w] if "/" not in w else w.split("/")
        for p in parts:
            if not p:
                continue
            is_tech = (re.search(r"[a-z][A-Z]|[A-Z].*[A-Z]|\d|\+|#", p) and len(p) >= 2) \
                or (p[0].isupper() and not sent_start and p not in STOP_CAPS and len(p) > 1) \
                or p.lower() in LOWER_TECH
            if is_tech and p not in STOP_CAPS and not re.fullmatch(r"\d+", p) and p not in toks["tech"]:
                toks["tech"].append(p)
        lw = w.lower()
        if lw in OWNERSHIP and lw not in toks["ownership"]:
            toks["ownership"].append(lw)
        sent_start = False
    return toks


def strong_tech(t: str) -> bool:
    """A token that is almost surely a technology name (not a capitalized English word or place)."""
    return bool(re.search(r"[a-z][A-Z]|[A-Z]{2}|\d|\+|#", t)) or t.lower() in LOWER_TECH


def supported(tok: str, kind: str, ev_plain: str, ev_nums: set[str]) -> bool:
    if kind == "numbers":
        if tok in ev_nums:
            return True
        bare = re.sub(r"[%kmbx+]$", "", tok)
        return any(re.sub(r"[%kmbx+]$", "", e) == bare for e in ev_nums) and not tok.endswith("%") \
            or (tok.endswith("%") and (bare + "%") in ev_nums)
    if kind == "ownership":
        stem = tok[:4] if len(tok) > 4 else tok
        return re.search(rf"\b{re.escape(stem)}", ev_plain, re.I) is not None
    return re.search(rf"(?<![A-Za-z0-9]){re.escape(tok.lower())}(?![A-Za-z0-9])", ev_plain.lower()) is not None


# ----------------------------------------------------------------------------- evidence

def facts_blocks(root: Path) -> dict[str, str]:
    p = root / ".tailor" / "facts.md"
    if not p.exists():
        return {}
    out = {}
    cur = None
    for line in p.read_text().splitlines():
        m = re.match(r"###\s+(F\d+)\b", line)
        if m:
            cur = m.group(1)
            out[cur] = ""
            continue
        if cur:
            out[cur] += line + "\n"
    return out


def profile_text(root: Path, cfg: dict, ref: str) -> tuple[str | None, str]:
    path, _, anchor = ref.partition("#")
    cands = []
    for row in cfg["profiles"]:
        d = expand(root, row.get("path", ""))
        key = row.get("key", "")
        rel = path
        if key and path.startswith(key + "/"):
            rel = path[len(key) + 1:]
        cands.append(d / rel)
        if d.is_dir():
            cands += list(d.rglob(Path(rel).name))
    f = next((c for c in cands if c.is_file()), None)
    if not f:
        return None, f"profile file not found: {path}"
    text = f.read_text(errors="replace")
    if not anchor:
        return text, str(f)
    lm = re.fullmatch(r"L(\d+)(?:-L?(\d+))?", anchor)
    lines = text.splitlines()
    if lm:
        a0 = int(lm.group(1))
        b0 = int(lm.group(2) or a0)
        return "\n".join(lines[a0 - 1:b0]), f"{f}:{a0}-{b0}"
    key = anchor.lower().replace("-", " ")
    for i, l in enumerate(lines):
        if l.lstrip().startswith("#") and key in l.lower().replace("-", " "):
            lvl = len(l) - len(l.lstrip("#"))
            j = i + 1
            while j < len(lines) and not (lines[j].startswith("#") and len(lines[j]) - len(lines[j].lstrip("#")) <= lvl):
                j += 1
            return "\n".join(lines[i:j]), f"{f}#{anchor}"
    for i, l in enumerate(lines):
        if key in l.lower():
            return "\n".join(lines[max(0, i - 3):i + 12]), f"{f}:~{i + 1}"
    return None, f"anchor not found in {f}: #{anchor}"


def resolve_evidence(ws: Path, root: Path, cfg: dict, evidence: str):
    """Return (texts, notes). Each citation separated by '·' or ','."""
    texts, notes = [], []
    cites = [c.strip() for c in re.split(r"\s+·\s+|;\s*", evidence) if c.strip()]
    maps = []
    for f in ("resume.tex", "source.tex"):
        if (ws / f).exists():
            maps.append((f, parse_tex((ws / f).read_text())))
    letter = ws / "cover-letter.tex"
    facts = None
    for c in cites:
        c = re.sub(r"\s*\[[^\]]*\]\s*$", "", c)  # drop tier tag
        kind, _, ref = c.partition(":")
        kind = kind.strip().lower()
        ref = ref.strip().strip("`")
        if kind == "resume":
            found = False
            for fname, mp in maps:
                for n in mp["nodes"]:
                    if n["id"] == ref:
                        t = n.get("plain") or detex(n["tex"])
                        if n["kind"] == "heading":
                            t = " · ".join(n["fields"])
                        if n["parked"]:
                            notes.append(f"PARKED evidence {ref} ({fname}): commented out, may have been cut as untrue — needs a fact")
                        else:
                            texts.append(t)
                        found = True
                        break
                if found:
                    break
            if not found:
                notes.append(f"unknown resume id: {ref}")
        elif kind == "fact":
            facts = facts if facts is not None else facts_blocks(root)
            if ref in facts:
                texts.append(facts[ref])
            else:
                notes.append(f"unknown fact: {ref}")
        elif kind == "profile":
            t, where = profile_text(root, cfg, ref)
            if t is None:
                notes.append(where)
            else:
                texts.append(t)
        elif kind == "jd":
            notes.append(f"{c}: JD citations justify relevance only, not that the candidate did it")
        elif kind == "letter" and letter.exists():
            texts.append(detex(letter.read_text()))
        else:
            notes.append(f"unrecognized citation: {c}")
    return texts, notes


def safe_eval(expr: str) -> float | None:
    if not re.fullmatch(r"[\d.\s+\-*/()]+", expr):
        return None
    try:
        return float(eval(expr, {"__builtins__": {}}, {}))  # digits and operators only
    except Exception:
        return None


def check_claims(text_plain: str, ev_texts: list[str], mapping: str = "", derived: str = "") -> dict:
    ev_plain = detex(" \n ".join(ev_texts))
    ev_plain_raw = " \n ".join(ev_texts)
    ev_all = ev_plain + " " + ev_plain_raw
    ev_nums = {norm_num(m.group(0)) for m in NUM_RE.finditer(ev_all)}
    toks = claim_tokens(text_plain)
    mapped_ok = set()
    for mm in re.finditer(r'"([^"]+)"\s*=\s*"([^"]+)"', mapping or ""):
        lhs, rhs = mm.group(1), mm.group(2)
        if rhs.lower() in ev_all.lower():
            for k, v in claim_tokens(lhs).items():
                mapped_ok.update(v)
            mapped_ok.update(w for w in re.findall(r"[A-Za-z][A-Za-z0-9+#]*", lhs))
    derived_ok = set()
    derived_notes = []
    for dm in re.finditer(r"([^=;]+?)\s*=\s*([^;]+)", derived or ""):
        lhs, rhs = dm.group(1).strip(), dm.group(2).strip()
        val = safe_eval(rhs)
        target = norm_num(lhs)
        tv = re.sub(r"[%kmbx+]$", "", target)
        operands = [norm_num(x) for x in re.findall(r"\d+(?:\.\d+)?", rhs)]
        ok_ops = all(any(re.sub(r"[%kmbx+]$", "", e) == o for e in ev_nums) for o in operands
                     if o not in ("100", "1000", "60", "24"))
        try:
            close = val is not None and abs(val - float(tv)) <= max(0.5, abs(float(tv)) * 0.01)
        except ValueError:
            close = False
        if close and ok_ops:
            derived_ok.add(target)
            derived_notes.append(f"derived {lhs} = {rhs} ✓ (operands in evidence)")
        else:
            derived_notes.append(f"derived {lhs} = {rhs} ✗ ({'arithmetic off' if not close else 'operand not in evidence'})")
    bad, via_map = [], []
    for kind, lst in toks.items():
        for t in lst:
            if supported(t, kind, ev_all, ev_nums):
                continue
            if t in derived_ok:
                continue
            if t in mapped_ok:
                via_map.append(t)
                continue
            bad.append(f"{t}" if kind != "ownership" else f"{t} (ownership)")
    return {"unsupported": bad, "mapped": via_map, "derived": derived_notes, "tokens": toks}


# ----------------------------------------------------------------------------- suggestions.md

HDR = re.compile(r"^###\s+(S\d+)\s*[·|]\s*([\w-]+)\s*[·|]\s*(.*?)\s*(?:[·|]\s*impact:\s*(\w+))?\s*$")
QHDR = re.compile(r"^###\s+(Q\d+)\b(.*)$")
FIELD = re.compile(r"^([a-z][a-z_-]*):\s?(.*)$")
IMPACT_RANK = {"high": 0, "medium": 1, "med": 1, "low": 2}


def parse_blocks(text: str):
    """Items in file order: S/Q blocks (raw lines + parsed fields `f`) and plain text lines."""
    items = []
    cur = None
    for ln in text.splitlines():
        m = HDR.match(ln)
        q = QHDR.match(ln) if not m else None
        if m or q or (ln.startswith("## ") or ln.startswith("# ")):
            if cur:
                items.append(cur)
                cur = None
            if m:
                cur = {"type": "S", "id": m.group(1), "kind": m.group(2).lower(), "target": m.group(3).strip(),
                       "impact": (m.group(4) or "medium").lower(), "raw": [ln]}
                continue
            if q:
                cur = {"type": "Q", "id": q.group(1), "raw": [ln]}
                continue
            items.append({"type": "text", "raw": [ln]})
            continue
        if cur:
            cur["raw"].append(ln)
        else:
            items.append({"type": "text", "raw": [ln]})
    if cur:
        items.append(cur)
    for it in items:
        if it["type"] in ("S", "Q"):
            fields = {}
            last = None
            for ln in it["raw"][1:]:
                fm = FIELD.match(ln)
                if fm and not ln.startswith(" "):
                    last = fm.group(1)
                    fields[last] = fm.group(2)
                elif last and ln.startswith("  ") and ln.strip():
                    fields[last] += "\n" + ln[2:]
                elif not ln.strip():
                    last = None
            it["f"] = fields
    return items


def set_field(it: dict, key: str, value: str):
    raw = it["raw"]
    for i, ln in enumerate(raw):
        if ln.startswith(key + ":"):
            j = i + 1
            while j < len(raw) and raw[j].startswith("  ") and raw[j].strip():
                j += 1
            raw[i:j] = [f"{key}: {value}"]
            it["f"][key] = value
            return
    # insert after status (or header)
    pos = next((i + 1 for i, ln in enumerate(raw) if ln.startswith("status:")), 1)
    raw.insert(pos, f"{key}: {value}")
    it["f"][key] = value


def dump_blocks(items) -> str:
    return "\n".join(l for it in items for l in it["raw"]).rstrip() + "\n"


def status_of(it) -> tuple[str, str]:
    s = it["f"].get("status", "pending").split("<!--")[0].strip()
    k, _, rest = s.partition(":")
    return k.strip().lower(), rest.strip()


# ----------------------------------------------------------------------------- vet

def est_lines(plain: str, cpl: int) -> int:
    return max(1, -(-len(plain) // cpl)) if plain else 0


def cmd_vet(a):
    ws = ws_path(a.ws)
    root = need_root()
    cfg = parse_config(root)
    p = ws / "suggestions.md"
    items = parse_blocks(p.read_text())
    report = []
    for it in items:
        if it["type"] != "S":
            continue
        st, _ = status_of(it)
        if st in ("reject", "keep"):
            continue
        f = it["f"]
        prop = f.get("proposed", "")
        if it["kind"] == "reorder" or not prop.strip():
            set_field(it, "check", "ok (no new text)")
            report.append(f"{it['id']}: ok (no new text)")
            continue
        ev, notes = resolve_evidence(ws, root, cfg, f.get("evidence", ""))
        orig_plain, new_plain = detex(f.get("original", "")), detex(prop)
        res = check_claims(new_plain, ev, f.get("mapping", ""), f.get("derived", ""))
        cpl = cfg["chars_per_line"]
        if orig_plain:
            ln = f"{len(new_plain) - len(orig_plain):+d} chars ({est_lines(orig_plain, cpl)} → {est_lines(new_plain, cpl)} lines est.)"
        else:
            ln = f"+{len(new_plain)} chars (+{est_lines(new_plain, cpl)} lines est.)"
        set_field(it, "length", ln)
        bits = []
        if res["unsupported"]:
            bits.append("UNSUPPORTED " + ", ".join(f"`{t}`" for t in res["unsupported"]))
        if res["mapped"]:
            bits.append("via mapping " + ", ".join(f"`{t}`" for t in res["mapped"]))
        bits += res["derived"]
        bits += notes
        clean = not res["unsupported"] and not any(k in n for n in notes for k in ("PARKED", "unknown", "not found"))
        chk = "; ".join((["ok"] if clean else []) + bits)
        set_field(it, "check", chk)
        report.append(f"{it['id']}: {chk} · {ln}")
    p.write_text(dump_blocks(items))
    print("\n".join(report) or "no open suggestions")


def cmd_claimcheck(a):
    ws = ws_path(a.ws)
    root = need_root()
    cfg = parse_config(root)
    ev, notes = resolve_evidence(ws, root, cfg, a.evidence or "")
    res = check_claims(detex(a.text), ev, a.mapping or "", a.derived or "")
    res["notes"] = notes
    print(json.dumps(res, indent=1, ensure_ascii=False))
    sys.exit(0 if not res["unsupported"] else 4)


# ----------------------------------------------------------------------------- apply

class Stale(Exception):
    pass


def live_occurrences(tex: str, needle: str) -> list[int]:
    mask = comment_mask(tex)
    out = []
    i = tex.find(needle)
    while i >= 0:
        if not any(mask[i:i + len(needle)]):
            out.append(i)
        i = tex.find(needle, i + 1)
    return out


def line_bounds(tex: str, a: int, b: int) -> tuple[int, int]:
    s = tex.rfind("\n", 0, a) + 1
    e = tex.find("\n", b)
    e = len(tex) if e < 0 else e + 1
    return s, e


def comment_out(tex: str, s0: int, e0: int, sid: str) -> str:
    """Comment out whole lines [s0, e0) as `% tailor-cut S<n>: …` (restorable; never deleted)."""
    seg = "".join(f"% tailor-cut {sid}: {ln}" if ln.strip() else ln for ln in tex[s0:e0].splitlines(True))
    return tex[:s0] + seg + tex[e0:]


def entry_span(tex: str, p: dict, n: dict) -> tuple[int, int]:
    """Whole lines from an entry's heading to just before the next live heading/section/list end."""
    heads = sorted([h for h in p["nodes"] if h["kind"] in ("heading", "section") and not h["parked"]],
                   key=lambda h: h["start"])
    nxt = next((h["start"] for h in heads if h["start"] > n["start"]), len(tex))
    endm = re.search(r"\\resumeSubHeadingListEnd|\\end\{document\}", tex[n["start"]:nxt])
    e = n["start"] + endm.start() if endm else nxt
    s0, _ = line_bounds(tex, n["start"], n["start"])
    mask = comment_mask(tex)
    # stop at the entry's last live line: trailing blank or comment-only lines (parked blocks) stay outside
    lines = tex[s0:e].splitlines(True)
    pos = s0
    last_live_end = s0
    for ln in lines:
        body = [i for i in range(pos, pos + len(ln)) if not tex[i].isspace()]
        if body and not all(mask[i] for i in body):
            last_live_end = pos + len(ln)
        pos += len(ln)
    return s0, last_live_end


def transform(tex: str, it: dict) -> str:
    f = it["f"]
    kind = it["kind"]
    orig = f.get("original", "")
    prop = f.get("proposed", "")
    if kind == "reorder":
        order = [x.strip().strip("`") for x in re.split(r"[,\s]+", f.get("order", "")) if x.strip()]
        if len(order) < 2:
            raise Stale("reorder needs `order:` with ≥2 line-ids")
        p = parse_tex(tex)
        nodes = {n["id"]: n for n in p["nodes"] if not n["parked"]}
        missing = [o for o in order if o not in nodes]
        if missing:
            raise Stale(f"unknown/parked ids {missing}")
        kinds = {nodes[o]["kind"] for o in order}
        if kinds == {"bullet"}:
            if len({nodes[o]["entry"] for o in order}) != 1:
                raise Stale("bullets in a reorder must share one entry")
            spans = {o: line_bounds(tex, nodes[o]["start"], nodes[o]["end"] - 1) for o in order}
        elif kinds == {"heading"}:
            if len({nodes[o]["section"] for o in order}) != 1:
                raise Stale("entries in a reorder must share one section")
            spans = {o: entry_span(tex, p, nodes[o]) for o in order}
        else:
            raise Stale("reorder ids must all be bullets or all entries")
        slots = sorted(spans.values())
        for (a0, b0), (a1, b1) in zip(slots, slots[1:]):
            if b0 > a1:
                raise Stale("overlapping spans in reorder")
        texts = [tex[spans[o][0]:spans[o][1]] for o in order]
        out = []
        last = 0
        for (s0, e0), t in zip(slots, texts):
            out.append(tex[last:s0])
            out.append(t if t.endswith("\n") or e0 == len(tex) else t + "\n")
            last = e0
        out.append(tex[last:])
        return "".join(out)
    if kind == "insert" or kind == "restore":
        anchor = f.get("anchor", "")
        if not anchor:
            raise Stale("insert needs `anchor:` (exact live text of the line to insert after)")
        occ = live_occurrences(tex, anchor)
        if len(occ) != 1:
            raise Stale(f"anchor occurs {len(occ)}× in live text (need exactly 1)")
        s0, e0 = line_bounds(tex, occ[0], occ[0] + len(anchor) - 1)
        indent = re.match(r"\s*", tex[s0:e0]).group(0)
        block = "\n".join(indent + ln if ln.strip() else ln for ln in prop.splitlines()) + "\n"
        return tex[:e0] + block + tex[e0:]
    if kind == "cut":
        if not orig:
            p = parse_tex(tex)
            tgt = it["target"].strip().strip("`")
            n = next((n for n in p["nodes"] if n["id"] == tgt and not n["parked"]), None)
            if not n or n["kind"] != "heading":
                raise Stale("cut needs `original:` (a line), or a heading line-id as target (the whole entry)")
            return comment_out(tex, *entry_span(tex, p, n), it["id"])
        occ = live_occurrences(tex, orig)
        if len(occ) != 1:
            raise Stale(f"original occurs {len(occ)}× in live text (need exactly 1)")
        return comment_out(tex, *line_bounds(tex, occ[0], occ[0] + len(orig) - 1), it["id"])
    # replace family: rewrite, terminology, surface-skill, summary, fix, ...
    if not orig:
        raise Stale(f"{kind} needs `original:` (verbatim live tex) and `proposed:`")
    occ = live_occurrences(tex, orig)
    if len(occ) != 1:
        raise Stale(f"original occurs {len(occ)}× in live text (need exactly 1)")
    i = occ[0]
    return tex[:i] + prop + tex[i + len(orig):]


def git(root: Path, *args):
    return run(["git", "-C", str(root), *args])


def is_git(root: Path) -> bool:
    return git(root, "rev-parse", "--is-inside-work-tree").stdout.strip() == "true"


def commit(root: Path, paths: list[Path], msg: str) -> str | None:
    if not is_git(root):
        return None
    rel = sorted({str(p.relative_to(root)) for p in paths
                  if p.exists() or tracked(root, p)
                  or git(root, "ls-tree", "-r", "--name-only", "HEAD", "--", str(p.relative_to(root))).stdout.strip()})
    for r0 in rel:  # one at a time: a single unmatched pathspec would abort a combined add
        git(root, "add", "-A", "--", r0)
    files = git(root, "diff", "--cached", "--no-renames", "--name-only", "--", *rel).stdout.split("\n") if rel else []
    files = [f for f in files if f]
    if not files:
        return None
    r = git(root, "commit", "-q", "-m", msg, "--", *files)
    if r.returncode:
        if "nothing to commit" in r.stdout + r.stderr or "no changes added" in r.stdout + r.stderr:
            return None
        print(r.stdout + r.stderr, file=sys.stderr)
        return None
    return git(root, "rev-parse", "--short", "HEAD").stdout.strip()


def next_round(ws: Path) -> int:
    p = ws / "changelog.md"
    if not p.exists():
        return 1
    return len(re.findall(r"^## Round \d+", p.read_text(), re.M)) + 1


def cmd_apply(a):
    ws = ws_path(a.ws)
    root = need_root()
    cfg = parse_config(root)
    sp = ws / "suggestions.md"
    if not sp.exists():
        die("no suggestions.md")
    items = parse_blocks(sp.read_text())
    sugg = [it for it in items if it["type"] == "S"]
    files = {}
    log = {"applied": [], "rejected": [], "kept": [], "blocked": [], "stale": [], "check-failed": [],
           "regenerate": [], "facts": [], "pending": []}
    # cuts first (they only free space), then by impact, then by id
    order = sorted(sugg, key=lambda it: (it["kind"] != "cut", IMPACT_RANK.get(it["impact"], 1), int(it["id"][1:])))
    for it in order:
        st, rest = status_of(it)
        if st == "reject":
            log["rejected"].append(it)
            continue
        if st == "keep":
            log["kept"].append(it)
            continue
        if st in ("alt", "stale"):
            log["regenerate"].append((it, f"{st}: {rest}" if rest else st))
            continue
        if st == "info":
            log["facts"].append((it, rest))
            continue
        if st not in ("accept", "edit"):
            log["pending"].append(it)
            continue
        fname = it["f"].get("file", "resume.tex").strip() or "resume.tex"
        fpath = ws / fname
        if fname not in files:
            if not fpath.exists():
                set_field(it, "status", f"stale: {fname} does not exist")
                log["stale"].append(it)
                continue
            files[fname] = fpath.read_text()
        # claim check (again) on the text being applied
        prop = it["f"].get("proposed", "")
        if prop.strip() and it["kind"] != "reorder":
            ev, notes = resolve_evidence(ws, root, cfg, it["f"].get("evidence", ""))
            res = check_claims(detex(prop), ev, it["f"].get("mapping", ""), it["f"].get("derived", ""))
            if res["unsupported"]:
                msg = "unsupported " + ", ".join(res["unsupported"])
                set_field(it, "status", f"check-failed: {msg}")
                log["check-failed"].append(it)
                continue
        try:
            new = transform(files[fname], it)
        except Stale as e:
            set_field(it, "status", f"stale: {e}")
            log["stale"].append(it)
            continue
        limit = cfg["letter_page_limit"] if "letter" in fname else cfg["page_limit"]
        tmp = fpath.with_name(f"tailor-tmp-{fpath.stem}.tex")  # no leading dot: TeX refuses to write dotfiles
        tmp.write_text(new)
        try:
            res = build(tmp, cfg["engine"], page_limit=limit)
        finally:
            tmp.unlink(missing_ok=True)
        if not res["ok"]:
            err = "; ".join(res["errors"][:2])
            if "missing \\item" in err:
                err = "the change leaves an empty list (e.g. cutting an entry's only bullet): cut the whole entry instead (target its heading id, no `original:`)"
            set_field(it, "status", f"blocked: compile error: {err}")
            log["blocked"].append(it)
            continue
        if res["pages"] > limit:
            set_field(it, "status", f"blocked: overflow +{res['overflow_lines']} lines onto page {limit + 1}")
            log["blocked"].append(it)
            continue
        files[fname] = new
        set_field(it, "status", "applied")
        log["applied"].append(it)
    for fname, text in files.items():
        (ws / fname).write_text(text)
    rnd = next_round(ws)
    resolved = {id(x) for x in log["applied"] + log["rejected"] + log["kept"]}
    # changelog
    cl = ws / "changelog.md"
    if not cl.exists():
        cl.write_text(f"# Changelog: {ws.name}\n\nRound 0 = workspace creation. Each round is one commit "
                      f"`tailor({ws.name}): round N`.\n")
    ids = lambda L: ",".join(x["id"] for x in L) or "—"
    lines = [f"\n## Round {rnd} · {TODAY}", "",
             f"applied {ids(log['applied'])} · rejected {ids(log['rejected'])} · kept {ids(log['kept'])} · "
             f"blocked {ids(log['blocked'])} · stale {ids(log['stale'])} · check-failed {ids(log['check-failed'])}", ""]
    for it in log["applied"] + log["rejected"] + log["kept"]:
        lines += [ln.replace("### ", "#### ", 1) if ln.startswith("### ") else ln for ln in it["raw"]]
        lines.append("")
    with cl.open("a") as fh:
        fh.write("\n".join(lines))
    keep_items = [it for it in items if id(it) not in resolved]
    sp.write_text(dump_blocks(keep_items))
    if (ws / "resume.tex").exists():
        write_map(ws)
    final = {}
    for fname in ("resume.tex", "cover-letter.tex"):
        if (ws / fname).exists():
            lim = cfg["letter_page_limit"] if "letter" in fname else cfg["page_limit"]
            b = build(ws / fname, cfg["engine"], page_limit=lim)
            final[fname] = {"pages": b["pages"], "overfull": len(b["overfull"]), "ok": b["ok"]}
    lint = lint_tex((ws / "resume.tex").read_text()) if (ws / "resume.tex").exists() else []
    h = None
    if cfg["auto_commit"] and not a.no_commit and (log["applied"] or log["rejected"] or log["kept"]):
        msg = (f"tailor({ws.name}): round {rnd}: applied {ids(log['applied'])}; rejected {ids(log['rejected'])}; "
               f"kept {ids(log['kept'])}" + (f"; blocked {ids(log['blocked'])}" if log["blocked"] else ""))
        h = commit(root, [ws, root / ".tailor"], msg)
    out = {
        "round": rnd, "commit": h,
        "applied": [x["id"] for x in log["applied"]], "rejected": [x["id"] for x in log["rejected"]],
        "kept": [(x["id"], x["target"]) for x in log["kept"]],
        "blocked": [(x["id"], status_of(x)[1]) for x in log["blocked"]],
        "stale": [(x["id"], status_of(x)[1]) for x in log["stale"]],
        "check_failed": [(x["id"], status_of(x)[1]) for x in log["check-failed"]],
        "regenerate": [(x["id"], why) for x, why in log["regenerate"]],
        "facts_to_record": [(x["id"], fact) for x, fact in log["facts"]],
        "still_pending": [x["id"] for x in log["pending"]],
        "build": final, "lint": lint,
    }
    print(json.dumps(out, indent=1, ensure_ascii=False))


# ----------------------------------------------------------------------------- facts / status / index

def cmd_fact(a):
    ws = ws_path(a.ws) if a.ws else None
    root = need_root()
    p = root / ".tailor" / "facts.md"
    if not p.exists():
        p.write_text("# Confirmed facts\n\nAppend-only. Each fact is the candidate's own answer; cite as `fact:F<n>`.\n")
    n = max([int(x) for x in re.findall(r"^### F(\d+)", p.read_text(), re.M)] or [0]) + 1
    src = ws.name if ws else "manual"
    block = f"\n### F{n} · {TODAY} · from {src}\nq: {a.q}\na: {a.a}\nclaim: {a.claim}\n"
    with p.open("a") as fh:
        fh.write(block)
    print(f"F{n}")


INDEX_HDR = "| slug | company | role | base | created | state | final tag |\n|---|---|---|---|---|---|---|\n"


def index_update(root: Path, slug: str, **kw):
    p = root / ".tailor" / "index.md"
    if not p.exists():
        p.write_text("# Applications\n\n" + INDEX_HDR)
    text = p.read_text()
    lines = text.splitlines()
    cols = ["slug", "company", "role", "base", "created", "state", "final tag"]
    for i, ln in enumerate(lines):
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if ln.startswith("|") and cells and cells[0] == slug:
            row = dict(zip(cols, cells + [""] * (7 - len(cells))))
            row.update({k.replace("_", " "): v for k, v in kw.items() if v is not None})
            lines[i] = "| " + " | ".join(row[c] for c in cols) + " |"
            p.write_text("\n".join(lines) + "\n")
            return
    row = {c: "" for c in cols}
    row["slug"] = slug
    row.update({k.replace("_", " "): v for k, v in kw.items() if v is not None})
    p.write_text(text.rstrip("\n") + "\n| " + " | ".join(row[c] for c in cols) + " |\n")


def blob_hash(p: Path) -> str:
    data = p.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def cmd_status(a):
    root = need_root()
    cfg = parse_config(root)
    if Path(a.ws or ".").resolve() == root:
        idx = root / ".tailor" / "index.md"
        print(idx.read_text() if idx.exists() else "no workspaces yet")
        return
    ws = ws_path(a.ws or ".")
    out = {"workspace": ws.name}
    sm = ws / "source.md"
    if sm.exists():
        t = sm.read_text()
        bp = re.search(r"^- path:\s*(.+)$", t, re.M)
        bh = re.search(r"^- blob:\s*([0-9a-f]+)", t, re.M)
        if bp and bh:
            cur = expand(root, bp.group(1))
            out["base_drift"] = (not cur.exists()) or blob_hash(cur) != bh.group(1)
    st = (ws / "state").read_text().strip() if (ws / "state").exists() else "active"
    out["state"] = st
    out["jd"] = (ws / "jd.md").exists()
    out["round_next"] = next_round(ws)
    if (ws / "suggestions.md").exists():
        items = parse_blocks((ws / "suggestions.md").read_text())
        counts: dict[str, int] = {}
        for it in items:
            if it["type"] == "S":
                k = status_of(it)[0]
                counts[k] = counts.get(k, 0) + 1
        out["suggestions"] = counts
        qs = [it for it in items if it["type"] == "Q"]
        out["questions_open"] = [q["id"] for q in qs if not q["f"].get("answer", "").strip()]
        out["questions_answered_unrecorded"] = [q["id"] for q in qs if q["f"].get("answer", "").strip()
                                                and not q["f"].get("recorded", "").strip()]
    if (ws / "changelog.md").exists():
        cl = (ws / "changelog.md").read_text().replace("\n#### S", "\n### S")
        done = [it for it in parse_blocks(cl) if it["type"] == "S"]
        out["kept_targets"] = [it["target"] for it in done if status_of(it)[0] == "keep"]
        out["rejected"] = [f"{it['id']} {it['kind']} {it['target']}" for it in done if status_of(it)[0] == "reject"]
    tags = git(root, "tag", "--list", f"{ws.name}-final*").stdout.split() if is_git(root) else []
    out["final_tags"] = tags
    print(json.dumps(out, indent=1, ensure_ascii=False))


# ----------------------------------------------------------------------------- new / bases / fetch

def cmd_new(a):
    root = need_root()
    cfg = parse_config(root)
    base = next((b for b in cfg["bases"] if b.get("key") == a.base), None)
    if not base:
        die(f"unknown base key {a.base}; registered: {[b.get('key') for b in cfg['bases']]}")
    bpath = expand(root, base["path"])
    if not bpath.exists():
        die(f"base file missing: {bpath}")
    slug = re.sub(r"[^a-z0-9-]+", "-", a.slug.lower()).strip("-")
    ws = root / cfg["workspaces"] / slug
    if ws.exists():
        die(f"workspace exists: {ws}")
    ws.mkdir(parents=True)
    shutil.copy(bpath, ws / "resume.tex")
    shutil.copy(bpath, ws / "source.tex")
    (ws / "source.md").write_text(
        f"# Source\n\n- key: {a.base}\n- path: {base['path']}\n- blob: {blob_hash(bpath)}\n- forked: {TODAY}\n"
        f"\n`source.tex` is a frozen copy of the base at fork time. Never edit it.\n")
    jd = Path(a.jd_file).read_text() if a.jd_file else ""
    front = (f"---\nurl: {a.url or ''}\nfetched: {TODAY}\nmethod: {a.method}\ncompany: {a.company}\n"
             f"role: {a.role}\nreq_id: {a.req_id or ''}\n---\n\n")
    (ws / "jd.md").write_text(front + jd.strip() + "\n")
    (ws / "suggestions.md").write_text(
        f"# Suggestions: {a.company} · {a.role}\n\nSet each `status:` then run `/tailor apply`. "
        "Statuses: pending · accept · reject · keep · alt: <hint> · edit (edit `proposed:` yourself) · info: <fact>\n\n"
        "## Questions\n\n## Suggestions\n")
    (ws / "changelog.md").write_text(f"# Changelog: {slug}\n\nRound 0 = workspace creation from base `{a.base}` "
                                     f"on {TODAY}. Each round is one commit `tailor({slug}): round N`.\n")
    write_map(ws)
    index_update(root, slug, company=a.company, role=a.role, base=a.base, created=TODAY, state="active")
    h = None
    if cfg["auto_commit"]:
        h = commit(root, [ws, root / ".tailor"], f"tailor({slug}): new workspace from {a.base}")
    print(json.dumps({"workspace": str(ws), "commit": h}, indent=1))


def cmd_bases(a):
    root = need_root()
    cfg = parse_config(root)
    jd = detex(Path(a.jd).read_text())
    terms = [t for t in claim_tokens(jd)["tech"] if len(t) > 1 and strong_tech(t)]
    terms = list(dict.fromkeys(terms))
    rows = []
    for b in cfg["bases"]:
        p = expand(root, b["path"])
        if not p.exists():
            rows.append((b.get("key"), -1, "missing"))
            continue
        pl = " ".join(n.get("plain", "") or " ".join(n.get("fields", [])) for n in parse_tex(p.read_text())["nodes"]
                      if not n["parked"]).lower()
        hits = [t for t in terms if re.search(rf"(?<![a-z0-9]){re.escape(t.lower())}(?![a-z0-9])", pl)]
        rows.append((b.get("key"), len(hits), ", ".join(hits[:15])))
    rows.sort(key=lambda r: -r[1])
    print(f"JD terms considered ({len(terms)}): {', '.join(terms[:40])}\n")
    for k, n, h in rows:
        print(f"{k}: {n} hits  [{h}]")


class _HTML2Text(html.parser.HTMLParser):
    BLOCK = {"p", "div", "br", "ul", "ol", "tr", "section"}

    def __init__(self):
        super().__init__()
        self.out = []

    def handle_starttag(self, tag, attrs):
        if tag == "li":
            self.out.append("\n- ")
        elif tag in ("h1", "h2", "h3", "h4", "h5"):
            self.out.append("\n\n## ")
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("p", "ul", "ol", "h1", "h2", "h3", "h4", "h5"):
            self.out.append("\n")

    def handle_data(self, d):
        self.out.append(d)


def html2text(h: str) -> str:
    h = html.unescape(h) if "&lt;" in h else h
    p = _HTML2Text()
    p.feed(h)
    t = "".join(p.out)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n\s*\n\s*\n+", "\n\n", t)
    return "\n".join(l.strip() for l in t.splitlines()).strip()


def http(url):
    req = urllib.request.Request(url, headers={"User-Agent": "tailor-skill/1.0 (job posting fetch)",
                                               "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode())


def fetch_jd(url: str) -> dict:
    u = url.strip()
    m = re.search(r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/([^/?#]+)/jobs/(\d+)", u) or \
        re.search(r"greenhouse\.io/.*?[?&]for=([^&#]+).*?[?&]token=(\d+)", u) or \
        re.search(r"[?&]gh_jid=(\d+)", u)
    if m and len(m.groups()) == 2:
        j = http(f"https://boards-api.greenhouse.io/v1/boards/{m.group(1)}/jobs/{m.group(2)}")
        return {"method": "greenhouse-api", "title": j.get("title"), "company": m.group(1),
                "location": (j.get("location") or {}).get("name"), "req_id": str(j.get("id")),
                "text": html2text(j.get("content", ""))}
    m = re.search(r"jobs\.lever\.co/([^/?#]+)/([0-9a-f-]{36})", u)
    if m:
        j = http(f"https://api.lever.co/v0/postings/{m.group(1)}/{m.group(2)}")
        parts = [j.get("descriptionPlain") or html2text(j.get("description", ""))]
        for l in j.get("lists", []):
            parts.append(f"\n## {l.get('text')}\n" + html2text(l.get("content", "")))
        parts.append(j.get("additionalPlain") or html2text(j.get("additional", "")))
        return {"method": "lever-api", "title": j.get("text"), "company": m.group(1),
                "location": (j.get("categories") or {}).get("location"), "req_id": m.group(2),
                "text": "\n".join(p for p in parts if p)}
    m = re.search(r"jobs\.ashbyhq\.com/([^/?#]+)/([0-9a-f-]{36})", u)
    if m:
        board = http(f"https://api.ashbyhq.com/posting-api/job-board/{m.group(1)}?includeCompensation=true")
        for j in board.get("jobs", []):
            if j.get("id") == m.group(2) or m.group(2) in (j.get("jobUrl") or ""):
                return {"method": "ashby-api", "title": j.get("title"), "company": m.group(1),
                        "location": j.get("location"), "req_id": m.group(2),
                        "text": j.get("descriptionPlain") or html2text(j.get("descriptionHtml", ""))}
        raise LookupError("posting not on the Ashby public board (unlisted?); ask for a paste")
    m = re.search(r"https?://([^.]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([^/]+)(/job/.+?)(?:[?#]|$)", u)
    if m:
        t, dc, site, path = m.groups()
        j = http(f"https://{t}.{dc}.myworkdayjobs.com/wday/cxs/{t}/{site}{path}")
        info = j.get("jobPostingInfo", {})
        return {"method": "workday-cxs", "title": info.get("title"), "company": t, "location": info.get("location"),
                "req_id": info.get("jobReqId"), "text": html2text(info.get("jobDescription", ""))}
    m = re.search(r"jobs\.smartrecruiters\.com/([^/?#]+)/(\d+)", u)
    if m:
        j = http(f"https://api.smartrecruiters.com/v1/companies/{m.group(1)}/postings/{m.group(2)}")
        sec = (j.get("jobAd") or {}).get("sections", {})
        text = "\n\n".join(f"## {v.get('title', k)}\n" + html2text(v.get("text", "")) for k, v in sec.items())
        return {"method": "smartrecruiters-api", "title": j.get("name"), "company": m.group(1),
                "location": (j.get("location") or {}).get("city"), "req_id": m.group(2), "text": text}
    raise NotImplementedError("no known ATS pattern")


def cmd_fetch(a):
    try:
        r = fetch_jd(a.url)
    except NotImplementedError as e:
        print(json.dumps({"unsupported": str(e)}))
        sys.exit(3)
    except (urllib.error.URLError, LookupError, json.JSONDecodeError, TimeoutError) as e:
        print(json.dumps({"failed": str(e)}))
        sys.exit(5)
    text = r.pop("text") or ""
    r["chars"] = len(text)
    r["looks_complete"] = bool(re.search(r"(qualif|requirement|you have|what you|responsib|about the role)", text, re.I)) \
        and len(text) > 800
    if a.out:
        Path(a.out).write_text(text)
    else:
        r["text"] = text
    print(json.dumps(r, indent=1, ensure_ascii=False))


# ----------------------------------------------------------------------------- check / finalize

def cmd_check(a):
    ws = ws_path(a.ws)
    root = need_root()
    cfg = parse_config(root)
    rep = []
    tex_p = ws / "resume.tex"
    with tempfile.TemporaryDirectory(prefix="tailor-check-") as td:
        pdf = Path(td) / "resume.pdf"
        b = build(tex_p, cfg["engine"], out=pdf, page_limit=cfg["page_limit"])
        rep.append(f"## Build\n- ok: {b['ok']} · pages: {b['pages']} (limit {cfg['page_limit']}) · "
                   f"overfull boxes: {len(b['overfull'])} · errors: {b['errors'] or 'none'}")
        if b["overfull"]:
            rep.append("- overfull: " + ", ".join(f"{w} at L{l}" for w, l in b["overfull"]))
        lint = lint_tex(tex_p.read_text())
        rep.append("## Lint\n" + ("\n".join(f"- {x}" for x in lint) if lint else "- clean"))
        if b["ok"]:
            pc = pdfcheck(pdf, tex_p)
            rep.append("## Parse/readability\n" + ("\n".join(f"- ISSUE: {x}" for x in pc["issues"]) or "- no issues")
                       + "\n" + "\n".join(f"- {x}" for x in pc["info"]))
            rep.append("## Extracted text, first lines (as a parser sees it)\n```\n" + pc["layout_preview"] + "\n```")
            (ws / ".extracted.txt").write_text(pdftext(pdf))
    cur = parse_tex(tex_p.read_text())
    src = parse_tex((ws / "source.tex").read_text()) if (ws / "source.tex").exists() else {"nodes": []}
    # headings: fields (titles, companies, dates) unchanged?
    def heads(p):
        return [n for n in p["nodes"] if n["kind"] == "heading" and not n["parked"]]
    sh = {tuple(n["fields"]) for n in heads(src)}
    changed = [n for n in heads(cur) if tuple(n["fields"]) not in sh]
    gone = [f for f in sh if f not in {tuple(n["fields"]) for n in heads(cur)}]
    rep.append("## Headings vs source (titles, companies, dates, locations)")
    if not changed and not gone:
        rep.append("- unchanged")
    for n in changed:
        rep.append(f"- CHANGED/NEW `{n['id']}`: {' · '.join(n['fields'])} — needs an applied suggestion that changed it")
    cuts = re.findall(r"^% tailor-cut (S\d+): (.*)$", tex_p.read_text(), re.M)
    for f in gone:
        by = sorted({sid for sid, ln in cuts if f[0] and detex(ln).find(f[0][:25]) >= 0})
        rep.append(f"- REMOVED/CHANGED from source: {' · '.join(f)}" + (f" (cut by {', '.join(by)})" if by else ""))
    # page-level claim trace: tokens new relative to the source must be backed by evidence of applied suggestions
    live_plain = lambda p: " ".join((n.get("plain") or " ".join(n.get("fields", []))) for n in p["nodes"]
                                    if not n["parked"] and n["kind"] != "section")
    cur_t, src_t = claim_tokens(live_plain(cur)), live_plain(src)
    src_nums = {norm_num(m.group(0)) for m in NUM_RE.finditer(src_t)}
    new_toks = {k: [t for t in v if not supported(t, k, src_t, src_nums)] for k, v in cur_t.items()}
    cl = (ws / "changelog.md").read_text() if (ws / "changelog.md").exists() else ""
    evs = re.findall(r"^evidence:\s*(.+)$", cl, re.M)
    maps = " ; ".join(re.findall(r"^mapping:\s*(.+)$", cl, re.M))
    ders = " ; ".join(re.findall(r"^derived:\s*(.+)$", cl, re.M))
    ev_texts, _ = resolve_evidence(ws, root, cfg, " · ".join(evs)) if evs else ([], [])
    flat_new = " ".join(t for v in new_toks.values() for t in v)
    res = check_claims(flat_new, ev_texts, maps, ders) if flat_new else {"unsupported": [], "mapped": []}
    rep.append("## Claim trace (tokens on the page that are not in the source resume)")
    rep.append(f"- new tokens: {flat_new or 'none'}")
    rep.append(f"- UNSUPPORTED by any applied suggestion's evidence: {', '.join(res['unsupported']) or 'none'}")
    if res.get("mapped"):
        rep.append(f"- via terminology mapping: {', '.join(res['mapped'])}")
    # skills vs bullets
    skill_lines = " , ".join(n["plain"] for n in cur["nodes"] if n["kind"] == "line" and n["section"].startswith("skills"))
    bullets = " ".join(n["plain"] for n in cur["nodes"] if n["kind"] in ("bullet", "summary") and not n["parked"])
    stack = " ".join(n["fields"][0].split("|", 1)[1] for n in heads(cur) if "|" in n["fields"][0])  # project stacks
    seen = (bullets + " " + stack).lower()
    btech = [t for t in claim_tokens(bullets + " " + stack)["tech"] if len(t) > 1 and strong_tech(t)]
    stech = [t.strip() for t in re.split(r"[,;]| and ", skill_lines) if t.strip()]
    not_in_skills = sorted({t for t in btech if t.lower() not in skill_lines.lower()})
    def shown(skill):
        alts = [a.strip() for a in re.split(r"[/()]", skill) if len(a.strip()) > 1]
        return any(re.search(rf"(?<![a-z0-9]){re.escape(a.lower())}", seen) for a in alts)
    not_in_bullets = sorted({x for x in stech if x and not shown(x)})
    rep.append("## Skills ↔ bullets")
    rep.append(f"- named in bullets/headings, absent from Skills (fine for product names; check real skills): "
               f"{', '.join(not_in_skills) or 'none'}")
    rep.append(f"- on the Skills line with no bullet showing them (defensible?): {', '.join(not_in_bullets) or 'none'}")
    # metrics with context, for the agent's consistency read
    rep.append("## Metrics on the page (check each is used consistently)")
    for n in cur["nodes"]:
        if n["parked"] or n["kind"] not in ("bullet", "summary", "line"):
            continue
        nums = [norm_num(m.group(0)) for m in NUM_RE.finditer(n["plain"])]
        if nums:
            rep.append(f"- `{n['id']}`: {', '.join(nums)}")
    print("\n\n".join(rep))


def cmd_finalize(a):
    ws = ws_path(a.ws)
    root = need_root()
    cfg = parse_config(root)
    out = ws / cfg["output"]
    b = build(ws / "resume.tex", cfg["engine"], out=out, page_limit=cfg["page_limit"])
    if not b["ok"] or b["pages"] > cfg["page_limit"]:
        die(f"build not finalizable: {json.dumps(b)}")
    made = [str(out)]
    if (ws / "cover-letter.tex").exists():
        lo = ws / cfg["letter_output"]
        bl = build(ws / "cover-letter.tex", cfg["engine"], out=lo, page_limit=cfg["letter_page_limit"])
        if bl["ok"] and bl["pages"] <= cfg["letter_page_limit"]:
            made.append(str(lo))
        else:
            print(f"warning: cover letter not exported: {bl}", file=sys.stderr)
    (ws / "state").write_text("final\n")
    tag = None
    h = None
    if is_git(root):
        existing = git(root, "tag", "--list", f"{ws.name}-final*").stdout.split()
        tag = f"{ws.name}-final" if not existing else f"{ws.name}-final-{len(existing) + 1}"
        index_update(root, ws.name, state="final", final_tag=tag)
        h = commit(root, [ws, root / ".tailor"], f"tailor({ws.name}): final ({tag})")
        git(root, "tag", tag)
    else:
        index_update(root, ws.name, state="final")
    if not a.no_open:
        subprocess.Popen([cfg["open"], str(out)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    print(json.dumps({"pdf": made, "pages": b["pages"], "tag": tag, "commit": h}, indent=1))


# ----------------------------------------------------------------------------- doctor / migrate

def cmd_root(a):
    r = find_root()
    if not r:
        sys.exit(2)
    print(r)


def cmd_doctor(a):
    ok = True
    for tool in ("pdflatex", "pdfinfo", "pdftotext", "pdffonts", "git"):
        w = shutil.which(tool)
        print(f"{'✓' if w else '✗'} {tool}{'' if w else ' (missing)'}")
        ok &= bool(w) or tool == "git"
    r = find_root()
    if not r:
        print("✗ no .tailor/ root")
        sys.exit(2)
    cfg = parse_config(r)
    print(f"root: {r}  git: {is_git(r)}")
    for b in cfg["bases"]:
        p = expand(r, b.get("path", ""))
        if not p.exists():
            print(f"✗ base {b.get('key')}: missing {p}")
            ok = False
            continue
        res = build(p, cfg["engine"], page_limit=cfg["page_limit"])
        pr = parse_tex(p.read_text())
        nb = sum(1 for n in pr["nodes"] if n["kind"] == "bullet" and not n["parked"])
        print(f"{'✓' if res['ok'] and res['pages'] <= cfg['page_limit'] else '✗'} base {b.get('key')}: "
              f"{res['pages']} page(s), {len(res['overfull'])} overfull, {nb} live bullets"
              + (f", errors {res['errors']}" if res["errors"] else "") + "".join(f"; ⚠ {w}" for w in pr["warnings"]))
    for pr in cfg["profiles"]:
        p = expand(r, pr.get("path", ""))
        print(f"{'✓' if p.exists() else '✗'} profile {pr.get('key')}: {p}")
    if cfg["letter_template"]:
        p = expand(r, cfg["letter_template"])
        print(f"{'✓' if p.exists() else '✗'} letter template: {p}")
    sys.exit(0 if ok else 1)


def cmd_migrate_plan(a):
    root = need_root()
    cfg = parse_config(root)
    base_paths = {expand(root, b["path"]).resolve() for b in cfg["bases"]}
    plan = []
    for top in ("resumes", "cover-letters"):
        d = root / top
        if not d.is_dir():
            continue
        for sub in sorted(p for p in d.iterdir() if p.is_dir()):
            if sub.name in ("base",):
                continue
            texs = sorted(sub.glob("*.tex"))
            pdfs = sorted(sub.glob("*.pdf"))
            if any(t.resolve() in base_paths for t in texs):
                plan.append({"from": str(sub.relative_to(root)), "action": "keep (registered base)"})
                continue
            slug = re.sub(r"[^a-z0-9]+", "-", sub.name.lower()).strip("-")
            if top == "resumes":
                kind = "tex-workspace" if texs else "archive"
                plan.append({"from": str(sub.relative_to(root)), "action": kind, "slug": slug,
                             "tex": str(texs[0].name) if texs else None, "pdfs": [p.name for p in pdfs]})
            else:
                plan.append({"from": str(sub.relative_to(root)), "action": "letters", "slug": slug,
                             "pdfs": [p.name for p in pdfs]})
    print(json.dumps(plan, indent=1))


def tracked(root: Path, p: Path) -> bool:
    return bool(git(root, "ls-files", "--", str(p.relative_to(root))).stdout.strip()) if is_git(root) else False


def move(root: Path, src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if tracked(root, src):
        r = git(root, "mv", str(src), str(dst))
        if r.returncode == 0:
            return
    shutil.move(str(src), str(dst))


def cmd_migrate_apply(a):
    root = need_root()
    cfg = parse_config(root)
    plan = json.loads(Path(a.plan).read_text())
    touched = []
    for item in plan:
        act = item.get("action", "")
        if act.startswith("keep") or act == "skip":
            continue
        src = root / item["from"]
        ws = root / cfg["workspaces"] / item["slug"]
        ws.mkdir(parents=True, exist_ok=True)
        if act == "tex-workspace":
            for f in sorted(src.iterdir()):
                name = "resume.tex" if f.name == item.get("tex") else ("legacy/" + f.name)
                move(root, f, ws / name)
            shutil.copy(ws / "resume.tex", ws / "source.tex")
            (ws / "source.md").write_text(f"# Source\n\n- key: unknown (pre-tailor)\n- path: {item['from']}\n"
                                          f"- migrated: {TODAY}\n\nNo JD on file; analysis is empty until one is supplied.\n")
            write_map(ws)
            state = "active (no JD)"
        elif act == "archive":
            for f in sorted(src.iterdir()):
                move(root, f, ws / "legacy" / f.name)
            (ws / "state").write_text("archived\n")
            (ws / "source.md").write_text(f"# Source\n\n- key: none\n- path: {item['from']}\n- migrated: {TODAY}\n\n"
                                          "Archive-only: submitted PDF, no LaTeX source. Not tailorable.\n")
            state = "archived (submitted, no source)"
        elif act == "letters":
            for f in sorted(src.iterdir()):
                move(root, f, ws / "legacy" / "cover-letters" / f.name)
            state = None
            if not (ws / "source.md").exists():
                (ws / "state").write_text("archived\n")
                (ws / "source.md").write_text(f"# Source\n\n- key: none\n- path: {item['from']}\n- migrated: {TODAY}\n\n"
                                              "Archive-only: cover letter(s) only.\n")
                state = "archived (letters only)"
        else:
            continue
        try:
            src.rmdir()
        except OSError:
            pass
        if state:
            index_update(root, item["slug"], company=item.get("company", item["slug"]), role=item.get("role", ""),
                         base="—", created=TODAY, state=state)
        touched += [src, ws]
    h = commit(root, touched + [root / ".tailor"], "tailor: migrate legacy folders") if cfg["auto_commit"] else None
    print(json.dumps({"migrated": len(touched) // 2, "commit": h}, indent=1))


# ----------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(prog="tailor", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("root").set_defaults(fn=cmd_root)
    sp.add_parser("doctor").set_defaults(fn=cmd_doctor)
    p = sp.add_parser("parse"); p.add_argument("tex"); p.add_argument("--json", action="store_true"); p.set_defaults(fn=cmd_parse)
    p = sp.add_parser("build"); p.add_argument("tex"); p.add_argument("--out"); p.add_argument("--page-limit", type=int); p.set_defaults(fn=cmd_build)
    p = sp.add_parser("lint"); p.add_argument("tex"); p.set_defaults(fn=cmd_lint)
    p = sp.add_parser("pdfcheck"); p.add_argument("pdf"); p.add_argument("--tex"); p.set_defaults(fn=cmd_pdfcheck)
    p = sp.add_parser("bases"); p.add_argument("--jd", required=True); p.set_defaults(fn=cmd_bases)
    p = sp.add_parser("fetch-jd"); p.add_argument("url"); p.add_argument("--out"); p.set_defaults(fn=cmd_fetch)
    p = sp.add_parser("new")
    for k in ("--slug", "--base", "--company", "--role"):
        p.add_argument(k, required=True)
    p.add_argument("--url"); p.add_argument("--jd-file"); p.add_argument("--req-id"); p.add_argument("--method", default="paste")
    p.set_defaults(fn=cmd_new)
    p = sp.add_parser("vet"); p.add_argument("ws"); p.set_defaults(fn=cmd_vet)
    p = sp.add_parser("claimcheck"); p.add_argument("ws"); p.add_argument("--text", required=True)
    p.add_argument("--evidence"); p.add_argument("--mapping"); p.add_argument("--derived"); p.set_defaults(fn=cmd_claimcheck)
    p = sp.add_parser("apply"); p.add_argument("ws"); p.add_argument("--no-commit", action="store_true"); p.set_defaults(fn=cmd_apply)
    p = sp.add_parser("fact"); p.add_argument("ws", nargs="?"); p.add_argument("--q", required=True)
    p.add_argument("--a", required=True); p.add_argument("--claim", required=True); p.set_defaults(fn=cmd_fact)
    p = sp.add_parser("status"); p.add_argument("ws", nargs="?"); p.set_defaults(fn=cmd_status)
    p = sp.add_parser("check"); p.add_argument("ws"); p.set_defaults(fn=cmd_check)
    p = sp.add_parser("finalize"); p.add_argument("ws"); p.add_argument("--no-open", action="store_true"); p.set_defaults(fn=cmd_finalize)
    sp.add_parser("migrate-plan").set_defaults(fn=cmd_migrate_plan)
    p = sp.add_parser("migrate-apply"); p.add_argument("plan"); p.set_defaults(fn=cmd_migrate_apply)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
