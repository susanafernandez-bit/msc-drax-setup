#!/usr/bin/env python3
"""
sweep_completed.py — moves finished task rows out of a live source into the
completions archive, so a source holds open work only.

CALLED FROM /process-wip, NEVER ON A SCHEDULE. The rule is Lexie's, 8 August
2026: moving a line deletes it from a curated file, so nothing sweeps unattended
and she sees the list before anything is written. process-wip is the host because
it is already editing that account's Section 11 with her in the room.

WHAT MOVES (both conditions come from Lexie, 14 August 2026):

  1. A `- [x]` or `- [-]` row whose completion date is more than --days old.
  2. A `- [x]` or `- [-]` row with NO completion date at all, on sight.

Rule 2 exists because 31 of 80 finished rows carried no completion date when this
was built, so a date-only rule would have left a residue that never cleared. Her
reasoning: an undated tick is already finished and the exact day does not matter.
The cost is that the archive date for such a row is a proxy, which is why the
first run is tagged --backfill and excluded from the wins harvest.

WHAT A COMPLETION DATE IS. A date sitting in the same field-segment as a word
like done / closed / resolved / answered / sent / ✅. NOT the `Due:` field: a due
date is when it was meant to happen, and treating one as the other is the same
class of mistake as reading `created_at` as a publication date, which is what
took the help centre out of the daily brief on 14 August 2026.

DRY RUN IS THE DEFAULT. --apply writes, and only after backing the file up.

Usage:
    python3 .claude/scripts/sweep_completed.py --source GYG
    python3 .claude/scripts/sweep_completed.py --source GYG --apply
    python3 .claude/scripts/sweep_completed.py --all --apply --backfill
    python3 .claude/scripts/sweep_completed.py --source COT --days 30

Built 14 August 2026, the sitting that retired TASK_LIST.md and TASK_OVERRIDES.md.
"""

import argparse
import datetime as dt
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harvest_tasks import SOURCES, task_section  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
ADMIN = REPO / "Claude | Admin"
ARCHIVE = ADMIN / "COMPLETED.md"
BACKUPS = ADMIN / ".backups"

CHECKBOX = re.compile(r"^(\s*)[-*]\s*\[([ xX\-])\]\s*(.+)$")
FIELD_SPLIT = re.compile(r"\s+[·—]\s+|\s+-\s+|(?<=[a-z])\.\s+")
DONE_WORD = re.compile(
    r"(done|closed|complete[d]?|resolved|answered|sent|settled|held|delivered"
    r"|approved|submitted|actioned|shipped|live|✅)", re.I)
MONTH = ("jan feb mar apr may jun jul aug sep oct nov dec")
DATE_PATTERNS = [
    re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"),
    re.compile(r"\b(\d{1,2})\s+(" + "|".join(MONTH.split()) +
               r")[a-z]*\.?\s*(\d{4})?\b", re.I),
    re.compile(r"\b(" + "|".join(MONTH.split()) +
               r")[a-z]*\.?\s+(\d{1,2})\b,?\s*(\d{4})?", re.I),
]
# Rows that look like a measured deliverable. Not blocked, but called out: a
# measured deliverable is only ever ticked in DELIVERABLES.md, so a checkbox
# for one in a profile is already wrong and sweeping it hides the fault.
MEASURED = re.compile(r"(health note|value playback|monthly pack|hours report"
                      r"|hours consumption|ai training|qpr)", re.I)


def iso_from(seg, default_year):
    """First parseable date in a segment, as YYYY-MM-DD, else None."""
    m = DATE_PATTERNS[0].search(seg)
    if m:
        return m.group(0)
    for pat, order in ((DATE_PATTERNS[1], "dmy"), (DATE_PATTERNS[2], "mdy")):
        m = pat.search(seg)
        if not m:
            continue
        g = m.groups()
        day, mon = (g[0], g[1]) if order == "dmy" else (g[1], g[0])
        year = g[2] or default_year
        mi = MONTH.split().index(mon[:3].lower()) + 1
        try:
            return dt.date(int(year), mi, int(day)).isoformat()
        except ValueError:
            return None
    return None


