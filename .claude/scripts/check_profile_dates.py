#!/usr/bin/env python3
"""Check that every account profile carries a readable staleness marker.

The daily brief's Step 2c reads `_Last major profile update: [date]_` from the
bottom of each profile to decide whether an account is stale. Two ways that
silently returns a wrong answer, both found live on 4 August 2026:

  1. The line is absent entirely (QRS, added that morning). Nothing to read, so
     the brief either reports the account stale forever or infers a date from
     somewhere else.
  2. The line is present but is NOT the newest date in the footer, because a
     later `_Updated [date]_` line was added above it without moving the marker
     (JKL read 29 July while the footer's newest entry was 30 July). From
     2 November 2026 the same fault covers the top block's bold form too: a
     `**Last Updated**: [date]` line moved forward while the marker stayed put
     (AMY read 23 October while the top block said 1 November).

Both fail quietly: the brief still prints a date, it is just the wrong one.
This check reports and stops. It never edits a profile.

From 14 August 2026 it also checks a second line, `_Product announcements checked:
[date]_`, added when the help centre came out of the daily brief. Step 2c part 3
reads it to decide whether to raise the announcements-sweep row, so a missing or
unreadable line has the same failure mode as a missing staleness marker: the check
cannot run and nothing says so. Only active accounts are checked, and the literal
`never` is valid, meaning a sweep is due.

Exit codes:
  0  every profile has a marker and it is the newest date in the file, and every
     active profile has a readable announcements stamp
  1  one or more profiles have a missing or out-of-date marker, or an active
     profile is missing a readable announcements stamp
  2  structural problem (no profiles found)
"""

import json
import re
import sys
from datetime import date
from pathlib import Path

BOB = Path("Claude | BoB")
CONFIG_PATH = Path(".claude") / "scripts" / "hours_ledger_config.json"

MARKER = re.compile(r"_Last major profile update:\s*(.+?)(?:\.)?_", re.IGNORECASE)
# Added 14 August 2026 with the ad hoc help centre sweep. The brief's Step 2c
# part 3 reads this line to decide whether to raise the announcements row, so a
# missing line has the same failure mode as a missing staleness marker: the check
# silently cannot run. `never` is a legitimate value and means a sweep is due.
# Deliberately carries NO word from STAMP_WORDS, so it can never be mistaken for
# an update stamp and pull the staleness comparison forward.
ANNOUNCE = re.compile(r"_Product announcements checked:\s*(.+?)(?:\.)?_", re.IGNORECASE)
# What makes a footer line an update stamp rather than just a line with a date in it.
STAMP_WORDS = re.compile(
    r"\b(updated|update|rebuilt|rebuild|prior updates|previous update)\b", re.IGNORECASE
)
# The top block's bold label line: `**Last Updated**: 1 November 2026 (...)`.
# The bold wraps only the label, not the date or the prose, so this needs its
# own pattern rather than a wrapper test. Added 2 November 2026.
BOLD_STAMP = re.compile(r"\*\*\s*Last Updated\s*\*\*", re.IGNORECASE)
# Any date written the way the profiles write them: "30 July 2026".
LONG_DATE = re.compile(
    r"\b(\d{1,2})\s+"
    r"(January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+(\d{4})\b",
    re.IGNORECASE,
)
MONTHS = {
    m.lower(): i
    for i, m in enumerate(
        [
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December",
        ],
        start=1,
    )
}

# Accounts that are not the consultant's. Still checked, because a wrong date
# on a handed-over account is still a wrong date, but reported as a note not a
# fault. The notes live in the gitignored ledger config (per-account
# `not_mine_note`), never hardcoded here: handovers are personal facts and this
# file ships.
def load_not_mine():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as fh:
            cfg = json.load(fh)
    except OSError:
        return {}
    return {
        a["code"].lower(): a["not_mine_note"]
        for a in cfg.get("accounts", [])
        if a.get("not_mine_note")
    }


def parse_dates(text):
    out = []
    for day, month, year in LONG_DATE.findall(text):
        try:
            out.append(date(int(year), MONTHS[month.lower()], int(day)))
        except ValueError:
            continue
    return out


def stamp_dates(text):
    """Dates from update-stamp lines only.

    A stamp is either an italic footer line that says it is an update, a rebuild
    or a previous update (`_Updated 30 July 2026: ..._`, `_Profile rebuilt 21
    July 2026 ..._`, `_Prior updates: 15 July 2026, ..._`) or the top block's
    bold label line (`**Last Updated**: 1 November 2026 (...)`). Anything else
    carrying a date (a next-meeting line, a deadline, a due date) is not a
    stamp and must not be compared against the marker.
    """
    out = []
    for line in text.splitlines():
        line = line.strip()
        # Strip blockquote markers first: the top block's bold line is written
        # as `> **Last Updated**: ...` inside a quote, and the `>` would defeat
        # both wrapper tests below.
        line = line.lstrip("> ").strip()
        if line.startswith("_") and line.endswith("_"):
            # Strip the italic underscores BEFORE the word test. `_` is a word
            # character to `re`, so `\bupdated` never matches `_Updated` at the
            # start of a line, and every stamp written in JKL's style was
            # silently skipped. Caught on the second test run: JKL's real 30
            # July fault stopped being reported the moment the false-positive
            # fix went in.
            inner = line.strip("_").strip()
            if not STAMP_WORDS.search(inner):
                continue
        elif BOLD_STAMP.search(line):
            # The bold form wraps only the label, not the whole line, so a
            # start/end wrapper test cannot see it. Match the label itself.
            # Found 2 November 2026 on AMY: a 1 November `**Last Updated**`
            # line sat above a 23 October marker and the check passed, because
            # this form was invisible to it.
            inner = line
        else:
            continue
        # A date in the future is a deadline quoted in the stamp's prose (XYZ's
        # 9 September 2026 stamp mentions a possible 1 June 2027 Flow Builder
        # deadline extension), not the date the update happened. Counted, it
        # makes the account look stale against a date that has not arrived yet,
        # and the profile can never pass. Found 29 September 2026.
        out.extend(d for d in parse_dates(inner) if d <= date.today())
    return out


