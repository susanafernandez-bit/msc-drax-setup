#!/usr/bin/env python3
"""Gather the portfolio dashboard snapshot.

Reads every source the dashboard displays and writes one structured snapshot
file (Claude | Admin/dashboard_snapshot.json). The render step
(render_dashboard.py) reads the snapshot and writes the HTML, so gathering and
display stay separable and a future UI can read the same snapshot.

Sources, per the 7-8 Oct 2026 design (agent-roadmap.md):
  - account profiles: health line, the five markers, staleness stamps
  - Salesforce exports (refresh_salesforce_hours.py): all-resources hours
    per Assist Core milestone, per account
  - Certinia personal utilisation CSV: Lexie's hours per project per week,
    plus the rolling 4-week billable % (reuses brief_utilisation's rule)
  - hours ledger store: Lexie's calendar month-to-date per account
  - DELIVERABLES.md: health notes and monthly pack cells
  - _LATEST.md: latest other-people Slack activity per account
  - radar_latest.json per account, if the brief has written it
  - harvest_tasks.py --scan-open --json: open task rows per account

The account registry lives in dashboard_config.json (local, personalised);
this script stays generic so it can ship.

    python3 .claude/scripts/gather_dashboard.py
    python3 .claude/scripts/gather_dashboard.py --out /tmp/snap.json
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parents[1]
sys.path.insert(0, str(SCRIPT_DIR))

from brief_utilisation import (  # noqa: E402
    FLOOR,
    latest_csv as util_latest_csv,
    read_rows as util_read_rows,
    rolling_four_weeks,
)

CONFIG = json.loads((SCRIPT_DIR / "dashboard_config.json").read_text(encoding="utf-8"))
BOB = ROOT / "Claude | BoB"
OUT_DEFAULT = ROOT / "Claude | Admin" / "dashboard_snapshot.json"
DELIVERABLES = ROOT / "Claude | Admin" / "DELIVERABLES.md"
SLACK_REGISTRY = ROOT / "Claude | Admin" / "slack-channels.md"


def parse_slack_registry():
    """Client channel rows from slack-channels.md, keyed by account code.
    The registry is the single source of truth for channel IDs, so the
    dashboard reads it rather than keeping its own list."""
    channels = {}
    if not SLACK_REGISTRY.exists():
        return channels
    in_client = False
    for line in SLACK_REGISTRY.read_text(encoding="utf-8").splitlines():
        if line.startswith("## Client channels"):
            in_client = True
            continue
        if in_client and line.startswith("## "):
            break
        if not (in_client and line.startswith("|")):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 4 or cells[0] in ("Account", "") or set(cells[0]) <= set("-: "):
            continue
        code, name, cid = cells[1], cells[2].strip(), cells[3]
        if not name.startswith("#"):
            continue
        channels.setdefault(code, []).append(
            {"name": name, "id": cid, "type": cells[4] if len(cells) > 4 else ""})
    return channels

MARKERS = ("Live now", "Top risk", "Renewal", "Zendesk team", "Key contacts")
MARKER_RE = re.compile(r"^\*\*(" + "|".join(MARKERS) + r"):\*\* (.*?) · _as at (.*?)_$")
HEALTH_RE = re.compile(r"^\*\*Assist Health: (.+?)\*\*(.*?)$")
HUMAN_DATE_RE = re.compile(r"(\d{1,2}) (\w+) (\d{4})")
MONTHS = {m.lower(): i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], start=1)}
# Derived from the config registry, not hardcoded, so the script stays
# generic: an adopter's DELIVERABLES.md columns follow their own accounts.
DELIV_CODES = [a["code"] for a in CONFIG["accounts"]]


def human_date(s: str):
    m = HUMAN_DATE_RE.search(s or "")
    if not m:
        return None
    d, mon, y = m.groups()
    if mon.lower() not in MONTHS:
        return None
    try:
        return dt.date(int(y), MONTHS[mon.lower()], int(d))
    except ValueError:
        return None


def parse_profile(acct):
    path = BOB / acct["folder"] / acct["profile"]
    if not path.exists():
        return {"error": f"profile not found: {path}"}
    out = {"markers": {}, "marker_dates": {}}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("**Assist Health:") and "health" not in out:
            m = HEALTH_RE.match(line.strip())
            rating, tail = m.group(1).strip(), m.group(2)
            out["health_raw"] = line.strip()
            out["health_rating"] = rating
            out["health_note"] = ""
            pm = re.match(r" \((.+?)\)", tail)
            if pm:
                out["health_note"] = pm.group(1)
            d = (re.search(r"rating set (\d{1,2} \w+ \d{4})", tail)
                 or re.search(r"as at (\d{1,2} \w+ \d{4})", tail))
            d = human_date(d.group(1)) if d else human_date(tail) or human_date(rating)
            out["health_as_at"] = d.isoformat() if d else None
        else:
            m = MARKER_RE.match(line.strip())
            if m:
                key, val, date = m.groups()
                out["markers"][key] = val
                out["marker_dates"][key] = date
        if line.startswith("_Last major profile update:") and "profile_updated" not in out:
            d = human_date(line)
            out["profile_updated"] = d.isoformat() if d else None
        if line.startswith("_Product announcements checked:") and "announcements_checked" not in out:
            d = human_date(line)
            out["announcements_checked"] = d.isoformat() if d else None
    return out


def parse_sf(acct):
    folder = BOB / acct["folder"] / acct["sf_folder"]
    files = sorted(folder.glob("*_Salesforce_as_at_*.csv"))
    if not files:
        return {"as_at": None, "months": {}, "milestone_ends": {}}
    path = files[-1]
    as_at = re.search(r"as_at_(.+)$", path.stem).group(1)
    months, ends = {}, {}
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            ms = (r.get("Milestone") or "").strip()
            if not re.fullmatch(r"Month \d+", ms):
                continue  # Assist Core only: excludes Month N - TAM and AI Expert Phase
            n = int(ms.split()[1])
            try:
                h = float(r["Total Hours"] or 0)
            except ValueError:
                h = 0.0
            months[n] = months.get(n, 0.0) + h
            end = (r.get("Milestone End") or "").strip()
            if end:
                ends[n] = end
    return {"as_at": as_at,
            "months": {str(k): round(v, 2) for k, v in sorted(months.items())},
            "milestone_ends": ends}


def current_and_prev(sf, today):
    """Open milestone = the one whose end date is still ahead (PBE's numbering
    restarts each term, so highest number is wrong). Prev = the closed
    milestone with the latest end date. None means no open milestone."""
    def end(n):
        e = sf["milestone_ends"].get(n) or sf["milestone_ends"].get(str(n))
        return dt.date.fromisoformat(e) if e else None
    nums = [int(n) for n in sf["months"]]
    open_ms = [n for n in nums if end(n) and end(n) >= today]
    cur = max(open_ms, key=lambda n: (end(n), n)) if open_ms else None
    closed = [n for n in nums if n != cur]
    prev = max(closed, key=lambda n: (end(n) or dt.date.min, n)) if closed else None
    return cur, prev


def utilisation_by_project(rows):
    """Lexie's hours per week per project name, all rows."""
    by = {}
    for r in rows:
        ws, proj, h = r["Week Start"], r["Project"], float(r["Hours"] or 0)
        by.setdefault(proj, {}).setdefault(ws, 0.0)
        by[proj][ws] += h
    return by


