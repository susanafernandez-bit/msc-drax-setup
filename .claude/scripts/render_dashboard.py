#!/usr/bin/env python3
"""Render the portfolio dashboard HTML from the snapshot.

Reads dashboard_snapshot.json (written by gather_dashboard.py) and writes
PORTFOLIO_DASHBOARD.html. Rendering is deterministic: every judgement call
lives in the gather step or the sources, and this step only lays out what the
snapshot holds. The POC file (POC_dashboard.html) stays untouched as the
design reference.

    python3 .claude/scripts/render_dashboard.py
    python3 .claude/scripts/render_dashboard.py --snap /tmp/snap.json --out /tmp/dash.html
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import calendar
from pathlib import Path
from urllib.parse import quote

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parents[1]
SNAP_DEFAULT = ROOT / "Claude | Admin" / "dashboard_snapshot.json"
OUT_DEFAULT = ROOT / "Claude | Admin" / "PORTFOLIO_DASHBOARD.html"

CAP = 28.0
DAY = 7.5  # standard working day, the Certinia weekly bar basis used in the POC


def e(s):
    return html.escape(str(s or ""), quote=True)


def fmt_h(x):
    x = x or 0.0
    return f"{x:g}h"


def pct(h, cap=CAP):
    return (h or 0.0) / cap * 100


def r0(p):
    """Round half up, so 62.5% reads as 63% the way a person expects."""
    return int(p + 0.5)


def bar_class(p):
    if p > 100:
        return "over"
    if p > 75:
        return "warn"
    return "safe"


def first_friday_after_month_end(y, m):
    """The deliverable due date: first Friday of the month after month (y, m) ends."""
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    d = dt.date(ny, nm, 1)
    while d.weekday() != 4:  # Friday
        d += dt.timedelta(days=1)
    return d


def health_class(rating):
    r = (rating or "").lower()
    if "green" in r:
        return "green"
    if "amber" in r or "yellow" in r:
        return "amber"
    return "unk"


HEALTH_LABEL = {"green": "Green", "amber": "Amber", "unk": "Not recorded"}


def human(iso):
    if not iso:
        return ""
    try:
        d = dt.date.fromisoformat(iso)
    except ValueError:
        return iso
    return d.strftime("%-d %b")


def human_long(iso_or_str):
    if not iso_or_str:
        return ""
    try:
        d = dt.date.fromisoformat(iso_or_str)
    except ValueError:
        return iso_or_str
    return d.strftime("%-d %b %Y")


# ---------------------------------------------------------------- cards

def health_banner(acct):
    cls = health_class(acct.get("health_rating"))
    label = HEALTH_LABEL[cls]
    as_at = human_long(acct.get("health_as_at"))
    reason = acct.get("health_note") or acct.get("markers", {}).get("Top risk", "")
    lab = f"{'🟢' if cls == 'green' else '🟡' if cls == 'amber' else '⚪'} {label}"
    if as_at:
        lab += f" · as at {as_at}"
    if cls == "unk":
        lab += " · rating not recorded"
    return (f'<div class="health-banner {cls}">'
            f'<div class="hb-label">{e(lab)}</div>'
            f'<div class="hb-reason">{e(reason)}</div></div>')


def frow(key, val, warn=False):
    return (f'<div class="frow"><span class="fkey">{e(key)}</span>'
            f'<span class="fval{" warn" if warn else ""}">{e(val)}</span></div>')


def team_card(acct):
    rows = []
    text = acct.get("markers", {}).get("Zendesk team", "not recorded")
    if " · " in text:
        for part in text.split(" · "):
            key, _, val = part.strip().partition(" ")
            rows.append(frow(key, val))
    else:
        rows.append(frow("Team", text))
    return card("Zendesk team", "".join(rows))


def contacts_card(acct):
    rows = []
    text = acct.get("markers", {}).get("Key contacts", "not recorded")
    warn = "not named" in text.lower() or "not yet known" in text.lower()
    for part in [p.strip() for p in text.split(";")]:
        if not part:
            continue
        key, _, val = part.partition(" ")
        rows.append(frow(key.rstrip(","), val.strip(), warn=warn))
    return card("Customer contacts", "".join(rows))


def card(title, body, extra_head="", title_html=None):
    """title_html, when given, replaces the escaped title. Only for markup
    this script built itself from trusted IDs; never for source prose."""
    shown = title_html if title_html is not None else e(title)
    return (f'<div class="scard"><div class="scard-head"><h2>{shown}</h2>{extra_head}</div>'
            f'<div class="scard-body">{body}</div></div>')


def hours_card(acct, month_label):
    sf = acct["sf"]
    months, ends = sf["months"], sf["milestone_ends"]
    cur, prev = acct.get("sf_current"), acct.get("sf_prev")
    ledger = acct.get("ledger", {})
    rows = []
    if cur is not None:
        h = months.get(str(cur), 0.0)
        p = pct(h)
        end = human(ends.get(str(cur), ""))
        fig = f"{fmt_h(h)} SF · {fmt_h(ledger.get('hours'))} Lexie · {r0(p)}% · ends {end}"
        rows.append(hours_row(f"Month {cur} ({month_label})",
                              f'width:{r0(min(p, 100))}%', bar_class(p), fig))
    else:
        fig = f"{fmt_h(ledger.get('hours'))} Lexie · new SF project pending"
        rows.append(hours_row(f"{month_label} (no open milestone)", 'width:2%', "safe", fig))
    if prev is not None:
        h = months.get(str(prev), 0.0)
        p = pct(h)
        fig = f"{fmt_h(h)} closed · {r0(p)}%"
        over = p > 100
        rows.append(hours_row(f"Month {prev} ✓", f'width:{min(p, 100):.0f}%',
                              bar_class(p), fig, over=over))
    body = (f'<div style="margin-bottom:14px">'
            f'<div style="font-size:11px;font-weight:600;text-transform:uppercase;'
            f'letter-spacing:0.4px;color:var(--text-muted);margin-bottom:8px">'
            f'Salesforce · all resources · Assist Core only</div>{"".join(rows)}</div>')
    body += projection_block(acct)
    certs = []
    for w in acct.get("certinia_weeks", []):
        h = w["hours"]
        certs.append(hours_row(f"Wk {human(w['week'])}",
                               f'width:{min(h / DAY * 100, 100):.0f}%',
                               "warn" if h >= DAY else "safe", f"{fmt_h(h)} of week"))
    body += (f'<div><div style="font-size:11px;font-weight:600;text-transform:uppercase;'
             f'letter-spacing:0.4px;color:var(--text-muted);margin-bottom:8px">'
             f'Certinia · Lexie only</div>{"".join(certs)}'
             f'<div class="hours-note">Certinia weeks show Lexie\'s personal hours on this '
             f'account. Salesforce above is total account consumption, all resources.</div></div>')
    return card("Hours", body)


def hours_row(label, width_style, cls, fig, over=False):
    return (f'<div class="hours-row"><span class="hours-label-cell">{e(label)}</span>'
            f'<div class="bar-wrap"><div class="bar-fill {cls}" style="{width_style}"></div></div>'
            f'<span class="hours-fig{" over" if over else ""}">{e(fig)}</span></div>')


def projection_block(acct):
    """Forward-looking line on the hours card, from hours_ledger's forecast:
    spent (all resources) + Lexie's booked + ad-hoc estimate + others' stored
    estimate, against the 28. The early-month guard speaks instead of a
    number, because a day-3 projection is a guess in a number's clothes."""
    fc = acct.get("forecast")
    if not fc or fc.get("is_eac"):
        return ""
    if fc.get("early_guard") or fc.get("projected") is None:
        return ('<div class="hours-note" style="margin-top:10px">'
                'Projection: too early this month (guard lifts once enough working days '
                'have elapsed).</div>')
    proj = fc["projected"]
    budget = fc.get("budget") or 28
    parts = []
    if fc.get("known_remaining"):
        parts.append(f"{fmt_h(fc['known_remaining'])} booked")
    if fc.get("adhoc_est"):
        parts.append(f"~{fmt_h(fc['adhoc_est'])} est")
    if fc.get("others_est_hours"):
        stale = " · may be stale" if fc.get("others_est_stale") else ""
        parts.append(f"{fmt_h(fc['others_est_hours'])} others est "
                     f"({fc.get('others_est_note', '')}, as at {human(fc.get('others_est_as_at') or '')}{stale})")
    comp = " + ".join(parts) if parts else "no forward time counted yet"
    col = fc.get("month_end_colour") or "⚪"
    over = proj > budget
    return (f'<div class="hours-row" style="margin-top:10px">'
            f'<span class="hours-label-cell">Projected at end</span>'
            f'<div class="bar-wrap"><div class="bar-fill {bar_class(pct(proj))}" '
            f'style="width:{min(pct(proj), 100):.0f}%"></div></div>'
            f'<span class="hours-fig{" over" if over else ""}">'
            f'{col} {fmt_h(proj)} / {r0(budget)} · {e(comp)}</span></div>')


