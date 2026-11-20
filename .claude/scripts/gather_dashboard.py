#!/usr/bin/env python3
"""Gather the portfolio dashboard snapshot.

Reads every source the dashboard displays and writes one structured snapshot
file (Claude | Admin/dashboard_snapshot.json). The render step
(render_dashboard.py) reads the snapshot and writes the HTML, so gathering and
display stay separable and a future UI can read the same snapshot.

Sources, per the 7-9 Oct 2026 design (agent-roadmap.md):
  - account profiles: health line, the seven markers (Live now, Emerging,
    Top risk, Renewal, Entitlements, Zendesk team, Key contacts), staleness
    stamps
  - Salesforce exports (refresh_salesforce_hours.py): all-resources hours
    per Assist Core milestone, per account
  - Certinia personal utilisation CSV: Lexie's hours per project per week,
    plus the rolling 4-week billable % (reuses brief_utilisation's rule)
  - hours ledger store: Lexie's calendar month-to-date per account, and for
    instance-split accounts (ABC) the per-instance split from the stored
    row titles, current and previous month
  - the month's calendar (/tmp/brief_calendar.json, present after a brief
    run): the booked line for the capacity card, ALL billable bookings
    including EAC and non-BoB, classified by hours_ledger's day_rows so
    the billable rule lives in one place only
  - DELIVERABLES.md: health notes and monthly pack cells
  - _LATEST.md: latest other-people Slack activity per account
  - radar_latest.json per account, if the brief has written it
  - harvest_tasks.py --scan-open --json: open task rows per account, plus
    the watch rows for the muted Watching group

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
    BILLABLE_CATS,
    FLOOR,
    latest_csv as util_latest_csv,
    latest_official_csv as util_official_csv,
    read_rows as util_read_rows,
    rolling_eight_weeks_official,
    rolling_four_weeks,
)
import hours_ledger as HL  # noqa: E402  day_rows: the one billable classifier
from sf_milestone import current_milestone as _sf_current_milestone  # noqa: E402
from email_age import region_holidays  # noqa: E402  one region holiday list, one owner

WORKDAY_HOURS = 7.5
HOLIDAYS = region_holidays()
INTERNAL_CATEGORIES = ("admin", "internal", "training", "customer-travel")
# Annual leave on the calendar: the absence words hours_ledger excludes,
# minus the ones that are not leave (lunch, travel, birthday, public
# holiday). Sick is not here and never was: Certinia excludes sick from
# capacity itself (Time Excluded), so the official ring starts post-sick.
LEAVE_KEYWORDS = ("annual leave", "on leave", "is off", "day off", "ooo",
                  "out of office")

CONFIG = json.loads((SCRIPT_DIR / "dashboard_config.json").read_text(encoding="utf-8"))
BOB = ROOT / "Claude | BoB"
OUT_DEFAULT = ROOT / "Claude | Admin" / "dashboard_snapshot.json"
DELIVERABLES = ROOT / "Claude | Admin" / "DELIVERABLES.md"
SLACK_REGISTRY = ROOT / "Claude | Admin" / "slack-channels.md"

# Resolved per-account paths, filled by resolve_account_paths() below from
# the folder trees via account_lookup.py (set 20 November 2026). The config
# carries account facts only (codes, matching tokens, cadence, instances):
# the per-account path copies it held until today were a second copy of
# facts the trees already own, the same staleness class the z3n account
# table had. Keyed by account code and held outside the config dicts, so
# resolved Path objects never leak into the snapshot JSON. Closed entries
# (eac.closed, nonbob_closed) keep their recorded paths: they are
# provenance for where history lives, like the registry's out-of-scope
# rows, and are never re-resolved against trees that active accounts move
# through.
ACCOUNT_PATHS = {}
NONBOB_PATHS = {}


def resolve_account_paths():
    """Resolve every config account's paths from the folder trees.

    Discovery, not convention: the Hours Reports and Salesforce Exports
    folders are found by name inside the account folder, so a folder named
    outside the scaffold convention still resolves. When discovery fails,
    the scaffold convention is the fallback and a warning prints, because
    the sites downstream already guard missing paths with .exists()."""
    import account_lookup

    accounts, _notes, _found = account_lookup.scan()
    index = {}
    for rec in accounts:
        index[rec["code"].lower()] = rec
        index[rec["name"].lower()] = rec

    def resolve_rec(code, name):
        rec = index.get((code or "").lower()) or index.get((name or "").lower())
        if rec is None and name:
            hits = [r for r in accounts if name.lower() in r["name"].lower()]
            if len(hits) == 1:
                rec = hits[0]
        return rec

    def profile_of(rec):
        if rec["profile_dir"] is None:
            return None
        profile_file, _note = account_lookup.find_profile(rec)
        if profile_file is None:
            return None
        return rec["profile_dir"] / profile_file

    warnings = []
    for acct in CONFIG.get("accounts", []):
        code = acct.get("code", "")
        rec = resolve_rec(code, acct.get("name"))
        if rec is None:
            warnings.append(
                f"dashboard_config account {code} does not resolve in the folder trees; "
                "its dashboard sections will fail loudly. Fix the folder or the config code.")
            continue
        folder = ROOT / rec["folder"]
        profile = profile_of(rec)
        hours_dir = sf_folder = None
        for sub in folder.iterdir():
            if sub.is_dir() and sub.name.endswith("| Hours Reports"):
                hours_dir = sub
                for sf in sub.iterdir():
                    if sf.is_dir() and sf.name == f"{code}_Salesforce Exports":
                        sf_folder = sf
                        break
                if sf_folder is None:
                    for sf in sub.iterdir():
                        if sf.is_dir() and "Salesforce Exports" in sf.name:
                            sf_folder = sf
                            break
                break
        if hours_dir is None:
            hours_dir = folder / f"CB_{code} | Hours Reports"
            warnings.append(f"{code}: no '| Hours Reports' folder found under {folder}; "
                            "using the scaffold convention path")
        if sf_folder is None:
            sf_folder = hours_dir / f"{code}_Salesforce Exports"
        latest = (profile.parent / "Slack Summaries" / "_LATEST.md"
                  if profile is not None else None)
        ACCOUNT_PATHS[code] = {
            "folder": folder,
            "profile": profile,
            "hours_dir": hours_dir,
            "sf_folder": sf_folder,
            "latest": latest,
        }

    for nb in CONFIG.get("nonbob", []):
        rec = resolve_rec(nb.get("code"), nb.get("name"))
        nb_profile = profile_of(rec) if rec is not None else None
        if nb_profile is not None:
            NONBOB_PATHS[nb.get("code", "")] = nb_profile
        elif nb.get("profile_path"):
            NONBOB_PATHS[nb.get("code", "")] = ROOT / nb["profile_path"]

    for w in warnings:
        print(f"path resolution warning: {w}", file=sys.stderr)


resolve_account_paths()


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
        # The registry's Channel column carries rename notes in brackets
        # ("(renamed from #x, 4 Nov 2026; ID unchanged)"). They are registry
        # record, not display: the dashboard link shows the channel name only
        # (Lexie's call, 10 November 2026).
        name = re.sub(r"\s*\(renamed\b[^)]*\)", "", name).strip()
        if not name.startswith("#"):
            continue
        channels.setdefault(code, []).append(
            {"name": name, "id": cid, "type": cells[4] if len(cells) > 4 else ""})
    return channels

MARKERS = ("Live now", "Emerging", "Top risk", "Renewal", "Entitlements",
           "Zendesk team", "Key contacts")
MARKER_RE = re.compile(r"^\*\*(" + "|".join(MARKERS) + r"):\*\* (.*?) · _as at (.*?)_$")
# Block form (Top risk, 12 Oct 2026): bare marker line, "- " bullets, then
# the as-at date on its own line. Bullets are stored newline-joined with the
# "- " prefix stripped, so single-line and block markers read the same way.
MARKER_HEAD_RE = re.compile(r"^\*\*(" + "|".join(MARKERS) + r"):\*\*$")
MARKER_DATE_RE = re.compile(r"^· ?_as at (.*?)_$")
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
    path = ACCOUNT_PATHS[acct["code"]]["profile"]
    if path is None:
        return {"error": f"no profile file resolves for {acct['code']}"}
    if not path.exists():
        return {"error": f"profile not found: {path}"}
    out = {"markers": {}, "marker_dates": {}}
    lines = path.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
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
            i += 1
            continue
        m = MARKER_RE.match(line.strip())
        if m:
            key, val, date = m.groups()
            out["markers"][key] = val
            out["marker_dates"][key] = date
            i += 1
            continue
        hm = MARKER_HEAD_RE.match(line.strip())
        if hm:
            key = hm.group(1)
            bullets, date = [], None
            j = i + 1
            while j < len(lines):
                nxt = lines[j].strip()
                if nxt.startswith("- "):
                    bullets.append(nxt[2:].strip())
                    j += 1
                    continue
                dm = MARKER_DATE_RE.match(nxt)
                if dm:
                    date = dm.group(1)
                    j += 1
                break
            if bullets:
                out["markers"][key] = "\n".join(bullets)
                if date:
                    out["marker_dates"][key] = date
            i = j
            continue
        if line.startswith("_Last major profile update:") and "profile_updated" not in out:
            d = human_date(line)
            out["profile_updated"] = d.isoformat() if d else None
        if line.startswith("_Product announcements checked:") and "announcements_checked" not in out:
            d = human_date(line)
            out["announcements_checked"] = d.isoformat() if d else None
        i += 1
    return out


def parse_sf(acct):
    folder = ACCOUNT_PATHS[acct["code"]]["sf_folder"]
    out = {"as_at": None, "months": {}, "milestone_ends": {}, "milestone_status": {}}
    # Companion account-facts JSON from the weekly refresh: ARR off the
    # Account record plus the Assist term end, for the entitlements card.
    facts_files = sorted(folder.glob(f"{acct['code']}_account_as_at_*.json"))
    if facts_files:
        try:
            out["account_facts"] = json.loads(facts_files[-1].read_text(encoding="utf-8"))
        except (ValueError, OSError):
            pass
    files = sorted(folder.glob("*_Salesforce_as_at_*.csv"))
    if not files:
        return out
    path = files[-1]
    as_at = re.search(r"as_at_(.+)$", path.stem).group(1)
    months, ends, resources = {}, {}, {}
    # Prior-term months are kept aside (not skipped) for the prev-month
    # fallback in current_and_prev: a renewal's first weeks are often still
    # logged to the old project (a renewal, Sep 2026), and the new term has no closed
    # milestone yet, so without the fallback the Capacity card's Prev column
    # shows nothing for the month that just closed.
    prior_months, prior_ends = {}, {}
    # Milestone Status (Planned / Open / Approved / Canceled) off the Milestone
    # record, written by the refresh. An Open milestone with no logged time
    # arrives as a synthetic zero-hour row, so months/ends/status cover a
    # freshly opened month the timecards alone would hide.
    ms_status = {}
    with open(path, encoding="utf-8-sig") as f:
        sf_rows = list(csv.DictReader(f))
    # Identify current term's project via shared helper so months/ends/resources
    # are scoped to one term. Without this, a renewal whose new-term Month N
    # shares a number with the old term's Month N would add hours from both
    # terms into the same bucket and could pick the wrong end date.
    _, current_project = _sf_current_milestone(sf_rows)
    for r in sf_rows:
            ms = (r.get("Milestone") or "").strip()
            if not re.fullmatch(r"Month \d+", ms):
                continue  # Assist Core only: excludes Month N - TAM and AI Expert Phase
            if current_project and (r.get("Project") or "").strip() != current_project:
                n = int(ms.split()[1])
                try:
                    h = float(r["Total Hours"] or 0)
                except ValueError:
                    h = 0.0
                prior_months[n] = prior_months.get(n, 0.0) + h
                end = (r.get("Milestone End") or "").strip()
                if end:
                    prior_ends[n] = end
                continue
            n = int(ms.split()[1])
            try:
                h = float(r["Total Hours"] or 0)
            except ValueError:
                h = 0.0
            months[n] = months.get(n, 0.0) + h
            end = (r.get("Milestone End") or "").strip()
            if end:
                ends[n] = end
            st = (r.get("Milestone Status") or "").strip()
            if st:
                ms_status[n] = st
            name = (r.get("Resource") or "").strip()
            if name:
                res = resources.setdefault(n, {})
                res[name] = round(res.get(name, 0.0) + h, 2)
    out.update({"as_at": as_at,
                "months": {str(k): round(v, 2) for k, v in sorted(months.items())},
                "milestone_ends": ends,
                "milestone_status": {str(k): v for k, v in ms_status.items()},
                "resources": {str(k): v for k, v in sorted(resources.items())},
                "prior_months": {str(k): round(v, 2) for k, v in sorted(prior_months.items())},
                "prior_ends": prior_ends})
    return out


def current_and_prev(sf, today):
    """Open milestone = the one Certinia holds as Status "Open" when the
    refresh wrote statuses; that milestone accepts time even past its target
    date, which the end-date test alone would close (GYG/PRA/AMY, 2 Nov 2026:
    October still Open, November Planned and closed for time entry). Without
    statuses, falls back to the end-date test. Prev = the closed milestone
    with the latest end date. None means no open milestone.

    Renewal fallback: when the current term has no closed milestone yet (its
    first month is still open), the month that just closed sits on the prior
    term's project, so prev falls back to the prior term's latest-closed
    milestone. Prior numbers that collide with a live current-term month are
    excluded: the render reads prev hours out of "months", which holds the
    current term's figure, so a collision would label the new term's hours as
    the previous month. (a renewal, Sep 2026: September logged to the old
    project, so the Capacity card's Prev column was empty.)"""
    def end(n):
        e = sf["milestone_ends"].get(n) or sf["milestone_ends"].get(str(n))
        return dt.date.fromisoformat(e) if e else None

    def status(n):
        st = sf.get("milestone_status", {})
        return st.get(n) or st.get(str(n)) or ""

    def prior_end(n):
        e = sf.get("prior_ends", {}).get(n) or sf.get("prior_ends", {}).get(str(n))
        return dt.date.fromisoformat(e) if e else None
    nums = [int(n) for n in sf["months"]]
    open_by_status = [n for n in nums if status(n) == "Open"]
    if open_by_status:
        cur = max(open_by_status, key=lambda n: (end(n) or dt.date.min, n))
    else:
        open_ms = [n for n in nums if end(n) and end(n) >= today]
        cur = max(open_ms, key=lambda n: (end(n), n)) if open_ms else None
    closed = [n for n in nums if n != cur]
    prev = max(closed, key=lambda n: (end(n) or dt.date.min, n)) if closed else None
    if prev is None:
        pnums = [int(n) for n in sf.get("prior_months", {}) if int(n) not in nums]
        prev = (max(pnums, key=lambda n: (prior_end(n) or dt.date.min, n))
                if pnums else None)
    return cur, prev


def shift_month_back(d):
    return d.replace(day=1) - dt.timedelta(days=1)


def milestone_history(acct, today, hl_cfg=None):
    """Bar series for the render step's milestone chart card (13 Oct design):
    per-milestone all-resources hours against the account's monthly Assist
    package cap (28h default, per-account override in the ledger config),
    sibling to the sf block and read from the same newest export.

    Grouped by (Project, Milestone), never the milestone label alone, because
    a renewal opens a new Salesforce project and the numbering restarts at
    Month 1 (QRS holds two terms in one export, JKL renewed in September):
    label-only grouping merges the terms' like-numbered months and a numeric
    sort puts the new term before the dead one it replaced. Terms are ordered
    by their first logged week, milestones within a term by number.

    Interior zero months are filled (XYZ's Month 9, JKL's Month 7), a filled
    bar's end dated one month back from the milestone that follows it. A paid
    month with nothing logged is the one signal the chart must not skip, and
    without the fill the next bar's inferred start spans two months. Nothing
    is invented past a term's own first and last milestone.

    The oldest bar is dropped: the export window cuts it mid-milestone, so
    its total reads low. Which milestones show is a gather judgement; the
    render step lays out what arrives and never re-derives it."""
    folder = ACCOUNT_PATHS[acct["code"]]["sf_folder"]
    files = sorted(folder.glob("*_Salesforce_as_at_*.csv"))
    if not files:
        return None
    path = files[-1]
    as_at = re.search(r"as_at_(.+)$", path.stem).group(1)
    groups, first_week = {}, {}
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            ms = (r.get("Milestone") or "").strip()
            if not re.fullmatch(r"Month \d+", ms):
                continue  # Assist Core only: excludes Month N - TAM and AI Expert Phase
            try:
                h = float(r["Total Hours"] or 0)
            except ValueError:
                h = 0.0
            proj = (r.get("Project") or "").strip()
            g = groups.setdefault((proj, int(ms.split()[1])), {"hours": 0.0, "end": ""})
            g["hours"] += h
            end = (r.get("Milestone End") or "").strip()
            if end:
                g["end"] = end
            st = (r.get("Milestone Status") or "").strip()
            if st:
                g["status"] = st
            try:
                ws = dt.date.fromisoformat((r.get("Start Date") or "")[:10])
                first_week[proj] = min(first_week.get(proj, ws), ws)
            except ValueError:
                pass
    bars = []
    for proj in sorted({p for p, _ in groups}, key=lambda p: first_week.get(p, dt.date.max)):
        nums = sorted(n for p, n in groups if p == proj)
        seq = []
        for i, n in enumerate(nums):
            seq.append((n, groups[(proj, n)]))
            if i + 1 < len(nums) and nums[i + 1] > n + 1:
                nxt_end = groups[(proj, nums[i + 1])]["end"]
                for k in range(n + 1, nums[i + 1]):
                    end = ""
                    if nxt_end:
                        try:
                            e = dt.date.fromisoformat(nxt_end)
                            for _ in range(nums[i + 1] - k):
                                e = shift_month_back(e)
                            end = e.isoformat()
                        except ValueError:
                            pass
                    seq.append((k, {"hours": 0.0, "end": end}))
        for n, g in seq:
            # Status wins when the refresh wrote it: an Open milestone past
            # its target date is still the live one (the date test alone would
            # close it). Filled zero months carry no status, so they keep the
            # date test. One guard (20 Nov 2026, HUP's next-term Month 1):
            # a zero-hour placeholder whose end date is already past is never
            # the live milestone, whatever its status field says — a live
            # milestone slipping past its end always has timecards against it.
            end_future = False
            if g["end"]:
                try:
                    end_future = dt.date.fromisoformat(g["end"]) >= today
                except ValueError:
                    pass
            if g.get("status") == "Open" and (g["hours"] > 0 or end_future):
                is_open = True
            else:
                is_open = end_future
            bars.append({"label": f"M{n}", "hours": round(g["hours"], 2),
                         "end": g["end"], "open": is_open, "_proj": proj})
    if len(bars) > 1:
        bars = bars[1:]  # the export window cuts the oldest mid-milestone

    # Drop a next-term project that has no timecards at all (HUP's Month 1
    # placeholder, 20 Nov 2026): a 0h bar for a term that has not started
    # reads as a data fault on the client tab, and every other tab is clean
    # of it. A 0h milestone INSIDE a live term stays: a paid month with
    # nothing logged is the one signal the chart must not skip. A project
    # holding the open milestone always stays.
    proj_hours = {}
    for (p, _n), g in groups.items():
        proj_hours[p] = proj_hours.get(p, 0.0) + g["hours"]
    open_projs = {b["_proj"] for b in bars if b.get("open")}
    drop_projs = {p for p, tot in proj_hours.items()
                  if tot == 0 and p not in open_projs}
    bars = [b for b in bars if b.get("_proj") not in drop_projs]
    for b in bars:
        del b["_proj"]

    # Merge bars whose milestones end in the same calendar month: a mid-month
    # renewal closes the old term's final milestone and opens the new term's
    # first inside one month (REA, September 2026), and two bars for one
    # month read as a data fault. The merged bar keeps one part per
    # milestone so the render can stack them in two shades and the two
    # contracts stay visible (the consultant's call, 20 Nov 2026).
    merged = []
    for b in bars:
        key = b["end"][:7] if b["end"] else None
        if key and merged and merged[-1].get("end", "")[:7] == key:
            prev = merged[-1]
            prev.setdefault("parts", [{"label": prev["label"],
                                       "hours": prev["hours"],
                                       "end": prev["end"],
                                       "open": prev["open"]}])
            prev["parts"].append({"label": b["label"], "hours": b["hours"],
                                  "end": b["end"], "open": b["open"]})
            prev["hours"] = round(prev["hours"] + b["hours"], 2)
            prev["label"] = "+".join(p["label"] for p in prev["parts"])
            prev["open"] = prev["open"] or b["open"]
            prev["end"] = max(prev["end"], b["end"])
        else:
            merged.append(dict(b))
    bars = merged

    # Shared-cap groups (the consultant's call, 20 Nov 2026): split the
    # group's milestone bars per member using the ledger stores (calendar
    # attribution, the consultant's own time), because Certinia reports the
    # shared project as one figure and cannot separate the members. The
    # residual segment is other Assist resources, so the bar's total stays
    # the Certinia all-resources figure.
    grp = next((a.get("cap_group") for a in (hl_cfg or {}).get("accounts", [])
                if a.get("code") == acct["code"] and a.get("cap_group")), None)
    if grp:
        members = [a for a in hl_cfg["accounts"]
                   if a.get("cap_group") == grp and a.get("active")]
        for b in bars:
            if not b["end"]:
                continue
            month = b["end"][:7]
            parts = {}
            for m in members:
                spath = (ROOT / m["folder"] / "Monthly Ledgers" / ".store"
                         / f"{month}-{m['code']}.json")
                if spath.exists():
                    store = json.loads(spath.read_text(encoding="utf-8"))
                    tot = round(sum(d.get("total", 0.0)
                                    for d in store.get("days", {}).values()), 2)
                    if tot:
                        parts[m["code"]] = tot
            if len(parts) > 1:
                # Two segments only (the consultant's call, 20 Nov 2026): the
                # members' calendar time. The bar height is the consultant's
                # own total for the month; the all-resources figure stays in
                # b["hours"] for the tooltip, and the SF column carries it on
                # the surface.
                b["split"] = parts
    return {"as_at": as_at, "bars": bars}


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
    path = ACCOUNT_PATHS[acct["code"]]["hours_dir"] / "Monthly Ledgers" / ".store" / f"{month}-{acct['code']}.json"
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
    the two tables carry different extra columns (Due, DEF, Submitted)."""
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


def parse_latest(acct, path_override=None):
    """The top _LATEST.md entry. Two bullet generations exist side by side:
    legacy entries carry plain ▸ key-point lines, entries from 13 November
    2026 carry `▸ #channel — text · [link](permalink)` bullets (the scanner
    ts build). Points are extracted only from the new shape: a bullet needs
    both a #channel tag and a trailing [link](...) to count, so a legacy
    bullet, a coverage note or the Action/Watch line never lands in points,
    and old entries fall back to headline-only rendering."""
    path = path_override if path_override is not None \
        else ACCOUNT_PATHS[acct["code"]]["latest"]
    if path is None or not path.exists():
        return None
    headline, meta, action_line, points = None, None, None, []
    for line in path.read_text(encoding="utf-8").splitlines():
        if headline is None:
            m = re.match(r"^## \[(.+?)\] — (.+)$", line)
            if m:
                headline = {"date": m.group(1), "text": m.group(2)}
                continue
            # Old-format entries (pre-13-Nov scanner build) head with the
            # plain weekday-and-date line; accept it so the activity card
            # renders headline-only instead of nothing.
            mo = re.match(r"^## (?:Monday|Tuesday|Wednesday|Thursday|Friday|"
                          r"Saturday|Sunday) (\d{1,2} \w+ \d{4})", line)
            if mo:
                headline = {"date": mo.group(1), "text": ""}
                continue
        if headline and meta is None:
            m = re.match(r"^(\d+ msgs?[^·]*)·\s*(.+)$", line)
            if m:
                meta = {"count": m.group(1).strip(), "channels": m.group(2).strip()}
                continue
        if headline and action_line is None and line.startswith("▸ Action:"):
            action_line = line[len("▸ Action:"):].strip()
            break
        if headline and not headline.get("text"):
            # Old-format entries carry the summary as a **Status** line; use
            # it as the headline text so the activity card renders a summary
            # instead of a bare date (20 Nov 2026).
            ms_ = re.match(r"^\*\*Status\*\*: (.+)$", line)
            if ms_:
                headline["text"] = ms_.group(1).strip()
                continue
        if headline:
            m = re.match(r"^▸ (#\S+) — (.+)$", line)
            if m:
                text = m.group(2)
                lm = re.search(r"\s*·\s*\[link\]\((https?://\S+?)\)\s*$", text)
                if lm:
                    points.append({"channel": m.group(1),
                                   "text": text[:lm.start()].rstrip(),
                                   "link": lm.group(1)})
    if not headline:
        return None

    has_action = False
    blurb = "FYI"
    if action_line:
        action_part = re.split(r"\s*·\s*Watch:", action_line, maxsplit=1)[0].strip()
        if action_part and not re.match(r"^none\b", action_part, re.IGNORECASE):
            has_action = True
            first_item = action_part.split(" · ")[0].strip()
            first_item = re.sub(r"^Lexie\s+(?:to\s+)?", "", first_item, flags=re.IGNORECASE)
            if len(first_item) > 90:
                first_item = first_item[:87].rstrip() + "…"
            blurb = first_item

    return {"headline": headline, "meta": meta, "has_action": has_action,
            "blurb": blurb, "points": points}


def parse_radar(acct):
    profile = ACCOUNT_PATHS[acct["code"]]["profile"]
    if profile is None:
        return None
    path = profile.parent / "radar_latest.json"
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
# Pipeline tiers (locked 10 November 2026): generic words as script defaults,
# per-label override in ~/.claude/asana-config.json -> pipeline. Ready To
# Start is Active on Lexie's reasoning that it is the decision output of
# scoping. Excluded statuses are never rendered; the exclusion is silent on
# the surface, the excluded count lives here only. Tiering is a gather
# judgement: the render lays out the block and never re-derives it.
ACTIVE_STATUSES = ("In Progress", "Awaiting Client Feedback", "Scoping",
                   "Ready To Start")
EXCLUDED_STATUSES = ("Completed", "Cancelled", "No Action", "Admin/Other")


# Ongoing-task sections (the consultant's call, 20 Nov 2026): everything at
# or past In Progress, plus anything blocked. Drives the Ongoing tasks card,
# which is work-in-flight, not backlog.
ONGOING_SECTION_KEYS = ("in progress", "awaiting response feedback",
                        "awaiting client feedback", "blocked", "on hold")
ACTIVE_SECTIONS = ("In Progress", "Ready to Start", "Ready To Start",
                   "Awaiting Response/Feedback", "Awaiting Client Feedback",
                   "Scoping")
EXCLUDED_SECTIONS = ("Completed", "On Hold", "Cancelled", "No Action")


def norm_section(name):
    """Section names match across boards regardless of emoji prefixes
    ('🛠️In Progress'), hyphens ('On-Hold') or casing: strip leading
    symbols, normalise separators, lowercase."""
    s = re.sub(r"^[^a-zA-Z0-9]+", "", (name or ""))
    s = s.replace("-", " ").replace("—", " ").replace("/", " ").lower()
    return re.sub(r"\s+", " ", s).strip()


def pipeline_tier(status, active, excluded, section="", active_sections=None,
                  excluded_sections=None):
    """active | emerging | None (excluded, never rendered).

    Boards that organise by SECTIONS (columns) tier by the section first
    (20 Nov 2026: the Status custom field is blank on boards whose whole
    workflow lives in the columns, and every card fell to Emerging); the
    Status field remains the fallback for boards that fill it. Section
    names are normalised before matching, so emoji prefixes and hyphens
    do not defeat the defaults. Sets are overridable per board in
    ~/.claude/asana-config.json -> pipeline -> active_sections /
    excluded_sections."""
    if section:
        ns = norm_section(section)
        a = tuple(norm_section(x) for x in (active_sections or ACTIVE_SECTIONS))
        x = tuple(norm_section(x) for x in (excluded_sections or EXCLUDED_SECTIONS))
        if ns in x:
            return None
        if ns in a:
            return "active"
        return "emerging"
    if status in active:
        return "active"
    if status in excluded:
        return None
    return "emerging"


def asana_account_boards(hl_cfg=None):
    """Per-account board list from the Asana config, in config order (which
    holds the natural instance order for ABC). A label belongs to an account
    when it is the code (XYZ) or code-prefixed (ABC-PX). A shared-cap
    account additionally carries its cap_group members' boards (20 Nov 2026,
    the consultant's call: the shared tab shows both airlines' boards, each
    card labelled by its board)."""
    cfg_path = Path.home() / ".claude" / "asana-config.json"
    if not cfg_path.exists():
        return {}
    projects = json.loads(cfg_path.read_text(encoding="utf-8")).get("projects", {})
    out = {}
    for acct in CONFIG["accounts"]:
        code = acct["code"]
        labels = [l for l in projects if l == code or l.startswith(code + "-")]
        grp = next((a.get("cap_group") for a in (hl_cfg or {}).get("accounts", [])
                    if a.get("code") == code and a.get("cap_group")), None)
        if grp:
            for m in (hl_cfg or {}).get("accounts", []):
                if m.get("cap_group") == grp and m["code"] != code:
                    labels += [l for l in projects
                               if l == m["code"] or l.startswith(m["code"] + "-")]
        out[code] = [{"label": l, "project_gid": str(projects[l])} for l in labels]
    return out


def asana_boards():
    """Read every configured board and return {item_id: card info}.
    The profile's Live now marker carries the card ID per workstream
    (e.g. '[Asana ABCID-29]'), so this is a lookup by ID, never by name."""
    cfg_path = Path.home() / ".claude" / "asana-config.json"
    if not cfg_path.exists():
        return {}, ["asana-config.json not found; Asana lines will not show"]
    labels = [l for l in json.loads(cfg_path.read_text(encoding="utf-8"))
              .get("projects", {}) if l not in ASANA_SKIP_LABELS]
    cards, warnings = {}, []
    for label in labels:
        cmd = [sys.executable, str(SCRIPT_DIR / "asana_create.py"), "list", label, "--json"]
        # 12 Oct 2026: the scheduled brief was killed at the 40-minute watchdog,
        # most likely on an Asana board read hanging under the intermittent SSL
        # certificate fault. The dashboard is best-effort, so a board read that
        # hangs warns and moves on rather than holding the whole run.
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        except subprocess.TimeoutExpired:
            warnings.append(f"Asana board {label} unreadable (timed out after 90s)")
            continue
        if res.returncode != 0:
            warnings.append(f"Asana board {label} unreadable")
            continue
        try:
            for t in json.loads(res.stdout):
                # Every card is kept (20 Nov 2026, the consultant's call): the
                # board's label already ties it to the account, so cards
                # without an item-ID custom-field value still render in the
                # pipeline and task cards. The item_id key remains for the
                # profile-marker cross-reference ('[Asana HUPID-3]'); a card
                # without one keys on its gid so nothing collides, and the
                # marker chips simply do not highlight until IDs exist.
                key = t.get("item_id") or f"gid:{t.get('gid') or t['name']}"
                cards[key] = {
                    "item_id": t.get("item_id", ""),
                    "name": t["name"], "status": t.get("status", ""),
                    "section": t.get("section", ""), "due": t.get("due", ""),
                    "modified": (t.get("modified_at") or "")[:10],
                    "completed": bool(t.get("completed")),
                    "initiative": t.get("initiative", ""),
                    "board": label, "gid": t.get("gid", ""),
                    "project_gid": t.get("project", "")}
        except json.JSONDecodeError:
            warnings.append(f"Asana board {label} returned unparseable JSON")
    return cards, warnings


def pipeline_block(acct, cards, boards, cfg_path):
    """The per-account pipeline block (locked 10 November 2026): every open
    card per board with item_id, name, status, modified, initiative, board
    label, gids and its tier (a gather judgement; the render never
    re-derives it). Boards carry open/closed counts and whether the
    initiative field is configured (the column renders even when every
    value is blank, the PRA hygiene signal)."""
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    overrides = cfg.get("pipeline", {})
    defaults = cfg.get("create_defaults", {})
    out_boards, all_cards = [], []
    for b in boards:
        label = b["label"]
        active = tuple(overrides.get(label, {}).get("active_statuses", ACTIVE_STATUSES))
        excluded = tuple(overrides.get(label, {}).get("excluded_statuses", EXCLUDED_STATUSES))
        bc = [c for c in cards.values() if c.get("board") == label]
        open_cards, closed = [], 0
        for c in bc:
            if c.get("completed"):
                closed += 1
                continue
            open_cards.append({
                "item_id": c["item_id"], "name": c["name"],
                "status": c.get("status", ""), "modified": c.get("modified", ""),
                "initiative": c.get("initiative", ""),
                "section": c.get("section", ""), "due": c.get("due", ""),
                "ongoing": (bool(c.get("section")
                             and norm_section(c["section"]) in ONGOING_SECTION_KEYS)
                            or (not c.get("section") and pipeline_tier(
                                c.get("status", ""), active, excluded) == "active")),
                "tier": pipeline_tier(c.get("status", ""), active, excluded,
                                      c.get("section", ""),
                                      overrides.get(label, {}).get("active_sections"),
                                      overrides.get(label, {}).get("excluded_sections")),
                "board": label, "board_suffix": label.split("-", 1)[-1],
                "project_gid": c.get("project_gid", ""), "gid": c.get("gid", "")})
        all_cards.extend(open_cards)
        out_boards.append({
            "label": label, "suffix": label.split("-", 1)[-1],
            "project_gid": b["project_gid"], "open": len(open_cards),
            "closed": closed,
            "initiative_field": bool((defaults.get(label) or {}).get("project_field_gid"))})
    return {"boards": out_boards, "cards": all_cards}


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


def watch_rows(harvest, code, limit=24):
    """Watch task rows for the muted Watching group. The watch flag lives in
    the task rows (owned by others), never in the profile markers; the card
    IDs inside the row text are what the render matches to the Asana lookup
    for status, date and link."""
    for src in (harvest or {}).get("sources", []):
        if src.get("code") != code:
            continue
        rows = [r for r in src.get("open", []) if r.get("watch")]
        out = []
        for r in rows[:limit]:
            text = re.sub(r"\*\*(.+?)\*\*", r"\1", r.get("text") or r.get("full", ""))
            out.append({"text": text, "owner": r.get("owner"),
                        "due": r.get("due_raw"),
                        "cards": sorted(set(ASANA_ID_RE.findall(text)))})
        return out
    return []


def month_working_days(month):
    first = dt.date.fromisoformat(month + "-01")
    if first.month == 12:
        last = dt.date(first.year, 12, 31)
    else:
        last = dt.date(first.year, first.month + 1, 1) - dt.timedelta(days=1)
    return [first + dt.timedelta(days=i) for i in range((last - first).days + 1)
            if (first + dt.timedelta(days=i)).weekday() < 5
            and (first + dt.timedelta(days=i)) not in HOLIDAYS]


def prev_month_str(month):
    y, m = map(int, month.split("-"))
    return "%04d-%02d" % (y - (m == 1), (m - 2) % 12 + 1)


def internal_share(rows, weeks):
    """Internal/admin share of Lexie's own actuals over the rolling window,
    history not calendar. The same categories the utilisation tile groups as
    Internal / Admin."""
    internal = bill = 0.0
    for r in rows or []:
        if r.get("Week Start") not in weeks:
            continue
        h = float(r.get("Hours") or 0)
        if r.get("Category") in INTERNAL_CATEGORIES:
            internal += h
        else:
            bill += h
    return round(internal / (internal + bill) * 100, 1) if (internal + bill) else None


def booked_hours(cal_path, month, today, cfg):
    """ALL billable bookings from today to month-end, every account including
    EAC and non-BoB. Classified by hours_ledger.day_rows so the billable rule
    (C| prefix or account-named, any organiser, unaccepted invites out) is
    written in exactly one place."""
    events = HL.parse_events(json.loads(cal_path.read_text(encoding="utf-8")))
    by_date = {}
    for ev in events:
        s, _ = HL.event_times(ev)
        if s is None:
            continue
        d = s.date()
        if d.isoformat()[:7] != month or d < today:
            continue
        by_date.setdefault(d, []).append(ev)
    booked, per_code = 0.0, {}
    for d, evs in sorted(by_date.items()):
        rows, _, _, _ = HL.day_rows(evs, cfg)
        for r in rows:
            booked += r["hours"]
            per_code[r["code"]] = round(per_code.get(r["code"], 0.0) + r["hours"], 2)
    return round(booked, 2), per_code


def leave_hours(cal_path, month, today):
    """Annual leave booked on the calendar from today to month end: the future
    commitment that stays inside capacity on the official basis (annual leave
    is not excluded, it is committed like a booking). Past leave is not added
    here; it already sits inside the elapsed split as non-billable time, and
    counting it again would double it. Timed leave blocks sum their duration;
    an all-day leave event counts the working days it spans at 7.5h. None
    when the month's calendar is absent (an ad hoc rebuild)."""
    if not cal_path.exists():
        return None
    events = HL.parse_events(json.loads(cal_path.read_text(encoding="utf-8")))
    total = 0.0

    def in_window(d):
        return d.isoformat()[:7] == month and d >= today and d.weekday() < 5

    for ev in events:
        if (ev.get("status") or "").lower() == "cancelled":
            continue
        title = (ev.get("summary") or "").lower()
        if not any(k in title for k in LEAVE_KEYWORDS):
            continue
        s, e = HL.event_times(ev)
        if s is None:
            # All-day leave: count the working days it spans, holidays out.
            sd = (ev.get("start") or {}).get("date")
            ed = (ev.get("end") or {}).get("date") or sd
            if not sd:
                continue
            try:
                d, end = dt.date.fromisoformat(sd), dt.date.fromisoformat(ed)
            except ValueError:
                continue
            while d <= end:
                if in_window(d) and d not in HOLIDAYS:
                    total += WORKDAY_HOURS
                d += dt.timedelta(days=1)
            continue
        if in_window(s.date()):
            total += (e - s).total_seconds() / 3600
    return round(total, 2)


