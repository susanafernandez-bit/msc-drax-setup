#!/usr/bin/env python3
"""
Rolling-file pair consistency check.

Every dated entry in a Slack Summaries `_LATEST.md` must also exist in the
matching `_ARCHIVE.md`. Not the reverse: the archive is a superset by design,
because `_LATEST.md` compresses entries older than 14 days and the archive
never prunes anything.

Why this exists: on 31 July 2026 both GYG and TIC were missing their 29 July
entry from the archive. The two writes are separate, so one can fail or be
skipped silently. `_LATEST.md` compresses after 14 days, which means an archive
gap becomes unrecoverable on a two-week delay rather than being noticed.

The comparison is on the DATE in each heading, not the whole heading. Headlines
get reworded between the two files, and that is harmless. A missing date is not.

Dates are compared as a multiset, not a set. Two entries can legitimately share
a date (TIC has two for 13 July 2026), and comparing sets would hide the case
where `_LATEST.md` holds two and the archive only got one.

Read-only. Reports, never edits.

Usage:  python3 .claude/scripts/check_rolling_files.py
Exit:   0 = all pairs consistent, 1 = at least one gap, 2 = structural problem
"""

import collections
import glob
import os
import re
import sys

# Heading form: "## 29 July 2026 — Headline text"
HEADING = re.compile(r"^##\s+(\d{1,2}\s+[A-Z][a-z]+\s+\d{4})", re.M)

GLOB = "Claude | BoB/*/*/Slack Summaries/_LATEST.md"


def entry_dates(path):
    with open(path, encoding="utf-8") as fh:
        return HEADING.findall(fh.read())


def account_label(latest_path):
    # ".../05 CB | GYG/CB_GYG | Profile/Slack Summaries/_LATEST.md" -> "GYG"
    profile_dir = os.path.basename(os.path.dirname(os.path.dirname(latest_path)))
    code = profile_dir.split("|")[0].strip()      # "CB_GYG"
    return code.replace("CB_", "") or profile_dir


def main():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    os.chdir(root)

    pairs = sorted(glob.glob(GLOB))
    if not pairs:
        print("🔴 No _LATEST.md files found. Check the folder layout.")
        return 2

    gaps = []
    structural = []
    rows = []

    for latest in pairs:
        account = account_label(latest)
        archive = os.path.join(os.path.dirname(latest), "_ARCHIVE.md")

        if not os.path.exists(archive):
            structural.append(f"{account}: no _ARCHIVE.md alongside _LATEST.md")
            rows.append((account, "🔴", "archive file missing"))
            continue

        latest_dates = entry_dates(latest)
        archive_dates = entry_dates(archive)

        # Multiset difference: how many of each date are short in the archive.
        remaining = collections.Counter(archive_dates)
        missing = []
        for d in latest_dates:
            if remaining[d] > 0:
                remaining[d] -= 1
            else:
                missing.append(d)

        if missing:
            for d in missing:
                gaps.append(f"{account}: {d} is in _LATEST.md but not _ARCHIVE.md")
            rows.append((account, "🔴", f"{len(missing)} missing: {', '.join(missing)}"))
        else:
            rows.append(
                (account, "🟢", f"{len(latest_dates)} entries in _LATEST, all present in "
                                f"_ARCHIVE ({len(archive_dates)} entries)")
            )

    width = max(len(r[0]) for r in rows)
    for account, status, detail in rows:
        print(f"{status}  {account.ljust(width)}  {detail}")

    print()
    if structural:
        print("Structural problems:")
        for s in structural:
            print(f"  - {s}")
    if gaps:
        print("Archive gaps to backfill (copy the entry from _LATEST.md into _ARCHIVE.md,")
        print("newest first, keeping full detail):")
        for g in gaps:
            print(f"  - {g}")
        return 1
    if structural:
        return 2

    print("All pairs consistent. Nothing to backfill.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
