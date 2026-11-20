#!/usr/bin/env python3
"""Sync the deliverables spreadsheet snapshot into the local records.

The spreadsheet is the consultant's submission destination, but it sits
behind a Google login the dashboard cannot pass. The long-term path
(2026-11-20): the daily brief reads the sheet through the google-drive
MCP server when connected, writes a local snapshot, then runs this
script. The snapshot becomes the bridge; the sheet is the source of
truth and the local files mirror it, so the two can never drift apart
the way the October health ratings did (tick in the sheet, stub in the
profiles, "Not recorded" on the dashboard for a month).

SNAPSHOT: Claude | Admin/deliverables_sheet_snapshot.json (gitignored)

{
  "as_at": "2026-11-20",                // fetch date, written by the brief
  "source": "deliverables spreadsheet, column G + packs status",
  "health": {                            // per-account rating, latest month
    "HUP": {"rating": "green", "note": "optional one-line reason",
            "month": "October 2026"},
    ...                                  // only accounts the sheet answers
  },
  "packs": {                             // month -> account -> status
    "October 2026": {"HUP": "delivered", ...}
  }
}

WHAT IT WRITES
  health:  the **Assist Health:** marker line at the top of each account
           profile: rating, optional reason bracket, "rating set <date>"
           stamp, and the profile's existing history link preserved.
           A profile that already carries a real rating (anything other
           than the scaffold's "rating not recorded") is only overwritten
           with --force, so a hand-set rating never silently loses to a
           stale sheet cell.
  packs:   blank cells in DELIVERABLES.md's monthly pack tracker are
           ticked "delivered". A cell that already says something is
           reported as a mismatch and left alone: the local file may be
           ahead of the sheet, and the hand-tick rule stays honoured.

Exit codes: 0 ok (or nothing to do) · 2 bad input/usage
"""

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SNAPSHOT = ROOT / "Claude | Admin" / "deliverables_sheet_snapshot.json"
DELIVERABLES = ROOT / "Claude | Admin" / "DELIVERABLES.md"
LEDGER_CFG = ROOT / ".claude" / "scripts" / "hours_ledger_config.json"

STUB_RATING = "rating not recorded"
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
TODAY_LONG = "%-d %B %Y"


def fail(msg):
    print(f"🔴 {msg}")
    return 2


def long_today():
    d = dt.date.today()
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def profile_paths():
    cfg = json.loads(LEDGER_CFG.read_text(encoding="utf-8"))
    return {a["code"]: ROOT / a["profile_path"]
            for a in cfg["accounts"] if a.get("profile_path")}


HEALTH_RE = re.compile(r"^(\*\*Assist Health: )(.+?)(\*\*)(.*)$")


def rewrite_health_marker(path, rating, note, force, dry):
    """Replace the profile's Assist Health line, keeping its history tail."""
    lines = path.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        m = HEALTH_RE.match(line.strip())
        if not m:
            continue
        current = m.group(2).strip()
        if current != STUB_RATING and current.lower() != rating.lower() and not force:
            return (f"⏭️  {path.name}: keeps '{current}' "
                    f"(sheet says '{rating}'; use --force to overwrite)")
        tail = m.group(4)
        hist = ""
        h = tail.find("history:")
        if h >= 0:
            hist = " · " + tail[h:].strip()
        elif tail.strip():
            hist = " · " + tail.strip()
        note_part = f" ({note})" if note else ""
        new = (f"**Assist Health: {rating}**{note_part}"
               f" · rating set {long_today()}{hist}")
        if line.strip() == new:
            return f"✅ {path.name}: already '{rating}'"
        if not dry:
            lines[i] = new
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return f"{'DRY: ' if dry else ''}📝 {path.name}: '{current}' -> '{rating}'"
    return fail(f"{path.name}: no **Assist Health:** marker line found")


