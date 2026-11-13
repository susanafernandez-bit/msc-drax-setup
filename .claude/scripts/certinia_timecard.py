#!/usr/bin/env python3
"""
certinia_timecard.py — write Saved-draft Certinia timecards from the weekly
timesheet workbook.

Design approved 16 October 2026 (agent-roadmap.md, "timecard draft write").
Rules encoded here:
  * Preview by default. Nothing touches Certinia until --write.
  * Status is always 'Saved'. Submit stays a manual click.
  * Projects resolve from Certinia at write time, per account, never from the
    timesheet label (a renewal moves an account to a new project; a custom
    engagement carries a differently-named project).
  * Milestones: Month-N milestones picked by date-window containment on the
    week start (a week can straddle two months; the window covering the Sunday
    wins, matching Lexie's approved cards). A milestone closed for time entry
    (month-end close) refuses the card up front with the reason, rather than
    failing mid-write on the server's validation. The four internal 2026
    projects carry a single year-long milestone named after themselves.
  * Duplicate guard: Certinia auto-creates zero-hour cards, so query
    resource+project+week before every write. Saved → update,
    Submitted/Approved/Rejected → refuse and flag, never a second card.
  * Notes: per-day, one line per distinct work item (same-titled events on the
    same day merge to one note), joined " / ". Account codes stay in the text
    (manual cards keep them); the calendar prefix is already stripped by the
    workbook. Over 255 chars → the card is refused and flagged, never
    silently truncated.

Usage:
  python3 certinia_timecard.py                       # preview newest workbook
  python3 certinia_timecard.py --file PATH           # preview given workbook
  python3 certinia_timecard.py --write               # write all cards
  python3 certinia_timecard.py --write --only "Admin (2026)"
"""

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent

TIMESHEET_DIRS = sorted((SCRIPTS_DIR.parents[1] / "Claude | Admin")
                        .glob("* | Timesheet Entries"))
LEDGER_CONFIG = SCRIPTS_DIR / "hours_ledger_config.json"

# Everything personal lives in the gitignored configs, never here: the
# Salesforce resource ID in .claude/.consultant under sf_contact_id (the same
# home every other Salesforce query reads), and in the ledger config's
# certinia_timecard section the sf org alias, the internal project names,
# engagements that are not owned accounts, and the label-to-code alias map
# (built from the config's own account table). An adopter's configs carry
# their own values.
_LEDGER_CFG = json.loads(LEDGER_CONFIG.read_text(encoding="utf-8"))
_TC = _LEDGER_CFG.get("certinia_timecard", {})
RESOURCE_ID = json.loads((SCRIPTS_DIR.parent / ".consultant")
                         .read_text(encoding="utf-8")).get("sf_contact_id", "")
TARGET_ORG = _TC.get("sf_org_alias", "prod")
INTERNAL_PROJECT_MAP = _TC.get("internal_projects", {})
INTERNAL_PROJECTS = list(INTERNAL_PROJECT_MAP.values())
ENGAGEMENTS = _TC.get("extra_engagements", [])


def _build_client_aliases(cfg):
    """Timesheet label -> account code, from the config's account table
    (code, name, names, aliases) plus each engagement's match labels, plus
    client_aliases_extra for former client names and odd spellings."""
    m = {}
    for a in cfg.get("accounts", []):
        for n in [a.get("code"), a.get("name"), *a.get("names", []),
                  *a.get("aliases", [])]:
            if n:
                m[str(n)] = a["code"]
    for e in ENGAGEMENTS:
        for n in e.get("matches", []):
            m[n] = e.get("code")
    m.update(_TC.get("client_aliases_extra", {}))
    return m


CLIENT_ALIASES = _build_client_aliases(_LEDGER_CFG)

ASSIST_SERVICE_RE = re.compile(r"(Assist Core|Custom Assist)")
MONTH_RE = re.compile(r"^Month (\d+)$", re.IGNORECASE)

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
DAY_FIELDS = {  # Sunday-start week; workbook renders Mon-Fri only
    "Sunday": "pse__Sunday_Hours__c", "Monday": "pse__Monday_Hours__c",
    "Tuesday": "pse__Tuesday_Hours__c", "Wednesday": "pse__Wednesday_Hours__c",
    "Thursday": "pse__Thursday_Hours__c", "Friday": "pse__Friday_Hours__c",
    "Saturday": "pse__Saturday_Hours__c",
}
NOTE_FIELDS = {d: f"pse__{d}_Notes__c" for d in DAY_FIELDS}