def held_internal_hours(cal_path, month, today, cfg):
    """The month's future internal hold off the calendar (11 Nov 2026 switch,
    replacing the rolling timecard split as the hold basis): the non-billable
    PREFIXED blocks (A/T/TR/IM/IP/P, Lexie's own statement of committed
    internal time) from the day after today to month end, net of contested
    minutes. Unprefixed events are not held: an invite she may not attend or a
    flight is not reserved capacity, and the rolling average's failure was
    exactly this class of time being smoothed away.

    Classification is hours_ledger.classify so the prefix, RSVP, notice,
    cancellation and all-day rules live in one place only. Leave is excluded
    (it has its own slice) but its timed blocks still claim their minutes, and
    hold blocks on all-day leave days are dropped, so the leave slice and the
    hold never count the same time twice. Contested minutes where an internal
    block sits under a billable one go to the billable side via
    resolve_overlaps, the same minute-sweep the ledger runs. The window starts
    the day AFTER today: elapsed capacity already covers today (official_month
    sums d <= today), so today's blocks would be subtracted twice; the verified
    11 Nov figures (internal 31.0h) were computed on exactly this edge.
    Weekends and holidays are out, since left is working-day capacity and a
    hold hour must have capacity behind it. None without the month's calendar,
    which leaves the rolling split standing (official_month picks the basis)."""
    if not cal_path.exists():
        return None
    events = HL.parse_events(json.loads(cal_path.read_text(encoding="utf-8")))
    workdays = set(month_working_days(month))
    # All-day leave spans first, so hold blocks on those days can be dropped
    # (leave_hours bills them 7.5h per working day; holding the same day again
    # would double-subtract it from remaining).
    leave_days = set()
    for ev in events:
        if (ev.get("status") or "").lower() == "cancelled":
            continue
        if not any(k in (ev.get("summary") or "").lower() for k in LEAVE_KEYWORDS):
            continue
        if HL.event_times(ev)[0] is not None:
            continue  # timed leave: claims minutes below instead
        sd = (ev.get("start") or {}).get("date")
        ed = (ev.get("end") or {}).get("date") or sd
        if not sd:
            continue
        try:
            d, end = dt.date.fromisoformat(sd), dt.date.fromisoformat(ed)
        except ValueError:
            continue
        while d <= end:
            leave_days.add(d)
            d += dt.timedelta(days=1)
    by_date = {}
    for ev in events:
        s, _ = HL.event_times(ev)
        if s is None:
            continue
        d = s.date()
        if d.isoformat()[:7] != month or d <= today or d not in workdays:
            continue
        by_date.setdefault(d, []).append(ev)
    total = 0.0
    for d, evs in sorted(by_date.items()):
        classified = [HL.classify(ev, cfg) for ev in evs]
        for c, ev in zip(classified, evs):
            c["_has_attendees"] = bool(ev.get("attendees"))
        claim, hold_items = [], []
        for c in classified:
            if c["start"] is None:
                continue
            is_leave = any(k in (c["title"] or "").lower() for k in LEAVE_KEYWORDS)
            if c["billable"] or is_leave:
                claim.append(c)  # billable wins contested minutes; leave has its own slice
                continue
            if c.get("kind") in cfg["nonbillable_prefixes"] and d not in leave_days:
                hold_items.append(c)
        claimed = set()
        for c in HL.resolve_overlaps(claim):
            claimed.update(c["_minutes"])
        for c in HL.resolve_overlaps(hold_items):
            c["_minutes"] = [m for m in c["_minutes"] if m not in claimed]
        for blk in HL.merge_and_round([c for c in hold_items if c["_minutes"]]):
            total += blk["hours"]
    return round(total, 2)


