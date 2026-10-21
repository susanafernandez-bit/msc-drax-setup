#!/usr/bin/env python3
"""
Rolling-file pair consistency check — RETIRED 23 September 2026.

The archive (`_ARCHIVE.md`) was retired 23 Sep 2026: Slack is the
permanent channel record, and the local archive duplicated it. `_LATEST.md`
is now a short, recent, other-people-only working file that does not keep
history (old entries drop out rather than compressing to a one-line form).

With no archive, there is no pair to check. This script is kept as a
no-op so any caller or health check that still references it gets a clean
"archive retired" report rather than a missing-file error. Read-only, never edits.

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
    # ".../05 CB | ABC/CB_ABC | Profile/Slack Summaries/_LATEST.md" -> "ABC"
    profile_dir = os.path.basename(os.path.dirname(os.path.dirname(latest_path)))
    code = profile_dir.split("|")[0].strip()      # "CB_ABC"
    return code.replace("CB_", "") or profile_dir


def main():
    print("check_rolling_files.py — archive retired 23 Sep 2026.")
    print("Slack is the permanent channel record; _LATEST.md is a short, recent,")
    print("other-people-only working file (old entries drop out, not compressed).")
    print("No _ARCHIVE.md pair to check. Nothing to do.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