ASANA_TAG_RE = re.compile(r"\s*\[Asana ([A-Z]{2,4}ID-\d+(?:,\s*[A-Z]{2,4}ID-\d+)*)\]")
ASANA_ID_RE = re.compile(r"\b[A-Z]{2,4}ID-\d+\b")


def asana_line(ids, asana):
    """One muted line per card ID: status and last-moved date, with the ID
    linking to the card itself in Asana (board GID + task GID)."""
    out = []
    for iid in ids:
        c = (asana or {}).get(iid)
        if c is None:
            out.append(f'<div style="font-size:11px;color:var(--text-muted);margin-top:6px">'
                       f'Asana {e(iid)} · not found on any board</div>')
            continue
        if c.get("completed"):
            st = "completed"
        else:
            st = c.get("status") or "open"
        moved = f" · moved {human(c['modified'])}" if c.get("modified") else ""
        link = (f'<a href="{ASANA_BASE}{quote(str(c.get("project_gid", "")))}/'
                f'{quote(str(c.get("gid", "")))}" style="color:var(--blue);'
                f'text-decoration:none">{e(iid)}</a>')
        out.append(f'<div style="font-size:11px;color:var(--text-muted);margin-top:6px">'
                   f'Asana {link} · {e(st)}{e(moved)}</div>')
    return "".join(out)


