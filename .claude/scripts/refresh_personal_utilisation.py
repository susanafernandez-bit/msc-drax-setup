#!/usr/bin/env python3
"""Refresh personal utilisation from Certinia.

Two pulls, answering two different questions (set 10 November 2026):

1. The OFFICIAL figures: Certinia's Utilization Result object, the finished
   daily numbers the official reports read (capacity, billable, credited,
   time-excluded). Certinia computes these nightly, including the leave
   rules, sick exclusion, public holidays and the 7.5h capacity day; this
   script copies them and never recomputes them. Written to
   ``official_utilisation_as_at_*.csv``; brief_utilisation.py reads this for
   the rolling 8-week billable % against the 70% target.
2. The TIMECARD category split: your own timecards across all projects with
   the billable flag, classified into own-accounts / helping-others / eac /
   admin / internal / training / travel / leave. This answers "where did the
   time go", feeds the capacity card's internal hold and the brief's
   category breakdown, and is deliberately NOT the utilisation figure.

Queries go through the Salesforce CLI (``sf``) directly, same as
refresh_salesforce_hours.py: auth is the cached CLI login (alias ``prod``), so
it runs headless with no tam-ops dependency. ``sf org login web --alias prod``
is only needed when the cached session expires.

Run weekly alongside refresh_salesforce_hours.py for the full pull; the
wrapper (run-daily-brief.sh) runs ``--official-only`` every morning so the
official CSV is never more than a day old:

    python3 "<DRIVE>/.claude/scripts/refresh_personal_utilisation.py" [--dry-run]
    python3 "<DRIVE>/.claude/scripts/refresh_personal_utilisation.py" --official-only
"""

import argparse
import calendar
import csv
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

TARGET_ORG = "prod"


def run_sf_query(soql):
    """Run a SOQL query through the Salesforce CLI and return rows as dicts.
    The CLI's CSV keeps the field paths exactly as written in the query."""
    if shutil.which("sf") is None:
        print("❌ sf (Salesforce CLI) not found. Install it: brew install sf")
        sys.exit(1)
    env = dict(os.environ)
    env["SF_DISABLE_LOG_FILE"] = "true"
    result = subprocess.run(
        ["sf", "data", "query", "--query", soql,
         "--result-format", "csv", "--target-org", TARGET_ORG],
        capture_output=True, text=True, timeout=180, env=env,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip()[:500])
    lines = result.stdout.splitlines()
    if not lines:
        return []
    return list(csv.DictReader(lines))


def to_bool(value):
    """The CLI's CSV renders booleans as the words 'true'/'false'; bool('false')
    would be True, so convert on the word, never with bool()."""
    return str(value).strip().lower() in ("true", "1")

# --- locations --------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parents[1]  # the "00 AVS Claude Code" drive root
OUT_DIR = ROOT / "Claude | Admin" / "Admin | Utilisation"
CONSULTANT_CFG = SCRIPT_DIR.parent / ".consultant"
LEDGER_CONFIG = SCRIPT_DIR / "hours_ledger_config.json"


def _load_consultant():
    """Read identity (resource name, email) from .consultant."""
    with open(CONSULTANT_CFG, encoding="utf-8") as f:
        return json.load(f)