def approval_lag(util_rows):
    """Billable hours sitting at Submitted on the timecard CSV: logged and
    finished, but not yet approved, so the official Utilization Result does
    not count them and the official figures read low until the approvals
    land (found live 10 November 2026: a 33h AMY onsite week read as
    internal time on the capacity card). Drafts are not a lag (still being
    edited) and non-billable time changes no displayed figure, so neither
    flags. Per-account split for chasing the approver. None when nothing is
    waiting, so the flag disappears the moment the lag clears."""
    by = {}
    for r in util_rows or []:
        if str(r.get("Billable")) != "True" or (r.get("Status") or "") != "Submitted":
            continue
        code = (r.get("Display") or "").split(" · ")[0].strip()
        if not code:
            continue
        by[code] = round(by.get(code, 0.0) + float(r.get("Hours") or 0), 2)
    if not by:
        return None
    return {"hours": round(sum(by.values()), 2), "by_account": by}


def official_month(orows, month, today, cal_path, hold_pct, booked, hold_cal=None):
    """The month block of official_utilisation (10 Nov 2026, the display half
    of the utilisation switch): the one block the capacity card and both
    portfolio pieces read. Capacity is Certinia's own (calendar hours less
    time-excluded, so sick/medical/Recharge and holidays are already off);
    elapsed covers the month's days to today; the hold is the calendar's
    future internal blocks when the month's calendar exists (11 Nov 2026
    switch, hold_cal from held_internal_hours), otherwise the rolling timecard
    split applied to the official left; hold_basis records which, so a
    mid-month basis switch is visible rather than silent. Booked is the
    calendar's billable bookings, EAC and non-BoB included; annual leave is
    the calendar's future leave. The local working-time model (capacity_block)
    is retired from display and now only feeds the hold and booked."""
    mcal = mexcl = ecal = eexcl = ebill = 0.0
    for r in orows:
        try:
            d = dt.date.fromisoformat(r["Date"][:10])
        except (ValueError, KeyError):
            continue
        if d.isoformat()[:7] != month:
            continue
        mcal += float(r["Calendar Hours"] or 0)
        mexcl += float(r["Time Excluded"] or 0)
        if d <= today:
            ecal += float(r["Calendar Hours"] or 0)
            eexcl += float(r["Time Excluded"] or 0)
            ebill += float(r["Billable"] or 0)
    capacity = round(mcal - mexcl, 2)
    elapsed_cap = round(ecal - eexcl, 2)
    left = round(capacity - elapsed_cap, 2)
    if hold_cal is not None:
        hold, hold_basis = hold_cal, "calendar"
    elif hold_pct is not None and left:
        hold, hold_basis = round(left * hold_pct / 100, 2), "rolling"
    else:
        hold, hold_basis = None, None
    leave = leave_hours(cal_path, month, today)
    remaining = None
    if left and hold is not None and leave is not None and booked is not None:
        remaining = round(left - hold - leave - booked, 2)
    return {"month": month, "calendar_hours": round(mcal, 2),
            "excluded_hours": round(mexcl, 2), "capacity": capacity,
            "elapsed_capacity": elapsed_cap,
            "elapsed_billable": round(ebill, 2),
            "elapsed_internal": round(elapsed_cap - ebill, 2),
            "left_hours": left, "hold_hours": hold, "hold_basis": hold_basis,
            "leave_hours": leave,
            "booked": booked, "remaining": remaining}