def main():
    profiles = sorted(BOB.glob("*/CB_* | Profile/*-account-profile.md"))
    if not profiles:
        print("🔴 No account profiles found. Run from the workspace root.")
        return 2

    faults, notes, announce_missing = [], [], []
    not_mine = load_not_mine()

    for path in profiles:
        code = path.name.split("-")[0].lower()
        text = path.read_text(encoding="utf-8")
        label = not_mine.get(code)

        # The announcements stamp is checked FIRST, before any `continue` below
        # can skip it. Only an active account needs one: a handed-over profile is
        # nobody's sweep target, and flagging it would pull the brief's oldest-stamp
        # figure onto an account that is not Lexie's.
        if not label:
            am = ANNOUNCE.search(text)
            if not am:
                announce_missing.append(
                    f"{code.upper()}: no `_Product announcements checked:` line, so the "
                    f"brief's Step 2c part 3 cannot tell when this account was last swept"
                )
            else:
                val = am.group(1).strip()
                if not parse_dates(val) and "never" not in val.lower():
                    announce_missing.append(
                        f"{code.upper()}: announcements stamp present but unreadable → {val[:50]!r} "
                        f"(needs a long date like '31 July 2026', or the literal 'never')"
                    )

        match = MARKER.search(text)
        if not match:
            msg = f"{code.upper()}: no `_Last major profile update:` line at all"
            (notes if label else faults).append(f"{msg} ({label})" if label else msg)
            continue

        # A second `Last major profile update` line is a fault even when the first
        # one is current: the daily brief's staleness check may read either one.
        # Seen live: a stale duplicate sat below a fresh marker and the brief
        # reported the account weeks stale while the profile was two days old.
        # The old line belongs in the footer as a `_Previous update:` entry instead.
        duplicates = MARKER.findall(text)
        if len(duplicates) > 1:
            msg = (
                f"{code.upper()}: {len(duplicates)} `_Last major profile update:` lines — "
                f"the brief may read a stale one; demote the older to `_Previous update:`"
            )
            (notes if label else faults).append(f"{msg} ({label})" if label else msg)

        marker_dates = parse_dates(match.group(1))
        if not marker_dates:
            msg = f"{code.upper()}: marker present but no readable date in it → {match.group(1)[:60]!r}"
            (notes if label else faults).append(f"{msg} ({label})" if label else msg)
            continue

        marker_date = max(marker_dates)
        # Compare only against other UPDATE STAMPS, never against every date in
        # the file or even in the footer. Profiles carry meeting dates, due dates
        # and deadlines in prose, and a "next WIP 25 December" line sitting in the
        # footer read as an update stamp on the first test run and reported ABC as
        # 150 days stale. So a candidate line has to look like a stamp: wrapped in
        # italics and saying it is an update or a rebuild.
        newest = max(stamp_dates(text), default=marker_date)

        if newest > marker_date:
            msg = (
                f"{code.upper()}: marker says {marker_date:%-d %B %Y} but the footer's "
                f"newest date is {newest:%-d %B %Y} → the brief reads this account "
                f"{(newest - marker_date).days} day(s) staler than it is"
            )
            (notes if label else faults).append(f"{msg} ({label})" if label else msg)

    total = len(profiles)
    if faults:
        print(f"🔴 {len(faults)} of {total} profiles have a staleness-marker problem:")
        for f in faults:
            print(f"   - {f}")
    else:
        print(f"🟢 All {total} profiles carry a marker and it is the newest date in the footer.")

    if announce_missing:
        print(f"\n🔴 {len(announce_missing)} active profile(s) have an announcements-stamp problem:")
        for a in announce_missing:
            print(f"   - {a}")
    else:
        print("🟢 Every active profile carries a readable `_Product announcements checked:` stamp.")

    if notes:
        print("\nNotes (accounts that are not Lexie's, reported but not a fault):")
        for n in notes:
            print(f"   - {n}")

    print("\nFix: move the `_Last major profile update:` line's date forward, or add the")
    print("line above the footer's other `_Updated ..._` entries. For an announcements")
    print("stamp, add `_Product announcements checked: [date or never]_` at the end of the")
    print("footer. Do not edit a profile from a check — this reports only.")

    return 1 if (faults or announce_missing) else 0


if __name__ == "__main__":
    sys.exit(main())
