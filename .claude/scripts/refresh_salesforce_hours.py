#!/usr/bin/env python3
"""Refresh Salesforce (Certinia) hours exports from the live tam-ops connection.

Queries submitted timecards per active Assist Core account, across all resources,
filtered to Assist Core milestones (``Month N`` only, excluding ``Month N - TAM``
and AI Expert ``Phase`` milestones), and writes one CSV per account into each
account's ``[CODE]_Salesforce Exports`` folder. The previous CSV is removed first
so there is only ever one file per account. ``milestone_hours.py`` reads the new
file unchanged (it picks up the newest CSV in that folder and reads the as-at
date from the filename).

This is the live Certinia source that replaces the manual CSV download. Run it
weekly, manually: tam-ops auth is a browser sign-in per session, so it cannot run
headless. Run ``tam_doctor`` first to verify the Salesforce connection is live.

Usage (must use the tam-ops venv, which has the salesforce client and its deps):

    cd ~/repos/tam-ops && ./venv/bin/python "<DRIVE>/.claude/scripts/refresh_salesforce_hours.py" [--dry-run]

The drive root is auto-detected from this script's own path. ``--dry-run`` queries
and prints what would be written but does not touch any files.
"""

import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

# --- tam-ops connection -----------------------------------------------------
# This script lives in .claude/scripts/ but must run under tam-ops' venv, because
# the Salesforce client and its dependencies are installed there. Add tam-ops to
# the path so `from connections.salesforce import client` resolves.
TAM_OPS = os.path.expanduser("~/repos/tam-ops")
if TAM_OPS not in sys.path:
    sys.path.insert(0, TAM_OPS)

# --- locations --------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parents[1]  # the "00 AVS Claude Code" drive root
LEDGER_CONFIG = SCRIPT_DIR / "hours_ledger_config.json"

# --- Assist Core milestone filter -------------------------------------------
# Milestones named "Month 10", "Month 11" etc. are Assist Core. "Month 10 - TAM"
# is the separate TAM project, and "Phase ..." is AI Expert. Both must be excluded
# or the cap figure is wrong (GYG would read 53h not 29h with AI Expert folded in).
MONTH_RE = re.compile(r"^Month\s+(\d+)$")

# --- account -> Salesforce project keyword ---------------------------------
# The project name is a legal-entity string + plan + term, e.g.
# "RP Data Pty Ltd t/a Cotality - Custom Assist - Nov 2025". The keyword is the
# stable legal-entity fragment that survives renewals (the term date changes, the
# entity name does not). Cotality is "Custom Assist" in Salesforce, not "Assist
# Core", so do not filter on the plan string; filter on the keyword + the
# Month-N milestone filter above.
KEYWORDS = {
    "GYG": "Guzman",
    "ZM": "ZipMoney",
    "COT": "Cotality",
    "PBE": "Pacific Blue",
    "AMY": "Amaysim",
}

DAYS_BACK = 180  # cover ~3 closed milestones plus the current one


def load_active_accounts():
    with open(LEDGER_CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    out = []
    for a in cfg.get("accounts", []):
        if not a.get("active"):
            continue
        if "BoB" not in a.get("folder", ""):
            continue  # skip EAC accounts (no 28h cap)
        if a["code"] not in KEYWORDS:
            print(f"  ⚠️  {a['code']} is active but has no Salesforce keyword in this script; skipping")
            continue
        out.append(a)
    return out


def query_timecards(client, keyword, since):
    """Return Assist Core timecards for projects whose name contains `keyword`,
    from `since` onward, across all resources."""
    q = (
        "SELECT pse__Start_Date__c, pse__End_Date__c, pse__Project__r.Name, "
        "pse__Milestone__r.Name, pse__Milestone__r.pse__Target_Date__c, "
        "pse__Resource__r.Name, pse__Total_Hours__c, pse__Status__c "
        "FROM pse__Timecard__c "
        f"WHERE pse__Project__r.Name LIKE '%{keyword}%' "
        f"AND pse__Start_Date__c >= {since.isoformat()} "
        "ORDER BY pse__Start_Date__c, pse__Milestone__r.Name, pse__Resource__r.Name"
    )
    df = client.query(q, limit=400)
    rows = []
    for _, r in df.iterrows():
        milestone = str(r.get("pse__Milestone__r.Name") or "").strip()
        if not MONTH_RE.match(milestone):
            continue  # drop TAM and AI Expert Phase rows
        rows.append({
            "Total Hours": f"{float(r.get('pse__Total_Hours__c') or 0):.2f}",
            "Start Date": str(r.get("pse__Start_Date__c") or "")[:10],
            "End Date": str(r.get("pse__End_Date__c") or "")[:10],
            "Status": str(r.get("pse__Status__c") or "").strip(),
            "Milestone": milestone,
            "Milestone End": str(r.get("pse__Milestone__r.pse__Target_Date__c") or "")[:10],
            "Resource": str(r.get("pse__Resource__r.Name") or "").strip() or "(unnamed)",
        })
    return rows


def export_folder(account):
    return ROOT / account["folder"] / f"{account['code']}_Salesforce Exports"


def write_csv(account, rows, today, dry_run):
    folder = export_folder(account)
    if not folder.exists():
        print(f"  ⚠️  folder missing: {folder}")
        return
    new_name = f"{account['code']}_Salesforce_as_at_{today.strftime('%d%b%Y')}.csv"
    new_path = folder / new_name
    if dry_run:
        print(f"  [dry-run] would write {new_name} ({len(rows)} rows), removing prior CSVs")
        return
    # Remove prior dated CSVs so only the latest remains. Match both the
    # underscore convention ("as_at") and the legacy space convention ("as at").
    pattern = re.compile(rf"^{re.escape(account['code'])}_Salesforce_as[_ ]at[_ ].*\.csv$")
    for old in folder.iterdir():
        if old.is_file() and pattern.match(old.name) and old.name != new_name:
            old.unlink()
    with open(new_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["Total Hours", "Start Date", "End Date",
                                          "Status", "Milestone", "Milestone End", "Resource"])
        w.writeheader()
        w.writerows(rows)
    print(f"  ✅ wrote {new_name} ({len(rows)} rows)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="query and print, write nothing")
    args = ap.parse_args()

    try:
        from connections.salesforce import client
    except Exception as e:
        print(f"❌ could not import tam-ops Salesforce client: {e}")
        print("   run via: cd ~/repos/tam-ops && ./venv/bin/python <this script>")
        sys.exit(1)

    today = dt.date.today()
    since = today - dt.timedelta(days=DAYS_BACK)
    accounts = load_active_accounts()
    print(f"Refreshing Salesforce hours for {len(accounts)} active accounts, "
          f"from {since} to today ({today}){' [dry-run]' if args.dry_run else ''}:\n")

    for a in accounts:
        code = a["code"]
        kw = KEYWORDS[code]
        print(f"{code} (keyword '{kw}'):")
        try:
            rows = query_timecards(client, kw, since)
        except Exception as e:
            print(f"  ❌ query failed: {e}")
            continue
        if not rows:
            print(f"  ⚠️  no Assist Core timecards matched; check the keyword")
            continue
        # Summary by milestone
        by_ms = {}
        for r in rows:
            by_ms.setdefault(r["Milestone"], 0.0)
            by_ms[r["Milestone"]] += float(r["Total Hours"])
        for ms, hrs in sorted(by_ms.items(), key=lambda kv: int(MONTH_RE.match(kv[0]).group(1))):
            print(f"    {ms}: {hrs:.2f}h")
        write_csv(a, rows, today, args.dry_run)
        print()

    print("Done.")


if __name__ == "__main__":
    main()