def certinia_weeks(acct, by_project):
    weeks = {}
    for proj, wsh in by_project.items():
        if not any(s.lower() in proj.lower() for s in acct["util_matches"]):
            continue
        for ws, h in wsh.items():
            weeks[ws] = weeks.get(ws, 0.0) + h
    last2 = sorted(weeks)[-2:]
    return [{"week": w, "hours": round(weeks[w], 2)} for w in last2]


def ledger_mtd(acct, month):
    path = BOB / acct["folder"] / acct["sf_folder"].split("/")[0] / "Monthly Ledgers" / ".store" / f"{month}-{acct['code']}.json"
    if not path.exists():
        return {"hours": None, "through": None}
    store = json.loads(path.read_text(encoding="utf-8"))
    days = store.get("days", {})
    total = round(sum(d.get("total", 0.0) for d in days.values()), 2)
    through = max(days) if days else None
    return {"hours": total, "through": through}


def parse_deliverables():
    """Health-notes and monthly-pack cells from DELIVERABLES.md tables.
    Columns are mapped from each table's header row, not by position, because
    the two tables carry different extra columns (Due, TIC, Submitted)."""
    text = DELIVERABLES.read_text(encoding="utf-8").splitlines()
    tables = {"health_notes": {}, "packs": {}}
    current, colmap = None, None
    for line in text:
        if line.startswith("## Account health notes"):
            current, colmap = "health_notes", None
            continue
        if line.startswith("### Monthly pack tracker"):
            current, colmap = "packs", None
            continue
        if line.startswith("## ") or line.startswith("# "):
            current, colmap = None, None
            continue
        if not (current and line.startswith("|")):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not cells:
            continue
        if colmap is None and any(c in DELIV_CODES for c in cells):
            colmap = {c: i for i, c in enumerate(cells) if c in DELIV_CODES}
            continue
        if colmap is None or set(cells[0]) <= set("-: ") or "Month" in cells[0]:
            continue
        m = re.match(r"(\w+) (\d{4})", cells[0])
        if not m or m.group(1).lower() not in MONTHS:
            continue
        tables[current][f"{m.group(1)} {m.group(2)}"] = {
            code: cells[i] for code, i in colmap.items() if i < len(cells)}
    return tables


