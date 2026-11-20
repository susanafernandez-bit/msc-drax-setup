#!/usr/bin/env python3
"""Emit the daily-brief utilisation line from the OFFICIAL Certinia figures.

Reads ``official_utilisation_as_at_*.csv`` (written by
refresh_personal_utilisation.py from Certinia's Utilization Result object,
the source the official reports read), computes the rolling 8-week billable %
against the 70% target, and prints the blockquote line only when the figure
is more than FIRE_MARGIN points under target. Within the margin it prints
ABOVE_TARGET and the brief carries no line.

Why the margin: the figure is always visible on the dashboard tile, and a
brief line that prints every morning over a standing gap becomes wallpaper
inside a fortnight (set 10 November 2026, the consultant's call). Silence
means within reach, not above target.

The timecard CSV (category split) is still read for the "main drag" clause:
the biggest non-billable category across the recent weeks.

Kept unchanged for gather_dashboard.py until its phase 2 switch to the
official basis: FLOOR, latest_csv, read_rows, rolling_four_weeks, and the
category constants. Those answer "where did the time go"; this file's main
now answers "where am I against target" from the official numbers.

    python3 .claude/scripts/brief_utilisation.py
    python3 .claude/scripts/brief_utilisation.py --json   # {line, pct, fired, target}
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import json
import re
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parents[1]
UTIL_DIR = ROOT / "Claude | Admin" / "Admin | Utilisation"

# --- official basis (set 10 November 2026) ---------------------------------
TARGET = 70      # percent billable; 80% total customer is the composite target,
                 # and equals billable while credited hours read zero
FIRE_MARGIN = 5  # points under target before the brief line speaks
OFFICIAL_BILLABLE_WINDOW_WEEKS = 8  # 8-week rolling, the reporting convention
STALE_DAYS = 4   # the wrapper pulls daily, so an as-at date older than this
                 # means the pull has been failing silently (expired sf session,
                 # the known failure mode). Staleness always fires the line.

# --- legacy 4-week category basis, kept for gather_dashboard.py ------------
FLOOR = 60  # percent; the old floor, still imported by gather_dashboard.py
BILLABLE_CATS = ("own-accounts", "helping-others", "eac")
NONBILL_WORKING_CATS = ("admin", "internal", "training", "customer-travel")


def latest_csv() -> Path | None:
    """The TIMECARD csv (category split). Legacy basis; still the source of
    the main-drag clause and gather_dashboard's tile until phase 2."""
    files = sorted(glob.glob(str(UTIL_DIR / "utilisation_as_at_*.csv")))
    return Path(files[-1]) if files else None


def latest_official_csv() -> Path | None:
    files = sorted(glob.glob(str(UTIL_DIR / "official_utilisation_as_at_*.csv")))
    return Path(files[-1]) if files else None


def official_as_at(path: Path) -> dt.date | None:
    """The as-at date encoded in the official CSV's filename, e.g.
    official_utilisation_as_at_10Nov2026.csv → 2026-11-10."""
    m = re.search(r"as_at_(\d+[A-Za-z]{3}\d{4})\.csv$", path.name)
    if not m:
        return None
    try:
        return dt.datetime.strptime(m.group(1), "%d%b%Y").date()
    except ValueError:
        return None


def read_rows(path: Path):
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def rolling_eight_weeks_official(rows, today):
    """Official rolling 8-week billable %: sum billable and denominator
    (calendar hours less time-excluded) over the last 8 weeks with capacity,
    the current partial week included, matching a week-on-week read. The
    filter is on the DAY, never the week start: the official CSV runs to
    month end since 10 November 2026 (the capacity card needs the whole
    month), and a week-start filter would pull the future days of the
    current week into its denominator as zero-billable capacity."""
    by_week = {}
    for r in rows:
        d = dt.date.fromisoformat(r["Date"][:10])
        wk = d - dt.timedelta(days=d.weekday())
        if d > today:
            continue
        w = by_week.setdefault(wk, {"cal": 0.0, "excl": 0.0, "bill": 0.0, "cred": 0.0})
        w["cal"] += float(r["Calendar Hours"] or 0)
        w["excl"] += float(r["Time Excluded"] or 0)
        w["bill"] += float(r["Billable"] or 0)
        w["cred"] += float(r["Credited"] or 0)
    weeks = [w for w in sorted(by_week) if by_week[w]["cal"] > 0][-OFFICIAL_BILLABLE_WINDOW_WEEKS:]
    bill = sum(by_week[w]["bill"] for w in weeks)
    denom = sum(by_week[w]["cal"] - by_week[w]["excl"] for w in weeks)
    cred = sum(by_week[w]["cred"] for w in weeks)
    return bill, denom, cred, weeks


