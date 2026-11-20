#!/usr/bin/env python3
"""
harvest_tasks.py — locates task rows across the live task sources, and counts.

TWO LIVE MODES, both called by the daily brief:

  --scan-open        Extract the open `- [ ]` rows from every live task source:
                     every active account profile, ADMIN_TASKS.md,
                     the internal manager profile and each open EAC engagement profile,
                     with line numbers, sub-section, owner and any date. This
                     stops
                     Step 2e opening ~470,000 characters of profile to use the
                     ~124,000 in the open rows. Prints a per-source count, and an
                     ACTIVE source returning zero open rows is a FAILURE, not an
                     empty section — see "the failure mode is silence" below.

  --archived-since   Rows swept into COMPLETED.md on or after a date, for the
     YYYY-MM-DD      Monday wins harvest (Step 3c source 4). Needed because
                     process-wip moves finished rows out of a profile, so a
                     completion ticked midweek can be gone before Monday.

  --include-done     With --scan-open, also count the ticked and cancelled rows.
                     This is what the process-wip sweep moves.

THE TWO MODES FAIL DIFFERENTLY, AND THAT IS DELIBERATE. An active source with
zero open rows is a fault, because the likely cause is a reworded heading rather
than an empty list. Zero archived rows in a window is NOT a fault: a quiet week
is legitimate, and an account with no WIP is never swept at all, which is why
the profile read stays the primary record and the archive read is a supplement.

DELETED 14 AUGUST 2026: --scan, --roundtrip, --strays, --all, --task-list and
--overrides. They read TASK_LIST.md and TASK_OVERRIDES.md, which were retired to
`Claude | Admin/.backups/` the same day. They are still declared, so calling one
prints why it went instead of "unrecognized arguments", which would read like a
typo. Do not wire them back in and do not recreate a compiled task list: two
separate audits of TASK_LIST.md (8 and 14 August) each found rows that existed in
no live source, ten the first time and seven the second.

THE FAILURE MODE IS SILENCE, NOT SLOWNESS. If a profile's heading is reworded,
a naive parser finds no rows and the brief prints a Next Actions table with that
account quietly absent — which looks identical to an account with nothing due.
So --scan-open prints a count per source and exits non-zero when an active
source yields zero open rows, is missing, or has no recognisable task heading.
The precedent is the 8 August 2026 phase 1 audit: ten task rows existed in no
profile at all, four of them 🔴, and the design was correct while the data was
not. SKILL.md Step 2e turns a non-zero exit into a 🔴 naming the file.

Two prefixes are recognised and they mean different things. `Watch:` is owed by
someone else and needs chasing, so it is handed over for the reframing. `Hold:`
is parked and is nobody's action right now, so it must never compete for a
top-priority slot. Both are counted, neither is dropped, and a `Hold:` row with
no `Review:` date is named every run because a dateless hold is a hidden task.

Deliberately does NOT decide anything: it counts and locates. Which items are
suppressed, which row is a top priority, the ownership test and the `Watch:`
reframing all stay with the model, per the "fail towards showing" rule. Dates
are a case in point: many open rows carry no `Due:` field and the rest run from
an ISO date to "When Bron returns", so the script returns a parsed date only
where there genuinely is one and the raw text otherwise. It never guesses a year.

Usage:
    python3 .claude/scripts/harvest_tasks.py --scan-open [--json] [--verbose]
    python3 .claude/scripts/harvest_tasks.py --scan-open --include-done
    python3 .claude/scripts/harvest_tasks.py --archived-since 2026-08-10

Built 7 August 2026 alongside verify_brief.py. --scan-open added 8 August 2026,
wired into the brief 11 August. --archived-since added 14 August 2026 with the
retirement of the two old files.
"""

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ADMIN = REPO / "Claude | Admin"
BOB = REPO / "Claude | BoB"
EAC = REPO / "Claude | EAC"
LEDGER_CONFIG = Path(__file__).resolve().parent / "hours_ledger_config.json"
CONSULTANT_CFG = Path(__file__).resolve().parents[1] / ".consultant"