def run_sf_query(soql):
    if shutil.which("sf") is None:
        sys.exit("❌ sf (Salesforce CLI) not found.")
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
    return list(csv.DictReader(lines)) if lines else []


def sf_write(action, sobject, record_id, values):
    """action: 'create' or 'update'. values: dict of API name → value.

    Writes go through `sf api request rest` (this sf install has no
    `sf data create record`), with a JSON body so note text needs no
    CLI value escaping. Dates must be ISO; floats are written as numbers.
    """
    payload = {}
    for k, v in values.items():
        if isinstance(v, date):
            payload[k] = v.isoformat()
        elif isinstance(v, float):
            payload[k] = round(v, 2)
        else:
            payload[k] = v
    if action == "create":
        method, path = "POST", f"/services/data/v62.0/sobjects/{sobject}"
    else:
        method = "PATCH"
        path = f"/services/data/v62.0/sobjects/{sobject}/{record_id}"
    cmd = ["sf", "api", "request", "rest", path,
           "-X", method, "-b", json.dumps(payload),
           "-H", "Content-Type: application/json",
           "--target-org", TARGET_ORG, "-i"]
    env = dict(os.environ)
    env["SF_DISABLE_LOG_FILE"] = "true"
    result = subprocess.run(cmd, capture_output=True, text=True,
                            timeout=180, env=env)
    if result.returncode != 0 and "HTTP/" not in result.stdout:
        raise RuntimeError((result.stdout or result.stderr).strip()[:500])
    out = result.stdout
    m = re.search(r"^HTTP/\S+\s+(\d+)", out, re.MULTILINE)
    status = int(m.group(1)) if m else None
    if status is None or not (200 <= status < 300):
        # pull an error message out of the body if there is one
        body = response_body(out)
        em = re.search(r'"message"\s*:\s*"([^"]+)"', body)
        raise RuntimeError(f"HTTP {status}: {em.group(1) if em else body[:300]}")
    return out


def response_body(out):
    """The -i output is status + headers + body; line endings vary.

    Chunked responses print no blank line between headers and body, so the
    separator scan alone returns "" and the error message is lost (seen on a
    400 whose body held the real validation message). Fall back to the first
    line that opens a JSON value, which no HTTP header line can look like.
    """
    for sep in ("\r\n\r\n", "\n\n"):
        idx = out.rfind(sep)
        if idx != -1:
            return out[idx + len(sep):]
    m = re.search(r"(?m)^\s*[\[{]", out)
    if m:
        return out[m.start():]
    return out if out.lstrip().startswith("{") else ""


# --- workbook parsing ------------------------------------------------------

def load_workbook(path):
    try:
        import openpyxl
    except ImportError:
        sys.exit("❌ openpyxl not installed")
    return openpyxl.load_workbook(path, data_only=True)