def _own_account_keywords():
    """Derive the account-matching keywords from hours_ledger_config.json.

    Each account's `names` list holds the matching strings; the first is the
    stable legal-entity fragment that survives renewals. Falls back to the
    `name` field if `names` is absent.
    """
    with open(LEDGER_CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    kws = []
    for a in cfg.get("accounts", []):
        if not a.get("active"):
            continue
        if "BoB" not in a.get("folder", ""):
            continue  # EAC accounts are not "own accounts" for the split
        names = a.get("names") or [a.get("name")]
        for n in names:
            if n:
                kws.append(str(n))
    return tuple(kws)


CONSULTANT = _load_consultant()
RESOURCE = CONSULTANT["sf_resource_name"]
OWN_ACCOUNT_KEYWORDS = _own_account_keywords()
DAYS_BACK = 140                   # ~20 weeks: a stable rolling 4-wk plus history
EAC_MARKER = "Expert Access"


def _display_names():
    """(keyword, friendly label) pairs for every account in the ledger config,
    active or not, so the CSV's Display column reads in account names rather
    than legal entities (a legal-entity string → the account code and name)."""
    with open(LEDGER_CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    pairs = []
    for a in cfg.get("accounts", []):
        label = f"{a.get('code', '')} · {a.get('name', '')}".strip(" ·")
        for n in (a.get("names") or [a.get("name")]):
            if n:
                pairs.append((str(n), label))
    return tuple(pairs)


DISPLAY_NAMES = _display_names()


def display_name(project: str) -> str:
    for kw, label in DISPLAY_NAMES:
        if kw in (project or ""):
            return label
    return project or ""


def classify(project: str, billable: bool) -> str:
    """Map a timecard row to a category for the split."""
    p = project or ""
    if "Workday" in p:
        return "leave"           # PTO / Sick / Leave all arrive under Workday (2026)
    if "Admin" in p:
        return "admin"
    if "Internal Meetings" in p or "Internal Projects" in p:
        return "internal"
    if "Training" in p:
        return "training"
    if "Travel" in p:
        return "customer-travel"   # onsite travel, esp. clients outside Sydney
    if EAC_MARKER in p:
        return "eac"
    if billable:
        if any(kw in p for kw in OWN_ACCOUNT_KEYWORDS):
            return "own-accounts"
        return "helping-others"
    return "other-nonbill"


def query_timecards(since, today):
    """All of your timecards across all projects, with the billable flag."""
    q = (
        "SELECT pse__Start_Date__c, pse__End_Date__c, pse__Project__r.Name, "
        "pse__Milestone__r.Name, pse__Billable__c, pse__Exclude_from_Billing__c, "
        "pse__Total_Hours__c, pse__Status__c "
        "FROM pse__Timecard__c "
        f"WHERE pse__Resource__r.Name = '{RESOURCE}' "
        f"AND pse__Start_Date__c >= {since.isoformat()} "
        f"AND pse__Start_Date__c <= {today.isoformat()} "
        "ORDER BY pse__Start_Date__c DESC, pse__Project__r.Name"
    )
    df = run_sf_query(q)
    rows = []
    for r in df:
        hours = float(r.get("pse__Total_Hours__c") or 0)
        if hours <= 0:
            continue  # drop zero-hour placeholder rows
        project = str(r.get("pse__Project__r.Name") or "").strip()
        billable = to_bool(r.get("pse__Billable__c"))
        rows.append({
            "Week Start": str(r.get("pse__Start_Date__c") or "")[:10],
            "Project": project,
            "Display": display_name(project),
            "Milestone": str(r.get("pse__Milestone__r.Name") or "").strip(),
            "Billable": billable,
            "Exclude from Billing": to_bool(r.get("pse__Exclude_from_Billing__c")),
            "Hours": f"{hours:.2f}",
            "Status": str(r.get("pse__Status__c") or "").strip(),
            "Category": classify(project, billable),
        })
    return rows


def query_utilization_results(since, today):
    """Official daily utilisation rows from Certinia's Utilization Result
    object: the finished figures behind the official reports. Capacity is
    Certinia's own calendar model (contracted hours less public holidays,
    sick, medical and Recharge; annual leave stays in the denominator), so
    nothing here is recomputed locally. Days with zero calendar hours
    (weekends) carry nothing worth keeping."""
    q = (
        "SELECT pse__Date__c, pse__Calendar_Hours__c, "
        "pse__Billable_Timecard_Hours__c, pse__Credited_Timecard_Hours__c, "
        "pse__Non_Billable_Timecard_Hours__c, pse__Time_Excluded_Timecard_Hours__c "
        "FROM pse__Utilization_Result__c "
        f"WHERE pse__Resource__r.Name = '{RESOURCE}' "
        f"AND pse__Date__c >= {since.isoformat()} "
        f"AND pse__Date__c <= {today.isoformat()} "
        "ORDER BY pse__Date__c ASC"
    )
    df = run_sf_query(q)
    rows = []
    for r in df:
        date = str(r.get("pse__Date__c") or "")[:10]
        if not date:
            continue
        cal = float(r.get("pse__Calendar_Hours__c") or 0)
        if cal <= 0:
            continue
        rows.append({
            "Date": date,
            "Calendar Hours": f"{cal:.2f}",
            "Time Excluded": f"{float(r.get('pse__Time_Excluded_Timecard_Hours__c') or 0):.2f}",
            "Billable": f"{float(r.get('pse__Billable_Timecard_Hours__c') or 0):.2f}",
            "Credited": f"{float(r.get('pse__Credited_Timecard_Hours__c') or 0):.2f}",
            "Non Billable": f"{float(r.get('pse__Non_Billable_Timecard_Hours__c') or 0):.2f}",
        })
    return rows


def write_official_csv(rows, today, dry_run):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    name = f"official_utilisation_as_at_{today.strftime('%d%b%Y')}.csv"
    path = OUT_DIR / name
    if dry_run:
        print(f"  [dry-run] would write {name} ({len(rows)} daily rows)")
        return
    pattern = re.compile(r"^official_utilisation_as_at_.*\.csv$")
    for old in OUT_DIR.iterdir():
        if old.is_file() and pattern.match(old.name) and old.name != name:
            old.unlink()
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["Date", "Calendar Hours", "Time Excluded",
                                          "Billable", "Credited", "Non Billable"])
        w.writeheader()
        w.writerows(rows)
    print(f"  ✅ wrote {name} ({len(rows)} daily rows) → {OUT_DIR.relative_to(ROOT)}")


def summarise_official(rows, today):
    """Print the official figures: weekly, monthly and rolling 8 weeks,
    billable against the 70% target and total customer against 80.

    Weeks and months are cut at today (the pull runs to month end since
    10 November 2026 so the capacity card has the whole month; future
    calendar rows would otherwise print as zero-billable weeks and corrupt
    the rolling 8). The whole-month capacity lives in the dashboard's
    official_utilisation month block, not in this summary."""
    if not rows:
        print("  no official utilisation rows in window")
        return
    weeks = {}
    months = {}
    for r in rows:
        d = dt.date.fromisoformat(r["Date"])
        if d > today:
            continue  # future calendar rows: capacity for the card, never a utilisation week
        wk = d - dt.timedelta(days=d.weekday())
        w = weeks.setdefault(wk, {"cal": 0.0, "excl": 0.0, "bill": 0.0, "cred": 0.0})
        months_d = months.setdefault(d.strftime("%Y-%m"), {"cal": 0.0, "excl": 0.0, "bill": 0.0, "cred": 0.0})
        cal, excl = float(r["Calendar Hours"]), float(r["Time Excluded"])
        bill, cred = float(r["Billable"]), float(r["Credited"])
        for tgt in (w, months_d):
            tgt["cal"] += cal; tgt["excl"] += excl
            tgt["bill"] += bill; tgt["cred"] += cred

    print("\n=== official utilisation (Certinia Utilization Result) ===")
    print(f"  {'week':12s} {'denom':>6s} {'bill':>6s} {'bill%':>6s} {'total%':>7s}")
    for wk in sorted(weeks):
        w = weeks[wk]
        denom = w["cal"] - w["excl"]
        bp = w["bill"]/denom*100 if denom else 0
        tp = (w["bill"]+w["cred"])/denom*100 if denom else 0
        print(f"  {wk.isoformat():12s} {denom:6.1f} {w['bill']:6.1f} {bp:5.0f}% {tp:6.0f}%")
    print("\n  monthly:")
    for m in sorted(months):
        w = months[m]
        denom = w["cal"] - w["excl"]
        bp = w["bill"]/denom*100 if denom else 0
        tp = (w["bill"]+w["cred"])/denom*100 if denom else 0
        print(f"    {m}: billable {w['bill']:.1f}/{denom:.1f} = {bp:.0f}% | total customer {tp:.0f}%")
    last8 = sorted(weeks)[-8:]
    c8 = sum(weeks[w]["cal"] - weeks[w]["excl"] for w in last8)
    b8 = sum(weeks[w]["bill"] for w in last8)
    r8 = sum(weeks[w]["cred"] for w in last8)
    if c8:
        print(f"\n  rolling 8 weeks: billable {b8:.1f}/{c8:.1f} = {b8/c8*100:.0f}% "
              f"(target 70) | total customer {(b8+r8)/c8*100:.0f}% (target 80)")


def write_csv(rows, today, dry_run):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    name = f"utilisation_as_at_{today.strftime('%d%b%Y')}.csv"
    path = OUT_DIR / name
    if dry_run:
        print(f"  [dry-run] would write {name} ({len(rows)} rows)")
        return
    # Remove prior dated CSVs so only the latest remains.
    pattern = re.compile(r"^utilisation_as_at_.*\.csv$")
    for old in OUT_DIR.iterdir():
        if old.is_file() and pattern.match(old.name) and old.name != name:
            old.unlink()
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["Week Start", "Project", "Display", "Milestone",
                                          "Billable", "Exclude from Billing", "Hours",
                                          "Status", "Category"])
        w.writeheader()
        w.writerows(rows)
    print(f"  ✅ wrote {name} ({len(rows)} rows) → {OUT_DIR.relative_to(ROOT)}")