# --- The live task sources. BUILT FROM CONFIG, NOT HARDcoded. ---------------
# The account profile sources come from hours_ledger_config.json: every active
# BoB account with a `profile_path` field. The manager profile and open EAC
# engagements come from .consultant. ADMIN_TASKS is a fixed structural path.
#
# `active` False means a zero open count is a legitimate state rather than a
# fault, for a profile still read for context but carrying no open rows of
# yours. Nothing is flagged False by default, so every source here must return
# rows or something is broken. The flag is kept for the next account that sits
# in that middle state.
# An account leaving the portfolio is a one-line edit in hours_ledger_config.json
# (set `active` false). EAC engagements are listed individually in .consultant
# and removed when they close. They are not globbed on purpose: an Expert Access
# engagement is finite, so a closed one legitimately holds no open rows, and a
# glob would turn every closed engagement into a permanent ZERO OPEN ROWS fault.
# Take the row out at close, or set `active` False if the profile is still worth
# reading.
def _load_sources():
    sources = []
    with open(LEDGER_CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    for a in cfg.get("accounts", []):
        if not a.get("active") or not a.get("profile_path"):
            continue
        if "BoB" not in a.get("folder", ""):
            continue  # EAC accounts are not task sources here
        sources.append({"code": a["code"], "label": a.get("name", a["code"]),
                        "active": True, "path": REPO / a["profile_path"]})
    sources.append({"code": "ADMIN", "label": "your own work", "active": True,
                    "whole_file": True, "path": ADMIN / "ADMIN_TASKS.md"})
    with open(CONSULTANT_CFG, encoding="utf-8") as f:
        cons = json.load(f)
    mp = cons.get("manager_profile")
    if mp:
        sources.append({"code": "MANAGER", "label": "Manager-visible",
                        "active": True, "path": REPO / mp})
    for e in cons.get("eac_engagements", []):
        if e.get("active") and e.get("path"):
            sources.append({"code": e["code"], "label": e.get("label", e["code"]),
                            "active": True, "path": REPO / e["path"]})
    for e in cons.get("extra_sources", []):
        if e.get("active") and e.get("path"):
            sources.append({"code": e["code"], "label": e.get("label", e["code"]),
                            "active": e.get("active", True), "path": REPO / e["path"]})
    return sources


SOURCES = _load_sources()

# The task heading in each file. Account profiles use `## 11. Next Actions &
# Follow-ups`, the internal manager profile uses `## Open Threads & Commitments` and an EAC
# engagement profile uses `## 10. Open Actions`; all three were verified against
# the live files rather than assumed. The number is optional because a profile
# renumbering its sections must not break the parse. "Open Actions" was added
# 17 August 2026 and checked for collisions first: no other source carries an
# earlier heading that matches, and the parse takes the FIRST match in a file.
TASK_HEADING = re.compile(
    r"^#{2,}\s*(?:\d+\.\s*)?(Next Actions|Open Threads|Open Actions)", re.I)

# A checkbox row. Accepts `-` or `*`, and the three states only.
CHECKBOX = re.compile(r"^\s*[-*]\s*\[([ xX\-])\]\s*(.+)$")

# A bold lead-in line, e.g. `**From WIP (28 July)**:`. These group the rows
# inside Section 11 and are NOT headings, so heading tracking cannot see them.
LEAD_IN = re.compile(r"^\*\*[^*]{2,}?\*\*\s*:?\s*$")

MONTHS = {m: i for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}

# Field separator inside a task row. THREE forms, and all three are live.
# Rows written from about late July 2026 use ` · `, but older ones use ` - ` or
# ` — `, e.g. "Confirm ABC's plan - Due: Mon 28 July - Owner: Lexie - Status:".
# Splitting on `·` alone made the Due value swallow the Owner and Status fields
# on 14 of the 140 open rows, so a date field read "Mon 28 July - Owner: Lexie -
# Status: Not started - Fill the". Found on the first verbose run, 8 Aug 2026.
# The hyphen must be space-padded, or "follow-up" and "2026-08-07" split too.
FIELD_SPLIT = re.compile(r"\s+[·—]\s+|\s+-\s+")


def read(p):
    return p.read_text(encoding="utf-8") if p.exists() else ""




# ---------------------------------------------------------------------------
# --scan-open: the live mode
# ---------------------------------------------------------------------------

def task_section(lines):
    """
    (start, end) line indices of the task section, or (None, None).

    The two file shapes end differently and this was checked on all six files
    rather than assumed: the account profiles put Section 11 last and it ends at
    a horizontal rule before the footer, while the internal manager profile has a
    `## Recent Activity` heading after it. So the end is whichever of the two
    comes FIRST. Taking only the `---` would swallow the manager profile's next two sections
    and report activity notes as tasks.
    """
    start = next((i for i, l in enumerate(lines) if TASK_HEADING.match(l)), None)
    if start is None:
        return None, None
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if re.match(r"^-{3,}\s*$", lines[j]) or lines[j].startswith("## "):
            end = j
            break
    return start, end


def field(text, name):
    """
    A named field's value, bounded by the next field separator.

    One function for Due and Owner so both get the same three separators. The
    value stops at the first ` · `, ` — ` or ` - ` after it, which is what keeps
    "Due: Mon 28 July - Owner: Lexie" from returning the owner as part of the
    date. Returns None when the field is absent, never an empty string, so a
    caller can tell "no Due field" from "Due field with nothing in it".
    """
    m = re.search(r"\*{0,2}" + name + r"\*{0,2}\s*:\s*(.+)$", text)
    if not m:
        return None
    val = FIELD_SPLIT.split(m.group(1), 1)[0]
    val = val.strip().strip("*").strip(" .,;")
    return val or None


def parse_due(text):
    """
    (iso_or_None, raw_or_None) for a row's due date.

    `Review:` is read as an alias for `Due:` (added 18 August 2026 alongside the
    `Hold:` prefix). A parked row has no deadline, so calling the field `Due`
    would be a small lie, but the staleness check has to be able to read it or a
    hold becomes permanently invisible. Same parser, honest field name.

    Two returns on purpose. 58 of 140 open rows carry no `Due:` at all, and the
    ones that do include `TBD`, `next WIP`, `When Bron returns (away July)` and
    `before the config book build starts`. A parser that forces those into a
    date invents a deadline, so the raw text is handed back untouched and the
    model reads it. Only an unambiguous form becomes an ISO date, and a day and
    month with no year is left as raw rather than assuming the current year:
    "16 July" in a row written in July 2026 is past, and guessing 2026 would
    quietly make a stale row look current.
    """
    raw = field(text, "(?:Due(?:\\s*date)?|Review)")
    if raw is None:
        return None, None
    iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})", raw)
    if iso:
        return iso.group(0), raw
    # "before 2026-08-19" / "by 2026-08-03" — a real date with a qualifier. The
    # qualifier is kept in raw so the model sees it is a bound, not a due date.
    emb = re.search(r"(\d{4})-(\d{2})-(\d{2})", raw)
    if emb:
        return emb.group(0), raw
    return None, raw