def parse_workbook(path):
    """Return (week_sunday, summary_rows, detailed_events).

    summary_rows: [{'label', 'hours': {Mon..Fri}, 'total'}] — zero-total rows
        are kept (parsed for reference) but flagged by the caller.
    detailed_events: {(code, group): {day_idx: [titles in order]}}
        group = internal label for A/IM/IP/T, account code for C events.
    """
    wb = load_workbook(path)

    # Week dates from the filename: Timesheet_12Oct2026-17Oct2026.xlsx
    m = re.search(r"(\d{1,2}[A-Z][a-z]{2}\d{4})-", path.name)
    if not m:
        sys.exit(f"❌ cannot read a start date from {path.name}")
    monday = datetime.strptime(m.group(1), "%d%b%Y").date()
    week_sunday = monday - timedelta(days=1)

    ws = wb["Summary"]
    grid = [[c for c in row] for row in ws.iter_rows(values_only=True)]
    header = grid[0]
    day_cols = {}  # day name -> column index of the hours cell
    for idx, cell in enumerate(header):
        s = str(cell or "")
        if s[:3].upper() in ("MON", "TUE", "WED", "THU", "FRI") and "DETAIL" not in s.upper():
            day_cols[DAYS[[d[:3].upper() for d in DAYS].index(s[:3].upper())]] = idx
    sum_col = next(i for i, c in enumerate(header) if str(c or "").strip().upper() == "SUM")

    summary = []
    for row in grid[1:]:
        label = str(row[0] or "").strip()
        if not label or label.upper() == "DAILY TOTALS":
            break
        hours = {d: float(row[day_cols[d]] or 0) for d in DAYS if d in day_cols}
        # Detail cell sits immediately right of each day's hours column; kept
        # because it is the fallback note when the Detailed-tab titles run
        # past Certinia's 255-character cap (see row_to_card).
        details = {d: str(row[day_cols[d] + 1] or "").strip()
                   for d in DAYS if d in day_cols}
        summary.append({"label": label, "hours": hours,
                        "total": float(row[sum_col] or 0), "details": details})

    ws = wb["Detailed"]
    events = {}
    current_day = None
    for row in ws.iter_rows(values_only=True):
        cells = [str(c or "").strip() for c in row]
        joined = " ".join(cells)
        m = re.match(r"^(Monday|Tuesday|Wednesday|Thursday|Friday)\b", joined)
        if m:
            current_day = DAYS.index(m.group(1))
            continue
        if current_day is None or len(cells) < 5 or not cells[1].replace(".", "").isdigit():
            continue
        code, client, desc = cells[2], cells[3], cells[4]
        if code in INTERNAL_PROJECT_MAP:
            key = (code, INTERNAL_PROJECT_MAP[code])
        elif code == "C":
            # A split event renders its Client cell as "A + B": map each part
            # and attach the desc to every card that shares the block.
            parts = [p.strip() for p in client.split("+") if p.strip()]
            groups = ([CLIENT_ALIASES[p] for p in parts]
                      if len(parts) > 1 and all(p in CLIENT_ALIASES for p in parts)
                      else None)
            if groups is None:
                group = CLIENT_ALIASES.get(client)
                if group is None:
                    group = f"UNMAPPED:{client}"
                key = ("C", group)
            elif len(set(groups)) == 1:
                key = ("C", groups[0])
            else:
                for g in dict.fromkeys(groups):
                    events.setdefault(("C", g), {}).setdefault(current_day, []).append(desc)
                continue
        else:
            key = (code, client)
        events.setdefault(key, {}).setdefault(current_day, []).append(desc)

    return week_sunday, summary, events


# --- Certinia resolution ---------------------------------------------------

def load_config_accounts():
    return _LEDGER_CFG.get("accounts", [])


def resolve_projects(accounts):
    """One live query. Returns (by_internal_name, by_account_code, flags)."""
    flags = []
    ids = [a["salesforce_account_id"] for a in accounts
           if a.get("salesforce_account_id") and a.get("active")]
    where = []
    if ids:
        where.append("pse__Account__c IN ('" + "','".join(ids) + "')")
    names = INTERNAL_PROJECTS + [e["project_name"] for e in ENGAGEMENTS]
    where.append("Name IN ('" + "','".join(names) + "')")
    q = ("SELECT Id, Name, pse__Account__c, pse__Start_Date__c, "
         "pse__Is_Active__c, pse__Is_Billable__c FROM pse__Proj__c WHERE "
         + " OR ".join(where))
    rows = run_sf_query(q)

    by_internal = {}
    for name in INTERNAL_PROJECTS:
        match = [r for r in rows if r["Name"] == name]
        if len(match) == 1:
            by_internal[name] = match[0]
        else:
            flags.append(f"internal project '{name}': {len(match)} live matches")

    by_account = {}
    for a in accounts:
        if not (a.get("active") and a.get("salesforce_account_id")):
            continue
        cands = [r for r in rows
                 if r["pse__Account__c"] == a["salesforce_account_id"]
                 and r["pse__Is_Active__c"] == "true"
                 and ASSIST_SERVICE_RE.search(r["Name"] or "")]
        if not cands:
            flags.append(f"account {a['code']}: no live Assist Core project")
            continue
        by_account[a["code"]] = max(cands, key=lambda r: r["pse__Start_Date__c"] or "")

    # Engagements that are not owned accounts: resolved by exact live project
    # name, with the recorded project ID as a cross-check.
    for e in ENGAGEMENTS:
        ename = e.get("project_name", "")
        ecode = e.get("code", "?")
        erows = [r for r in rows if r["Name"] == ename
                 and r["pse__Is_Active__c"] == "true"]
        if len(erows) == 1:
            pid = e.get("project_id")
            if pid and erows[0]["Id"] != pid:
                flags.append(f"engagement {ecode} project ID moved: live "
                             f"{erows[0]['Id']} vs recorded {pid} "
                             f"— refusing {ecode}")
            else:
                by_account[ecode] = erows[0]
        else:
            flags.append(f"engagement {ecode} project '{ename}': "
                         f"{len(erows)} live active matches")

    return by_internal, by_account, flags