def summarise(rows, today):
    """Print the split, the two billable-% formulas, and the rolling 4 weeks."""
    if not rows:
        print("  no non-zero timecards in window")
        return

    by_cat = {}
    for r in rows:
        cat = r["Category"]
        by_cat.setdefault(cat, 0.0)
        by_cat[cat] += float(r["Hours"])

    total = sum(by_cat.values())
    billable = by_cat.get("own-accounts", 0) + by_cat.get("helping-others", 0) + by_cat.get("eac", 0)
    leave = by_cat.get("leave", 0)
    nonbill_working = total - billable - leave  # admin + internal + training + other

    print("\n=== category split (full window) ===")
    order = ["own-accounts", "helping-others", "eac", "admin", "internal",
             "training", "customer-travel", "leave", "other-nonbill"]
    for cat in order:
        h = by_cat.get(cat, 0.0)
        if h:
            print(f"  {cat:16s} {h:6.1f}h  ({h/total*100:4.0f}%)")
    print(f"  {'total':16s} {total:6.1f}h")

    print("\n=== billable % ===")
    if total:
        print(f"  inclusive (leave in denominator)   : {billable/total*100:.0f}%  ({billable:.1f}h / {total:.1f}h)")
    working = billable + nonbill_working
    if working:
        print(f"  leave-excluded (working time only) : {billable/working*100:.0f}%  ({billable:.1f}h / {working:.1f}h)")

    # Rolling 4 weeks (leave-excluded), most recent 4 week-starts <= today.
    by_week = {}
    for r in rows:
        ws = r["Week Start"]
        by_week.setdefault(ws, {"bill": 0.0, "work": 0.0})
        h = float(r["Hours"])
        if r["Category"] in ("own-accounts", "helping-others", "eac"):
            by_week[ws]["bill"] += h
            by_week[ws]["work"] += h
        elif r["Category"] != "leave":
            by_week[ws]["work"] += h
    weeks = sorted(by_week.keys(), reverse=True)[:4]
    print("\n=== rolling 4 weeks (leave-excluded) ===")
    roll_bill = roll_work = 0.0
    for ws in weeks:
        d = by_week[ws]
        roll_bill += d["bill"]
        roll_work += d["work"]
        pct = d["bill"]/d["work"]*100 if d["work"] else 0
        print(f"  wk {ws}: {d['bill']:5.1f}h / {d['work']:5.1f}h  ({pct:.0f}%)")
    if roll_work:
        print(f"  rolling 4-wk: {roll_bill:.1f}h / {roll_work:.1f}h  ({roll_bill/roll_work*100:.0f}%)")

    # Own-account hours (which of the five are drawing time).
    print("\n=== own-account billable hours ===")
    own = {}
    for r in rows:
        if r["Category"] == "own-accounts":
            own.setdefault(r["Project"], 0.0)
            own[r["Project"]] += float(r["Hours"])
    for p, h in sorted(own.items(), key=lambda kv: -kv[1]):
        print(f"  {p[:55]:57s} {h:5.1f}h")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="query and print, write nothing")
    ap.add_argument("--official-only", action="store_true",
                    help="refresh only the official Utilization Result CSV (the cheap "
                         "daily pull the wrapper runs); skip the timecard pull")
    args = ap.parse_args()

    today = dt.date.today()
    since = today - dt.timedelta(days=DAYS_BACK)
    # The official pull runs to month end (10 Nov 2026, the capacity card
    # needs the whole month): Certinia already holds the future calendar
    # rows, and every rolling-figure reader (brief_utilisation,
    # gather_dashboard) filters future weeks out, so the extension changes
    # the CSV's coverage, never the figures.
    month_end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    print(f"Refreshing personal utilisation for {RESOURCE}, "
          f"{since} → {month_end} (official, to month end)"
          f"{' [dry-run]' if args.dry_run else ''}"
          f"{' [official-only]' if args.official_only else ''}:\n")

    official = query_utilization_results(since, month_end)
    print(f"  {len(official)} official utilisation days in window")
    summarise_official(official, today)
    write_official_csv(official, today, args.dry_run)

    if not args.official_only:
        rows = query_timecards(since, today)
        print(f"\n  {len(rows)} non-zero timecards across all projects")
        summarise(rows, today)
        write_csv(rows, today, args.dry_run)
    print("\nDone.")


if __name__ == "__main__":
    main()