def parse_latest(acct):
    path = BOB / acct["folder"] / acct["latest"]
    if not path.exists():
        return None
    headline, meta = None, None
    for line in path.read_text(encoding="utf-8").splitlines():
        if headline is None:
            m = re.match(r"^## \[(.+?)\] — (.+)$", line)
            if m:
                headline = {"date": m.group(1), "text": m.group(2)}
                continue
        if headline and meta is None:
            m = re.match(r"^(\d+ msgs?[^·]*)·\s*(.+)$", line)
            if m:
                meta = {"count": m.group(1).strip(), "channels": m.group(2).strip()}
                break
    if not headline:
        return None
    return {"headline": headline, "meta": meta}


def parse_radar(acct):
    path = BOB / acct["folder"] / Path(acct["profile"]).parent / "radar_latest.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"error": "unparseable"}


def harvest_tasks():
    cmd = [sys.executable, str(SCRIPT_DIR / "harvest_tasks.py"), "--scan-open", "--json"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        return None, res.stderr.strip()
    try:
        return json.loads(res.stdout), None
    except json.JSONDecodeError:
        return None, "unparseable JSON from harvest_tasks.py"


def forecasts(month):
    """Per-account projection from `hours_ledger.py forecast`. Pure script,
    but it needs the month's calendar, which only a brief run has fetched
    (/tmp/brief_calendar.json, Step 1b Part 3): inside a brief run the
    dashboard carries projections, on an ad hoc rebuild it skips them with a
    warning rather than inventing a fetch."""
    cal = Path("/tmp/brief_calendar.json")
    if not cal.exists():
        return {}, "no /tmp/brief_calendar.json: projection lines skipped (present after a brief run's calendar fetch)"
    cmd = [sys.executable, str(SCRIPT_DIR / "hours_ledger.py"), "forecast", str(cal),
           "--month", month, "--json"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        return {}, f"hours_ledger forecast failed: {(res.stderr or res.stdout).strip()[:200]}"
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError:
        return {}, "unparseable forecast JSON"
    return {c["code"]: c for c in data.get("clients", [])}, None


ASANA_SKIP_LABELS = {"_comment", "TEST"}
ASANA_ID_RE = re.compile(r"\b([A-Z]{2,4}ID-\d+)\b")


def asana_account_boards():
    """Per-account board list from the Asana config, in config order (which
    holds the natural instance order for GYG). A label belongs to an account
    when it is the code (COT) or code-prefixed (GYG-PX)."""
    cfg_path = Path.home() / ".claude" / "asana-config.json"
    if not cfg_path.exists():
        return {}
    projects = json.loads(cfg_path.read_text(encoding="utf-8")).get("projects", {})
    out = {}
    for acct in CONFIG["accounts"]:
        code = acct["code"]
        out[code] = [{"label": l, "project_gid": str(projects[l])}
                     for l in projects if l == code or l.startswith(code + "-")]
    return out


def asana_boards():
    """Read every configured board and return {item_id: card info}.
    The profile's Live now marker carries the card ID per workstream
    (e.g. '[Asana GYGID-29]'), so this is a lookup by ID, never by name."""
    cfg_path = Path.home() / ".claude" / "asana-config.json"
    if not cfg_path.exists():
        return {}, ["asana-config.json not found; Asana lines will not show"]
    labels = [l for l in json.loads(cfg_path.read_text(encoding="utf-8"))
              .get("projects", {}) if l not in ASANA_SKIP_LABELS]
    cards, warnings = {}, []
    for label in labels:
        cmd = [sys.executable, str(SCRIPT_DIR / "asana_create.py"), "list", label, "--json"]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            warnings.append(f"Asana board {label} unreadable")
            continue
        try:
            for t in json.loads(res.stdout):
                if t.get("item_id"):
                    cards[t["item_id"]] = {
                        "name": t["name"], "status": t.get("status", ""),
                        "modified": (t.get("modified_at") or "")[:10],
                        "completed": bool(t.get("completed")),
                        "board": label, "gid": t.get("gid", ""),
                        "project_gid": t.get("project", "")}
        except json.JSONDecodeError:
            warnings.append(f"Asana board {label} returned unparseable JSON")
    return cards, warnings


def task_rows(harvest, code, limit=3):
    for src in (harvest or {}).get("sources", []):
        if src.get("code") != code:
            continue
        rows = [r for r in src.get("open", []) if not r.get("watch") and not r.get("hold")]
        rows.sort(key=lambda r: (r.get("due_iso") is None, r.get("due_iso") or ""))
        out = []
        for r in rows[:limit]:
            text = re.sub(r"\*\*(.+?)\*\*", r"\1", r.get("text") or r.get("full", ""))
            out.append({"text": text, "due": r.get("due_raw"),
                        "due_iso": r.get("due_iso"), "owner": r.get("owner"),
                        "red": bool(r.get("red"))})
        return out
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT_DEFAULT))
    ap.add_argument("--month", default=dt.date.today().strftime("%Y-%m"),
                    help="ledger month to read (default: current)")
    args = ap.parse_args()

    today = dt.date.today()
    snap = {"generated": dt.datetime.now().isoformat(timespec="seconds"),
            "today": today.isoformat(),
            "floor_pct": FLOOR,
            "accounts": [], "warnings": []}

    # Certinia: rolling utilisation + per-project weeks
    upath = util_latest_csv()
    util_weeks = {}
    if upath:
        rows = util_read_rows(upath)
        snap["certinia_as_at"] = re.search(r"as_at_(.+)", upath.stem).group(1)
        bill, work, weeks, driver, driver_rate = rolling_four_weeks(rows, today)
        snap["utilisation"] = {
            "rolling_pct": round(bill / work * 100, 1) if work else None,
            "window_weeks": weeks,
            "billable_hours": round(bill, 2), "working_hours": round(work, 2),
            "nonbill_driver": driver, "nonbill_driver_rate": round(driver_rate, 2),
            "above_floor": bool(work and bill / work * 100 >= FLOOR),
        }
        by_project = utilisation_by_project(rows)
        # latest-week category breakdown for the stat tile
        if weeks:
            wk = {}
            for r in rows:
                if r["Week Start"] == weeks[0]:
                    cat = r["Category"]
                    wk[cat] = round(wk.get(cat, 0.0) + float(r["Hours"] or 0), 2)
            snap["utilisation"]["latest_week"] = {"week": weeks[0], "categories": wk}
        util_weeks = by_project
    else:
        snap["warnings"].append("Certinia utilisation CSV not found")
        snap["utilisation"] = None

    harvest, err = harvest_tasks()
    if err:
        snap["warnings"].append(f"harvest_tasks.py failed: {err}")

    fc, fc_warn = forecasts(args.month)
    if fc_warn:
        snap["warnings"].append(fc_warn)

    # Non-BoB Certinia hours (last two weeks per entry, plus this/last month)
    for nb in CONFIG.get("nonbob", []):
        if not nb.get("util_matches"):
            continue
        weeks = {}
        for proj, wsh in util_weeks.items():
            if any(s.lower() in proj.lower() for s in nb["util_matches"]):
                for ws, h in wsh.items():
                    weeks[ws] = weeks.get(ws, 0.0) + h
        last2 = sorted(weeks)[-2:]
        nb["certinia_weeks"] = [{"week": w, "hours": round(weeks[w], 2)} for w in last2]
        months = {}
        for ws, h in weeks.items():
            months[ws[:7]] = months.get(ws[:7], 0.0) + h
        keep = sorted(months)[-2:]
        nb["util_months"] = {m: round(months[m], 2) for m in keep}
        if nb.get("task_source"):
            # Long-form non-BoB engagements keep tasks in their engagement
            # profile, which harvest reads as a source; cover stints do not.
            nb["tasks"] = task_rows(harvest, nb["task_source"], limit=4)
        if nb.get("profile_path"):
            nb["profile_path"] = str((ROOT / nb["profile_path"]).resolve())

    snap["asana"], asana_warns = asana_boards()
    snap["warnings"].extend(asana_warns)
    account_boards = asana_account_boards()

    deliverables = parse_deliverables()
    snap["deliverables"] = deliverables
    slack_channels = parse_slack_registry()

    for acct in CONFIG["accounts"]:
        entry = {k: acct[k] for k in ("code", "name", "sub")}
        entry["sf"] = parse_sf(acct)
        cur, prev = current_and_prev(entry["sf"], today)
        entry["sf_current"] = cur
        entry["sf_prev"] = prev
        entry["ledger"] = ledger_mtd(acct, args.month)
        entry.update(parse_profile(acct))
        entry["certinia_weeks"] = certinia_weeks(acct, util_weeks)
        entry["forecast"] = fc.get(acct["code"])
        entry["latest"] = parse_latest(acct)
        entry["radar"] = parse_radar(acct)
        entry["tasks"] = task_rows(harvest, acct["code"])
        entry["channels"] = slack_channels.get(acct["code"], [])
        entry["asana_boards"] = account_boards.get(acct["code"], [])
        entry["profile_path"] = str((BOB / acct["folder"] / acct["profile"]).resolve())
        snap["accounts"].append(entry)

    snap["nonbob"] = CONFIG.get("nonbob", [])
    eac = dict(CONFIG.get("eac", {}))
    for c in eac.get("closed", []) + eac.get("active", []):
        if c.get("profile_path"):
            c["profile_path"] = str((ROOT / c["profile_path"]).resolve())
    for c in eac.get("closed", []):
        if c.get("util_matches") and util_weeks:
            tot = 0.0
            for proj, wsh in util_weeks.items():
                if any(s.lower() in proj.lower() for s in c["util_matches"]):
                    tot += sum(wsh.values())
            c["logged_hours"] = round(tot, 2)
    label = eac.get("asana_label")
    if label:
        cfg_path = Path.home() / ".claude" / "asana-config.json"
        if cfg_path.exists():
            projects = json.loads(cfg_path.read_text(encoding="utf-8")).get("projects", {})
            if projects.get(label):
                eac["asana_project_gid"] = str(projects[label])
    snap["eac"] = eac

    out = Path(args.out)
    out.write_text(json.dumps(snap, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"snapshot written: {out}")
    for w in snap["warnings"]:
        print(f"WARNING: {w}", file=sys.stderr)
    missing = [a["code"] for a in snap["accounts"] if not a.get("markers")]
    if missing:
        print(f"WARNING: no markers found in: {', '.join(missing)}", file=sys.stderr)


if __name__ == "__main__":
    main()