def resolve_milestone(project_id, project_name, week_start):
    """Pick the milestone whose date window contains the week start.

    Not sf_milestone.current_milestone: that helper assumes rows derived from
    logged timecards, where only past-and-current months exist. The milestone
    *table* carries every future month, each with an end date beyond today, so
    'open milestone, highest number' picks the last month of the term. The
    window-containment pick matches Lexie's approved cards (week of 4 Oct →
    ABC Month 23, MNO Month 14: the windows covering that Sunday).
    """
    rows = run_sf_query(
        "SELECT Id, Name, pse__Target_Date__c, pse__Start_Date__c, "
        "pse__Closed_for_Time_Entry__c "
        f"FROM pse__Milestone__c WHERE pse__Project__c = '{project_id}'")
    month_rows = [r for r in rows if MONTH_RE.match(r["Name"] or "")]
    if month_rows:
        ws = week_start.isoformat()
        containing = [r for r in month_rows
                      if (r["pse__Start_Date__c"] or "")[:10] <= ws
                      and (r["pse__Target_Date__c"] or "")[:10] >= ws]
        if len(containing) == 1:
            ms, note = containing[0], None
        elif len(containing) > 1:  # overlapping windows: latest start wins
            ms, note = max(containing,
                           key=lambda r: r["pse__Start_Date__c"] or ""), None
        else:
            # Gap or pre-term week: the next milestone ending on/after the
            # week start, else the last one that has ended.
            upcoming = sorted((r for r in month_rows
                                if (r["pse__Target_Date__c"] or "")[:10] >= ws),
                               key=lambda r: r["pse__Target_Date__c"] or "")
            if upcoming:
                ms = upcoming[0]
                note = (f"note: no milestone window contains {ws}; "
                        "nearest upcoming picked")
            else:
                ms = max(month_rows,
                         key=lambda r: r["pse__Target_Date__c"] or "")
                note = "note: week is past every milestone window; latest picked"
    elif len(rows) == 1:
        ms, note = rows[0], None
    else:
        return None, (f"project '{project_name}': {len(rows)} non-month "
                      "milestones, cannot pick")

    # A milestone closed for time entry (month-end close locks each month)
    # refuses the whole card up front with a readable reason, rather than
    # failing mid-write on the server's validation. Reopening it or moving
    # the hours to another milestone is the PSA project owner's call, so
    # the card is never silently re-targeted.
    if ms is not None and (ms.get("pse__Closed_for_Time_Entry__c") or ""
                           ).lower() == "true":
        return ms, (f"milestone '{ms['Name']}' is closed for time entry — "
                    "card refused; the PSA project owner must reopen it "
                    "before this week can be logged there")
    return ms, note


# --- card assembly ---------------------------------------------------------

