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


def stacked(text):
    """Marker text as stacked bullet lines: a multi-line marker value (the
    Top risk bullet block, 12 Oct 2026) renders one line per bullet; a
    single-line value renders unchanged."""
    lines = [l.strip() for l in str(text or "").split("\n") if l.strip()]
    if len(lines) <= 1:
        return e(text or "")
    return ('<div class="stacked">'
            + "".join(f"<div>{e(l)}</div>" for l in lines) + "</div>")


def fmt_h(x):
    x = x or 0.0
    return f"{x:g}h"


def fmt_opt(x):
    """fmt_h that keeps None visible as an em dash, never a confident 0h."""
    return f"{x:g}h" if x is not None and x != "" else "—"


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
            f'<div class="hb-reason">{stacked(reason)}</div></div>')


def frow(key, val, warn=False, strong=False):
    cls = "fval" + (" warn" if warn else "") + (" strong-val" if strong else "")
    return (f'<div class="frow"><span class="fkey">{e(key)}</span>'
            f'<span class="{cls}">{e(val)}</span></div>')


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


def card(title, body, extra_head="", title_html=None, card_class=""):
    """title_html, when given, replaces the escaped title. Only for markup
    this script built itself from trusted IDs; never for source prose."""
    shown = title_html if title_html is not None else e(title)
    cls = f'scard {card_class}' if card_class else 'scard'
    return (f'<div class="{cls}"><div class="scard-head"><h2>{shown}</h2>{extra_head}</div>'
            f'<div class="scard-body">{body}</div></div>')


def hours_row(label, width_style, cls, fig, over=False):
    return (f'<div class="hours-row"><span class="hours-label-cell">{e(label)}</span>'
            f'<div class="bar-wrap"><div class="bar-fill {cls}" style="{width_style}"></div></div>'
            f'<span class="hours-fig{" over" if over else ""}">{e(fig)}</span></div>')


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


def split_marker(marker_text):
    """Semicolon segments from a marker value, tags and all."""
    return [p.strip() for p in (marker_text or "").split(";") if p.strip()]


def seg_ids(part):
    m = ASANA_TAG_RE.search(part)
    return ASANA_ID_RE.findall(m.group(1)) if m else []


def marker_ids(acct):
    """Card IDs named by the Live now or Emerging markers: these are the
    active/emerging workstreams, so a watch row carrying one of them is
    already counted and never doubles into the Watching group."""
    ids = []
    for key in ("Live now", "Emerging"):
        for part in split_marker(acct.get("markers", {}).get(key, "")):
            ids.extend(seg_ids(part))
    return set(ids)


def streams_cell(acct):
    """'N active · M emerging' for the capacity tables. Watch never counts as
    capacity (9 Oct design), so the watch rows add no number here; they show
    only as the muted Watching group on the workstreams card."""
    live = split_marker(acct.get("markers", {}).get("Live now", ""))
    emerg = split_marker(acct.get("markers", {}).get("Emerging", ""))
    watch = [r for r in acct.get("watch", [])
             if not set(r.get("cards") or []) & marker_ids(acct)]
    parts = [f'<span class="cap-count">{len(live)} active</span>']
    if emerg:
        parts.append(f'<span class="cap-count ghost">· {len(emerg)} emerging</span>')
    return " ".join(parts), len(watch)


def ws_cards_for(parts, asana, muted=False):
    out = []
    for part in parts:
        ids = seg_ids(part)
        text = ASANA_TAG_RE.sub("", part)
        cls = " ws-card muted" if muted else ""
        out.append(f'<div class="ws-card{cls}"><div class="ws-detail">{e(text)}</div>'
                   f'{asana_line(ids, asana)}</div>')
    return out


def workstreams_card(acct, snap):
    """Split three ways (9 Oct design): Active and Emerging from the markers,
    Watching muted from the watch task rows, never counted as capacity. A
    watch row whose card is already active or emerging is skipped, because
    the marker already carries that workstream."""
    asana = snap.get("asana", {})
    m = acct.get("markers", {})
    live = split_marker(m.get("Live now", ""))
    emerg = split_marker(m.get("Emerging", ""))
    watch = [r for r in acct.get("watch", [])
             if not set(r.get("cards") or []) & marker_ids(acct)]
    date = (acct.get("marker_dates") or {}).get("Live now", "")
    groups = []
    if live:
        groups.append('<div class="ws-group-label first">Active</div>')
        groups.append(f'<div class="two-col">{"".join(ws_cards_for(live, asana))}</div>')
    if emerg:
        groups.append(f'<div class="ws-group-label{" first" if not live else ""}">Emerging</div>')
        groups.append(f'<div class="two-col">{"".join(ws_cards_for(emerg, asana))}</div>')
    if watch:
        cards = []
        for r in watch[:8]:
            text = re.sub(r"^Watch:\s*", "", r.get("text") or "")
            tail = ""
            if r.get("owner"):
                tail += f' · {e(r["owner"])}'
            if r.get("due"):
                tail += f' · due {e(r["due"])}'
            cards.append(f'<div class="ws-card muted"><div class="ws-detail">'
                         f'{e(text)}{tail}</div>'
                         f'{asana_line(r.get("cards") or [], asana)}</div>')
        if len(watch) > 8:
            cards.append(f'<div class="ws-card muted"><div class="ws-detail">'
                         f'+{len(watch) - 8} more watch items · the full list lives in the '
                         f'profile\'s task rows and Watch bullets</div></div>')
        groups.append(f'<div class="ws-group-label{" first" if not (live or emerg) else ""}">'
                      f'Watching · not yours, never counted as capacity</div>')
        groups.append(f'<div class="two-col">{"".join(cards)}</div>')
    if not groups:
        groups = ['<div class="ws-group-label first">Active</div><div class="two-col">'
                  '<div class="ws-card"><div class="ws-detail">not recorded</div></div></div>']
    sub = (f' <span style="font-size:11px;color:var(--text-muted);text-transform:none">'
           f'as at {e(date)}</span>') if date else ""
    return card("", "".join(groups), title_html=f"Workstreams{sub}")