def parse_owner(text):
    """Owner field if present. Bold markers stripped, value otherwise verbatim."""
    return field(text, "Owner")


def scan_open(sources, include_done=False):
    """
    Walk every source and return its rows plus a per-source verdict.

    Verdicts: "ok", "MISSING FILE", "NO TASK HEADING", "ZERO OPEN ROWS".
    The last three are faults on an active source and only "ok" is silent.
    """
    out = []
    for src in sources:
        rec = {"code": src["code"], "label": src["label"],
               "active": src["active"], "path": str(src["path"]),
               "open": [], "done": 0, "cancelled": 0, "watch": 0, "hold": 0,
               "verdict": "ok", "chars_read": 0, "chars_section": 0}

        if not src["path"].exists():
            rec["verdict"] = "MISSING FILE"
            out.append(rec)
            continue

        text = src["path"].read_text(encoding="utf-8")
        rec["chars_read"] = len(text)
        lines = text.split("\n")

        if src.get("whole_file"):
            # ADMIN_TASKS.md is tasks top to bottom, so there is no section to
            # find and nothing is wasted by reading all of it.
            start, end = 0, len(lines)
        else:
            start, end = task_section(lines)
            if start is None:
                rec["verdict"] = "NO TASK HEADING"
                out.append(rec)
                continue
        rec["chars_section"] = sum(len(l) + 1 for l in lines[start:end])
        rec["section_lines"] = [start + 1, end]

        group = None
        for i in range(start, end):
            line = lines[i]
            s = line.strip()
            if LEAD_IN.match(s):
                group = s.strip("*: ")
                continue
            if s.startswith("#"):
                group = s.lstrip("# ").strip()
                continue
            m = CHECKBOX.match(line)
            if not m:
                continue
            state, body = m.group(1).lower(), m.group(2).strip()
            if state == "x":
                rec["done"] += 1
                if not include_done:
                    continue
            elif state == "-":
                rec["cancelled"] += 1
                if not include_done:
                    continue

            # `Watch:` rows are NOT dropped. They are flagged and handed over,
            # because the reframing (turning a watch into the ask Lexie owns)
            # needs reading, not matching. JKL carried eight of these on
            # 8 August 2026, three past their date, and the oldest would have
            # been picked as JKL's top priority. See SKILL.md Step 2e.
            # `Hold:` is the second prefix, added 18 August 2026. It means
            # parked, which is NOT what `Watch:` means: a watch is owed by
            # someone else and needs chasing, a hold is nobody's action right
            # now and must not compete for a top-priority slot. ABC carried four
            # of these under a heading reading IMMEDIATE (This Week), one parked
            # since 30 July, and they surfaced as actions every morning.
            # A hold needs a `Review:` date or it is simply a hidden task, which
            # is the failure the watch rows had, so a dateless hold is warned on.
            plain = re.sub(r"[*`]", "", body)
            is_watch = bool(re.match(r"\s*(🔴\s*)?Watch\s*:", plain, re.I))
            is_hold = bool(re.match(r"\s*(🔴\s*)?Hold\s*:", plain, re.I))
            iso, raw = parse_due(body)
            rec["open"].append({
                "line": i + 1,
                "state": {" ": "open", "x": "done", "-": "cancelled"}[state],
                "group": group,
                "watch": is_watch,
                "hold": is_hold,
                "red": "🔴" in body,
                "due_iso": iso,
                "due_raw": raw,
                "owner": parse_owner(body),
                "text": FIELD_SPLIT.split(plain, 1)[0].strip(" .,;:")[:120],
                "full": body,
            })
            if is_watch and state == " ":
                rec["watch"] += 1
            if is_hold and state == " ":
                rec["hold"] += 1

        n_open = sum(1 for r in rec["open"] if r["state"] == "open")
        if n_open == 0 and rec["verdict"] == "ok" and src["active"]:
            rec["verdict"] = "ZERO OPEN ROWS"
        out.append(rec)
    return out