def row_to_card(row, by_internal, by_account, events, flags):
    """Map a Summary row to a card dict, or None (with a flag) if unmappable."""
    label = row["label"]
    m = re.match(r"^Client - ([A-Za-z &]+?) \(20\d\d\)$", label)
    if m:
        code = CLIENT_ALIASES.get(m.group(1), m.group(1))
    elif label in by_internal:
        proj = by_internal[label]
        code = None
    else:
        # Project-name-shaped label (an owned account or a resource
        # engagement): resolve the account it belongs
        # to at write time, then cross-check against the label.
        proj, code = None, None
        for acct, p in by_account.items():
            if p["Name"] == label:
                code = acct
                proj = p
                break
        if code is None:
            flags.append(f"row '{label}': no live project matches the label")
            return None
        proj = by_account[code]

    if code is not None:
        proj = by_account.get(code)
        if proj is None:
            flags.append(f"row '{label}': account {code} has no resolved project")
            return None
        if label != proj["Name"] and "Client -" not in label:
            flags.append(f"row '{label}' resolves to a different live project: "
                         f"'{proj['Name']}' (account resolution wins)")

    internal_code = {v: k for k, v in INTERNAL_PROJECT_MAP.items()}
    if label in internal_code:
        key = (internal_code[label], label)
    else:
        key = ("C", code)
    day_notes = {}
    for day_idx, titles in (events.get(key) or {}).items():
        seen, ordered = set(), []
        for t in titles:
            if t not in seen:
                seen.add(t)
                ordered.append(t)
        note = " / ".join(ordered)
        if len(note) > 255:
            # Certinia caps notes at 255 and the write refuses the card rather
            # than truncating. Fall back to the Summary tab's detail cell for
            # that day, which the weekly-timesheet skill keeps under 255 by
            # combining a heavy day's titles into one workstream line. If the
            # cell is empty or still over, the refusal below fires as before.
            cell = (row.get("details") or {}).get(DAYS[day_idx], "")
            cell_note = " / ".join(l.strip() for l in cell.splitlines()
                                   if l.strip())
            if cell_note:
                note = cell_note
        day_notes[day_idx] = note

    return {"label": label, "project": proj, "account": code, "notes": day_notes}


def build_cards(week_sunday, summary, events):
    accounts = load_config_accounts()
    by_internal, by_account, flags = resolve_projects(accounts)
    cards = []
    for row in summary:
        if row["total"] == 0:
            continue  # no hours, no card
        card = row_to_card(row, by_internal, by_account, events, flags)
        if card is None:
            continue
        ms, err = resolve_milestone(card["project"]["Id"],
                                    card["project"]["Name"], week_sunday)
        if err:
            flags.append(f"row '{row['label']}': {err}")
            continue
        card["milestone"] = ms
        cards.append(card)
    for key in events:
        if key[0] == "C" and str(key[1]).startswith("UNMAPPED:"):
            # Hours come from the Summary tab, so the card still gets its
            # time; without this flag the Detailed note vanishes silently.
            flags.append(f"unmatched client '{key[1].split(':', 1)[1]}' in the "
                         "Detailed tab: its notes were attached to no card")
    return cards, flags


def fetch_assignments(week_sunday, flags):
    """Resource assignments covering the week, keyed by project ID.

    The Certinia UI resolves the assignment automatically when a card is
    saved; API-created headers need it set explicitly, or the hours never
    attach to the resource's project assignment (bill rates, utilisation).
    Internal 2026 projects have no assignments and are non-billable, which
    matches the cards the UI produces for them.
    """
    ws = week_sunday.isoformat()
    we = (week_sunday + timedelta(days=6)).isoformat()
    q = ("SELECT Id, pse__Project__c, pse__Start_Date__c, pse__End_Date__c "
         "FROM pse__Assignment__c "
         f"WHERE pse__Resource__c = '{RESOURCE_ID}' "
         f"AND pse__Start_Date__c <= {we} AND pse__End_Date__c >= {ws}")
    by_project = {}
    for r in run_sf_query(q):
        by_project.setdefault(r["pse__Project__c"], []).append(r)
    out = {}
    for pid, cands in by_project.items():
        if len(cands) > 1:
            flags.append(f"project {pid}: {len(cands)} assignments cover the "
                         "week; latest start picked")
        out[pid] = max(cands, key=lambda r: r["pse__Start_Date__c"] or "")
    return out


def existing_cards(week_sunday):
    """Duplicate guard, both levels: Certinia holds a Timecard Header per
    resource+project+week, and the pse__Timecard__c card hangs off it. Query
    both before any write."""
    ws = week_sunday.isoformat()
    headers = {r["pse__Project__c"]: r for r in run_sf_query(
        "SELECT Id, pse__Project__c, pse__Status__c, pse__Total_Hours__c "
        "FROM pse__Timecard_Header__c "
        f"WHERE pse__Resource__c = '{RESOURCE_ID}' AND pse__Start_Date__c = {ws}")}
    splits = {r["pse__Project__c"]: r for r in run_sf_query(
        "SELECT Id, pse__Project__c, pse__Status__c, pse__Timecard_Header__c "
        "FROM pse__Timecard__c "
        f"WHERE pse__Resource__c = '{RESOURCE_ID}' AND pse__Start_Date__c = {ws}")}
    return headers, splits