def split_top(text):
    """Split a marker value on ' · ' outside parentheses, so ABC's per-instance
    seat counts in brackets do not shatter into chips."""
    out, buf, depth, s, i = [], "", 0, text or "", 0
    while i < len(s):
        ch = s[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if depth == 0 and s[i:i + 3] == " · ":
            out.append(buf)
            buf = ""
            i += 3
            continue
        buf += ch
        i += 1
    out.append(buf)
    return [p.strip() for p in out if p.strip()]


def entitlements_card(acct):
    """Entitlement chips from the marker, the ARR chip (SF account record via
    the weekly refresh's companion JSON; the config figure is a fallback), and
    the renewal, Assist-term, cadence and working-preference rows."""
    text = acct.get("markers", {}).get("Entitlements", "")
    chips, confirmed = [], ""
    for part in split_top(text):
        if part.lower().startswith("confirmed"):
            confirmed = part
            continue
        m = re.search(r"\d", part)
        if m:
            name, rest = part[:m.start()].strip(), part[m.start():].strip()
        else:
            name, rest = part, ""
        chip = f'<span class="ent-chip"><b>{e(name)}</b>'
        if rest:
            chip += f' · {e(rest)}'
        chips.append(chip + "</span>")
    facts = (acct.get("sf") or {}).get("account_facts") or {}
    arr = None
    if facts.get("arr_usd") not in (None, ""):
        try:
            arr = f"US${float(facts['arr_usd']):,.0f}"
        except ValueError:
            arr = str(facts["arr_usd"])
    if arr:
        chips.append(f'<span class="ent-chip"><b>ARR</b> · {e(arr)}</span>')
    elif acct.get("arr"):
        chips.append(f'<span class="ent-chip"><b>ARR</b> · {e(acct["arr"])}</span>')
    else:
        chips.append('<span class="ent-chip unk"><b>ARR</b> · figure lands at the next SF refresh</span>')
    body = "".join(chips)
    if confirmed:
        body += f'<div class="hours-note" style="margin-top:4px">{e(confirmed)}</div>'
    rows = [frow("Renewal", acct.get("markers", {}).get("Renewal", "not recorded"))]
    if facts.get("renewal_end"):
        term = (f"{human_long(facts['renewal_end'])} · {e(facts.get('renewal_project') or '')}"
                f" · SF {human_long(facts.get('as_at'))}")
        rows.append(frow("Assist term ends", term))
    if acct.get("cadence"):
        rows.append(frow("Cadence", acct["cadence"]))
    body += f'<div style="margin-top:8px">{"".join(rows)}</div>'
    return card("Entitlements & renewal", body)


def lagging_open(acct, today=None):
    """(is_lagging, state_line) for an account whose open milestone belongs to
    an earlier month than the calendar: Certinia has not opened the current
    month's milestone yet, so the live, cap-bearing figure is last month's.
    Usually a timing gap while a resource request or assignment is actioned
    (GYG/PRA/AMY, Nov 2026), self-resolving on the next refresh once the
    successor opens. The ⏳ marks exactly this and nothing else: over-cap has
    its own red signal and never carries the hourglass. Lexie's call, 2 Nov
    2026, after seeing both icons: the hourglass reads as timing, the warning
    triangle as a problem with the hours."""
    if today is None:
        today = dt.date.today()
    cur = acct.get("sf_current")
    if cur is None:
        return False, ""
    st = (acct["sf"].get("milestone_status", {}) or {}).get(str(cur)) or ""
    end = (acct["sf"].get("milestone_ends", {}) or {}).get(str(cur)) or ""
    if st != "Open" or not end:
        return False, ""
    try:
        e = dt.date.fromisoformat(end[:10])
    except ValueError:
        return False, ""
    if (e.year, e.month) >= (today.year, today.month):
        return False, ""
    line = (f"{e.strftime('%b')} milestone still live · "
            f"{today.strftime('%b')} not open in Certinia yet")
    return True, line


def projected_cell(acct):
    """The Projected column. No open SF milestone means no contractual unit to
    project against, so the guard speaks instead of a number. When the open
    milestone lags the calendar (lagging_open), the projection assumes the
    current month's milestone is open, so it carries a one-line caveat: until
    the successor opens, hours still log to the still-live milestone."""
    fc = acct.get("forecast") or {}
    if acct.get("sf_current") is None:
        return '<span class="nb-hours">— · no open SF milestone</span>'
    if not fc or fc.get("is_eac"):
        return '<span class="nb-hours">—</span>'
    if fc.get("early_guard") or fc.get("projected") is None:
        return '<span class="nb-hours">too early this month</span>'
    proj, budget = fc["projected"], fc.get("budget") or 28
    p = proj / budget * 100
    over = proj > budget
    col = fc.get("month_end_colour") or "⚪"
    # Bar removed 12 Oct 2026 at Lexie's call: it was wallpaper beside the
    # marker. The information is the marker and the figure.
    style = "font-weight:600" if over else ""
    style_attr = f' style="{style}"' if style else ""
    cell = (f'<span class="nb-hours"{style_attr}>'
            f'{col} ~{fmt_h(proj)} of {budget:g} ({r0(p)}%)</span>')
    if lagging_open(acct)[0]:
        cell += (f'<div style="font-size:10px;color:var(--text-muted)">'
                 f'assumes this month\'s milestone opens; hours still log to '
                 f'the still-live one until then</div>')
    return cell


def sf_as_at(s):
    """'07Oct2026' -> '7 Oct'. The export is a weekly snapshot and its last
    week usually lags the calendar, so the two figures on a hours cell carry
    their own cut-offs rather than reading as one window."""
    try:
        return dt.datetime.strptime(s or "", "%d%b%Y").date().strftime("%-d %b")
    except ValueError:
        return s or ""



def sf_prev_cell(acct, prev_label):
    """The latest closed milestone's figure. The cell names its own month
    (set 2 Nov 2026): when an account's open milestone lags the calendar, the
    latest closed one is two months back, and a bare 'Prev' header would
    mislabel September's figure as October's."""
    cap = acct.get("cap", CAP)
    sf, months = acct["sf"], acct["sf"]["months"]
    prev = acct.get("sf_prev")
    if prev is None:
        return '<span class="nb-hours">—</span>'
    h = months.get(str(prev), 0.0)
    p = pct(h, cap)
    over = f' · {r0(p)}%' if p > 100 else ""
    style = "color:var(--crit);font-weight:600" if p > 100 else ""
    mon = ""
    end = (sf.get("milestone_ends", {}) or {}).get(str(prev)) or ""
    try:
        mon = " · " + dt.date.fromisoformat(end[:10]).strftime("%b")
    except ValueError:
        pass
    return (f'<span class="nb-hours" style="{style}">'
            f'{fmt_h(h)} · Month {prev}{mon}{over}</span>')


def pace_cell(acct):
    """Pace, all-resources spend against the cap's even rate (set 12 Oct 2026,
    Lexie's call): 100% = landing exactly on the cap; over 100% = trending
    over. Week-one pace is jumpy, so it sits beside the projection, never
    alone."""
    fc = acct.get("forecast") or {}
    p = fc.get("pace_all_pct")
    if not p:
        return '<span class="nb-hours">—</span>'
    col = fc.get("pace_all_colour") or "⚪"
    return f'<span class="nb-hours">{col} {p:g}%</span>'


def per_resource_card(acct):
    """Hours by resource, current month (built 12 Oct 2026, Lexie's call):
    one row per person from the Salesforce export, total row against the cap.
    Hidden when the month has no logged hours. The red line fires on the
    pattern test: two months over the cap."""
    cap = acct.get("cap", CAP)
    res = acct.get("sf_resources") or {}
    months = acct["sf"]["months"]
    cur = acct.get("sf_current")
    if cur is None or not res or not months.get(str(cur)):
        return ""
    total = months[str(cur)]
    ends = acct["sf"].get("milestone_ends", {})
    logged = sum(res.values())
    rows = []
    for name, h in sorted(res.items(), key=lambda kv: -kv[1]):
        share = round(h / logged * 100) if logged else 0
        sub = "you" if "Lexie" in name else ""
        sub_html = f'<div class="acct-code">{e(sub)}</div>' if sub else ""
        rows.append(f'<tr><td><div class="acct-name">{e(name)}</div>{sub_html}</td>'
                    f'<td><span class="nb-hours">{h:g}h</span></td>'
                    f'<td><span class="nb-hours">{share}%</span></td></tr>')
    end_human = ""
    try:
        end_human = " target " + dt.date.fromisoformat(ends[str(cur)]).strftime("%-d %b")
    except (KeyError, ValueError):
        end_human = ""
    rows.append(f'<tr style="border-top:2px solid var(--gridline);font-weight:600">'
                f'<td><div class="acct-name">All resources</div>'
                f'<div class="acct-code">Month {cur}{end_human}</div></td>'
                f'<td><span class="nb-hours">{total:g}h</span></td>'
                f'<td><span class="nb-hours">{r0(pct(total, cap))}% of {cap:g}h</span></td></tr>')
    risk = ""
    fc = acct.get("forecast") or {}
    prev = acct.get("sf_prev")
    prev_h = months.get(str(prev)) if prev is not None else None
    if prev_h and prev_h > cap and fc.get("projected") and fc["projected"] > cap:
        try:
            prev_month = dt.date.fromisoformat(ends[str(prev)]).strftime("%B")
        except (KeyError, ValueError):
            prev_month = f"Month {prev}"
        risk = (f'<div class="hours-note" style="margin-top:6px;color:var(--crit);'
                f'font-weight:600">&#128308; Over the cap two months running: '
                f'{e(prev_month)} closed at {prev_h:g}h ({r0(pct(prev_h, cap))}%) and this '
                f'month is tracking over. The fix is a bigger package or less work, '
                f'and that conversation hasn\'t happened.</div>')
    body = (f'<table class="port-table"><thead><tr><th>Resource</th>'
            f'<th style="width:140px">Hours · Month {cur}</th>'
            f'<th style="width:110px">Share</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>'
            f'<div class="hours-note">Salesforce export as at '
            f'{e(sf_as_at(acct["sf"].get("as_at")))}, refreshed Mondays. Shares are of '
            f'the logged total; the total row reads against the {cap:g}h cap. Current month '
            f'only.</div>' + risk)
    return card("Hours by resource", body)


def ms_bar_path(x, y, w, h, r=3):
    """Bar with rounded top corners only, matching the CSS bars' 3px radius."""
    r = min(r, w / 2, h / 2 if h else r)
    return (f'M{x},{y + h} L{x},{y + r} Q{x},{y} {x + r},{y} L{x + w - r},{y} '
            f'Q{x + w},{y} {x + w},{y + r} L{x + w},{y + h} Z')


def milestone_chart_card(acct):
    """Hours by milestone, all resources, against the monthly cap (13 Oct 2026
    design). Render lays out what the snapshot holds: which milestones to show
    (the gather step drops the window-cut oldest one, fills interior zero
    months and orders renewal terms chronologically) and which is open are
    gather judgements, never re-derived here."""
    cap = acct.get("cap", CAP)
    hist = acct.get("milestone_history") or {}
    bars = hist.get("bars") or []
    if not bars:
        return ""
    W, H = 740, 230
    ML, MR, MT, MB = 36, 12, 26, 40
    pw, ph = W - ML - MR, H - MT - MB
    n = len(bars)
    slot = pw / n
    bw = min(46, slot * 0.5)
    top_h = max(b["hours"] for b in bars)
    ymax = 7 * -(-max(top_h * 1.12, cap) // 7)  # step-7 ceiling with label headroom

    def Y(v):
        return MT + ph * (1 - v / ymax)

    def state_colour(h):
        return {"safe": "var(--blue)", "warn": "var(--warn)",
                "over": "var(--crit)"}[bar_class(pct(h, cap))]

    svg = [f'<svg class="ms-chart" viewBox="0 0 {W} {H}" style="width:100%;'
           f'height:auto;font-family:inherit;display:block">']
    # gridlines + y labels, every 7h; cap line drawn separately instead
    for gv in range(0, int(ymax) + 1, 7):
        if gv == int(cap):
            continue
        gy = Y(gv)
        svg.append(f'<line x1="{ML}" y1="{gy:.1f}" x2="{W - MR}" y2="{gy:.1f}" '
                   f'stroke="var(--gridline)" stroke-width="1"/>')
        svg.append(f'<text x="{ML - 6}" y="{gy + 3:.1f}" text-anchor="end" '
                   f'font-size="10" fill="var(--text-muted)">{gv}</text>')
    cy = Y(cap)
    svg.append(f'<line x1="{ML}" y1="{cy:.1f}" x2="{W - MR}" y2="{cy:.1f}" '
               f'stroke="var(--text-muted)" stroke-width="1" stroke-dasharray="4 3"/>')
    svg.append(f'<text x="{W - MR}" y="{cy - 4:.1f}" text-anchor="end" '
               f'font-size="10" fill="var(--text-muted)">{cap:g}h cap</text>')
    for i, b in enumerate(bars):
        cx = ML + slot * (i + 0.5)
        h, is_open = b["hours"], b.get("open")
        bx, by = cx - bw / 2, Y(h)
        col = state_colour(h)
        fill_op = '0.35' if is_open else '1'
        stroke = (f' stroke="{col}" stroke-width="1"' if is_open else '')
        end = b.get("end") or ""
        start = ""
        if i > 0 and bars[i - 1].get("end"):
            try:
                start = (dt.date.fromisoformat(bars[i - 1]["end"])
                         + dt.timedelta(days=1)).isoformat()
            except ValueError:
                start = ""
        tip = (f'Month {b["label"][1:]} · {human(start)} to {human(end)} · '
               f'{fmt_h(h)} all resources'
               + (' · open milestone, partial' if is_open else
                  ' · over the cap' if h > cap else ''))
        over_cls = ' fill="var(--crit-text)" font-weight="600"' if h > cap \
            else ' fill="var(--text-secondary)"'
        svg.append(f'<g class="ms-bar"><path d="{ms_bar_path(bx, by, bw, ph + MT - by)}" '
                   f'fill="{col}" fill-opacity="{fill_op}"{stroke}><title>{e(tip)}</title></path>'
                   f'<text x="{cx:.0f}" y="{by - 5:.1f}" text-anchor="middle" '
                   f'font-size="11" font-variant-numeric="tabular-nums"{over_cls}>'
                   f'{fmt_h(h)}</text>'
                   f'<text x="{cx:.0f}" y="{H - 24}" text-anchor="middle" font-size="11" '
                   f'fill="var(--text-secondary)">{e(b["label"])}</text>'
                   f'<text x="{cx:.0f}" y="{H - 10}" text-anchor="middle" font-size="10" '
                   f'fill="var(--text-muted)">{e("open · " + human(end) if is_open else human(end))}</text></g>')
    svg.append("</svg>")
    note = (f"All resources, Assist Core milestones only, against the {cap:g}h cap. "
            "Salesforce export as at " + e(sf_as_at(hist.get("as_at")))
            + ", refreshed Mondays. The oldest milestone in the export is dropped: "
            "the 180-day window cuts it mid-milestone. The lighter bar is the open "
            "milestone, partial by definition. Hover a bar for its milestone dates.")
    sub = (f' <span style="font-size:11px;color:var(--text-muted);'
           f'text-transform:none">last {len(bars)} · all resources</span>')
    return card("", "".join(svg) + f'<div class="hours-note">{note}</div>',
                title_html=f"Hours by milestone{sub}")


def sf_month_cell(acct):
    """SF all-resources for the open milestone (set 12 Oct 2026, Lexie's call):
    its own column with its own as-at, because the weekly export and the daily
    calendar move at different speeds. '—' when there is no open milestone.
    When the open milestone lags the calendar (lagging_open), the figure
    carries ⏳ and a one-line state note, so the number is never read as this
    calendar month's spend (set 2 Nov 2026, Lexie's call: hourglass over
    warning triangle, because it is timing between milestones, not a problem
    with the hours)."""
    cur = acct.get("sf_current")
    if cur is None:
        return '<span class="nb-hours">—</span>'
    h = acct["sf"]["months"].get(str(cur), 0.0)
    as_at = sf_as_at(acct["sf"].get("as_at"))
    lag, line = lagging_open(acct)
    pre = "⏳ " if lag else ""
    note = f"all resources · {e(as_at)}"
    if lag:
        note += f'</div><div style="font-size:10px;color:var(--text-muted)">{e(line)}'
    return (f'<span class="nb-hours">{pre}{fmt_h(h)} · Month {cur}</span>'
            f'<div style="font-size:10px;color:var(--text-muted)">'
            f'{note}</div>')


def yours_cell(h, sub="calendar"):
    if h is None:
        return '<span class="nb-hours">—</span>'
    return (f'<span class="nb-hours">{fmt_h(h)}</span>'
            f'<div style="font-size:10px;color:var(--text-muted)">{e(sub)}</div>')


def capacity_card(acct, month_label, prev_label, snap):
    """The account capacity card (9 Oct design, reworked 12 Oct 2026 at
    Lexie's review): Streams narrowed to a fixed width (was 40%, it squished
    the tail columns) and Hours split into SF · open milestone (all resources, own
    as-at) and Yours (calendar), the same two-fact split as the overview.
    ABC breaks into instance rows plus a pool row; instance rows carry
    Lexie's own time only with '—' in SF (Salesforce bills the account, not
    the instance), the pool row carries the all-resources figure and the
    projection."""
    fc = acct.get("forecast") or {}
    inst = acct.get("instances") or {}
    first_col = "Instance" if inst else "Account"
    rows = []
    if inst:
        for i in inst.get("instances", []):
            if i["active"] or i["emerging"]:
                counts = f'<span class="cap-count">{len(i["active"])} active</span>'
                if i["emerging"]:
                    counts += (f' <span class="cap-count ghost">'
                                f'· {len(i["emerging"])} emerging</span>')
            else:
                counts = '<span class="cap-count ghost">quiet on Assist</span>'
            if i.get("note"):
                counts += (f'<div style="font-size:11px;color:var(--text-muted)">'
                           f'{e(i["note"])}</div>')
            rows.append(
                f'<tr><td><div class="acct-name">{e(i["code"])}</div>'
                f'<div class="acct-code">{e(i["name"])}</div></td>'
                f'<td>{counts}</td>'
                f'<td><span class="nb-hours">—</span></td>'
                f'<td>{yours_cell(i.get("hours_cur"))}</td>'
                f'<td><span class="nb-hours">{fmt_opt(i.get("hours_prev"))}</span></td>'
                f'<td><span class="nb-hours">—</span></td>'
                f'<td><span class="nb-hours">—</span></td></tr>')
        streams, _ = streams_cell(acct)
        ledger = acct.get("ledger", {}).get("hours")
        sf, months = acct["sf"], acct["sf"]["months"]
        cur, prev = acct.get("sf_current"), acct.get("sf_prev")
        pool_prev = (f'{fmt_h(months.get(str(prev), 0.0))} · Month {prev}'
                      if prev is not None else "—")
        rows.append(
            f'<tr style="border-top:2px solid var(--gridline)">'
            f'<td><div class="acct-name">The pool</div>'
            f'<div class="acct-code">one Assist budget, all instances</div></td>'
            f'<td>{streams}</td>'
            f'<td>{sf_month_cell(acct)}</td>'
            f'<td>{yours_cell(ledger, "calendar · " + human(acct.get("ledger", {}).get("through")))}</td>'
            f'<td><span class="nb-hours">{pool_prev}</span></td>'
            f'<td>{projected_cell(acct)}</td>'
            f'<td>{pace_cell(acct)}</td></tr>')
    else:
        streams, _ = streams_cell(acct)
        rows.append(
            f'<tr><td><div class="acct-name">{e(acct["name"])}</div>'
            f'<div class="acct-code">{e(acct["code"])}</div></td>'
            f'<td>{streams}</td>'
            f'<td>{sf_month_cell(acct)}</td>'
            f'<td>{yours_cell(acct.get("ledger", {}).get("hours"), "calendar · " + human(acct.get("ledger", {}).get("through")))}</td>'
            f'<td>{sf_prev_cell(acct, prev_label)}</td>'
            f'<td>{projected_cell(acct)}</td>'
            f'<td>{pace_cell(acct)}</td></tr>')
    note = ("Salesforce is total account consumption, all resources, as at its "
            "weekly export; 'Yours' is Lexie's calendar month-to-date, so the "
            "two columns carry their own dates. "
            "Pace is all-resources spend against the cap's even rate; "
            "week-one pace is jumpy, so it reads beside the projection, "
            "never alone.")
    if inst:
        note += (" Instance rows carry Lexie's own time (the calendar titles name "
                 "the instance) with '—' in SF, because Salesforce bills the "
                 "account, not the instance; the pool row carries the "
                 "all-resources figure and the projection, because the package hours "
                 "are shared, not per instance. The AI Expert workstream is "
                 "muted as never Assist hours.")
    body = (f'<table class="port-table"><thead><tr><th style="width:130px">{first_col}</th>'
            f'<th style="width:150px">Streams</th>'
            f'<th style="width:170px">SF · open milestone</th>'
            f'<th style="width:100px">Yours</th>'
            f'<th style="width:120px">Prev closed</th>'
            f'<th style="width:150px">Projected · {e(month_label)} end</th>'
            f'<th style="width:80px">Pace</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>'
            f'<div class="hours-note">{e(note)}</div>')
    return card("Capacity", body)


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
    has_action = lat.get("has_action", False)
    if has_action:
        blurb = e(lat.get("blurb", ""))
        body = (
            f'<div class="activity-row">'
            f'<div><div class="activity-date">{date}</div><div>{e(head["text"])}</div></div>'
            f'<div class="activity-icon action">!</div>'
            f'<div class="activity-blurb action">{blurb}</div>'
            f'</div>'
        )
    else:
        body = (f'<div class="activity-box"><div class="activity-date">{date}</div>'
                f'<div>{e(head["text"])}</div></div>')
    return card("", body, title_html=title_html,
                card_class="has-action" if has_action else "")


def radar_card(acct):
    """Radar rows: the item links are the announcement permalinks and, where
    the source carried one, the Help Centre article. The card head carries no
    channel link: the activity card head already links the channels, and a
    second channel link on the radar head read as the same link again
    (dropped at checkpoint 2, 9 Oct, Lexie's read on the live page)."""
    radar = acct.get("radar")
    title = "Product radar · matched updates"
    if not radar:
        body = ('<div class="activity-box">No radar file yet. The brief writes '
                'radar_latest.json per account on every run; the first file arrives '
                'at the next brief.</div>')
    else:
        rows = []
        for item in radar if isinstance(radar, list) else radar.get("items", []):
            # Source icon, inferred from the Slack permalink's presence (exact,
            # because a Slack-leg item always has its permalink and an email-leg
            # item never does): 💬 Slack-sourced, ✉️ email-sourced. The email
            # viewUrl rides in its own field (email_link, added 28 Oct 2026) so
            # this inference stays intact.
            src = "💬 " if item.get("link") else "✉️ "
            # Head link: the Slack permalink where the Slack leg saw it, else
            # the announcement email's viewUrl where the email leg did.
            link = item.get("link") or item.get("email_link")
            # Linked updates read blue like every other link on the page;
            # unlinked ones stay plain, so the colour itself says which items
            # carry a source link.
            head = (f'<a href="{e(link)}" style="color:var(--blue);text-decoration:none">'
                    f'<strong>{src}{e(item.get("update"))}</strong></a>') if link else \
                   f'<strong>{src}{e(item.get("update"))}</strong>'
            if item.get("hc_link"):
                # The Help Centre announcement article, where the source post
                # carries one: a second link, never a dead placeholder.
                head += (f' · <a href="{e(item["hc_link"])}" style="color:var(--blue);'
                         f'text-decoration:none">Help Centre</a>')
            why = e(item.get("why", ""))
            why_html = f'<div class="radar-why">{why}</div>' if why else ""
            rows.append(
                f'<div class="radar-row"><div class="radar-update">'
                f'{head}{why_html}</div>'
                f'<div class="radar-rel">{e(item.get("relevance", ""))}</div>'
                f'<div class="radar-move">{e(item.get("move", ""))}</div></div>')
        as_at = radar.get("as_at") if isinstance(radar, dict) else None
        empty = '<div class="activity-box">no matches in the window</div>'
        body = "".join(rows) or empty
        if as_at:
            body += f'<div class="hours-note" style="margin-top:6px">as at {e(as_at)}</div>'
    return card("", body, title_html=title)


SLACK_BASE = "https://zendesk.slack.com/archives/"
ASANA_BASE = "https://app.asana.com/0/"


def asana_board_buttons(acct, snap):
    """Single-board accounts get one Open Asana button. Multi-board accounts
    (ABC) get one collapsible Asana boards dropdown listing every board with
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


def section_nav(acct):
    """Sticky mini nav that sits just below the tab bar and lets you jump to
    any section on the account tab without scrolling. Hidden on small screens
    where the full tab list already fills the bar."""
    code = acct["code"].lower()
    sections = [
        ("health", "Health"),
        ("entitlements", "Entitlements"),
        ("capacity", "Capacity"),
        ("milestones", "Milestones"),
        ("workstreams", "Workstreams"),
        ("tasks", "Tasks"),
        ("activity", "Activity"),
        ("radar", "Radar"),
    ]
    links = "".join(
        f'<a href="#{code}-{sid}" class="snav-link" target="_self">{e(label)}</a>'
        for sid, label in sections)
    return f'<nav class="section-nav">{links}</nav>'


def anchored(acct, section_id, html):
    """Wrap html in a scroll-target anchor for the section nav. The
    scroll-margin-top clears both sticky bars (tab bar ~40px + section nav
    ~57px) so the section head is never hidden on jump."""
    return f'<div id="{acct["code"].lower()}-{section_id}" class="scroll-target">{html}</div>'


def account_tab(acct, month_label, prev_label, snap):
    milestone_html = milestone_chart_card(acct)
    # only add the milestones anchor when the card exists
    ms_section = anchored(acct, "milestones", milestone_html) if milestone_html else ""
    return f"""
<div id="{acct['code'].lower()}" class="tab-panel">
  {tab_header(acct, snap)}
  {section_nav(acct)}
  {anchored(acct, "health", health_banner(acct))}
  {anchored(acct, "entitlements", entitlements_card(acct))}
  <div class="two-col">{team_card(acct)}{contacts_card(acct)}</div>
  {anchored(acct, "capacity", capacity_card(acct, month_label, prev_label, snap))}
  {per_resource_card(acct)}
  {ms_section}
  {anchored(acct, "workstreams", workstreams_card(acct, snap))}
  {anchored(acct, "tasks", tasks_card(acct))}
  {anchored(acct, "activity", activity_card(acct))}
  {anchored(acct, "radar", radar_card(acct))}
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
                 f"BoB: {fmt_h(bob)}<br>",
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


def overview_row(acct, month_label, sf_date_in_header=False, yours_date_in_header=False):
    """One row: Account | Health | SF hours | your hours | Renewal | Top risk.
    The two hour columns split what used to be one composite cell (9 Oct,
    Lexie's call after the composite squished the table): the SF figure is the
    cap-basis one so it carries the bar, yours is calendar information so it
    renders plain. Each cut-off lives in its column header when every account
    shares it (one SF pull, one ledger append); it falls back to the cell only
    when the dates ever disagree."""
    cap = acct.get("cap", CAP)
    cls = health_class(acct.get("health_rating"))
    as_at = f"<br><span style='font-size:11px;color:var(--text-muted)'>as at {e(human_long(acct.get('health_as_at')))}</span>" \
        if acct.get("health_as_at") else ""
    badge = (f'<span class="hbadge {cls}"><span class="dot"></span>{HEALTH_LABEL[cls]}</span>{as_at}')
    sf, months = acct["sf"], acct["sf"]["months"]
    cur = acct.get("sf_current")
    ledger = acct.get("ledger", {})
    subline = '<div style="font-size:10px;color:var(--text-muted);margin-top:2px">%s</div>'
    if cur is not None:
        h = months.get(str(cur), 0.0)
        p = pct(h, cap)
        tail = f"Month {cur}" if sf_date_in_header else \
            f"as at {sf_as_at(sf.get('as_at'))} · Month {cur}"
        lag, line = lagging_open(acct)
        if lag:
            # 2 Nov 2026: the open milestone lags the calendar, so the figure
            # is last month's spend; ⏳ plus the state line keeps it from
            # reading as this month's (Lexie's call, hourglass over triangle).
            tail = f"Month {cur} · {line}"
            fig = f"⏳ {fmt_h(h)}"
        else:
            fig = fmt_h(h)
        sf_cell = (f'<div class="hours-row" style="margin:0"><div class="bar-wrap">'
                   f'<div class="bar-fill {bar_class(p)}" style="width:{r0(min(p, 100))}%"></div></div>'
                   f'<span class="hours-fig" style="min-width:55px">{fig}</span></div>'
                   + subline % e(tail))
    else:
        sf_cell = ('<div style="font-size:12px;color:var(--text-muted)">—</div>'
                   + subline % "no open milestone")
    if yours_date_in_header:
        yours_cell = (f'<div style="font-size:12px;font-variant-numeric:tabular-nums;'
                      f'color:var(--text-secondary)">{fmt_h(ledger.get("hours"))}</div>')
    else:
        yours_cell = (f'<div style="font-size:12px;font-variant-numeric:tabular-nums;'
                      f'color:var(--text-secondary)">{fmt_h(ledger.get("hours"))}</div>'
                      + subline % e(f"calendar to {human(ledger.get('through'))}"))
    sub = f'<div class="acct-code">{e(acct["code"])}' + (f' · {e(acct["sub"])}' if acct.get("sub") else '') + '</div>'
    risk = acct.get("markers", {}).get("Top risk", "")
    renewal = acct.get("markers", {}).get("Renewal", "not recorded")
    return (f'<tr><td><div class="acct-name">{e(acct["name"])}</div>{sub}</td>'
            f'<td>{badge}</td><td>{sf_cell}</td><td>{yours_cell}</td>'
            f'<td style="font-size:12px;color:var(--text-secondary)">{e(renewal)}</td>'
            f'<td class="risk-cell">{stacked(risk)}</td></tr>')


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
        rows.append(
            f'<tr><td><div class="acct-name">{e(nb["name"])}</div>'
            f'<div class="acct-code">{e(nb["code"])} · {e(nb["sub"])}</div></td>'
            f'<td style="font-size:12px;color:var(--text-secondary)">{e(nb["type"])}</td>'
            f'<td><span class="nb-hours-strong">{e(hours_txt)}</span>{note}</td>'
            f'<td class="risk-cell">{e(nb.get("risk", ""))}</td></tr>')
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
    # Column count follows the account list (set inline, not in the CSS, so a
    # portfolio change never leaves the grid wrapping a column onto a new row).
    grid = [f'<div class="deliv-grid" style="grid-template-columns:140px repeat({len(codes)},1fr)">',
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


def your_capacity_tile(snap):
    """The small guard number on the Portfolio tab pointing at the Capacity
    tab, which carries the calculation."""
    c = snap.get("capacity") or {}
    if c.get("free") is not None:
        val = f"~{round(c['free']):d}h free"
        meta = "for client work · the Capacity tab carries the calculation"
    else:
        val = "—"
        meta = "booked and free need the month's calendar, present after a brief run"
    return stat_tile("Your capacity · this month", val, meta)


def portfolio_tab(snap, month_label, prev_label):
    codes = [a["code"] for a in snap["accounts"]]
    grid_html, prev_key, prev_due = deliverables_grid(snap, codes)
    # One refresh pull means one export date: it goes in the column header.
    # If the accounts' exports ever disagree, the date drops back into the
    # cells rather than the header claiming a date only some of them hold.
    sf_ats = sorted({a["sf"].get("as_at") for a in snap["accounts"] if a["sf"].get("as_at")})
    shared_sf_at = sf_as_at(sf_ats[0]) if len(sf_ats) == 1 else None
    sf_hdr = "SF · open milestone (all resources"
    if shared_sf_at:
        sf_hdr += f", as at {e(shared_sf_at)}"
    sf_hdr += ")"
    # Same treatment for the calendar column: the ledger append is one run
    # across every account, so the through date agrees and belongs in the
    # header; per-cell only if they ever differ.
    ledger_through = sorted({a["ledger"].get("through") for a in snap["accounts"]
                             if a["ledger"].get("through")})
    shared_through = human(ledger_through[0]) if len(ledger_through) == 1 else None
    yours_hdr = f"Yours · {e(month_label)} (calendar"
    if shared_through:
        yours_hdr += f", to {e(shared_through)}"
    yours_hdr += ")"
    rows = "".join(overview_row(a, month_label,
                                sf_date_in_header=shared_sf_at is not None,
                                yours_date_in_header=shared_through is not None)
                   for a in snap["accounts"])
    accounts_meta = " · ".join(codes)
    tiles = (f'<div class="stat-row">{utilisation_tile(snap)}'
             f'{your_capacity_tile(snap)}'
             f'{stat_tile("Active accounts", str(len(codes)), accounts_meta)}'
             f'{packs_tile(snap, prev_key, prev_due)}</div>')
    return f"""
<div id="portfolio" class="tab-panel active">
  {tiles}
  <div class="scard"><div class="scard-head"><h2>Account overview</h2></div>
    <div class="scard-body" style="padding:0"><table class="port-table">
      <thead><tr><th>Account</th><th>Health</th>
      <th style="min-width:120px">{sf_hdr}</th>
      <th style="min-width:100px">{yours_hdr}</th>
      <th style="max-width:170px">Renewal</th><th>Top risk</th></tr></thead>
      <tbody>{rows}</tbody></table>
      <div style="padding:5px 10px;background:var(--surface-2);font-size:11px;font-weight:600;
        text-transform:uppercase;letter-spacing:0.4px;color:var(--text-muted)">
        Non-BoB billable work · counts toward your utilisation %</div>
      <table class="port-table">
      <thead><tr><th>Account</th><th>Engagement</th>
      <th style="min-width:130px">Hours · Certinia, Lexie only</th>
      <th>Risk</th></tr></thead>
      <tbody>{nonbob_overview_rows(snap)}</tbody></table></div></div>
  <div class="scard"><div class="scard-head"><h2>Deliverables</h2></div>
    <div class="scard-body" style="padding:0">{grid_html}</div></div>
</div>"""


def your_capacity_card(snap):
    """Your capacity: her own 37.5h week, never the pooled account caps. The
    internal hold is the rolling Certinia split (history, not calendar); C|
    prep blocks are billable so they sit in booked, never in the hold; free
    subtracts each hour once."""
    c = snap.get("capacity") or {}
    if not c:
        return card("Your capacity", '<div class="activity-box">capacity block missing from the snapshot</div>')
    ml = c.get("month", "")
    month_name = dt.date.fromisoformat(ml + "-01").strftime("%B") if ml else ""
    hols = c.get("holidays") or []
    hol_txt = f" ({', '.join(hols)} excluded)" if hols else ""
    wt = c.get("working_time") or 0.0
    left = c.get("left_hours") or 0.0
    rows = [
        hours_row(f"{month_name} working time", "width:100%", "safe",
                  f"{fmt_h(wt)} · {c.get('working_days')} working days{hol_txt}"),
        hours_row("Elapsed", f"width:{round((c.get('elapsed_hours') or 0.0) / wt * 100):.0f}%", "",
                  f"{fmt_h(c.get('elapsed_hours'))} · {c.get('elapsed_days')} days gone"),
        hours_row("Working time left", "width:100%", "safe",
                  f"{fmt_h(left)} · {c.get('left_days')} days × 7.5h"),
    ]
    if c.get("hold_pct") is not None:
        rows.append(hours_row("Held for internal/admin",
                              f"width:{round(c.get('hold_pct') or 0):.0f}%", "",
                              f"~{fmt_h(c.get('hold_hours'))} · {c['hold_pct']}% rolling split"))
    if c.get("booked") is not None:
        bw = round((c.get("booked") or 0.0) / left * 100) if left else 0
        rows.append(hours_row("Booked to clients", f"width:{bw}%", "safe",
                              f"{fmt_h(c.get('booked'))} · all billable bookings, EAC and non-BoB included"))
    body = "".join(rows)
    if c.get("free") is not None:
        body += (f'<div style="font-size:16px;font-weight:600;margin-top:10px">'
                 f'~{round(c["free"]):d}h free for client work · {c.get("committed_pct")}% committed</div>')
    else:
        body += ('<div class="hours-note" style="margin-top:10px">Booked and free need the '
                'month\'s calendar, present after a brief run; this ad hoc rebuild shows the '
                'working-time lines only.</div>')
    body += ('<div class="hours-note" style="margin-top:8px">The internal share is a rolling '
             'average of Lexie\'s own Certinia actuals; an internal-heavy month moves it, by '
             'telling Drax. Colleague estimates draw on the account caps, not on these hours, '
             'and never reduce the free figure. Prep blocks are billable (Certinia actuals '
             'categorise them so), so they sit in booked and are never held twice.</div>')
    return card(f"Your capacity · {month_name}", body)


def account_capacity_table(snap, month_label, prev_label):
    """Account capacity on the Capacity tab: Streams | Hours · month |
    Prev · month | Projected at month end, one row per account (ABC at pool
    level; the instance rows live on the ABC tab)."""
    rows = []
    for a in snap["accounts"]:
        streams, _ = streams_cell(a)
        rows.append(
            f'<tr><td><div class="acct-name">{e(a["name"])}</div>'
            f'<div class="acct-code">{e(a["code"])}' + (f' · {e(a["sub"])}' if a.get("sub") else '') + '</div></td>'
            f'<td>{streams}</td>'
            f'<td>{sf_month_cell(a)}</td>'
            f'<td>{yours_cell(a.get("ledger", {}).get("hours"), "calendar · " + human(a.get("ledger", {}).get("through")))}</td>'
            f'<td>{sf_prev_cell(a, prev_label)}</td>'
            f'<td>{projected_cell(a)}</td>'
            f'<td>{pace_cell(a)}</td></tr>')
    header = (f'<table class="port-table"><thead><tr><th style="width:130px">Account</th>'
              f'<th style="width:150px">Streams</th>'
              f'<th style="width:170px">SF · open milestone</th>'
              f'<th style="width:100px">Yours</th>'
              f'<th style="width:120px">Prev closed</th>'
              f'<th style="width:150px">Projected · {e(month_label)} end</th>'
              f'<th style="width:80px">Pace</th></tr></thead>'
              f'<tbody>{"".join(rows)}</tbody></table>')
    # Outside the book: no cap bar, the cap is the project owner's; hours are
    # Lexie's own Certinia time. Cover stints show a row only while live.
    nb_rows = []
    for nb in snap.get("nonbob", []):
        if not nb.get("live", True):
            continue
        m = nb.get("markers") or {}
        live = split_marker(m.get("Live now", ""))
        emerg = split_marker(m.get("Emerging", ""))
        counts = f'<span class="cap-count">{len(live)} active</span>' if live else ""
        if emerg:
            counts += f' <span class="cap-count ghost">· {len(emerg)} emerging</span>'
        if nb.get("streams_note"):
            counts += (f'<div style="font-size:11px;color:var(--text-muted)">'
                       f'{e(nb["streams_note"])}</div>')
        months = nb.get("util_months", {})
        today = dt.date.fromisoformat(snap["today"])
        prev_m = today.replace(day=1) - dt.timedelta(days=1)
        cur_h = months.get(today.strftime("%Y-%m"))
        prev_h = months.get(prev_m.strftime("%Y-%m"))
        hours_txt = (f"{prev_label} {fmt_h(prev_h) if prev_h is not None else '—'} · "
                     f"{month_label} to date {fmt_h(cur_h) if cur_h is not None else '—'}")
        nb_rows.append(
            f'<tr><td><div class="acct-name">{e(nb["name"])}</div>'
            f'<div class="acct-code">{e(nb["code"])}</div></td>'
            f'<td>{counts}</td>'
            f'<td colspan="2"><span class="nb-hours-strong">{e(hours_txt)}</span></td>'
            f'<td><span class="nb-hours">no cap · project owner manages</span></td></tr>')
    outside = ""
    if nb_rows:
        # Section divider added 12 Oct 2026 at Lexie's call: the small label
        # alone did not read as a section break, so the outside-the-book block
        # now carries the same border the tables use.
        outside = (f'<div class="block-label" style="border-top:2px solid var(--gridline);'
                   f'margin-top:10px">Billable work outside the book · no package cap, '
                   f'the cap is the project owner\'s · figures are Lexie\'s own Certinia time</div>'
                   f'<table class="port-table"><thead><tr><th>Engagement</th>'
                   f'<th style="width:170px">Streams</th>'
                   f'<th style="width:200px" colspan="2">Your time</th>'
                   f'<th>Cap</th></tr></thead><tbody>{"".join(nb_rows)}</tbody></table>')
    note = ("Streams: active and emerging from each profile's markers; watch items never "
            "count as capacity. Projected: spent (all resources) + Lexie's booked + ad-hoc "
            "estimate + colleague estimate, against the package cap.")
    return header + outside + f'<div class="hours-note">{e(note)}</div>'


def estimates_card(snap):
    """Colleagues' stored estimates (hours_ledger_config), labelled, dated,
    flagged past a fortnight but never dropped. Honest empty state until the
    first one lands."""
    items = []
    for a in snap["accounts"]:
        fc = a.get("forecast") or {}
        h = fc.get("others_est_hours")
        if not h:
            continue
        stale = " · may be stale" if fc.get("others_est_stale") else ""
        items.append(f'<div class="task-item"><span class="task-icon">→</span><div>'
                     f'<div class="task-text"><strong>{e(a["name"])}</strong> · {fmt_h(h)} '
                     f'others est ({e(fc.get("others_est_note", ""))}, as at '
                     f'{e(human(fc.get("others_est_as_at") or ""))}{stale})</div></div></div>')
    if not items:
        body = ('<div style="font-size:12px;color:var(--text-secondary)">None stored. The '
                'first lands when Lexie gives one, at hours-check or as a sentence to Drax. '
                'Each entry is labelled (whose time), dated, and flagged if it sits past a '
                'fortnight.</div>')
    else:
        body = "".join(items)
    return card("Estimates in play", body)


def capacity_tab(snap, month_label, prev_label):
    return f"""
<div id="capacity" class="tab-panel">
  <div style="display:flex;justify-content:space-between;align-items:center;margin:14px 0 10px;gap:12px"><div style="font-size:16px;font-weight:600;letter-spacing:-0.2px">Capacity</div></div>
  {your_capacity_card(snap)}
  <div class="scard"><div class="scard-head"><h2>Account capacity</h2></div>
    <div class="scard-body" style="padding:0 14px 10px">{account_capacity_table(snap, month_label, prev_label)}</div></div>
  {estimates_card(snap)}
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
                   'no package cap, no monthly pack.</div>')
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
                  frow("Hours (Certinia)", cert_txt, strong=True)]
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
    btns = ['<button class="tab-btn active" onclick="showTab(\'portfolio\')">Portfolio</button>',
            '<button class="tab-btn" onclick="showTab(\'capacity\')">Capacity</button>']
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
    prev_label = (today.replace(day=1) - dt.timedelta(days=1)).strftime("%b")
    css = CSS or STYLE_FALLBACK

    tabs = [portfolio_tab(snap, month_label, prev_label)]
    tabs += [capacity_tab(snap, month_label, prev_label)]
    tabs += [account_tab(a, month_label, prev_label, snap) for a in snap["accounts"]]
    tabs += [eac_tab(snap), nonbob_tab(snap)]

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<base target="_blank">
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
