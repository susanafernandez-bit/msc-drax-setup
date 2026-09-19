#!/usr/bin/env python3
"""Emit the daily-brief utilisation line from the latest personal-utilisation CSV.

Reads the CSV written by refresh_personal_utilisation.py, computes the rolling
4-week billable % (leave-excluded), compares to FLOOR, and prints either the
blockquote line (below floor) or ABOVE_FLOOR (at/above floor). The brief skill
runs this in Step 1b-iii, passes --utilisation to scaffold_brief.py iff a line
printed, and pastes the line into the template placeholder.

Why a script and not inline maths: same reason as hours_ledger.py and email_age.py
— the figure is computed outside the conversation, testable and repeatable, and
the model only places the output.

    python3 .claude/scripts/brief_utilisation.py
    python3 .claude/scripts/brief_utilisation.py --json   # {line, pct, floor, fired}
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import os
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parents[1]
UTIL_DIR = ROOT / "Claude | Admin" / "Admin | Utilisation"

FLOOR = 60  # percent; matches the published account under-utilisation threshold
BILLABLE_CATS = ("own-accounts", "helping-others", "eac")
NONBILL_WORKING_CATS = ("admin", "internal", "training", "customer-travel")


def latest_csv() -> Path | None:
    files = sorted(glob.glob(str(UTIL_DIR / "Lexie_utilisation_as_at_*.csv")))
    return Path(files[-1]) if files else None


def read_rows(path: Path):
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def rolling_four_weeks(rows, today):
    """Sum billable and working (leave-excluded) hours over the last 4 weeks
    that have working time. Weeks with zero working hours (partial/leave-only)
    are skipped so they don't drag the figure as artefacts."""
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
    ap.add_argument("--floor", type=int, default=FLOOR)
    a = ap.parse_args()

    path = latest_csv()
    if path is None:
        msg = "no utilisation CSV yet — run refresh_personal_utilisation.py first"
        if a.json:
            import json
            print(json.dumps({"fired": False, "error": msg}))
        else:
            print(f"NO_CSV: {msg}")
        return

    rows = read_rows(path)
    today = dt.date.today()
    bill, work, weeks, driver, driver_rate = rolling_four_weeks(rows, today)
    pct = round(bill / work * 100) if work else 0

    fired = pct < a.floor
    if fired and work:
        drag = f"{driver} ~{driver_rate:.0f}h/wk is the main drag" if driver else "no single drag"
        line = (f"> 📉 **Utilisation** (Certinia actuals): rolling 4-wk {pct}% "
                f"billable, below your {a.floor}% floor. {drag}.")
    else:
        line = "ABOVE_FLOOR"

    if a.json:
        import json
        print(json.dumps({"fired": fired, "pct": pct, "floor": a.floor,
                          "weeks": len(weeks), "line": line}))
    else:
        print(line)


if __name__ == "__main__":
    main()