def completion_date(body, default_year):
    """
    The row's completion date, or None. Only a date sharing a field-segment with
    a completion word counts, so a bare `Due:` date is never mistaken for one.
    """
    for seg in FIELD_SPLIT.split(body):
        if re.match(r"\s*Due\s*:", seg, re.I):
            continue
        if DONE_WORD.search(seg):
            got = iso_from(seg, default_year)
            if got:
                return got
    return None


def find_rows(path, whole_file, as_of, days, default_year):
    """Finished rows in the task section, each marked move or keep."""
    lines = path.read_text(encoding="utf-8").split("\n")
    if whole_file:
        start, end = 0, len(lines)
    else:
        start, end = task_section(lines)
        if start is None:
            return None, None, "NO TASK HEADING"
    cutoff = (dt.date.fromisoformat(as_of) - dt.timedelta(days=days)).isoformat()

    rows = []
    for i in range(start, end):
        m = CHECKBOX.match(lines[i])
        if not m or m.group(2).lower() not in ("x", "-"):
            continue
        body = m.group(3).strip()
        done_on = completion_date(body, default_year)
        # Carry indented continuation lines. Anything flush-left is left alone
        # and flagged: on this filesystem the line after a row is as likely to
        # be the next group's lead-in as a continuation of the row, and
        # swallowing a group heading would be silent damage.
        span_end = i
        j = i + 1
        while j < end:
            nxt = lines[j]
            if not nxt.strip():
                break
            if CHECKBOX.match(nxt):
                break
            if nxt[:1] in (" ", "\t"):
                span_end = j
                j += 1
                continue
            break
        adjacent = ""
        if j < end and lines[j].strip() and not CHECKBOX.match(lines[j]) \
                and lines[j][:1] not in (" ", "\t"):
            adjacent = lines[j].strip()[:80]

        rows.append({
            "line": i + 1,
            "span": (i, span_end),
            "state": "done" if m.group(2).lower() == "x" else "cancelled",
            "body": body,
            "raw": lines[i:span_end + 1],
            "completed": done_on,
            "move": (done_on is None) or (done_on < cutoff),
            "reason": "no completion date" if done_on is None
                      else ("older than cutoff" if done_on < cutoff
                            else f"within {days} days"),
            "adjacent": adjacent,
            "measured": bool(MEASURED.search(body)),
        })
    return rows, (start, end), None


def archive_block(moved, as_of, backfill):
    """The rows to append, newest source first, as archive bullets."""
    out = []
    for code, r in moved:
        extra = f" · Source: {code} · Archived: {as_of}"
        if r["completed"]:
            extra += f" · Completed: {r['completed']}"
        if backfill:
            extra += " · Backfill: first sweep"
        mark = "x" if r["state"] == "done" else "-"
        first = f"- [{mark}] {r['body']}{extra}"
        out.append("\n".join([first] + r["raw"][1:]))
    return out