def workstreams_card(acct, snap):
    live = acct.get("markers", {}).get("Live now", "")
    asana = snap.get("asana", {})
    cards = []
    for part in [p.strip() for p in live.split(";") if p.strip()]:
        m = ASANA_TAG_RE.search(part)
        ids = ASANA_ID_RE.findall(m.group(1)) if m else []
        text = ASANA_TAG_RE.sub("", part)
        cards.append(f'<div class="ws-card"><div class="ws-detail">{e(text)}</div>'
                     f'{asana_line(ids, asana)}</div>')
    if not cards:
        cards = ['<div class="ws-card"><div class="ws-detail">not recorded</div></div>']
    return card("Live now", f'<div class="two-col">{"".join(cards)}</div>')


def tasks_card(acct):
    items = []
    for t in acct.get("tasks", []):
        icon = "🔴" if t.get("red") else "→"
        when = f'<div class="task-when">{e(t["due"])}</div>' if t.get("due") else ""
        items.append(f'<div class="task-item"><span class="task-icon">{icon}</span>'
                     f'<div><div class="task-text">{e(t["text"])}</div>{when}</div></div>')
    if not items:
        items = ['<div class="task-item"><div class="task-text">No open actions</div></div>']
    return card("Upcoming tasks", "".join(items))


def activity_card(acct):
    lat = acct.get("latest")
    chans = channel_links(acct) or "no channel"
    title_html = f'Recent activity · {chans}'
    if not lat:
        return card("", '<div class="activity-box">no _LATEST.md entry</div>',
                    title_html=title_html)
    head = lat["headline"]
    meta = lat.get("meta") or {}
    count = meta.get("count", "")
    date = f'{e(head["date"])}' + (f' · {e(count)}' if count else "")
    return card("", f'<div class="activity-box"><div class="activity-date">{date}</div>'
                f'<div>{e(head["text"])}</div></div>', title_html=title_html)


def radar_card(acct):
    radar = acct.get("radar")
    if not radar:
        body = ('<div class="activity-box">No radar file yet. The brief writes '
                'radar_latest.json per account on every run; the first file arrives '
                'at the next brief.</div>')
    else:
        rows = []
        for item in radar if isinstance(radar, list) else radar.get("items", []):
            link = item.get("link")
            head = (f'<a href="{e(link)}" style="color:inherit;text-decoration:none">'
                    f'<strong>{e(item.get("update"))}</strong></a>') if link else \
                   f'<strong>{e(item.get("update"))}</strong>'
            rows.append(
                f'<div class="radar-row"><div class="radar-update">'
                f'{head} — {e(item.get("why", ""))}</div>'
                f'<div class="radar-rel">{e(item.get("relevance", ""))}</div>'
                f'<div class="radar-move">{e(item.get("move", ""))}</div></div>')
        as_at = radar.get("as_at") if isinstance(radar, dict) else None
        empty = '<div class="activity-box">no matches in the window</div>'
        body = "".join(rows) or empty
        if as_at:
            body += f'<div class="hours-note" style="margin-top:6px">as at {e(as_at)}</div>'
    return card("Product radar · matched updates", body)


SLACK_BASE = "https://zendesk.slack.com/archives/"
ASANA_BASE = "https://app.asana.com/0/"


def asana_board_buttons(acct, snap):
    """Single-board accounts get one Open Asana button. Multi-board accounts
    (GYG) get one collapsible Asana boards dropdown listing every board with
    its open-card count, so parked boards are reachable and visible at a
    glance without filling the header."""
    boards = acct.get("asana_boards", [])
    if not boards:
        return ""
    if len(boards) == 1:
        return (f'<a href="{ASANA_BASE}{quote(boards[0]["project_gid"])}" '
                f'style="background:var(--blue-lt);color:#1a5faa;padding:6px 14px;'
                f'border-radius:5px;font-size:12px;font-weight:500;text-decoration:none;'
                f'white-space:nowrap">Open Asana ↗</a>')
    open_counts = {}
    for c in (snap.get("asana") or {}).values():
        if not c.get("completed"):
            open_counts[c.get("board")] = open_counts.get(c.get("board"), 0) + 1
    rows = []
    for b in boards:
        label = b["label"].split("-", 1)[-1]
        cnt = open_counts.get(b["label"], 0)
        rows.append(f'<a href="{ASANA_BASE}{quote(b["project_gid"])}">{e(label)}'
                    f'<span class="cnt">{cnt} open</span></a>')
    return ('<details class="asana-drop"><summary>Asana boards ▾</summary>'
            f'<div class="asana-drop-menu">{"".join(rows)}</div></details>')


