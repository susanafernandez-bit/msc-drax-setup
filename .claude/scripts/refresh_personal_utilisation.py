#!/usr/bin/env python3
"""Refresh personal utilisation from Certinia timecards.

Companion to refresh_salesforce_hours.py. Where that script pulls per-account
Assist Core consumption (the client-facing package-hours view), this one pulls your own
timecards across ALL projects with the billable flag, and writes one rolling
utilisation CSV that the daily brief reads for the exception line.

Queries go through the Salesforce CLI (``sf``) directly, same as
refresh_salesforce_hours.py: auth is the cached CLI login (alias ``prod``), so
it runs headless with no tam-ops dependency. ``sf org login web --alias prod``
is only needed when the cached session expires.

Run weekly, alongside refresh_salesforce_hours.py, on plain python3:

    python3 "<DRIVE>/.claude/scripts/refresh_personal_utilisation.py" [--dry-run]
"""

import argparse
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
    than legal entities ('Internet Services Australia 1' → 'TIC · The Iconic')."""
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
    args = ap.parse_args()

    today = dt.date.today()
    since = today - dt.timedelta(days=DAYS_BACK)
    print(f"Refreshing personal utilisation for {RESOURCE}, "
          f"{since} → {today}{' [dry-run]' if args.dry_run else ''}:\n")

    rows = query_timecards(since, today)
    print(f"  {len(rows)} non-zero timecards across all projects")
    summarise(rows, today)
    write_csv(rows, today, args.dry_run)
    print("\nDone.")


if __name__ == "__main__":
    main()