def rolling_four_weeks(rows, today):
    """Sum billable and working (leave-excluded) hours over the last 4 weeks
    that have working time. Weeks with zero working hours (partial/leave-only)
    are skipped so they don't drag the figure as artefacts.

    Legacy category basis, kept for gather_dashboard.py and the main-drag
    clause; not the utilisation figure."""
    by_week = {}
    for r in rows:
        ws = r["Week Start"]
        h = float(r["Hours"])
        cat = r["Category"]
        d = by_week.setdefault(ws, {"bill": 0.0, "work": 0.0, "nonbill": {}})
        if cat in BILLABLE_CATS:
            d["bill"] += h
            d["work"] += h
        elif cat in NONBILL_WORKING_CATS:
            d["work"] += h
            d["nonbill"][cat] = d["nonbill"].get(cat, 0.0) + h
        # leave + other-nonbill: excluded from working time
    # Last 4 weeks with working time, on or before today.
    weeks = [w for w in sorted(by_week, reverse=True)
             if w <= today.isoformat() and by_week[w]["work"] > 0][:4]
    bill = sum(by_week[w]["bill"] for w in weeks)
    work = sum(by_week[w]["work"] for w in weeks)
    # Biggest non-billable category across the window, as a per-week rate.
    nonbill = {}
    for w in weeks:
        for cat, h in by_week[w]["nonbill"].items():
            nonbill[cat] = nonbill.get(cat, 0.0) + h
    driver = max(nonbill, key=nonbill.get) if nonbill else None
    driver_rate = (nonbill[driver] / len(weeks)) if driver and weeks else 0.0
    return bill, work, weeks, driver, driver_rate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--target", type=int, default=TARGET)
    ap.add_argument("--margin", type=int, default=FIRE_MARGIN)
    a = ap.parse_args()

    opath = latest_official_csv()
    if opath is None:
        msg = "no official utilisation CSV yet — run refresh_personal_utilisation.py first"
        if a.json:
            print(json.dumps({"fired": False, "error": msg}))
        else:
            print(f"NO_CSV: {msg}")
        return

    today = dt.date.today()
    orows = read_rows(opath)
    bill, denom, cred, weeks = rolling_eight_weeks_official(orows, today)
    if not denom:
        msg = "official utilisation CSV has no capacity rows in window"
        if a.json:
            print(json.dumps({"fired": False, "error": msg}))
        else:
            print(f"NO_CSV: {msg}")
        return
    pct = round(bill / denom * 100)

    # Main drag: from the timecard CSV's category split (legacy basis, kept).
    drag = "no single drag"
    tpath = latest_csv()
    if tpath is not None:
        trows = read_rows(tpath)
        _, _, _, driver, driver_rate = rolling_four_weeks(trows, today)
        if driver:
            drag = f"{driver} ~{driver_rate:.0f}h/wk is the main drag"

    fired = pct < (a.target - a.margin)
    as_at = official_as_at(opath)
    stale = as_at is None or (today - as_at).days > STALE_DAYS
    if stale:
        # Staleness always fires, whatever the figure: the known failure mode
        # is the wrapper's daily pull failing silently on an expired sf
        # session, and a stale figure quoted without a date is worse than
        # no figure. The staleness clause replaces the drag clause, because
        # the pull is the actionable thing.
        date_txt = as_at.strftime("%d %b") if as_at else "an unreadable date"
        state = (f"{a.target - pct} points under the {a.target}% target"
                 if fired else f"within {a.margin} points of the {a.target}% target")
        line = (f"> 📉 **Utilisation** (Certinia official): rolling 8-wk {pct}% "
                f"billable, {state}. Figures as at {date_txt}: the daily pull "
                f"has not refreshed since, check the sf session.")
        fired = True
    elif fired:
        gap = a.target - pct
        line = (f"> 📉 **Utilisation** (Certinia official): rolling 8-wk {pct}% "
                f"billable, {gap} points under the {a.target}% target. {drag}.")
    else:
        line = "ABOVE_TARGET"

    if a.json:
        print(json.dumps({"fired": fired, "pct": pct, "target": a.target,
                          "margin": a.margin, "weeks": len(weeks),
                          "stale": stale,
                          "as_at": as_at.isoformat() if as_at else None,
                          "line": line}))
    else:
        print(line)


if __name__ == "__main__":
    main()