def capacity_block(month, today, util_rows, window_weeks, cal_path, ledger_cfg):
    """The Your-capacity card: working time, elapsed, left, the internal hold
    (rolling Certinia split), booked (all billable bookings incl. EAC and
    non-BoB; C| prep blocks are billable so they sit in booked, never in the
    hold), and free. Free = working time left - internal hold - booked, each
    hour subtracted once. Without the month's calendar (an ad hoc rebuild),
    booked and free are skipped with a warning rather than invented."""
    wd = month_working_days(month)
    total = round(len(wd) * WORKDAY_HOURS, 2)
    elapsed = round(len([d for d in wd if d < today]) * WORKDAY_HOURS, 2)
    left = round(len([d for d in wd if d >= today]) * WORKDAY_HOURS, 2)
    hold_pct = internal_share(util_rows, window_weeks)
    hold = round(left * hold_pct / 100, 2) if hold_pct is not None else None
    booked = per_code = free = committed = None
    if cal_path.exists():
        booked, per_code = booked_hours(cal_path, month, today, ledger_cfg)
        if hold is not None:
            free = round(left - hold - booked, 2)
            client_time = left - hold
            committed = round(booked / client_time * 100, 1) if client_time else None
    return {"month": month, "working_days": len(wd), "working_time": total,
            "elapsed_hours": elapsed, "elapsed_days": len([d for d in wd if d < today]),
            "left_hours": left, "left_days": len([d for d in wd if d >= today]),
            "hold_pct": hold_pct, "hold_hours": hold,
            "booked": booked, "booked_by_code": per_code,
            "free": free, "committed_pct": committed,
            "holidays": [f"{name} {d.strftime('%-d %b')}"
                         for d, name in sorted(HOLIDAYS.items())
                         if d.isoformat()[:7] == month]}