def open_profile_btn(path):
    """The prominent blue profile button, reused by account tabs, Non-BoB
    engagement cards and EAC cards. Opens the file in VS Code."""
    if not path:
        return ""
    href = "vscode://file" + quote(path)
    return (f'<a href="{href}" style="background:var(--blue);color:#fff;'
            f'padding:6px 14px;border-radius:5px;font-size:12px;font-weight:500;'
            f'text-decoration:none;white-space:nowrap">Open profile ↗</a>')


def tab_header(acct, snap):
    """Account name left, prominent buttons right. The profile opens in VS Code
    (a browser link would download an editable copy that stops syncing to
    Drive); the Asana button opens the board the live workstreams sit on."""
    btns = []
    if acct.get("profile_path"):
        href = "vscode://file" + quote(acct["profile_path"])
        btns.append(f'<a href="{href}" style="background:var(--blue);color:#fff;'
                    f'padding:6px 14px;border-radius:5px;font-size:12px;font-weight:500;'
                    f'text-decoration:none;white-space:nowrap">Open profile ↗</a>')
    btns.append(asana_board_buttons(acct, snap))
    sub = f' · {e(acct["sub"])}' if acct.get("sub") else ""
    return (f'<div style="display:flex;justify-content:space-between;'
            f'align-items:center;margin:14px 0 10px;gap:12px">'
            f'<div style="font-size:16px;font-weight:600;letter-spacing:-0.2px">'
            f'{e(acct["name"])} <span style="font-size:12px;color:var(--text-muted)">'
            f'{e(acct["code"])}{sub}</span></div>'
            f'<div style="display:flex;gap:8px">{"".join(btns)}</div></div>')


def channel_links(acct):
    """Linked channel names for the activity card head, from the registry."""
    return " + ".join(
        f'<a href="{SLACK_BASE}{quote(ch["id"])}" style="color:var(--blue);'
        f'text-decoration:none">{e(ch["name"])}</a>'
        for ch in acct.get("channels", []))


def account_tab(acct, month_label, snap):
    return f"""
<div id="{acct['code'].lower()}" class="tab-panel">
  {tab_header(acct, snap)}
  {health_banner(acct)}
  <div class="two-col">{team_card(acct)}{contacts_card(acct)}</div>
  {hours_card(acct, month_label)}
  {workstreams_card(acct, snap)}
  {tasks_card(acct)}
  {activity_card(acct)}
  {radar_card(acct)}
</div>"""


# ---------------------------------------------------------------- portfolio tab

def stat_tile(label, value, meta, cls="", breakdown=""):
    return (f'<div class="stat-tile {cls}"><div class="slabel">{e(label)}</div>'
            f'<div class="sval">{e(value)}</div><div class="smeta">{e(meta)}</div>{breakdown}</div>')


def utilisation_tile(snap):
    u = snap.get("utilisation") or {}
    if not u:
        return stat_tile("Consultant utilisation (rolling 4-wk)", "—",
                         "Certinia CSV not yet available")
    p = u.get("rolling_pct")
    cls = "good" if u.get("above_floor") else "warn"
    floor = f"{'🟢 Above' if u.get('above_floor') else '🔴 Below'} {snap['floor_pct']}% floor"
    weeks = u.get("window_weeks") or []
    window = f"{human(weeks[-1])} – {human(weeks[0])}" if len(weeks) > 1 else ""
    meta = f"{floor} · Certinia as at {snap.get('certinia_as_at', '—')} · window: {window}"
    breakdown = ""
    lw = u.get("latest_week")
    if lw:
        cats = lw.get("categories", {})
        week = lw["week"]
        bob = cats.get("own-accounts", 0.0)
        nb_total = cats.get("eac", 0.0) + cats.get("helping-others", 0.0)
        named = []
        for nb in snap.get("nonbob", []):
            h = sum(w["hours"] for w in nb.get("certinia_weeks", []) if w["week"] == week)
            if h > 0:
                named.append((nb["code"], h))
        named.sort(key=lambda kv: -kv[1])
        parts = [f"{e(c)} {fmt_h(h)}" for c, h in named[:2]]
        if len(named) > 2:
            parts.append(f"+{len(named) - 2} more")
        other = round(nb_total - sum(h for _, h in named), 2)
        if other > 0.005:
            parts.append(f"other {fmt_h(other)}")
        sub = f" ({' · '.join(parts)})" if parts else ""
        internal = (cats.get("admin", 0.0) + cats.get("internal", 0.0)
                    + cats.get("training", 0.0) + cats.get("customer-travel", 0.0))
        lines = [f"<strong style='color:var(--text-secondary)'>Wk {human(week)} breakdown</strong><br>",
                 f"BoB accounts: {fmt_h(bob)}<br>",
                 f"Non-BoB: {fmt_h(nb_total)}{sub}<br>",
                 f"Internal / Admin: {fmt_h(internal)}"]
        breakdown = ('<div style="margin-top:8px;padding-top:8px;border-top:1px solid '
                     f'var(--gridline);font-size:11px;color:var(--text-muted);line-height:1.7">'
                     + "".join(lines) + "</div>")
    return stat_tile("Consultant utilisation (rolling 4-wk)",
                     f"{p}%" if p is not None else "—", meta, cls, breakdown)