def tick_packs(month, statuses, dry):
    """Tick blank pack-tracker cells; report mismatches without writing."""
    text = DELIVERABLES.read_text(encoding="utf-8").splitlines()
    # find the pack tracker table: the one whose header carries a Due column
    # and starts a "Month covered" first column.
    hdr_i = None
    for i, line in enumerate(text):
        if line.startswith("| Month covered"):
            hdr_i = i
            break
    if hdr_i is None:
        return fail("DELIVERABLES.md: no monthly pack tracker table found")
    cols = [c.strip() for c in text[hdr_i].strip("|").split("|")]
    row_i = None
    for i in range(hdr_i + 2, len(text)):
        if not text[i].startswith("|"):
            break
        cells = [c.strip() for c in text[i].strip("|").split("|")]
        if cells and cells[0] == month:
            row_i = i
            break
    if row_i is None:
        return fail(f"DELIVERABLES.md: no '{month}' row in the pack tracker")
    cells = [c.strip() for c in text[row_i].strip("|").split("|")]
    notes = []
    for code, status in statuses.items():
        if code not in cols:
            notes.append(f"⚠️  {code}: no column in the pack tracker")
            continue
        j = cols.index(code)
        val = status.strip().lower()
        if val not in ("delivered", "done", "submitted", "y", "yes", "x"):
            notes.append(f"⏭️  {code}: sheet status '{status}' not a done-mark, left blank")
            continue
        if cells[j]:
            notes.append(f"ℹ️  {code}: already '{cells[j]}', unchanged")
            continue
        cells[j] = "delivered"
        notes.append(f"{'DRY: ' if dry else ''}📝 packs {month} {code}: ticked delivered")
    if not dry:
        text[row_i] = "| " + " | ".join(cells) + " |"
        DELIVERABLES.write_text("\n".join(text) + "\n", encoding="utf-8")
    return notes


MARKER_RE = {
    "Zendesk team": re.compile(r"^(\*\*Zendesk team:\*\*)(.*)$"),
    "Key contacts": re.compile(r"^(\*\*Key contacts:\*\*)(.*)$"),
}


def rewrite_simple_marker(path, key, value, dry):
    """Replace a one-value marker line (Zendesk team / Key contacts).
    The sheet owns these facts, so a present value always wins; an absent
    value leaves the line untouched (never blanks a filled profile)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    rx = MARKER_RE[key]
    for i, line in enumerate(lines):
        m = rx.match(line.strip())
        if m:
            new = f"**{key}:** {value} · _as at {long_today()}_"
            if line.strip() == new:
                return f"✅ {path.name}: {key} already current"
            if not dry:
                lines[i] = new
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return f"{'DRY: ' if dry else ''}📝 {path.name}: {key} set"
    return f"⚠️  {path.name}: no **{key}:** marker line found"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="Report, write nothing")
    ap.add_argument("--force", action="store_true",
                    help="Overwrite a profile rating that is not the scaffold stub")
    a = ap.parse_args()

    if not SNAPSHOT.exists():
        print("ℹ️  no snapshot yet (Claude | Admin/deliverables_sheet_snapshot.json); "
              "nothing to sync")
        return 0
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    paths = profile_paths()
    rc = 0

    for code, h in (snap.get("health") or {}).items():
        if code not in paths:
            print(f"⚠️  {code}: no profile_path in the ledger config, skipped")
            continue
        rating = (h.get("rating") or "").strip()
        if not rating:
            print(f"⏭️  {code}: snapshot carries no rating, skipped")
            continue
        out = rewrite_health_marker(paths[code], rating, h.get("note"), a.force, a.dry_run)
        if isinstance(out, int):
            rc = out
        else:
            print(out)
        for key, field in (("Zendesk team", "team"), ("Key contacts", "contacts")):
            if h.get(field):
                print(rewrite_simple_marker(paths[code], key, h[field], a.dry_run))

    for month, statuses in (snap.get("packs") or {}).items():
        out = tick_packs(month, statuses, a.dry_run)
        if isinstance(out, int):
            rc = out
        else:
            for n in out:
                print(n)

    if not rc:
        print(f"\nDone · snapshot as at {snap.get('as_at', '?')}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