# --- preview / write -------------------------------------------------------

def preview(cards, week_sunday, flags, existing):
    ws = week_sunday
    print(f"Week {ws.isoformat()} (Sunday) to {ws + timedelta(days=6)} (Saturday)\n")
    for card in cards:
        p, ms = card["project"], card["milestone"]
        ex = existing[0].get(p["Id"])
        ex_note = (f"  ⚠️ existing: header {ex['pse__Status__c']}"
                   if ex else "")
        print(f"── {card['label']}")
        print(f"   project:  {p['Name']}  [{p['Id']}]")
        print(f"   milestone: {ms['Name']}  [{ms['Id']}]{ex_note}")
        for i, d in enumerate(DAYS):
            print(f"   {d}: {card['hours'][d]:g}h  {card['notes'].get(i, '')}")
        total = sum(card["hours"].values())
        print(f"   total: {total:g}h")
        for i, d in enumerate(DAYS):
            n = card['notes'].get(i, "")
            if len(n) > 255:
                flags.append(f"{card['label']} {d}: notes {len(n)} chars > 255 "
                             "— card refused, not truncated")
            if "'" in n:
                flags.append(f"{card['label']} {d}: notes contain an apostrophe "
                             "— value escaping will be exercised on write")
        print()
    print(f"Cards to write: {len(cards)}")


def attach_hours(cards, summary):
    for card in cards:
        row = next(r for r in summary if r["label"] == card["label"])
        card["hours"] = row["hours"]


def find_header(project_id, week_sunday):
    """Header ID for resource+project+week, or None. Used after a create:
    the CLI's create response body is not reliably parseable (empty on some
    runs), so the record is looked up instead of read out of the response."""
    q = ("SELECT Id, pse__Status__c FROM pse__Timecard_Header__c "
         f"WHERE pse__Resource__c = '{RESOURCE_ID}' "
         f"AND pse__Start_Date__c = {week_sunday.isoformat()} "
         f"AND pse__Project__c = '{project_id}'")
    rows = run_sf_query(q)
    if len(rows) > 1:
        raise RuntimeError(f"project {project_id}: {len(rows)} headers for "
                           "the week; refusing to pick")
    return rows[0]["Id"] if rows else None


def find_split(project_id, week_sunday):
    """Fresh single-project split lookup. Creating a header makes Certinia
    auto-create a zero-hour split for it, so the guard data queried before
    the header create is stale: look again before writing the split."""
    q = ("SELECT Id, pse__Project__c, pse__Status__c FROM pse__Timecard__c "
         f"WHERE pse__Resource__c = '{RESOURCE_ID}' "
         f"AND pse__Start_Date__c = {week_sunday.isoformat()} "
         f"AND pse__Project__c = '{project_id}'")
    rows = run_sf_query(q)
    return rows[0] if rows else None