def ledger_store_rows(acct, month):
    path = (ACCOUNT_PATHS[acct["code"]]["hours_dir"]
            / "Monthly Ledgers" / ".store" / f"{month}-{acct['code']}.json")
    if not path.exists():
        return []
    store = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for day in sorted(store.get("days", {})):
        rows.extend(store["days"][day].get("rows", []))
    return rows


def instance_split(acct, month, markers):
    """Per-instance split for accounts whose instances are listed in the
    config (ABC). Instance rows carry Lexie's own time only (the stored row
    titles name the instance on every multi-instance booking), current and
    previous month; the pool row (rendered from the account-level figures)
    carries the all-resources figure and the projection. Marker segments are
    attributed by the same tokens for the per-instance stream counts."""
    insts = acct.get("instances")
    if not insts:
        return None

    def attribute(text):
        for inst in insts:
            for tok in inst["tokens"]:
                if re.search(r"\b%s\b" % re.escape(tok), text):
                    return inst["code"]
        return None

    def hours_by_instance(rows):
        out, unmatched = {}, 0.0
        for r in rows:
            code = attribute(r.get("activity") or "")
            if code:
                out[code] = round(out.get(code, 0.0) + r.get("hours", 0.0), 2)
            else:
                unmatched = round(unmatched + r.get("hours", 0.0), 2)
        return out, unmatched

    cur_rows = ledger_store_rows(acct, month)
    prev_rows = ledger_store_rows(acct, prev_month_str(month))
    cur_by, cur_unmatched = hours_by_instance(cur_rows)
    prev_by, prev_unmatched = hours_by_instance(prev_rows)

    out = []
    for inst in insts:
        segs_a, segs_e = [], []
        for seg in (markers.get("Live now") or "").split(";"):
            if seg.strip() and attribute(seg) == inst["code"]:
                segs_a.append(seg.strip())
        for seg in (markers.get("Emerging") or "").split(";"):
            if seg.strip() and attribute(seg) == inst["code"]:
                segs_e.append(seg.strip())
        out.append({"code": inst["code"], "name": inst["name"],
                    "note": inst.get("note", ""),
                    "hours_cur": cur_by.get(inst["code"]),
                    "hours_prev": prev_by.get(inst["code"]),
                    "active": segs_a, "emerging": segs_e})
    return {"instances": out, "hours_unmatched_cur": round(cur_unmatched, 2),
            "hours_unmatched_prev": round(prev_unmatched, 2)}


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
    util_rows = None
    if upath:
        rows = util_read_rows(upath)
        util_rows = rows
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

    # Official utilisation (phase 2 of the 10 Nov 2026 switch): Certinia's
    # Utilization Result rows, the figure behind the reports management
    # reads. Capacity basis, rolling 8 weeks against the 70% billable
    # target, weekly rows for the tile's trend. The timecard block above
    # stays untouched: it answers where the time went, a different question.
    opath = util_official_csv()
    if opath:
        orows = util_read_rows(opath)
        bill8, denom8, cred8, weeks8 = rolling_eight_weeks_official(orows, today)
        by_wk = {}
        for r in orows:
            d = dt.date.fromisoformat(r["Date"][:10])
            wk = d - dt.timedelta(days=d.weekday())
            # Day filter, never week start: the CSV runs to month end (10 Nov
            # 2026) and future days of the current week would otherwise land
            # in its denominator as zero-billable capacity.
            if d > today:
                continue
            w = by_wk.setdefault(wk, {"cal": 0.0, "excl": 0.0, "bill": 0.0})
            w["cal"] += float(r["Calendar Hours"] or 0)
            w["excl"] += float(r["Time Excluded"] or 0)
            w["bill"] += float(r["Billable"] or 0)
        weekly = []
        for wk in sorted(by_wk)[-8:]:
            w = by_wk[wk]
            denom = w["cal"] - w["excl"]
            weekly.append({"week": wk.isoformat(),
                           "pct": round(w["bill"] / denom * 100) if denom else 0,
                           "billable": round(w["bill"], 1),
                           "denominator": round(denom, 1)})
        snap["official_utilisation"] = {
            "as_at": re.search(r"as_at_(.+)", opath.stem).group(1),
            "target": 70,
            "rolling_pct": round(bill8 / denom8 * 100) if denom8 else None,
            "rolling_weeks": len(weeks8),
            "billable_hours": round(bill8, 1),
            "denominator_hours": round(denom8, 1),
            "credited_hours": round(cred8, 1),
            "weekly": weekly,
        }
    else:
        snap["warnings"].append("Official utilisation CSV not found")
        snap["official_utilisation"] = None

    harvest, err = harvest_tasks()
    if err:
        snap["warnings"].append(f"harvest_tasks.py failed: {err}")

    fc, fc_warn = forecasts(args.month)
    if fc_warn:
        snap["warnings"].append(fc_warn)

    # Your-capacity card (9 Oct design): working time and the internal hold
    # need no calendar; booked and free need the month's calendar, present
    # after a brief run, so an ad hoc rebuild skips them with a warning.
    hl_cfg = HL.load_config()
    hl_global_cap = float(hl_cfg["monthly_budget_hours"])
    hl_cap_by_code = {a["code"]: float(a["monthly_budget_hours"])
                      for a in hl_cfg["accounts"] if "monthly_budget_hours" in a}
    cal_path = Path("/tmp/brief_calendar.json")
    snap["capacity"] = capacity_block(
        args.month, today, util_rows,
        (snap.get("utilisation") or {}).get("window_weeks"),
        cal_path, hl_cfg)
    if snap["capacity"]["booked"] is None:
        snap["warnings"].append(
            "capacity booked/free skipped: no /tmp/brief_calendar.json (present after a brief run)")

    # Official month block (10 Nov 2026 spec): the capacity card and both
    # portfolio pieces read the one official_utilisation block, so the month
    # figures live on it rather than on the retired local model above. The
    # hold basis is the calendar's future internal blocks when the month's
    # calendar exists (11 Nov 2026 switch), with the rolling split standing
    # as the fallback; capacity.hold_pct keeps the rolling figure either way.
    if snap.get("official_utilisation") and opath:
        snap["official_utilisation"]["month"] = official_month(
            util_read_rows(opath), args.month, today, cal_path,
            snap["capacity"].get("hold_pct"), snap["capacity"].get("booked"),
            held_internal_hours(cal_path, args.month, today, hl_cfg))
        # Approval-lag flag (built 10 November 2026, Lexie's Variant A call):
        # the official figures count approved timecards only, so submitted
        # billable time is named at the bottom of the two cards that carry
        # the affected numbers, never folded into the figures themselves.
        snap["official_utilisation"]["approval_lag"] = approval_lag(util_rows)

    # Billable Utilisation KPI (26 Oct 2026, the consultant's call): billable
    # hours submitted this month (Certinia timecards, BILLABLE_CATS, weeks
    # attributed by Week Start) over the STANDARD working hours elapsed
    # (7.5h per working day, public holidays excluded, completed days only
    # through the last working day before today, matching the ledger's
    # --through-yesterday convention). The denominator is normal available
    # time, never submitted hours, so overtime and travel logged in a week do
    # not inflate the base. Deliberately a different question from the
    # official utilisation block above: month-to-date submitted billable vs
    # the standard day, not Certinia's approved rolling figure.
    if util_rows is not None:
        bill_mtd = round(sum(float(r.get("Hours") or 0) for r in util_rows
                             if (r.get("Week Start") or "")[:7] == args.month
                             and r.get("Category") in BILLABLE_CATS), 2)
        wd_elapsed = [d for d in month_working_days(args.month) if d < today]
        std_mtd = round(len(wd_elapsed) * WORKDAY_HOURS, 2)
        snap["billable_mtd"] = {
            "billable_hours": bill_mtd, "standard_hours": std_mtd,
            "pct": round(bill_mtd / std_mtd * 100, 1) if std_mtd else None,
            "target_pct": 80,
            "working_days_elapsed": len(wd_elapsed),
            "through": wd_elapsed[-1].isoformat() if wd_elapsed else today.isoformat()}
    else:
        snap["billable_mtd"] = None
        snap["warnings"].append("Billable Utilisation tile skipped: no Certinia utilisation CSV")

    # Non-BoB Certinia hours (last two weeks per entry, plus this/last month)
    for nb in CONFIG.get("nonbob", []):
        if not nb.get("util_matches"):
            continue
        # Read rows, not project names, so EAC-box rows can be excluded: the
        # customer can carry both a closed EAC project and the project Lexie
        # bills against now (UVW), and the closed box's hours belong on the
        # EAC tab, never on the resource card.
        weeks = {}
        for r in util_rows:
            if (r.get("Category") or "") == "eac":
                continue
            proj = r.get("Project") or ""
            if not any(s.lower() in proj.lower() for s in nb["util_matches"]):
                continue
            ws = r.get("Week Start")
            weeks[ws] = weeks.get(ws, 0.0) + float(r.get("Hours") or 0)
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
        nb_profile = NONBOB_PATHS.get(nb.get("code", ""))
        if nb_profile is not None:
            nb["profile_path"] = str(nb_profile.resolve())
            # Markers from the engagement profile, so the capacity tab's
            # outside-the-book rows show the same streams split.
            nb["markers"], nb["marker_dates"] = {}, {}
            if nb_profile.exists():
                for line in nb_profile.read_text(encoding="utf-8").splitlines():
                    m = MARKER_RE.match(line.strip())
                    if m:
                        nb["markers"][m.group(1)] = m.group(2)
                        nb["marker_dates"][m.group(1)] = m.group(3)

    snap["asana"], asana_warns = asana_boards()
    snap["warnings"].extend(asana_warns)
    account_boards = asana_account_boards(hl_cfg)

    deliverables = parse_deliverables()
    snap["deliverables"] = deliverables
    slack_channels = parse_slack_registry()

    for acct in CONFIG["accounts"]:
        entry = {k: acct.get(k) for k in ("code", "name", "sub", "arr", "cadence")}
        entry["cap"] = hl_cap_by_code.get(acct["code"], hl_global_cap)
        entry["sf"] = parse_sf(acct)
        cur, prev = current_and_prev(entry["sf"], today)
        if prev is not None and str(prev) in entry["sf"].get("prior_months", {}):
            # Prev sits on the prior term's project: surface its figure in the
            # months/ends the render reads, so the Prev column shows the closed
            # month. Current-month figures stay scoped to the current term.
            entry["sf"]["months"][str(prev)] = entry["sf"]["prior_months"][str(prev)]
            if str(prev) in entry["sf"].get("prior_ends", {}):
                entry["sf"]["milestone_ends"][str(prev)] = entry["sf"]["prior_ends"][str(prev)]
        entry["sf_current"] = cur
        entry["sf_prev"] = prev
        entry["sf_resources"] = (entry["sf"].get("resources", {}).get(str(cur))
                                 if cur is not None else None)
        entry["milestone_history"] = milestone_history(acct, today, hl_cfg)
        entry["ledger"] = ledger_mtd(acct, args.month)
        # Shared-cap groups (two accounts on one Certinia project): per-member
        # share of the group's calendar month-to-date. Salesforce cannot
        # separate the members (one project), so the split is calendar
        # attribution only, the consultant's own time, and is labelled as such
        # where it renders.
        grp = next((a.get("cap_group") for a in hl_cfg["accounts"]
                    if a.get("code") == acct["code"] and a.get("cap_group")), None)
        if grp:
            hours = {}
            members = [a for a in hl_cfg["accounts"] if a.get("cap_group") == grp]
            for m in members:
                # ledger-config folders are ROOT-relative ("Claude | BoB/NN ..."),
                # unlike the dashboard config's BOB-relative ones
                spath = (ROOT / m["folder"] / "Monthly Ledgers" / ".store"
                         / f"{args.month}-{m['code']}.json")
                if spath.exists():
                    store = json.loads(spath.read_text(encoding="utf-8"))
                    tot = round(sum(d.get("total", 0.0) for d in store.get("days", {}).values()), 2)
                    if tot:
                        hours[m["code"]] = tot
            if len(hours) > 1 and sum(hours.values()) > 0:
                entry["group_split_hours"] = hours
                entry["group_split"] = {c: round(v / sum(hours.values()) * 100)
                                       for c, v in hours.items()}
                entry["group_split_names"] = {
                    m["code"]: m.get("name", m["code"]) for m in members}
                # per-member workstream markers, so each line of the shared
                # capacity split carries its own airline's streams
                try:
                    gmk = parse_profile({"code": acct["code"]}).get("markers", {})
                except Exception:
                    gmk = {}
                entry["group_split_markers"] = {
                    m["code"]: (parse_profile({"code": m["code"]}).get("markers", {})
                                if ACCOUNT_PATHS.get(m["code"], {}).get("profile")
                                else gmk)
                    for m in members}
        entry.update(parse_profile(acct))
        entry["watch"] = watch_rows(harvest, acct["code"])
        entry["instances"] = instance_split(acct, args.month, entry.get("markers", {}))
        entry["certinia_weeks"] = certinia_weeks(acct, util_weeks)
        # Her own submitted Certinia hours MTD on the account's project(s).
        # Certinia is the source of truth for Assist hours (the consultant's
        # call, 20 Nov 2026): async work across Zendesk, Asana and Slack never
        # touches the calendar, only the timesheet. The calendar ledger stays
        # the daily-fresh figure (pace, projection, the shared-cap split);
        # both are shown, each labelled by its source.
        mine_mtd = 0.0
        for proj, wsh in (util_weeks or {}).items():
            if not any(s.lower() in proj.lower()
                       for s in acct.get("util_matches", [])):
                continue
            for ws, h in wsh.items():
                if (ws or "")[:7] == args.month:
                    mine_mtd += h
        entry["certinia_mine_mtd"] = round(mine_mtd, 2) or None
        entry["forecast"] = fc.get(acct["code"])
        latest_fb = None
        grp_l = next((a.get("cap_group") for a in hl_cfg["accounts"]
                      if a.get("code") == acct["code"] and a.get("cap_group")), None)
        if grp_l:
            leader = next((a["code"] for a in hl_cfg["accounts"]
                           if a.get("cap_group") == grp_l and a.get("active")), None)
            if leader and leader != acct["code"]:
                lp = ACCOUNT_PATHS.get(leader, {}).get("latest")
                if lp and lp.exists():
                    latest_fb = lp
        entry["latest"] = parse_latest(acct, latest_fb)
        entry["radar"] = parse_radar(acct)
        entry["tasks"] = task_rows(harvest, acct["code"])
        entry["channels"] = slack_channels.get(acct["code"], [])
        entry["asana_boards"] = account_boards.get(acct["code"], [])
        cfg_path = Path.home() / ".claude" / "asana-config.json"
        entry["pipeline"] = (pipeline_block(acct, snap["asana"],
                                            entry["asana_boards"], cfg_path)
                             if cfg_path.exists() else None)
        entry["profile_path"] = str(ACCOUNT_PATHS[acct["code"]]["profile"].resolve())
        snap["accounts"].append(entry)

    snap["nonbob"] = CONFIG.get("nonbob", [])
    # Closed non-BoBs (involvement ended, profile kept): carried through for
    # the tab's closed section, never processed for hours or tasks. The live
    # list above is a working view; the closed list is the machine-readable
    # archive, mirroring the EAC tab's active/closed split.
    snap["nonbob_closed"] = CONFIG.get("nonbob_closed", [])
    for c in snap["nonbob_closed"]:
        if c.get("profile_path"):
            c["profile_path"] = str((ROOT / c["profile_path"]).resolve())
    eac = dict(CONFIG.get("eac", {}))
    for c in eac.get("closed", []) + eac.get("active", []):
        if c.get("profile_path"):
            c["profile_path"] = str((ROOT / c["profile_path"]).resolve())
    for c in eac.get("closed", []) + eac.get("active", []):
        # EAC box hours only: rows the classifier tags "eac". Matching on the
        # customer name alone sweeps in their other projects (UVW's resource
        # engagement doubled the closed card to 11h when the CSV refreshed,
        # 12 Oct), because an EAC customer can carry non-EAC Certinia projects.
        if c.get("util_matches") and util_rows:
            tot = 0.0
            for r in util_rows:
                if (r.get("Category") or "") != "eac":
                    continue
                proj = r.get("Project") or ""
                if any(s.lower() in proj.lower() for s in c["util_matches"]):
                    tot += float(r.get("Hours") or 0)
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
