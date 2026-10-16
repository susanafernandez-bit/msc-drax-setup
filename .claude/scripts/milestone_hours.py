#!/usr/bin/env python3
"""
Milestone hours: where an account sits against its monthly Assist package cap
(28 hours for most accounts, the contract's figure where it differs, set
per account in hours_ledger_config.json), read from the Salesforce time export.

Built 19 August 2026, phase 0 of the portfolio dashboard. It is deliberately
separable from the dashboard: the finding that prompted it came out of a CSV and
some arithmetic with nothing visual involved, so this half is useful on its own
and ships first.

WHAT THIS ANSWERS
    "How many of the package hours has this account used, right now, and by whom."

THE THING IT GETS RIGHT THAT NOTHING ELSE DOES: THE MONTH IS A MILESTONE
    Salesforce bills an Assist Core subscription in Milestones ("Month 21"), and
    a Milestone is NOT the calendar month. GYG's Month 20 ran 5 July to 1 August
    and Month 21 opened on 2 August. So a calendar-month view starts in the wrong
    place, and two milestones can legitimately contain the same week.
    On 19 August 2026 that mattered by 8.25 hours on GYG.

AND IT COUNTS EVERYONE, NOT JUST LEXIE
    `hours_ledger.py` is built from Lexie's own calendar, which is correct for a
    timesheet and wrong for a cap. A Configuration Specialist or TA can be
    sourced to an account without her knowing, and their hours draw on the same
    28. On GYG's Month 21, a Configuration Specialist's 8.00h was 37% of the milestone and
    invisible to the calendar-derived figure. Where the two disagree, THIS is the
    number that goes to a customer or an accounts team, and the ledger is the
    internal cross-check.

WHAT IT DOES NOT DO, AND WILL NOT GUESS AT
    - It cannot fetch the export. Salesforce is not connected. You download the
      CSV into the account's `[CODE]_Salesforce Exports` folder and this reads
      whichever one is newest.
    - It cannot tell you how many weeks are LEFT in the milestone. The export
      gives a milestone's start but never its end, so weeks-remaining needs the
      contract term end date, which lives nowhere machine-readable yet. It prints
      the start and the last week seen and stops there rather than inferring.
    - The most recent week in an export is usually incomplete, and the newest
      week is the one that decides whether a month is tight. Hence the loud
      as-at line: a figure without its date reads as current no matter how old.

SOURCES, DECLARED ONCE
    Accounts, folders and the 28.0 cap all come from `hours_ledger_config.json`,
    the same file `hours_ledger.py` reads. Do not add a second account table
    here. Two copies of that table drifting is what cost 7.75h on the July TIC
    ledger. `active: false` in that file is what keeps handed-over accounts (TIC,
    AG, EH) out of the default sweep while `--code TIC` still reads them.

    EAC engagements are excluded on purpose, not by accident. Expert Access has
    its own Salesforce project and its hours never touch a package cap, so
    reporting one against the cap would be meaningless. The test is whether the
    account's folder sits under `Claude | BoB`.

USAGE
    python3 .claude/scripts/milestone_hours.py                 # all live accounts
    python3 .claude/scripts/milestone_hours.py --code GYG      # one account
    python3 .claude/scripts/milestone_hours.py --code GYG --closed 5
    python3 .claude/scripts/milestone_hours.py --code GYG --file /path/to.csv
"""

import argparse
import csv
import json
import re
import sys
from datetime import datetime, date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = Path(__file__).resolve().parent / "hours_ledger_config.json"

# "Month 21" -> 21, so milestones sort numerically. Lexical sort puts Month 10
# before Month 2, which silently picks the wrong current milestone.
MONTH_RE = re.compile(r"^\s*Month\s+(\d+)\s*$", re.I)