def packs_tile(snap, prev_month_key, due_date):
    packs = snap.get("deliverables", {}).get("packs", {}).get(prev_month_key, {})
    outstanding = [c for c, cell in packs.items() if cell.strip() == ""]
    today = dt.date.fromisoformat(snap["today"])
    overdue = max(0, (today - due_date).days)
    if not outstanding:
        return stat_tile(f"{prev_month_key.split()[0]} monthly packs", "done",
                         "All accounts delivered", "good")
    val = f"{len(outstanding)} due"
    meta = f"🔴 Overdue by {overdue} days · {', '.join(outstanding)}" if overdue \
        else f"Due {due_date.strftime('%-d %b')} · {', '.join(outstanding)}"
    return stat_tile(f"{prev_month_key.split()[0]} monthly packs", val, meta, "warn")


def overview_row(acct, month_label):
    cls = health_class(acct.get("health_rating"))
    as_at = f"<br><span style='font-size:11px;color:var(--text-muted)'>as at {e(human_long(acct.get('health_as_at')))}</span>" \
        if acct.get("health_as_at") else ""
    badge = (f'<span class="hbadge {cls}"><span class="dot"></span>{HEALTH_LABEL[cls]}</span>{as_at}')
    sf, months = acct["sf"], acct["sf"]["months"]
    cur, prev = acct.get("sf_current"), acct.get("sf_prev")
    ledger = acct.get("ledger", {})
    if cur is not None:
        h = months.get(str(cur), 0.0)
        p = pct(h)
        cur_cell = (f'<div class="hours-row" style="margin:0"><div class="bar-wrap">'
                    f'<div class="bar-fill {bar_class(p)}" style="width:{r0(min(p, 100))}%"></div></div>'
                    f'<span class="hours-fig" style="min-width:80px">{fmt_h(h)} SF · '
                    f'{fmt_h(ledger.get("hours"))} Lexie</span></div>')
    else:
        cur_cell = (f'<div class="hours-row" style="margin:0"><div class="bar-wrap">'
                    f'<div class="bar-fill safe" style="width:2%"></div></div>'
                    f'<span class="hours-fig" style="min-width:80px">{fmt_h(ledger.get("hours"))} · new project</span></div>')
    if prev is not None:
        h = months.get(str(prev), 0.0)
        p = pct(h)
        style = "color:var(--crit);font-weight:600" if p > 100 else \
            "font-variant-numeric:tabular-nums;font-size:12px;color:var(--text-secondary)"
        flag = " ⚠️" if p > 100 else ""
        prev_cell = f'<td style="{style}">{fmt_h(h)}{flag} {r0(p)}%</td>'
    else:
        prev_cell = '<td style="font-size:12px;color:var(--text-muted)">—</td>'
    # Forward marker under the current-hours bar: the projection, only when
    # the forecast produced one (guard active or no calendar file shows
    # nothing, so early-month mornings stay quiet). This line is the GYG
    # Month 21 lesson: an account heading over its cap visible without
    # opening the tab.
    fc = acct.get("forecast") or {}
    if cur is not None and fc and not fc.get("is_eac") \
            and not fc.get("early_guard") and fc.get("projected") is not None:
        col = fc.get("month_end_colour") or "⚪"
        over = fc["projected"] > (fc.get("budget") or 28)
        fstyle = "color:var(--crit);font-weight:600" if over else "color:var(--text-secondary)"
        cur_cell += (f'<div style="font-size:11px;{fstyle};margin-top:3px">'
                     f'→ {col} projected {fmt_h(fc["projected"])} / 28</div>')
    sub = f'<div class="acct-code">{e(acct["code"])}' + (f' · {e(acct["sub"])}' if acct.get("sub") else '') + '</div>'
    risk = acct.get("markers", {}).get("Top risk", "")
    renewal = acct.get("markers", {}).get("Renewal", "not recorded")
    return (f'<tr><td><div class="acct-name">{e(acct["name"])}</div>{sub}</td>'
            f'<td>{badge}</td><td>{cur_cell}</td>{prev_cell}'
            f'<td style="font-size:12px;color:var(--text-secondary)">{e(renewal)}</td>'
            f'<td class="risk-cell">{e(risk)}</td></tr>')