def print_scan_open(recs, verbose=False):
    faults = [r for r in recs if r["verdict"] != "ok"]
    tot_open = tot_watch = tot_hold = tot_read = tot_sec = 0

    print("── Open task scan ──  every live task source, open `- [ ]` rows only\n")
    print(f"   {'Source':<7} {'Open':>5} {'Watch':>6} {'Hold':>5} {'Done':>5} "
          f"{'Canc':>5}   {'Read':>9} {'Used':>8}   Verdict")
    for r in recs:
        n_open = sum(1 for x in r["open"] if x["state"] == "open")
        tot_open += n_open
        tot_watch += r["watch"]
        tot_hold += r["hold"]
        tot_read += r["chars_read"]
        tot_sec += r["chars_section"]
        mark = "✅" if r["verdict"] == "ok" else "❌"
        if r["verdict"] == "ok" and not r["active"]:
            mark = "⚪"
        print(f"{mark} {r['code']:<7} {n_open:>5} {r['watch']:>6} {r['hold']:>5} "
              f"{r['done']:>5} {r['cancelled']:>5}   {r['chars_read']:>9,} "
              f"{r['chars_section']:>8,}   "
              f"{r['verdict'] if r['verdict'] != 'ok' else ''}")
    print(f"\n   TOTAL {tot_open} open rows, {tot_watch} of them `Watch:` and "
          f"{tot_hold} `Hold:`. Read {tot_read:,} chars, used {tot_sec:,} "
          f"({round(100 * tot_sec / max(tot_read, 1))}%).")

    # A hold with no review date is a hidden task, so it is named every run
    # rather than left to be noticed. Never a fault, because the fix is a
    # decision about the work and not something a script can supply.
    undated = [(r["code"], x) for r in recs for x in r["open"]
               if x["state"] == "open" and x["hold"] and not x["due_iso"]]
    if undated:
        print(f"\n   ⏸  {len(undated)} `Hold:` row(s) carry no review date. A hold "
              f"with no date never resurfaces:")
        for code, x in undated:
            print(f"      · {code} L{x['line']}: {x['text'][:74]}")

    if faults:
        print("\n   ❌ FAULT. Do NOT write a Next Actions table that is simply "
              "missing these sources —")
        print("      an absent account reads identically to an account with "
              "nothing due. Raise a 🔴 naming the file:")
        for r in faults:
            print(f"      · {r['code']}: {r['verdict']} — {r['path']}")
    else:
        print("   ✅ every active source returned open rows.")

    if verbose:
        for r in recs:
            rows = [x for x in r["open"] if x["state"] == "open"]
            if not rows:
                continue
            print(f"\n   ── {r['code']} ── {len(rows)} open, "
                  f"lines {r.get('section_lines', ['?', '?'])[0]}"
                  f"–{r.get('section_lines', ['?', '?'])[1]}")
            for x in rows:
                tag = ("👀 watch" if x["watch"] else
                       "⏸ hold" if x["hold"] else
                       ("🔴" if x["red"] else "  "))
                due = x["due_iso"] or (f"raw: {x['due_raw']}" if x["due_raw"]
                                       else "no date")
                print(f"      L{x['line']:<5} {tag:9} [{due:<28}] {x['text'][:88]}")
    print()
    return 1 if faults else 0