def write_cards(cards, week_sunday, existing, flags):
    headers, splits = existing
    assignments = fetch_assignments(week_sunday, flags)
    written, refused = [], []

    def day_fields(card):
        out = {DAY_FIELDS["Sunday"]: 0, DAY_FIELDS["Saturday"]: 0}
        for i, d in enumerate(DAYS):
            out[DAY_FIELDS[d]] = card["hours"][d]
            if card["notes"].get(i):
                out[NOTE_FIELDS[d]] = card["notes"][i]
        return out

    for card in cards:
        p, ms = card["project"], card["milestone"]
        for i, d in enumerate(DAYS):
            if len(card["notes"].get(i, "")) > 255:
                refused.append((card["label"], f"{d} notes over 255 chars"))
                break
        else:
            try:
                hdr = headers.get(p["Id"])
                if hdr and hdr["pse__Status__c"] in ("Submitted", "Approved", "Rejected"):
                    refused.append((card["label"],
                                   f"header {hdr['Id']} is {hdr['pse__Status__c']}"))
                    continue
                if hdr:
                    header_id = hdr["Id"]
                    # The UI shows the header's own day hours, so keep them
                    # level with the split's on every write.
                    sf_write("update", "pse__Timecard_Header__c", header_id,
                            {"pse__Milestone__c": ms["Id"],
                             "pse__Status__c": "Saved", **day_fields(card)})
                else:
                    header = {
                        "pse__Resource__c": RESOURCE_ID,
                        "pse__Project__c": p["Id"],
                        "pse__Milestone__c": ms["Id"],
                        "pse__Start_Date__c": week_sunday,
                        "pse__End_Date__c": week_sunday + timedelta(days=6),
                        "pse__Status__c": "Saved",
                        "pse__Billable__c":
                            p.get("pse__Is_Billable__c") == "true",
                        **day_fields(card),
                    }
                    asg = assignments.get(p["Id"])
                    if asg:
                        header["pse__Assignment__c"] = asg["Id"]
                    sf_write("create", "pse__Timecard_Header__c", None, header)
                    header_id = find_header(p["Id"], week_sunday)
                    if not header_id:
                        raise RuntimeError("header create returned no record")

                split = find_split(p["Id"], week_sunday)
                if split and split["pse__Status__c"] in ("Submitted", "Approved",
                                                        "Rejected"):
                    refused.append((card["label"],
                                   f"card {split['Id']} is {split['pse__Status__c']}"))
                    continue
                if split:
                    # Resource, header, dates and project are set-once on a
                    # split; an update sending them is rejected outright.
                    values = {
                        "pse__Milestone__c": ms["Id"],
                        "pse__Status__c": "Saved",
                        "pse__Billable__c":
                            p.get("pse__Is_Billable__c") == "true",
                        **day_fields(card),
                    }
                    sf_write("update", "pse__Timecard__c", split["Id"], values)
                    kind = "updated"
                else:
                    values = {
                        "pse__Timecard_Header__c": header_id,
                        "pse__Project__c": p["Id"],
                        "pse__Milestone__c": ms["Id"],
                        "pse__Resource__c": RESOURCE_ID,
                        "pse__Start_Date__c": week_sunday,
                        "pse__End_Date__c": week_sunday + timedelta(days=6),
                        "pse__Status__c": "Saved",
                        "pse__Billable__c":
                            p.get("pse__Is_Billable__c") == "true",
                        **day_fields(card),
                    }
                    asg = assignments.get(p["Id"])
                    if asg:
                        values["pse__Assignment__c"] = asg["Id"]
                    sf_write("create", "pse__Timecard__c", None, values)
                    kind = "created"
                written.append((card["label"], kind))
            except RuntimeError as e:
                refused.append((card["label"], str(e)))
    return written, refused


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--only", action="append", default=[],
                    help="row label(s) to write; repeatable")
    args = ap.parse_args()

    if args.file:
        path = Path(args.file)
    else:
        files = sorted([f for d in TIMESHEET_DIRS
                        for f in d.glob("Timesheet_*.xlsx")],
                       key=lambda p: p.stat().st_mtime)
        if not files:
            sys.exit("❌ no Timesheet_*.xlsx found")
        path = files[-1]

    if not RESOURCE_ID:
        sys.exit("❌ no sf_contact_id in .claude/.consultant; the wizard's "
                 "consultant step writes it")

    week_sunday, summary, events = parse_workbook(path)
    cards, flags = build_cards(week_sunday, summary, events)
    attach_hours(cards, summary)
    existing = existing_cards(week_sunday)

    preview(cards, week_sunday, flags, existing)
    if flags:
        print("\nFlags:")
        for f in flags:
            print(f"  ⚠️ {f}")

    if not args.write:
        print("\nPreview only. Re-run with --write (add --only to write one card).")
        return

    if args.only:
        cards = [c for c in cards if c["label"] in args.only]
        missing = [l for l in args.only if l not in [c["label"] for c in cards]]
        if missing:
            print(f"\n❌ --only labels with no card: {missing}")
            return

    print("\nWriting…")
    written, refused = write_cards(cards, week_sunday, existing, flags)
    for label, kind in written:
        print(f"  ✅ {label}: card {kind} (Saved)")
    for label, why in refused:
        print(f"  ❌ {label} refused: {why}")
    print("\nOpen Certinia, eyeball, and click Submit yourself.")


if __name__ == "__main__":
    main()
