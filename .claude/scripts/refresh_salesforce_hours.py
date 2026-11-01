#!/usr/bin/env python3
"""Refresh Salesforce (Certinia) hours exports from the live tam-ops connection.

Queries submitted timecards per active Assist Core account, across all resources.
Projects are matched by Salesforce Account ID (stable across renewals) and then
filtered to the Assist Core / Custom Assist service only, so sibling services
under the same account (Premier Enterprise, AI Expert, TAM, FF Custom, legacy)
are excluded and do not fold into the package-hours figure. Milestones are filtered to
``Month N`` only (excluding ``Month N - TAM`` and AI Expert ``Phase`` milestones).
One CSV per account is written into each account's ``[CODE]_Salesforce Exports``
folder. The previous CSV is removed first so there is only ever one file per
account. ``milestone_hours.py`` reads the new file unchanged (it picks up the
newest CSV in that folder and reads the as-at date from the filename).

Since 2 November 2026 the CSV also carries a ``Milestone Status`` column
(Planned / Open / Approved / Canceled, read from the Milestone record, not the
timecard), and a milestone that is Open in Certinia but has no logged time yet
gets one synthetic zero-hour row, so a freshly opened month is visible to
readers that would otherwise only see milestones with time against them.

This is the live Certinia source that replaces the manual CSV download. Run it
weekly. Queries go through the Salesforce CLI (``sf``) directly: auth is the
cached CLI login (alias ``prod``), so it runs headless with no browser step and
no tam-ops dependency. ``sf org login web --alias prod --instance-url
https://zendesk.my.salesforce.com`` is only needed when the cached session
expires and the query starts failing auth. Install with ``brew install sf``.

Usage (plain python3, no venv):

    python3 "<DRIVE>/.claude/scripts/refresh_salesforce_hours.py" [--dry-run]

The drive root is auto-detected from this script's own path. ``--dry-run`` queries
and prints what would be written but does not touch any files.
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

# --- locations --------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parents[1]  # the "00 AVS Claude Code" drive root
LEDGER_CONFIG = SCRIPT_DIR / "hours_ledger_config.json"

# --- Assist Core milestone filter -------------------------------------------
# Milestones named "Month 10", "Month 11" etc. are Assist Core. "Month 10 - TAM"
# is the separate TAM project, and "Phase ..." is AI Expert. Both must be excluded
# or the cap figure is wrong (ABC would read 53h not 29h with AI Expert folded in).
MONTH_RE = re.compile(r"^Month\s+(\d+)$")

# --- account -> Salesforce Account ID --------------------------------------
# Match projects by Account ID rather than a name keyword. An account can carry
# several services (Assist Core, Premier Enterprise, AI Expert, TAM, legacy
# terms), and only Assist Core / Custom Assist count against the package cap. The
# Account ID gets the right customer; the service filter below gets the right
# project within it. The Account ID is stable across renewals; the project name
# is not (a keyword match catches prior-term project names too, which is correct
# for total account hours but not for filtering to the cap-bearing service).
# Matching by Account ID also avoids cross-account name collisions.
#
# Each account's Salesforce Account ID lives in hours_ledger_config.json under
# the account's "salesforce_account_id" field (that file is gitignored; the
# .template shows the shape). Add the ID there when an account is scaffolded.

# --- service filter ---------------------------------------------------------
# Within an account, keep only the Assist Core / Custom Assist project(s).
# At least one account's service is named "Custom Assist" in Salesforce rather
# than "Assist Core", so both strings
# are matched. This excludes Premier Enterprise (a separate service with its own
# hours that do not count against the Assist Core package cap), AI Expert (also
# dropped by the Month-N milestone filter below, since its milestones are
# "Phase ..."), TAM ("Month N - TAM"), FF Custom Implementation, and legacy
# "Zendesk Assist" projects.
ASSIST_SERVICE_RE = re.compile(r"(Assist Core|Custom Assist)")

DAYS_BACK = 180  # cover ~3 closed milestones plus the current one

TARGET_ORG = "prod"


def run_sf_query(soql):
    """Run a SOQL query through the Salesforce CLI and return rows as dicts.
    The CLI's CSV keeps the field paths exactly as written in the query, so
    relationship fields come back keyed by e.g. 'pse__Milestone__r.Name'."""
    if shutil.which("sf") is None:
        print("❌ sf (Salesforce CLI) not found. Install it: brew install sf")
        sys.exit(1)
    env = dict(os.environ)
    # Keep the CLI from writing log files it does not need for a read.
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


def load_active_accounts():
    with open(LEDGER_CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    out = []
    for a in cfg.get("accounts", []):
        if not a.get("active"):
            continue
        if "BoB" not in a.get("folder", ""):
            continue  # skip EAC accounts (no package cap)
        if not a.get("salesforce_account_id"):
            print(f"  ⚠️  {a['code']} is active but has no salesforce_account_id in hours_ledger_config.json; skipping")
            continue
        out.append(a)
    return out


def query_timecards(account_id, since):
    """Return Assist Core / Custom Assist timecards for projects belonging to
    ``account_id``, from ``since`` onward, across all resources. Sibling
    projects under the same account (Premier Enterprise, AI Expert, TAM, FF
    Custom, legacy) are dropped by the service filter."""
    q = (
        "SELECT pse__Start_Date__c, pse__End_Date__c, pse__Project__r.Name, "
        "pse__Project__r.pse__Account__c, "
        "pse__Milestone__r.Name, pse__Milestone__r.pse__Target_Date__c, "
        "pse__Resource__r.Name, pse__Total_Hours__c, pse__Status__c "
        "FROM pse__Timecard__c "
        f"WHERE pse__Project__r.pse__Account__c = '{account_id}' "
        f"AND pse__Start_Date__c >= {since.isoformat()} "
        "ORDER BY pse__Start_Date__c, pse__Milestone__r.Name, pse__Resource__r.Name"
    )
    df = run_sf_query(q)
    rows = []
    for r in df:
        milestone = str(r.get("pse__Milestone__r.Name") or "").strip()
        if not MONTH_RE.match(milestone):
            continue  # drop TAM and AI Expert Phase rows
        project = str(r.get("pse__Project__r.Name") or "").strip()
        if not ASSIST_SERVICE_RE.search(project):
            continue  # drop Premier Enterprise, FF Custom, legacy, etc.
        rows.append({
            "Total Hours": f"{float(r.get('pse__Total_Hours__c') or 0):.2f}",
            "Start Date": str(r.get("pse__Start_Date__c") or "")[:10],
            "End Date": str(r.get("pse__End_Date__c") or "")[:10],
            "Status": str(r.get("pse__Status__c") or "").strip(),
            "Milestone": milestone,
            "Milestone End": str(r.get("pse__Milestone__r.pse__Target_Date__c") or "")[:10],
            "Project": project,
            "Resource": str(r.get("pse__Resource__r.Name") or "").strip() or "(unnamed)",
        })
    return rows


def query_milestones(account_id):
    """Assist Core / Custom Assist milestone RECORDS for the account, across
    terms. The timecard query above only sees milestones that already have
    logged time, so a milestone opened ahead of its first logged week (or one
    still open past its target date while its successor sits Planned and
    closed for time entry) is invisible to every downstream reader. The record
    view carries Status (Planned / Open / Approved / Canceled),
    Closed_for_Time_Entry and the target date whether or not time exists.

    Returns [{project, milestone, status, closed_for_time_entry, end}],
    filtered by the same service and Month-N rules as the timecards."""
    q = (
        "SELECT pse__Project__r.Name, Name, pse__Status__c, "
        "pse__Closed_for_Time_Entry__c, pse__Target_Date__c "
        "FROM pse__Milestone__c "
        f"WHERE pse__Project__r.pse__Account__c = '{account_id}'"
    )
    rows = []
    for r in run_sf_query(q):
        milestone = str(r.get("Name") or "").strip()
        if not MONTH_RE.match(milestone):
            continue
        project = str(r.get("pse__Project__r.Name") or "").strip()
        if not ASSIST_SERVICE_RE.search(project):
            continue
        rows.append({
            "project": project,
            "milestone": milestone,
            "status": str(r.get("pse__Status__c") or "").strip(),
            "closed_for_time_entry":
                str(r.get("pse__Closed_for_Time_Entry__c") or "").strip().lower() == "true",
            "end": str(r.get("pse__Target_Date__c") or "")[:10],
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
                                          "Status", "Milestone", "Milestone End",
                                          "Project", "Resource", "Milestone Status"])
        w.writeheader()
        w.writerows(rows)
    print(f"  ✅ wrote {new_name} ({len(rows)} rows)")


def query_account_facts(accounts):
    """ARR off the Account record and the Assist term end per account, both in
    two queries across all accounts at once. The term end is the latest
    Assist Core / Custom Assist project end date, which is the contractual
    renewal (a renewed account carries both the old and new project, so latest
    wins). Written per account as a companion JSON next to the hours CSV; the
    dashboard reads it for the ARR chip and the Assist-term row."""
    ids = ",".join(f"'{a['salesforce_account_id']}'" for a in accounts)
    arrs = {r["Id"]: r.get("Account_ARR__c")
            for r in run_sf_query(
                f"SELECT Id, Account_ARR__c FROM Account WHERE Id IN ({ids})")}
    latest = {}
    for r in run_sf_query(
            "SELECT pse__Account__c, Name, pse__End_Date__c FROM pse__Proj__c "
            f"WHERE pse__Account__c IN ({ids}) "
            "AND (Name LIKE '%Assist Core%' OR Name LIKE '%Custom Assist%')"):
        aid, end = r["pse__Account__c"], (r.get("pse__End_Date__c") or "").strip()
        if not end:
            continue
        if aid not in latest or end > latest[aid]["renewal_end"]:
            latest[aid] = {"renewal_end": end, "renewal_project": r["Name"]}
    return arrs, latest


def write_account_json(account, facts, today, dry_run):
    folder = export_folder(account)
    if not folder.exists():
        print(f"  ⚠️  folder missing: {folder}")
        return
    name = f"{account['code']}_account_as_at_{today.strftime('%d%b%Y')}.json"
    if dry_run:
        print(f"  [dry-run] would write {name}")
        return
    pattern = re.compile(rf"^{re.escape(account['code'])}_account_as_at_.*\.json$")
    for old in folder.iterdir():
        if old.is_file() and pattern.match(old.name) and old.name != name:
            old.unlink()
    (folder / name).write_text(json.dumps(facts, indent=1), encoding="utf-8")
    print(f"  ✅ wrote {name} (ARR {facts.get('arr_usd')}, "
          f"term ends {facts.get('renewal_end')})")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="query and print, write nothing")
    args = ap.parse_args()

    today = dt.date.today()
    since = today - dt.timedelta(days=DAYS_BACK)
    accounts = load_active_accounts()
    with open(LEDGER_CONFIG, encoding="utf-8") as f:
        default_budget = json.load(f).get("monthly_budget_hours", 28.0)
    print(f"Refreshing Salesforce hours for {len(accounts)} active accounts, "
          f"from {since} to today ({today}){' [dry-run]' if args.dry_run else ''}:\n")

    for a in accounts:
        code = a["code"]
        acct_id = a["salesforce_account_id"]
        print(f"{code} (account {acct_id}):")
        try:
            rows = query_timecards(acct_id, since)
        except Exception as e:
            print(f"  ❌ query failed: {e}")
            continue
        try:
            milestones = query_milestones(acct_id)
        except Exception as e:
            print(f"  ❌ milestone query failed: {e}")
            milestones = []
        if not rows and not milestones:
            print(f"  ⚠️  no Assist Core / Custom Assist timecards or milestones matched; check the Account ID")
            continue
        # Milestone status from the record view, onto every timecard row so
        # downstream readers (sf_milestone.py, gather_dashboard.py) can pick
        # the live milestone by status rather than by target date alone.
        ms_meta = {(m["project"], m["milestone"]): m for m in milestones}
        for r in rows:
            m = ms_meta.get((r["Project"], r["Milestone"]))
            r["Milestone Status"] = m["status"] if m else ""
        # A milestone with Status "Open" but no logged time is the live month
        # in its first days (Certinia opens exactly one milestone per project
        # at a time). Without a row it is invisible to every reader, so it
        # gets one synthetic zero-hour row: totals stay 0.00, but the
        # milestone's number, end date and status become visible. Future
        # Planned milestones get nothing, so the export is not flooded with
        # months that cannot take time yet.
        logged = {(r["Project"], r["Milestone"]) for r in rows}
        for m in milestones:
            if m["status"] == "Open" and (m["project"], m["milestone"]) not in logged:
                rows.append({
                    "Total Hours": "0.00", "Start Date": "", "End Date": "",
                    "Status": "", "Milestone": m["milestone"],
                    "Milestone End": m["end"], "Project": m["project"],
                    "Resource": "", "Milestone Status": m["status"],
                })
        # Summary by milestone
        by_ms = {}
        for r in rows:
            by_ms.setdefault(r["Milestone"], 0.0)
            by_ms[r["Milestone"]] += float(r["Total Hours"])
        # Identify the current open milestone. Status is the source of truth
        # when the record query worked: the Open milestone is the one time can
        # be logged to, even when its target date has already passed (a stuck
        # successor: the next milestone is still Planned and closed for time
        # entry, so the old month stays live). Falls back to the target-date
        # test for accounts where the milestone query failed. Sort by
        # milestone NUMBER, never the string: "Month 10" sorts before
        # "Month 9" alphabetically, which mispicks the fallback.
        def ms_num(t):
            m = MONTH_RE.match(t[0])
            return int(m.group(1)) if m else 0

        open_ms, open_end = None, None
        open_recs = [m for m in milestones if m["status"] == "Open"]
        if open_recs:
            # Current term wins when two projects both hold an Open milestone
            # (renewal overlap): the later target date is the newer term.
            live = max(open_recs, key=lambda m: (m["end"], ms_num((m["milestone"],))))
            open_ms, open_end = live["milestone"], live["end"]
        else:
            today_str = today.isoformat()
            future = sorted({(r["Milestone"], r["Milestone End"]) for r in rows
                             if r["Milestone"] and r["Milestone End"] and r["Milestone End"] >= today_str},
                            key=ms_num)
            if future:
                open_ms, open_end = future[0]
            else:
                past = sorted({(r["Milestone"], r["Milestone End"]) for r in rows
                               if r["Milestone End"]}, key=ms_num)
                open_ms, open_end = (past[-1] if past else (None, None))
        # Display status read off the rows, never the milestone list alone:
        # the list is (project, milestone)-keyed but a renewal's new term
        # reuses the old term's month numbers, so a name-keyed lookup shows
        # the new term's Planned future months against the old term's logged
        # ones (ZM, 2 Nov 2026: old Month 6 printed [Planned] at 14.00h).
        row_status = {}
        for r in rows:
            row_status.setdefault(r["Milestone"], r.get("Milestone Status", ""))
        for ms, hrs in sorted(by_ms.items(), key=lambda kv: int(MONTH_RE.match(kv[0]).group(1))):
            marker = "  <- current open month" if ms == open_ms else ""
            st = row_status.get(ms, "")
            st_show = f" [{st}]" if st else ""
            print(f"    {ms}: {hrs:.2f}h{st_show}{marker}")
        if open_ms and open_ms not in by_ms:
            st = row_status.get(open_ms, "")
            st_show = f" [{st}]" if st else ""
            print(f"    {open_ms}: 0.00h{st_show}  <- current open month")
        if open_ms:
            budget = a.get("monthly_budget_hours", default_budget)
            print(f"    Cap watch: {open_ms} = {by_ms[open_ms]:.2f}h of "
                  f"{budget:g}h (target {open_end})")
        write_csv(a, rows, today, args.dry_run)
        print()

    print("Account facts (ARR, Assist term):")
    try:
        arrs, latest = query_account_facts(accounts)
    except Exception as e:
        print(f"  ❌ account-facts query failed: {e}")
        arrs, latest = {}, {}
    for a in accounts:
        facts = {"as_at": today.isoformat(),
                 "arr_usd": arrs.get(a["salesforce_account_id"])}
        facts.update(latest.get(a["salesforce_account_id"]) or {})
        write_account_json(a, facts, today, args.dry_run)

    print("Done.")


if __name__ == "__main__":
    main()