# ---------------------------------------------------------------------------
# --archived-since: the Monday wins read
# ---------------------------------------------------------------------------

ARCHIVE = ADMIN / "COMPLETED.md"

ARCH_ROW = re.compile(r"^\s*[-*]\s*\[[xX\-]\]\s*(.+)$")
ARCH_DATE = re.compile(r"Archived:\s*(\d{4}-\d{2}-\d{2})")


def archived_since(since, path=None):
    """
    Rows swept into COMPLETED.md on or after `since` (an ISO date string).

    Only rows carrying an `Archived: YYYY-MM-DD` field are returned, which is
    what keeps the pre-8-August history out: those are table rows migrated at
    the retirement and they have no such field. Rows marked
    `Backfill: first sweep` are skipped, because their archive date records
    when a long-finished backlog was moved rather than when the work happened.

    A zero return is NOT a fault, unlike --scan-open. A week where nothing was
    swept is a legitimate week, and an account with no WIP is never swept at
    all, so the profile read in Step 3c source 1 is the primary record and this
    is the supplement. Only a missing archive file is an error.
    """
    p = Path(path) if path else ARCHIVE
    if not p.exists():
        return None, f"MISSING: no archive at {p}"
    rows, skipped = [], 0
    for i, line in enumerate(p.read_text(encoding="utf-8").split("\n"), 1):
        m = ARCH_ROW.match(line)
        if not m:
            continue
        body = m.group(1).strip()
        d = ARCH_DATE.search(body)
        if not d:
            continue
        if "Backfill: first sweep" in body:
            skipped += 1
            continue
        if d.group(1) >= since:
            rows.append({"line": i, "archived": d.group(1), "text": body})
    return {"rows": rows, "skipped_backfill": skipped}, None