def load_config():
    with open(CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    cap = float(cfg["monthly_budget_hours"])
    accounts = []
    for a in cfg["accounts"]:
        folder = a.get("folder") or ""
        # Assist Core only: an EAC engagement has no package cap to report against.
        if "Claude | BoB" not in folder:
            continue
        accounts.append(a)
    return cap, accounts


def pick_export(account, override=None):
    """Newest export by file date. Choosing on mtime is fine; REPORTING on it is
    not, see export_as_at below."""
    if override:
        p = Path(override)
        return p if p.is_file() else None
    folder = ROOT / account["folder"] / f"{account['code']}_Salesforce Exports"
    if not folder.is_dir():
        return None
    csvs = sorted(folder.glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
    return csvs[0] if csvs else None


# `as at 14Aug2026`, `as_at_31July2026`. Both forms are in use and there is no
# guarantee of either, hence the tolerant pattern and the None fallback.
FILENAME_DATE_RE = re.compile(r"as[ _]?at[ _]?(\d{1,2})([A-Za-z]{3,9})(\d{4})", re.I)


def export_as_at(path):
    """When the export was PULLED, taken from the filename.

    Do not use the file's modification date for this. Google Drive rewrites mtime
    when it syncs, so on 19 August 2026 an export pulled on the 14th reported as
    "saved today, 0 days ago", a six-day-old figure presented as current, which
    is the exact failure this script exists to prevent. The filename is written
    by Lexie and means what it says. Returns None when it cannot be read, and the
    caller then says so rather than substituting mtime.
    """
    m = FILENAME_DATE_RE.search(path.name)
    if not m:
        return None
    day, month, year = m.groups()
    for fmt in ("%d%b%Y", "%d%B%Y"):
        try:
            return datetime.strptime(f"{day}{month}{year}", fmt).date()
        except ValueError:
            continue
    return None


def parse_date(s):
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def read_export(path):
    """Read by HEADER NAME, never by position. GYG's export has no
    'Saturday Hours'/'Sunday Hours' columns while every other account's does, so
    positional reads break on one account out of four."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        try:
            hours = float(r.get("Total Hours") or 0)
        except ValueError:
            hours = 0.0
        out.append({
            "hours": hours,
            "start": parse_date(r.get("Start Date")),
            "end": parse_date(r.get("End Date")),
            "status": (r.get("Status") or "").strip(),
            "milestone": (r.get("Milestone") or "").strip(),
            "resource": (r.get("Resource") or "").strip() or "(unnamed)",
            "project": (r.get("Project") or "").strip(),
        })
    return out


def month_num(label):
    m = MONTH_RE.match(label or "")
    return int(m.group(1)) if m else None


def milestone_key(g):
    n = month_num(g["label"])
    return (g.get("term", 0), 0, n) if n is not None else (g.get("term", 0), 1, g["label"])


def assign_terms(rows):
    """Split the export into contract TERMS, because one export can hold two.

    A renewal opens a NEW Salesforce project and the milestone numbering starts
    again at Month 1. PBE's 14 August 2026 export holds both: the old term's
    Month 2 to Month 13 running to 18 July, then a new Month 1 opening 26 July
    after the renewal signed. Grouping on the label alone therefore did two wrong
    things at once. It summed the two terms' Month 1 into one figure, and because
    milestones sort numerically it called the dead Month 13 the current one and
    reported PBE at 2.50h when the live milestone held 4.75h and a different
    resource. See `pbe-salesforce-project-name`: a customer can have two projects.

    The Project column is authoritative where it exists: one project is one
    contract term, ordered by each project's earliest logged week. The
    Month 1 heuristic below is the fallback for exports with no Project column,
    and it is not sufficient on its own: on ZM's 12 October 2026 export the
    renewal project's Month 1 had NO logged time (September hours still went to
    the old project's Month 10), so no Month 1 ever appeared and the restart
    never fired. The script then called the old term's closing Month 10 the
    current milestone and reported 18.00h of 28h when the live milestone was the
    new project's Month 2 at 4.50h.

    The fallback rule is that a term restarts when a Month 1 appears in date
    order after a higher-numbered milestone. A new subscription term always
    begins at Month 1, which is why that is the test rather than "the number
    went down". Milestones legitimately overlap by a week or two and their
    numbers interleave, so any looser rule reads an overlap as a renewal.
    """
    projects = sorted({r["project"] for r in rows if r["project"]})
    if projects:
        firsts = {}
        for r in rows:
            if r["project"] and r["start"]:
                cur = firsts.get(r["project"])
                if cur is None or r["start"] < cur:
                    firsts[r["project"]] = r["start"]
        order = sorted(projects, key=lambda p: firsts.get(p, date.min))
        idx = {p: i for i, p in enumerate(order)}
        for r in rows:
            r["term"] = idx.get(r["project"], 0)
        return
    dated = sorted({(r["start"], month_num(r["milestone"]))
                    for r in rows if r["start"] and month_num(r["milestone"]) is not None})
    term, past_first_month = 0, False
    lookup = {}
    for dt, n in dated:
        if n == 1 and past_first_month:
            term += 1
            past_first_month = False
        if n > 1:
            past_first_month = True
        lookup[(dt, n)] = term
    for r in rows:
        r["term"] = lookup.get((r["start"], month_num(r["milestone"])), 0)


def fill_empty_milestones(groups):
    """Put back the milestones that have NO time rows at all.

    A month with zero logged hours does not appear in the export, because the
    export is a list of time entries and there were none. Grouping alone
    therefore drops it, and "last 3 closed" then reads over the top of it as if
    the months were contiguous: on 19 August 2026 that hid two different
    accounts' empty months, each a full contract month at 0.00h of the cap. A zero month
    is the strongest churn signal a subscription has, so it must never be the
    thing the report is quietest about.

    Only interior gaps are filled, between the lowest and highest numbered
    milestone actually present. Nothing is invented past the end.

    Gaps are filled WITHIN a term, never across one. Two terms each starting at
    Month 1 would otherwise have the whole of the old term's range filled in as
    zero months.
    """
    for term in {g.get("term", 0) for g in groups}:
        nums = sorted(month_num(g["label"]) for g in groups
                      if g.get("term", 0) == term and month_num(g["label"]) is not None)
        if len(nums) < 2:
            continue
        have = set(nums)
        for n in range(nums[0], nums[-1] + 1):
            if n not in have:
                groups.append({
                    "label": f"Month {n}", "hours": 0.0, "by_resource": {},
                    "first_week": None, "last_week": None, "empty": True, "term": term,
                })
    return sorted(groups, key=milestone_key)


def summarise(rows):
    """Group into milestones. The Milestone label on each row is authoritative:
    Salesforce has already assigned that week to a contract month, which is why
    two milestones can both contain the same calendar week.

    Keyed on (term, label), not label alone, so a renewal's Month 1 is not added
    to the previous term's Month 1."""
    assign_terms(rows)
    groups = {}
    for r in rows:
        g = groups.setdefault((r["term"], r["milestone"]), {
            "hours": 0.0, "starts": [], "ends": [], "by_resource": {}, "term": r["term"],
        })
        g["hours"] += r["hours"]
        if r["start"]:
            g["starts"].append(r["start"])
        if r["end"]:
            g["ends"].append(r["end"])
        g["by_resource"][r["resource"]] = g["by_resource"].get(r["resource"], 0.0) + r["hours"]
    for (_term, label), g in groups.items():
        g["label"] = label
        g["first_week"] = min(g["starts"]) if g["starts"] else None
        g["last_week"] = max(g["ends"]) if g["ends"] else None
        g["empty"] = False
    return fill_empty_milestones(list(groups.values()))


def fmt_pct(hours, cap):
    return f"{hours / cap * 100:.0f}%" if cap else "n/a"


def bar(hours, cap, width=20):
    filled = min(int(round(hours / cap * width)), width) if cap else 0
    over = hours > cap
    return ("█" * filled).ljust(width, "·") + ("  OVER CAP" if over else "")


def report(account, cap, closed_count, override=None):
    code = account["code"]
    path = pick_export(account, override)
    print(f"\n{'=' * 66}")
    print(f"{code} · {account['name']}")
    print("=" * 66)

    if not path:
        print(f"  No export found in {account['code']}_Salesforce Exports.")
        print("  Download one from Salesforce and save it there, then re-run.")
        return

    rows = read_export(path)
    if not rows:
        print(f"  Export is empty: {path.name}")
        return

    as_at = export_as_at(path)
    latest_week = max((r["end"] for r in rows if r["end"]), default=None)
    latest_start = max((r["start"] for r in rows if r["start"]), default=None)
    print(f"  Export : {path.name}")
    # ONE date, not two. The filename's "as at" is the data cut-off, which is the
    # last Friday, not the day the file was downloaded. It therefore says the same
    # thing the data's own last week says, and printing both invited the reader to
    # treat one as freshness and the other as coverage when they are one fact. The
    # data is authoritative here and the filename is only a cross-check on it.
    #
    # The cut-off is the last week with time LOGGED, nothing more. Do not dress it
    # up as an approvals lag: every row in all four exports on 19 August 2026 was
    # Approved and the current week simply had no rows, because a timecard is
    # filled in at the end of its week. That distinction decides what to do about
    # it. A lag is waited out, an unlogged week is logged.
    if latest_week:
        behind = (date.today() - latest_week).days
        print(f"  Covers : to the week ending {latest_week:%-d %b %Y}, which is the"
              " last week with time logged against it")
        if behind > 0:
            print(f"           Anything worked in the {behind} days since is not in the"
                  " figures below, whether or not it has been logged yet")
    if as_at and latest_week and abs((latest_week - as_at).days) > 7:
        print(f"  Warning: the filename says {as_at:%-d %b %Y} but the data runs to"
              f" {latest_week:%-d %b %Y}. One of the two is wrong, and the data wins.")
    elif not as_at:
        print("  Note   : no 'as at' date in the filename, so there is nothing to"
              " cross-check the coverage against.")

    odd = sorted({r["status"] for r in rows if r["status"] and r["status"] != "Approved"})
    if odd:
        print(f"  Note   : contains non-Approved rows ({', '.join(odd)}), which are included in the totals")

    all_ms = summarise(rows)
    if not all_ms:
        print("  No milestones found.")
        return

    # Only the current term counts against a cap. The previous term's milestones
    # belong to a closed contract and are reported as history, not as position.
    terms = sorted({g["term"] for g in all_ms})
    ms = [g for g in all_ms if g["term"] == terms[-1]]
    if len(terms) > 1:
        prior = [g for g in all_ms if g["term"] == terms[-2]]
        prior_end = max((g["last_week"] for g in prior if g["last_week"]), default=None)
        # No "restarts at Month 1 on X" claim here: a renewed term whose Month 1
        # had no logged time never shows a Month 1, so the first milestone
        # present can be Month 2 and the CURRENT line below carries the real
        # first-logged date anyway.
        print("\n  RENEWED: this export holds two Salesforce projects, so the"
              " milestone numbering restarts.")
        print(f"    Everything below is the CURRENT term only. The previous term ran"
              f"{f' to {prior_end:%-d %B %Y}' if prior_end else ''} across"
              f" {len(prior)} milestones and is not counted in it.")

    # "first time logged", not "open since". The export shows which weeks have
    # time in them, and nothing about when a milestone actually started or ended.
    # A quiet month with time in its final week only therefore looks like a
    # one-week milestone: ZM's Month 8 and COT's Month 10 both read that way on
    # 19 August 2026 when both in fact ran the full 5 July to 1 August, the same
    # four weeks as GYG's Month 20. Milestones are aligned to a calendar shared
    # across accounts rather than to each customer's own anniversary, which is
    # what makes that cross-check possible and a logged span misleading.
    current = ms[-1]
    if current["first_week"]:
        print(f"\n  CURRENT: {current['label']}, first time logged"
              f" {current['first_week']:%-d %B %Y}")
    else:
        print(f"\n  CURRENT: {current['label']}")
    used, left = current["hours"], cap - current["hours"]
    print(f"    {used:>6.2f}h of {cap:.0f}h   {fmt_pct(used, cap):>4}   "
          f"{'OVER by' if left < 0 else 'left'} {abs(left):.2f}h")
    print(f"    {bar(used, cap)}")
    print("    The milestone's END date is not in the export, so weeks remaining is unknown.")

    print("\n    Who used it:")
    for name, hrs in sorted(current["by_resource"].items(), key=lambda kv: -kv[1]):
        share = f"{hrs / used * 100:.0f}%" if used else "n/a"
        print(f"      {name:<24} {hrs:>6.2f}h  {share:>4}")

    closed = ms[:-1][-closed_count:] if closed_count else []
    if closed:
        print(f"\n  LAST {len(closed)} CLOSED:   (dates are the weeks with time"
              " logged, not the milestone's own start and end)")
        for g in closed:
            if g.get("empty"):
                print(f"    {g['label']:<10} {0.0:>6.2f}h  {'0%':>4}   nothing logged for the whole month")
                continue
            span = (f"{g['first_week']:%-d %b} to {g['last_week']:%-d %b %Y}"
                    if g["first_week"] and g["last_week"] else "")
            print(f"    {g['label']:<10} {g['hours']:>6.2f}h  {fmt_pct(g['hours'], cap):>4}   {span}")

    # Raised separately from the table above, because a zero month older than the
    # closed window would otherwise never be seen at all.
    zeros = [g["label"] for g in ms if g.get("empty")]
    if zeros:
        print(f"\n  ZERO MONTHS: {', '.join(zeros)}. No time logged against the"
              " subscription at all.")
        print("    A paid month with nothing delivered. Worth a reason on the"
              " health note, whether the account was parked, reassigned or quiet.")


def main():
    ap = argparse.ArgumentParser(description="Milestone hours against the monthly Assist package cap.")
    ap.add_argument("--code", help="One account code (GYG, ZM, COT, PBE). Default: all live accounts.")
    ap.add_argument("--closed", type=int, default=3, help="How many closed milestones to show (default 3).")
    ap.add_argument("--file", help="Read this export instead of the newest one. Needs --code.")
    args = ap.parse_args()

    cap, accounts = load_config()

    if args.code:
        wanted = [a for a in accounts if a["code"].upper() == args.code.upper()]
        if not wanted:
            codes = ", ".join(a["code"] for a in accounts)
            sys.exit(f"Unknown code {args.code!r}. Assist Core accounts in the config: {codes}")
    else:
        if args.file:
            sys.exit("--file needs --code, so it is clear which account the export belongs to.")
        wanted = [a for a in accounts if a.get("active")]

    print(f"\nMilestone hours against the monthly cap (default {cap:.0f}h; per-account where set).")
    print("The month is a Salesforce Milestone, not the calendar month.")
    for a in wanted:
        report(a, a.get("monthly_budget_hours", cap), args.closed, args.file)
    print()


if __name__ == "__main__":
    main()