def nonbob_overview_rows(snap):
    """Non-BoB rows in their own table: hours are Lexie's Certinia time only
    (she is the resource), shown this month and last, never against a cap."""
    today = dt.date.fromisoformat(snap["today"])
    prev_m = today.replace(day=1) - dt.timedelta(days=1)
    keys = [prev_m.strftime("%Y-%m"), today.strftime("%Y-%m")]
    rows = []
    for nb in snap.get("nonbob", []):
        months = nb.get("util_months", {})
        cells = []
        for mk in keys:
            lbl = dt.date.fromisoformat(mk + "-01").strftime("%b")
            h = months.get(mk)
            cells.append(f"{lbl} {fmt_h(h) if h is not None else '—'}")
        hours_txt = " · ".join(cells)
        note = (f'<div style="font-size:11px;color:var(--text-muted);margin-top:2px">'
                f'{e(nb["hours_note"])}</div>') if nb.get("hours_note") else ""
        action = nb.get("open_action") or "None"
        rows.append(
            f'<tr><td><div class="acct-name">{e(nb["name"])}</div>'
            f'<div class="acct-code">{e(nb["code"])} · {e(nb["sub"])}</div></td>'
            f'<td style="font-size:12px;color:var(--text-secondary)">{e(nb["type"])}</td>'
            f'<td style="font-size:12px;font-variant-numeric:tabular-nums;'
            f'color:var(--text-secondary)">{e(hours_txt)}{note}</td>'
            f'<td class="risk-cell">{e(nb.get("risk", ""))}</td>'
            f'<td style="font-size:12px;color:var(--text-secondary)">{e(action)}</td></tr>')
    return "".join(rows)


def deliv_chip(cell, due_default):
    c = (cell or "").strip()
    if c.lower() in ("n/a", "na"):
        return '<span class="deliv-chip na">n/a</span>'
    if c:
        shown = c if c.startswith(("✅", "✓", "delivered")) else f"✓ {c}"
        return f'<span class="deliv-chip done">{e(shown)}</span>'
    return f'<span class="deliv-chip over">{e(due_default)}</span>'


def deliverables_grid(snap, codes):
    today = dt.date.fromisoformat(snap["today"])
    prev_month = today.replace(day=1) - dt.timedelta(days=1)
    prev_key = prev_month.strftime("%B %Y")
    cur_key = today.strftime("%B %Y")
    hn = snap["deliverables"]["health_notes"]
    packs = snap["deliverables"]["packs"]
    prev_hn = hn.get(prev_key, {})
    prev_packs = packs.get(prev_key, {})
    cur_due = first_friday_after_month_end(today.year, today.month)
    prev_due = first_friday_after_month_end(prev_month.year, prev_month.month)
    grid = ['<div class="deliv-grid">',
            '<div class="deliv-cell head">Deliverable</div>',
            "".join(f'<div class="deliv-cell head col-head">{c}</div>' for c in codes)]
    grid.append('<div class="deliv-cell head">%s health notes</div>' % e(prev_key.split()[0]))
    grid += [f'<div class="deliv-cell">{deliv_chip(prev_hn.get(c, ""), "due")}</div>' for c in codes]
    grid.append('<div class="deliv-cell head">%s monthly packs</div>' % e(prev_key.split()[0]))
    grid += [f'<div class="deliv-cell">{deliv_chip(prev_packs.get(c, ""), "Overdue" if today > prev_due else "due")}</div>' for c in codes]
    grid.append('<div class="deliv-cell head">%s health notes</div>' % e(cur_key.split()[0]))
    grid += [f'<div class="deliv-cell">{deliv_chip(hn.get(cur_key, {}).get(c, ""), "Due %s" % cur_due.strftime("%-d %b"))}</div>' for c in codes]
    grid.append("</div>")
    return "".join(grid), prev_key, prev_due


def portfolio_tab(snap, month_label):
    codes = [a["code"] for a in snap["accounts"]]
    grid_html, prev_key, prev_due = deliverables_grid(snap, codes)
    rows = "".join(overview_row(a, month_label) for a in snap["accounts"])
    accounts_meta = " · ".join(codes)
    tiles = (f'<div class="stat-row">{utilisation_tile(snap)}'
             f'{stat_tile("Active accounts", str(len(codes)), accounts_meta)}'
             f'{packs_tile(snap, prev_key, prev_due)}</div>')
    return f"""
<div id="portfolio" class="tab-panel active">
  {tiles}
  <div class="scard"><div class="scard-head"><h2>Account overview</h2></div>
    <div class="scard-body" style="padding:0"><table class="port-table">
      <thead><tr><th>Account</th><th>Health</th>
      <th style="min-width:130px">Hours · current month (all resources)</th>
      <th>Prev month</th><th style="max-width:170px">Renewal</th><th>Top risk</th></tr></thead>
      <tbody>{rows}</tbody></table>
      <div style="padding:5px 10px;background:var(--surface-2);font-size:11px;font-weight:600;
        text-transform:uppercase;letter-spacing:0.4px;color:var(--text-muted)">
        Non-BoB billable work · counts toward your utilisation %</div>
      <table class="port-table">
      <thead><tr><th>Account</th><th>Engagement</th>
      <th style="min-width:130px">Hours · Certinia, Lexie only</th>
      <th>Risk</th><th>Open action</th></tr></thead>
      <tbody>{nonbob_overview_rows(snap)}</tbody></table></div></div>
  <div class="scard"><div class="scard-head"><h2>Deliverables</h2></div>
    <div class="scard-body" style="padding:0">{grid_html}</div></div>
</div>"""