def print_archived(res, since):
    print(f"\n── Archived since {since} ──  {ARCHIVE.name}, swept rows only\n")
    for r in sorted(res["rows"], key=lambda x: x["archived"], reverse=True):
        print(f"   {r['archived']}  L{r['line']:<5} {r['text'][:120]}")
    n = len(res["rows"])
    print(f"\n   {n} row(s) archived on or after {since}.")
    if res["skipped_backfill"]:
        print(f"   {res['skipped_backfill']} backfill row(s) skipped, by design.")
    if not n:
        print("   Nothing swept in the window. This is a legitimate state, not a "
              "fault: harvest the wins from the profiles as normal.")
    print()
    return 0


def main():
    # allow_abbrev=False is load-bearing, not a style choice. With it on,
    # argparse treats `--scan` as an abbreviation of `--scan-open` and silently
    # runs the live mode, so an old call to the deleted mode would appear to
    # succeed while doing something else entirely. Found by test on 14 Aug 2026.
    ap = argparse.ArgumentParser(allow_abbrev=False)
    # The three deleted modes are declared only so they fail loudly. Removing
    # them outright would give "unrecognized arguments", which reads like a typo
    # rather than a retirement.
    for dead in ("--scan", "--roundtrip", "--strays", "--all",
                 "--task-list", "--overrides"):
        ap.add_argument(dead, action="store_true" if dead in
                        ("--scan", "--roundtrip", "--strays", "--all") else None,
                        default=None, help=argparse.SUPPRESS)
    ap.add_argument("--scan-open", action="store_true",
                    help="the live mode: open rows from every live task source")
    ap.add_argument("--include-done", action="store_true",
                    help="with --scan-open, also return the ticked and cancelled "
                         "rows, which is what the process-wip sweep moves")
    ap.add_argument("--verbose", "-v", action="store_true",
                    help="with --scan-open, print every row not just the counts")
    ap.add_argument("--archived-since", metavar="YYYY-MM-DD",
                    help="rows swept into COMPLETED.md on or after this date, "
                         "for the Monday wins harvest (Step 3c source 4)")
    ap.add_argument("--archive", default=None,
                    help="override the archive path, for testing")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    dead = [n for n in ("scan", "roundtrip", "strays", "all",
                        "task_list", "overrides") if getattr(a, n, None)]
    if dead:
        print("FAIL: --" + ", --".join(d.replace("_", "-") for d in dead)
              + " was deleted on 14 August 2026, along with `TASK_LIST.md` and "
                "`TASK_OVERRIDES.md`, the two files those modes read. Both are "
                "in `Claude | Admin/.backups/` and neither is a task source. "
                "Open work: --scan-open. Completion history: `COMPLETED.md`, "
                "read with --archived-since.")
        return 1

    if not (a.scan_open or a.archived_since):
        ap.error("nothing to do: pass --scan-open or --archived-since")

    if a.archived_since:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.archived_since):
            print(f"FAIL: --archived-since wants YYYY-MM-DD, got {a.archived_since!r}")
            return 1
        res, err = archived_since(a.archived_since, a.archive)
        if err:
            print(f"FAIL: {err}")
            return 1
        if a.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        return print_archived(res, a.archived_since)

    recs = scan_open(SOURCES, include_done=a.include_done)
    if a.json:
        print(json.dumps({"sources": recs}, indent=2, ensure_ascii=False))
        return 1 if any(r["verdict"] != "ok" for r in recs) else 0
    return print_scan_open(recs, verbose=a.verbose)


if __name__ == "__main__":
    sys.exit(main())