def write_archive(blocks, as_of):
    month = as_of[:7]
    text = ARCHIVE.read_text(encoding="utf-8")
    heading = f"## {month}"
    body = "\n\n".join(blocks)
    if heading in text:
        head, rest = text.split(heading, 1)
        rest = rest.split("\n", 1)
        # Drop the placeholder line the file ships with, once.
        tail = rest[1] if len(rest) > 1 else ""
        tail = tail.replace(
            "_Swept rows land here, newest at the top. Nothing yet._\n", "", 1)
        text = head + heading + "\n\n" + body + "\n" + tail
    else:
        marker = "---\n\n## Pre-8 August 2026"
        assert marker in text, "archive is missing its history marker"
        text = text.replace(marker, heading + "\n\n" + body + "\n\n" + marker, 1)
    ARCHIVE.write_text(text, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--source", help="source code, e.g. GYG. Repeatable via --all")
    ap.add_argument("--all", action="store_true", help="every live source")
    ap.add_argument("--days", type=int, default=14,
                    help="age floor in days for a dated row (default 14)")
    ap.add_argument("--as-of", default=dt.date.today().isoformat(),
                    help="treat this as today, YYYY-MM-DD")
    ap.add_argument("--apply", action="store_true",
                    help="write. Without this it is a dry run")
    ap.add_argument("--backfill", action="store_true",
                    help="tag every moved row `Backfill: first sweep`, which "
                         "excludes it from the Monday wins harvest")
    a = ap.parse_args()

    if not (a.source or a.all):
        ap.error("pass --source CODE or --all")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.as_of):
        print(f"FAIL: --as-of wants YYYY-MM-DD, got {a.as_of!r}")
        return 1
    if not ARCHIVE.exists():
        print(f"FAIL: no archive at {ARCHIVE}. It is created by the retirement, "
              f"not by this script.")
        return 1

    picked = [s for s in SOURCES
              if a.all or s["code"].upper() == (a.source or "").upper()]
    if not picked:
        print(f"FAIL: no source {a.source!r}. Known: "
              f"{', '.join(s['code'] for s in SOURCES)}")
        return 1

    default_year = a.as_of[:4]
    moved, kept, warn = [], 0, []
    per_source = {}
    for src in picked:
        if not src["path"].exists():
            print(f"FAIL: missing file for {src['code']}: {src['path']}")
            return 1
        rows, span, err = find_rows(src["path"], src.get("whole_file"),
                                    a.as_of, a.days, default_year)
        if err:
            print(f"FAIL: {src['code']}: {err}")
            return 1
        per_source[src["code"]] = (src, rows)
        for r in rows:
            if r["move"]:
                moved.append((src["code"], r))
                if r["adjacent"]:
                    warn.append((src["code"], r["line"], "flush-left line left "
                                 f"in place: {r['adjacent']!r}"))
                if r["measured"]:
                    warn.append((src["code"], r["line"], "reads like a measured "
                                 "deliverable, which should never be a checkbox "
                                 "outside DELIVERABLES.md"))
            else:
                kept += 1

    mode = "APPLY" if a.apply else "DRY RUN"
    print(f"\n── Sweep {mode} ──  as of {a.as_of}, floor {a.days} days"
          f"{', BACKFILL tagged' if a.backfill else ''}\n")
    for code, (src, rows) in per_source.items():
        mv = [r for r in rows if r["move"]]
        print(f"   {code:6} {len(mv):3} to move, {len(rows) - len(mv):3} staying "
              f"({len(rows)} finished rows)")
        for r in mv:
            d = r["completed"] or "no date"
            extra = f"  +{len(r['raw']) - 1} carried" if len(r["raw"]) > 1 else ""
            print(f"      L{r['line']:<5} [{r['state'][:4]}] {d:<12} "
                  f"{r['body'][:78]}{extra}")
    print(f"\n   {len(moved)} row(s) to move, {kept} staying.")
    if warn:
        print("\n   ⚠️  Look at these before applying:")
        for code, line, msg in warn:
            print(f"      {code} L{line}: {msg}")
    if not moved:
        print("   Nothing to sweep. A clean source is a legitimate state.\n")
        return 0
    if not a.apply:
        print("\n   Dry run, nothing written. Re-run with --apply to move them.\n")
        return 0

    # Write: archive first, then cut from each source, each backed up.
    write_archive(archive_block(moved, a.as_of, a.backfill), a.as_of)
    for code, (src, rows) in per_source.items():
        drop = sorted([r["span"] for r in rows if r["move"]], reverse=True)
        if not drop:
            continue
        shutil.copy2(src["path"],
                     BACKUPS / f"{src['path'].stem}_{a.as_of}_pre-sweep.md")
        lines = src["path"].read_text(encoding="utf-8").split("\n")
        for lo, hi in drop:
            del lines[lo:hi + 1]
        src["path"].write_text("\n".join(lines), encoding="utf-8")
        print(f"   ✅ {code}: {len(drop)} row(s) cut, backup in .backups/")
    print(f"   ✅ archive: {len(moved)} row(s) appended to {ARCHIVE.name}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