def eac_tab(snap):
    eac = snap.get("eac", {})
    btn = ""
    if eac.get("asana_project_gid"):
        btn = (f'<a href="{ASANA_BASE}{quote(eac["asana_project_gid"])}" '
               f'style="background:var(--blue-lt);color:#1a5faa;padding:6px 14px;'
               f'border-radius:5px;font-size:12px;font-weight:500;text-decoration:none;'
               f'white-space:nowrap">Open Asana ↗</a>')
    header = (f'<div style="display:flex;justify-content:space-between;'
              f'align-items:center;margin:14px 0 10px;gap:12px">'
              f'<div style="font-size:16px;font-weight:600;letter-spacing:-0.2px">'
              f'Expert Access</div>{btn}</div>')
    note = (f'<div style="padding:12px 14px;background:var(--unk-bg);border:1px solid '
            f'var(--gridline);border-radius:6px;margin-bottom:12px;font-size:12px;'
            f'color:var(--text-secondary)"><strong style="color:var(--text-primary)">'
            f'{e(eac.get("note", "No active EAC engagements."))}</strong></div>')
    cards = []
    for c in eac.get("closed", []):
        rows_l = [frow("Scope", c["scope"]), frow("Sessions", c["sessions"]),
                  frow("Billing", c["billing"]), frow("Outcome", c["outcome"])]
        rows_r = [frow("Customer", c["customer"]), frow("Hours logged", c["hours_logged"])]
        cap_html = ""
        if c.get("cap") and c.get("logged_hours") is not None:
            p = pct(c["logged_hours"], c["cap"])
            cap_html = (f'<div style="margin-top:10px"><div style="font-size:11px;font-weight:600;'
                        f'text-transform:uppercase;letter-spacing:0.5px;color:var(--text-muted);'
                        f'margin-bottom:6px">Cap</div>'
                        f'<div class="hours-row"><span class="hours-label-cell">EAC box</span>'
                        f'<div class="bar-wrap"><div class="bar-fill {bar_class(p)}"></div></div>'
                        f'<span class="hours-fig{" over" if p > 100 else ""}">'
                        f'{fmt_h(c["logged_hours"])} of {c["cap"]:g}h · {r0(p)}%'
                        f'{" ⚠️" if p > 100 else ""}</span></div>'
                        f'<div class="hours-note">{e(c.get("cap_note", ""))}</div></div>')
        cards.append(card(c["title"],
                          f'<div class="two-col"><div>{"".join(rows_l)}</div>'
                          f'<div>{"".join(rows_r)}</div></div>{cap_html}',
                          extra_head=(f'<span style="font-size:11px;color:var(--text-muted)">'
                                      f'{e(c["sub"])}</span> '
                                      f'{open_profile_btn(c.get("profile_path"))}')))
    placeholder = ('<div style="padding:10px 14px;background:var(--surface-2);border:1px solid '
                   'var(--gridline);border-radius:6px;font-size:12px;color:var(--text-muted)">'
                   '<strong style="color:var(--text-secondary)">When a new EAC engagement is '
                   'active, it will appear here with:</strong> engagement status · sessions '
                   'scheduled/remaining · customer contact · open pre/post-session actions · '
                   'deliverables (Z2 ticket, follow-up email) · hours logged. No health rating, '
                   'no 28h cap, no monthly pack.</div>')
    return f'<div id="eac" class="tab-panel">{header}{note}{"".join(cards)}{placeholder}</div>'


def nonbob_tab(snap):
    cards = []
    intro = ('<div style="padding:10px 14px;margin-bottom:12px;font-size:12px;'
             'color:var(--text-muted);border-bottom:1px solid var(--gridline)">'
             'Accounts where you are an Assist resource but do not own the account. Hours count '
             'toward your 37.5h week and your billable % but not against your BoB cap.</div>')
    for nb in snap.get("nonbob", []):
        certs = nb.get("certinia_weeks", [])
        cert_txt = ", ".join(f"Wk {human(w['week'])}: {fmt_h(w['hours'])}" for w in certs) or "no recent hours"
        asana_html = asana_line([nb["asana_id"]], snap.get("asana")) if nb.get("asana_id") else ""
        badge = (f'<span class="ws-badge {e(nb["current_work_badge"])}">'
                 f'{e("Live engagement" if nb["current_work_badge"] == "live" else "Wrapped up")}</span>'
                 if nb.get("current_work_badge") else "")
        current = ""
        if nb.get("current_work"):
            current = (f'<div class="ws-card" style="margin-bottom:12px;background:var(--surface-1)">'
                       f'<div style="font-size:11px;font-weight:600;text-transform:uppercase;'
                       f'letter-spacing:0.5px;color:var(--text-muted);margin-bottom:6px">Current work</div>'
                       f'<div style="font-size:13px;color:var(--text-primary);line-height:1.5">'
                       f'{e(nb["current_work"])}</div>{asana_html}{badge}</div>')
        rows_l = [frow("Type", nb["type"]), frow("Billing", nb["billing"]),
                  frow("Hours (Certinia)", cert_txt)]
        rows_r = [frow("Customer", nb.get("customer", "—")),
                  frow("Account owner", nb.get("account_owner", "—"))]
        if nb.get("tasks") is not None:
            items = []
            for t in nb["tasks"]:
                icon = "🔴" if t.get("red") else "→"
                when = f'<div class="task-when">{e(t["due"])}</div>' if t.get("due") else ""
                items.append(f'<div class="task-item"><span class="task-icon">{icon}</span>'
                             f'<div><div class="task-text">{e(t["text"])}</div>{when}</div></div>')
            action = "".join(items) or ('<div style="font-size:12px;color:var(--text-muted);'
                                        'padding:6px 0">No open actions</div>')
        else:
            action = (f'<div class="task-item"><span class="task-icon">→</span>'
                      f'<div class="task-text">{e(nb.get("open_action"))}</div></div>'
                      if nb.get("open_action") else
                      '<div style="font-size:12px;color:var(--text-muted);padding:6px 0">None</div>')
        heading = ("Open actions · tick in the profile" if nb.get("task_source")
                   else "Open actions")
        cards.append(card(f'{nb["name"]} · {nb["sub"]}',
                          f'{current}<div class="two-col"><div>{"".join(rows_l)}</div>'
                          f'<div>{"".join(rows_r)}</div></div>'
                          f'<div style="margin-top:12px"><div style="font-size:11px;font-weight:600;'
                          f'text-transform:uppercase;letter-spacing:0.5px;color:var(--text-muted);'
                          f'margin-bottom:8px">{e(heading)}</div>{action}</div>',
                          extra_head=open_profile_btn(nb.get("profile_path"))))
    return f'<div id="nonbob" class="tab-panel">{intro}{"".join(cards)}</div>'


def tab_bar(snap):
    btns = ['<button class="tab-btn active" onclick="showTab(\'portfolio\')">Portfolio</button>']
    for a in snap["accounts"]:
        dot = health_class(a.get("health_rating"))
        btns.append(f'<button class="tab-btn" onclick="showTab(\'{a["code"].lower()}\')">'
                    f'<span class="hdot {dot}"></span>{e(a["code"])}</button>')
    btns.append('<button class="tab-btn" onclick="showTab(\'eac\')">EAC</button>')
    btns.append('<button class="tab-btn" onclick="showTab(\'nonbob\')">Non-BoB</button>')
    return f'<nav class="tab-bar">{"".join(btns)}</nav>'


def footer(snap):
    sf_dates = ", ".join(f"{a['code']} {a['sf']['as_at']}" for a in snap["accounts"] if a["sf"]["as_at"])
    ledger_through = max((a["ledger"].get("through") or "" for a in snap["accounts"]), default="")
    gen = human_long(snap["generated"][:10]) + snap["generated"][10:16]
    return (f'<div class="page-footer">'
            f'<p><strong>Salesforce hours:</strong> total across all resources, Assist Core '
            f'milestones only (excludes AI Expert and TAM milestones). As at: {e(sf_dates)}.</p>'
            f'<p><strong>Certinia hours:</strong> Lexie\'s personal logged time only, from the '
            f'weekly export. As at {e(snap.get("certinia_as_at", "—"))}.</p>'
            f'<p><strong>Ledger:</strong> Lexie\'s calendar month-to-date, through '
            f'{e(human(ledger_through) or "—")}.</p>'
            f'<p><strong>Health ratings and markers:</strong> from each profile\'s Assist Health '
            f'line and marker block; dates shown are the marker\'s own as-at date.</p>'
            f'<p><strong>Generated:</strong> {e(gen)} by gather_dashboard.py + render_dashboard.py. '
            f'Snapshot: dashboard_snapshot.json.</p></div>')


CSS = open(SCRIPT_DIR / "dashboard_style.css", encoding="utf-8").read() if (SCRIPT_DIR / "dashboard_style.css").exists() else None

STYLE_FALLBACK = """/* dashboard_style.css missing */"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snap", default=str(SNAP_DEFAULT))
    ap.add_argument("--out", default=str(OUT_DEFAULT))
    args = ap.parse_args()

    snap = json.loads(Path(args.snap).read_text(encoding="utf-8"))
    today = dt.date.fromisoformat(snap["today"])
    month_label = today.strftime("%b")
    css = CSS or STYLE_FALLBACK

    tabs = [portfolio_tab(snap, month_label)]
    tabs += [account_tab(a, month_label, snap) for a in snap["accounts"]]
    tabs += [eac_tab(snap), nonbob_tab(snap)]

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Portfolio Dashboard · Drax</title>
<style>{css}</style>
</head>
<body>
<div class="page">
<div class="page-head">
  <h1>Portfolio Dashboard</h1>
  <p class="meta">{e(human_long(snap["today"]))} · generated from snapshot · Certinia as at {e(snap.get("certinia_as_at", "—"))}</p>
</div>
{tab_bar(snap)}
{"".join(tabs)}
{footer(snap)}
</div>
<script>
  function showTab(id) {{
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.getElementById(id).classList.add('active');
    event.currentTarget.classList.add('active');
  }}
</script>
</body>
</html>
"""
    Path(args.out).write_text(doc, encoding="utf-8")
    print(f"dashboard written: {args.out}")


if __name__ == "__main__":
    main()
