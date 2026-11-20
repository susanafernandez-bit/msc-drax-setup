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


def trim_cell(text, lo=30, hi=140):
    """Portfolio-overview cell trim, 19 November 2026, Lexie's calls from the
    POC iteration: cut at the first colon when it lands between lo and hi
    characters, else at the last word boundary before hi; the ellipsis shows
    only when something was actually cut. No semicolon-split rule: the
    profiles now hand the render clean bullets (the Stage 1 rewrite), so the
    cell trims one clean line rather than splitting chained facts.
    Paren-aware (same day, off the ZIP cell): a cut that would land inside an
    open bracket backs up to before the opening one, so a cell never ends on
    a dangling half-parenthetical."""
    t = str(text or "").strip()
    if len(t) <= hi:
        return t, False
    colon = t.find(":")
    if lo <= colon <= hi:
        cut = t[:colon]
    else:
        cut = t[:hi]
        if " " in cut:
            cut = cut[:cut.rfind(" ")].rstrip()
    # If the cut leaves an unmatched opening bracket, back up to before it.
    depth = 0
    for ch in cut:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
    if depth > 0:
        op = cut.rfind("(")
        if op >= 20:
            cut = cut[:op].rstrip()
    return cut, True


def tip_cell(text, cls, style=""):
    """A portfolio-table cell with the Top-risk treatment, 19 November 2026,
    from the POC (POC_top_risk_cells.html): the display text trimmed per
    trim_cell, a small blue italic 'more' cue, and the full text in the title
    attribute, which the page JS migrates to data-tip at load and shows as a
    cursor-following, body-anchored popover (so no native tooltip
    double-fires and the scard container cannot clip it). Cue-on-cut-only,
    Lexie's call the same day off the non-BoB rows: the cue signals hidden
    content, so it appears (with the title and the popover) only when the
    trim actually cut something. A line that fits shows in full with no cue,
    no title and nothing to hover, so TNG and KTI never carry a tooltip that
    repeats the visible cell."""
    t = str(text or "").strip()
    st = f' style="{style}"' if style else ""
    if not t:
        return f'<td class="{cls}"{st}></td>'
    disp, cut = trim_cell(t)
    if not cut:
        return f'<td class="{cls}"{st}>{e(t)}</td>'
    return (f'<td class="{cls}"{st} title="{e(t)}">{e(disp)} …'
            f'<span class="risk-more">more</span></td>')


def fmt_h(x):
    x = x or 0.0
    # Fixed 2dp (Lexie's call, 11 Nov 2026): :g stripped trailing zeros, so
    # 31.0 read "31h" beside "40.25h" on the same card.
    return f"{x:.2f}h"


def fmt_opt(x):
    """fmt_h that keeps None visible as an em dash, never a confident 0h."""
    return f"{x:.2f}h" if x is not None and x != "" else "—"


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
    if "red" in r:
        return "red"
    if "green" in r:
        return "green"
    if "amber" in r or "yellow" in r:
        return "amber"
    return "unk"
    # Red added 19 Nov 2026: COT's rating had always fallen through to unk
    # and rendered "Not recorded" on the banner and the portfolio badge,
    # surfaced by the banner round. Red checks first so "moved up from
    # Yellow" tails and similar never mask a red rating.


HEALTH_LABEL = {"green": "Green", "amber": "Amber", "red": "Red", "unk": "Not recorded"}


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
    # 19 Nov 2026, Lexie's call: the banner carries only the rating's own
    # reason (the bracket on the profile's Assist Health line, one sentence
    # per the Step 6-G rule). The Top risk block no longer falls back into
    # the banner, so a risk never appears under a green badge; the full
    # block lives in the risk strip beneath the banner, the portfolio
    # column's bullet one, and the profile.
    reason = acct.get("health_note") or ""
    lab = f"{'🟢' if cls == 'green' else '🟡' if cls == 'amber' else '🔴' if cls == 'red' else '⚪'} {label}"
    if as_at:
        lab += f" · as at {as_at}"
    if cls == "unk":
        lab += " · rating not recorded"
    reason_html = f'<div class="hb-reason">{stacked(reason)}</div>' if reason else ""
    return (f'<div class="health-banner {cls}">'
            f'<div class="hb-label">{e(lab)}</div>{reason_html}</div>')


def risk_strip(acct):
    """The account tab's home of the full Top risk block (19 Nov 2026,
    Lexie's call, POC_account_tab_risk_strip.html): every bullet, complete
    and untrimmed, beneath the health banner. This replaces the banner's old
    fallback, which showed the risk block under the rating and read as a
    contradiction on green accounts."""
    risk = str(acct.get("markers", {}).get("Top risk", "") or "").strip()
    if not risk:
        return ""
    as_at = human_long((acct.get("marker_dates") or {}).get("Top risk"))
    as_html = f'<span class="rs-asat">· as at {e(as_at)}</span>' if as_at else ""
    return (f'<div class="risk-strip">'
            f'<div class="rs-label">Top risk{as_html}</div>'
            f'{stacked(risk)}</div>')


def frow(key, val, warn=False, strong=False, raw=False):
    cls = "fval" + (" warn" if warn else "") + (" strong-val" if strong else "")
    # raw=True passes val through unescaped, for values that are themselves
    # HTML (a link); everything else is escaped.
    v = val if raw else e(val)
    return (f'<div class="frow"><span class="fkey">{e(key)}</span>'
            f'<span class="{cls}">{v}</span></div>')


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


def ws_cards_for(parts, muted=False):
    """Summary-pane narrative cards: text only, no per-card Asana status
    lines (that job moved to the pipeline panes, locked 10 November 2026)."""
    out = []
    for part in parts:
        text = ASANA_TAG_RE.sub("", part)
        cls = " ws-card muted" if muted else ""
        out.append(f'<div class="ws-card{cls}"><div class="ws-detail">{e(text)}</div></div>')
    return out


PIPELINE_CAP = 10   # per tier per pane
AGE_AMBER = 30      # days before an Active row's age goes amber bold
AGE_RED = 60        # days before it goes red bold


def marker_chips(acct):
    """item_id -> chip, read from the profile markers: 'live' (solid) for
    cards tagged in Live now, 'emerging' (outline) for the Emerging marker.
    Live wins where both tag the same card. The chip reads the profile while
    the tier reads the board, so a chip and a tier that disagree flag a
    stale board status or marker (both directions seen on AMY). That is the
    feature, not a fault."""
    chips = {}
    for key, chip in (("Live now", "live"), ("Emerging", "emerging")):
        for part in split_marker(acct.get("markers", {}).get(key, "")):
            for iid in seg_ids(part):
                chips.setdefault(iid, chip)
    return chips


def age_span(modified, today, tier):
    """'9 Nov · 1d'. Colour on Active rows only (Emerging and On Hold
    sitting still is normal): amber bold at 30 days, red bold at 60."""
    try:
        d = dt.date.fromisoformat((modified or "")[:10])
    except ValueError:
        return '<span class="moved">—</span>'
    days = (today - d).days
    age_txt = "today" if days <= 0 else f"{days}d"
    cls = ""
    if tier == "active":
        if days >= AGE_RED:
            cls = " crit"
        elif days >= AGE_AMBER:
            cls = " stale"
    return (f'<span class="moved">{e(human(modified))} '
            f'<span class="age{cls}">· {age_txt}</span></span>')


def pipeline_row(card, chips, with_inst, tier, today, show_section=True):
    """One pipeline row. Card takes the remainder; fixed widths elsewhere:
    Inst 52, Status 115 (Awaiting Client Feedback wraps to two lines,
    accepted), Initiative 140, Last moved 85."""
    link = (f'<a href="{ASANA_BASE}{quote(str(card.get("project_gid", "")))}/'
            f'{quote(str(card.get("gid", "")))}" class="card-id">{e(card["item_id"])}</a>')
    chip = ""
    c = chips.get(card["item_id"])
    if c == "live":
        chip = '<span class="tag-chip tag-live">live</span>'
    elif c == "emerging":
        chip = '<span class="tag-chip tag-emerging">emerging</span>'
    emg = ' class="emg-row"' if tier == "emerging" else ""
    inst = (f'<td{emg}><span class="inst-chip">{e(card.get("board_suffix", ""))}</span></td>'
            if with_inst else "")
    st_cls = "st-plain st-live" if tier == "active" else "st-plain"
    # Status column: the board's Status field when filled, else the section
    # (column) the card sits in, which is the organisation boards without a
    # Status field actually use (20 Nov 2026). Suppressed inside
    # section-grouped tables, where the group heading already names it.
    st_txt = card["status"] or (card.get("section") if show_section else "") or "—"
    return (f'<tr{emg}><td{emg}>{link} <span class="card-name">{e(card["name"])}</span>{chip}</td>'
            f'{inst}'
            f'<td{emg}><span class="{st_cls}">{e(st_txt)}</span></td>'
            f'<td{emg}><span class="init-name">{e(card.get("initiative") or "")}</span></td>'
            f'<td{emg}>{age_span(card.get("modified"), today, tier)}</td></tr>')


def tier_rows(cards, tier, chips, with_inst, ncols, today, more_gid, first=False):
    """One tier's heading plus its rows, most recently moved first, capped at
    10 with a '+N more in this tier · open the board' line. The tier is
    readable from the row, not just the nearest header: Active carries
    darker status text, Emerging tinted rows, and the heavier rule between
    the tiers sits on the Emerging heading unless it leads the table."""
    rows = sorted([c for c in cards if c.get("tier") == tier],
                  key=lambda c: (c.get("modified") or "", c.get("item_id") or ""),
                  reverse=True)
    if not rows:
        return ""
    head = ("⚙️ Active workstreams" if tier == "active" else "🧭 Emerging")
    div = ' class="tier-div"' if (tier == "emerging" and not first) else ""
    out = [f'<tr{div}><td colspan="{ncols}" class="tier-head tier-{tier}">{head} '
           f'<span class="tcount">{len(rows)}</span></td></tr>']
    for c in rows[:PIPELINE_CAP]:
        out.append(pipeline_row(c, chips, with_inst, tier, today))
    if len(rows) > PIPELINE_CAP:
        emg = ' class="emg-row"' if tier == "emerging" else ""
        gid = more_gid(tier) if callable(more_gid) else more_gid
        out.append(f'<tr{emg}><td colspan="{ncols}" class="empty-inst">'
                   f'+ {len(rows) - PIPELINE_CAP} more in this tier · '
                   f'<a href="{ASANA_BASE}{quote(str(gid))}" class="board-link">'
                   f'open the board</a></td></tr>')
    return "".join(out)


def pipeline_table(cards, chips, with_inst, today, more_gid, show_init=True):
    """The tier table one pane holds: both tiers when both have rows, a
    single tier keeping its heading when the pane is one tier. Column widths
    are locked (10 Nov 2026): Card takes the remainder, Inst 52px, Status
    115px (Awaiting Client Feedback wraps to two lines, accepted),
    Initiative 140px, Last moved 85px. The Initiative column renders
    whenever the board's project field is configured, even when every value
    is blank (the PRA hygiene signal)."""
    ncols = 2 + (1 if with_inst else 0) + (1 if show_init else 0)
    inst_head = '<th style="width:52px">Inst</th>' if with_inst else ""
    init_head = '<th style="width:140px">Initiative</th>' if show_init else ""
    head = (f'<table class="port-table"><thead><tr><th>Card</th>{inst_head}'
            f'<th style="width:115px">Status</th>{init_head}'
            f'<th style="width:85px">Last moved</th></tr></thead><tbody>')
    has_active = any(c.get("tier") == "active" for c in cards)
    body = (tier_rows(cards, "active", chips, with_inst, ncols, today, more_gid)
            + tier_rows(cards, "emerging", chips, with_inst, ncols, today, more_gid,
                        first=not has_active))
    return head + body + "</tbody></table>" if body else ""


def section_table(cards, chips, with_inst, today, more_gid, show_init=True):
    """Cards grouped by the board section each sits in (the consultant's
    call, 20 Nov 2026): the pane mirrors the Asana board's columns exactly,
    one heading per section with its count, rows newest-moved first.
    Excluded sections never arrive from the gather step. Active-tier
    sections lead, then the rest by size."""
    ncols = 2 + (1 if with_inst else 0) + (1 if show_init else 0)
    inst_head = '<th style="width:52px">Inst</th>' if with_inst else ""
    init_head = '<th style="width:140px">Initiative</th>' if show_init else ""
    head = (f'<table class="port-table"><thead><tr><th>Card</th>{inst_head}'
            f'<th style="width:115px">Status</th>{init_head}'
            f'<th style="width:85px">Last moved</th></tr></thead><tbody>')
    groups = {}
    for c in cards:
        groups.setdefault(c.get("section") or "Other", []).append(c)
    def gorder(g):
        act = 1 if any(c.get("tier") == "active" for c in groups[g]) else 0
        return (0 if act else 1, -len(groups[g]), g)
    body = []
    for g in sorted(groups, key=gorder):
        rows = sorted(groups[g],
                      key=lambda c: (c.get("modified") or "", c.get("item_id") or ""),
                      reverse=True)
        cls = "active" if any(c.get("tier") == "active" for c in rows) else "emerging"
        div = ' class="tier-div"' if body else ""
        body.append(f'<tr{div}><td colspan="{ncols}" class="tier-head tier-{cls}">'
                    f'{e(g)} <span class="tcount">{len(rows)}</span></td></tr>')
        for c in rows[:PIPELINE_CAP]:
            body.append(pipeline_row(c, chips, with_inst, c.get("tier"), today,
                                     show_section=False))
        if len(rows) > PIPELINE_CAP:
            emg = ' class="emg-row"' if cls == "emerging" else ""
            gid = more_gid(cls) if callable(more_gid) else more_gid
            body.append(f'<tr{emg}><td colspan="{ncols}" class="empty-inst">'
                        f'+{len(rows) - PIPELINE_CAP} more in {e(g)} · '
                        f'<a href="{ASANA_BASE}{quote(str(gid))}" style="color:var(--blue)">open the board</a>'
                        f'</td></tr>')
    return head + "".join(body) + "</tbody></table>" if body else ""


def pipeline_cards_table(cards, chips, with_inst, today, more_gid, show_init=True):
    """Section-grouped when the board organises by columns, tier-grouped
    otherwise (the Status-field boards)."""
    if any(c.get("section") for c in cards):
        return section_table(cards, chips, with_inst, today, more_gid, show_init)
    return pipeline_table(cards, chips, with_inst, today, more_gid, show_init)


def pane(key, title, body, visible=False):
    style = "" if visible else "display:none"
    return (f'<div class="tabpane" data-pane="{e(key)}" style="{style}">'
            f'<div class="pane-title">{title}</div>{body}</div>')


def summary_pane(acct, key, asana):
    """Profile narrative only: Active / Emerging / Watching exactly as the
    old Workstreams card, live and emerging as text with no per-card Asana
    lines (the pipeline panes do that for every card, tagged or not), watch
    rows keeping their Asana line because a watch card can live on a board
    outside the account's own. Each group capped at 3 with a more-card
    pointing at the profile."""
    m = acct.get("markers", {})
    live = split_marker(m.get("Live now", ""))
    emerg = split_marker(m.get("Emerging", ""))
    watch = [r for r in acct.get("watch", [])
             if not set(r.get("cards") or []) & marker_ids(acct)]
    date = (acct.get("marker_dates") or {}).get("Live now", "")
    title = (f'Workstreams <span style="font-size:11px;color:var(--text-muted);'
             f'text-transform:none">as at {e(date)}</span> · narrative from the profile; '
             f'board status lives in the pipeline tabs')
    groups = []

    def capped(parts):
        out = ws_cards_for(parts[:3])
        if len(parts) > 3:
            out.append(f'<div class="ws-card muted"><div class="ws-detail">'
                       f'+{len(parts) - 3} more · full list in the profile</div></div>')
        return out

    if live:
        groups.append('<div class="ws-group-label first">Active</div>')
        groups.append(f'<div class="two-col">{"".join(capped(live))}</div>')
    if emerg:
        groups.append(f'<div class="ws-group-label{" first" if not live else ""}">Emerging</div>')
        groups.append(f'<div class="two-col">{"".join(capped(emerg))}</div>')
    if watch:
        cards = []
        for r in watch[:3]:
            text = re.sub(r"^Watch:\s*", "", r.get("text") or "")
            tail = ""
            if r.get("owner"):
                tail += f' · {e(r["owner"])}'
            if r.get("due"):
                tail += f' · due {e(r["due"])}'
            cards.append(f'<div class="ws-card muted"><div class="ws-detail">'
                         f'{e(text)}{tail}</div>'
                         f'{asana_line(r.get("cards") or [], asana)}</div>')
        if len(watch) > 3:
            cards.append(f'<div class="ws-card muted"><div class="ws-detail">'
                         f'+{len(watch) - 3} more watch items · the full list lives in the '
                         f'profile\'s task rows and Watch bullets</div></div>')
        groups.append(f'<div class="ws-group-label{" first" if not (live or emerg) else ""}">'
                      f'Watching · not yours, never counted as capacity</div>')
        groups.append(f'<div class="two-col">{"".join(cards)}</div>')
    if not groups:
        groups = ['<div class="ws-group-label first">Active</div><div class="two-col">'
                  '<div class="ws-card"><div class="ws-detail">not recorded</div></div></div>']
    return pane(key, title, "".join(groups), visible=True)


def workstreams_pipeline_card(acct, snap):
    """The merged Workstreams & Pipeline card (locked 10 November 2026,
    POC_asana-pipeline-final): one card where the old Workstreams card sat,
    after Milestones, before Upcoming tasks, in the standard scard spacing.
    Notebook tabs along the card's top edge, not sticky. First tab Summary,
    no count; multi-instance accounts get All (count of open across boards,
    instance chip column present) plus one tab per instance board, a
    zero-open instance keeping a muted tab and a no-open-cards pane;
    single-instance accounts get the two tier tabs instead. Tab strip and
    tier tables are one component with two slicing modes: all row logic is
    shared, the modes differ only in pane assembly."""
    pipe = acct.get("pipeline") or {}
    boards = pipe.get("boards") or []
    cards = [c for c in (pipe.get("cards") or []) if c.get("tier")]
    today = dt.date.fromisoformat(snap["today"])
    chips = marker_chips(acct)
    asana = snap.get("asana", {})
    code = acct["code"]
    tabs = [f'<button class="ptab on" data-pkey="{e(code)}-sum">Summary</button>']
    panes = [summary_pane(acct, f"{code}-sum", asana)]

    def instance_name(suffix):
        for inst in (acct.get("instances") or {}).get("instances", []):
            if suffix == inst.get("code") or suffix in (inst.get("tokens") or []):
                return inst.get("name", "")
        return ""

    def board_gid(label):
        for b in boards:
            if b["label"] == label:
                return b.get("project_gid", "")
        return ""

    def fixed(gid):
        return lambda tier: gid

    if len(boards) > 1:
        order = {b["label"]: i for i, b in enumerate(boards)}

        def all_more_gid(tier):
            """The All pane's more-line links the board holding the most
            hidden cards of that tier; config order breaks ties."""
            hidden = {}
            for c in sorted([c for c in cards if c["tier"] == tier],
                            key=lambda c: (c.get("modified") or "",
                                           c.get("item_id") or ""),
                            reverse=True)[PIPELINE_CAP:]:
                hidden[c["board"]] = hidden.get(c["board"], 0) + 1
            if not hidden:
                return boards[0].get("project_gid", "")
            best = sorted(hidden, key=lambda l: (-hidden[l], order.get(l, 99)))[0]
            return board_gid(best)

        tabs.append(f'<button class="ptab" data-pkey="{e(code)}-all">All'
                    f'<span class="ptab-n">{len(cards)}</span></button>')
        panes.append(pane(
            f"{code}-all",
            f'All instances · {len(cards)} open · grouped by tier, '
            f'most recently moved first',
            pipeline_cards_table(cards, chips, True, today, all_more_gid,
                                 show_init=any(b.get("initiative_field") for b in boards))))
        for b in boards:
            key = f'{code}-{b["suffix"]}'
            bcards = [c for c in cards if c["board"] == b["label"]]
            name = instance_name(b["suffix"])
            name_txt = f' · {e(name)}' if name else ""
            tabs.append(f'<button class="ptab{" zero" if not bcards else ""}" '
                        f'data-pkey="{e(key)}">{e(b["suffix"])}'
                        f'<span class="ptab-n">{len(bcards)}</span></button>')
            if not bcards:
                body = (f'<div class="empty-inst" style="padding:8px 10px 4px">'
                        f'No open cards · {b.get("closed", 0)} closed</div>')
            else:
                body = pipeline_cards_table(bcards, chips, False, today,
                                            fixed(b.get("project_gid", "")),
                                            show_init=bool(b.get("initiative_field")))
            panes.append(pane(key, f'{e(b["suffix"])}{name_txt}'
                              + (f' · {len(bcards)} open' if bcards else ""), body))
    elif boards:
        gid = boards[0].get("project_gid", "")
        show_init = bool(boards[0].get("initiative_field"))
        if any(c.get("section") for c in cards):
            # Section-organised board: one pane mirroring the board's own
            # columns (the consultant's call, 20 Nov 2026) — tier tabs merge
            # sections, and their counts then match no column on the board.
            tabs.append(f'<button class="ptab" data-pkey="{e(code)}-board">📋 Board'
                        f'<span class="ptab-n">{len(cards)}</span></button>')
            panes.append(pane(
                f"{code}-board",
                f'Board sections · {len(cards)} open · grouped by the Asana board\'s columns, '
                f'most recently moved first',
                section_table(cards, chips, False, today, fixed(gid),
                              show_init=show_init)))
        else:
            for tier, key, tab_label in (("active", "act", "⚙️ Active"),
                                         ("emerging", "emg", "🧭 Emerging")):
                tcards = [c for c in cards if c["tier"] == tier]
                tabs.append(f'<button class="ptab" data-pkey="{e(code)}-{key}">{tab_label}'
                            f'<span class="ptab-n">{len(tcards)}</span></button>')
                title = (f'Active workstreams · {len(tcards)} open · most recently moved first'
                         if tier == "active" else
                         f'Emerging · {len(tcards)} open · most recently moved first')
                panes.append(pane(f"{code}-{key}", title,
                                  pipeline_table(tcards, chips, False, today,
                                                 fixed(gid), show_init=show_init)))

    sub = (f' <span style="font-size:11px;color:var(--text-muted);text-transform:none;'
           f'font-weight:500">· summary + pipeline · Asana boards as at '
           f'{e(human(snap["today"]))}</span>')
    return (f'<div class="scard"><div class="scard-head"><h2>Workstreams{sub}</h2></div>'
            f'<div class="ptabs">{"".join(tabs)}</div>'
            f'<div class="scard-body">{"".join(panes)}</div></div>')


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
    has_parts = any(b.get("parts") for b in bars)
    has_split = any(b.get("split") for b in bars)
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

        # Segmented bars (gather decisions, laid out here): "parts" = two
        # milestones ending in the same month (a mid-month renewal), stacked
        # in two shades of the state colour; "split" = a shared-cap group's
        # per-member calendar attribution, blue per member and grey for other
        # Assist resources, so the total stays the Certinia figure.
        segs = None
        if b.get("parts"):
            segs = [(p["label"], p["hours"], col, "1")
                    for p in b["parts"]]
            if len(segs) == 2:
                segs[1] = (segs[1][0], segs[1][1], col, "0.55")
            tip += " · " + " · ".join(
                f'{p["label"]} ({human(p["end"])}): {fmt_h(p["hours"])}'
                for p in b["parts"])
        elif b.get("split"):
            # Shared-cap bars (20 Nov 2026, the consultant's calls): the bar
            # keeps the Certinia all-resources height so it matches every
            # other tab, and two colours divide it by the calendar
            # attribution ratio between the members — Salesforce cannot
            # separate the one shared project, so the ratio is the only
            # honest divider. Segments are scaled to the bar; the hover
            # carries the actual per-member calendar hours.
            member_cols = ["var(--blue)", "#87bef5"]
            cal_total = sum(b["split"].values()) or 1.0
            segs = [(name, round(h * (val / cal_total), 2),
                     member_cols[min(mi, 1)], "1")
                    for mi, (name, val) in enumerate(b["split"].items())
                    if val > 0]
            tip += (" · split by calendar attribution: " + " · ".join(
                f"{name} {fmt_h(v)} ({round(v / cal_total * 100)}%)"
                for name, v in b["split"].items()))

        if segs:
            parts_svg = []
            cum = 0.0
            for j, (name, val, fill, op) in enumerate(segs):
                y_bot = Y(cum)
                cum += val
                y_top = Y(cum)
                div = (f'<line x1="{bx:.1f}" x2="{bx + bw:.1f}" y1="{y_bot:.1f}" '
                       f'y2="{y_bot:.1f}" stroke="#fff" stroke-width="1"/>') if j else ""
                parts_svg.append(
                    f'<rect x="{bx:.1f}" y="{y_top:.1f}" width="{bw:.1f}" '
                    f'height="{max(0.5, y_bot - y_top):.1f}" rx="2" fill="{fill}" '
                    f'fill-opacity="{op}">{div}</rect>')
            outline = (f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" '
                       f'height="{ph + MT - by:.1f}" rx="3" fill="none" '
                       f'stroke="{col}" stroke-width="1"/>') if is_open else ""
            svg.append(f'<g class="ms-bar"><title>{e(tip)}</title>'
                       + "".join(parts_svg) + outline
                       + f'<text x="{cx:.0f}" y="{by - 5:.1f}" text-anchor="middle" '
                         f'font-size="11" font-variant-numeric="tabular-nums"{over_cls}>'
                         f'{fmt_h(h)}</text>'
                       + f'<text x="{cx:.0f}" y="{H - 24}" text-anchor="middle" font-size="11" '
                         f'fill="var(--text-secondary)">{e(b["label"])}</text>'
                       + f'<text x="{cx:.0f}" y="{H - 10}" text-anchor="middle" font-size="10" '
                         f'fill="var(--text-muted)">{e("open · " + human(end) if is_open else human(end))}</text></g>')
        else:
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
    legend = ""
    if has_split:
        # Colour legend under the chart (the consultant's call, 20 Nov 2026):
        # which blue is which member. Member names read off the first split
        # bar, in the gather order the segments draw in.
        member_cols = ["var(--blue)", "#87bef5"]
        names = [k for k in next(b for b in bars if b.get("split"))["split"]
                 if k != "others"]
        sw = "".join(
            f'<span style="display:inline-block;width:10px;height:10px;'
            f'background:{member_cols[i]};border-radius:2px;margin:0 5px 0 14px;'
            f'vertical-align:-1px"></span>{e(nm)}'
            for i, nm in enumerate(names[:2]))
        legend = (f'<div style="font-size:11px;color:var(--text-secondary);'
                  f'padding:5px 2px 0">{sw}</div>')
    note = (f"All resources, Assist Core milestones only, against the {cap:g}h cap. "
            "Salesforce export as at " + e(sf_as_at(hist.get("as_at")))
            + ", refreshed Mondays. The oldest milestone in the export is dropped: "
            "the 180-day window cuts it mid-milestone. The lighter bar is the open "
            "milestone, partial by definition. Hover a bar for its milestone dates.")
    if has_parts:
        note += (" A stacked two-shade bar is one calendar month carrying two "
                 "milestones (a mid-month renewal closes the old term and opens "
                 "the new); hover it for each milestone's dates and hours.")
    if has_split:
        note += (" The shared subscription's bars keep the Certinia all-resources "
                 "height, divided two-tone by the calendar attribution ratio "
                 "between the members (Salesforce cannot separate the one shared "
                 "project); hover for the actual per-member hours.")
    sub = (f' <span style="font-size:11px;color:var(--text-muted);'
           f'text-transform:none">last {len(bars)} · all resources</span>')
    return card("", "".join(svg) + legend + f'<div class="hours-note">{note}</div>',
                title_html=f"Hours by milestone{sub}")


def sf_month_cell(acct):
    """SF all-resources for the open milestone (set 12 Oct 2026, Lexie's call):
    its own column with its own as-at, because the weekly export and the daily
    calendar move at different speeds. '—' when there is no open milestone.
    When the open milestone lags the calendar (lagging_open), the figure
    carries ⏳ and a one-line state note, so the number is never read as this
    calendar month's spend (set 2 Nov 2026, Lexie's call: hourglass over
    warning triangle, because it is timing between milestones, not a problem
    with the hours).
    The figure carries the same cap banding as the portfolio bars (set 13 Nov
    2026, Lexie's call): bar_class, so red and bold over the cap, amber past
    75% of it. The open milestone is partial by definition, so amber partway
    through a month reads as trending over, not a verdict."""
    cur = acct.get("sf_current")
    if cur is None:
        return '<span class="nb-hours">—</span>'
    h = acct["sf"]["months"].get(str(cur), 0.0)
    cap = acct.get("cap", CAP)
    cls = bar_class(pct(h, cap))
    style = ""
    if cls == "over":
        style = "color:var(--crit);font-weight:600"
    elif cls == "warn":
        style = "color:var(--warn)"
    style_attr = f' style="{style}"' if style else ""
    as_at = sf_as_at(acct["sf"].get("as_at"))
    lag, line = lagging_open(acct)
    pre = "⏳ " if lag else ""
    note = f"all resources · {e(as_at)}"
    if lag:
        note += f'</div><div style="font-size:10px;color:var(--text-muted)">{e(line)}'
    return (f'<span class="nb-hours"{style_attr}>{pre}{fmt_h(h)} · Month {cur}</span>'
            f'<div style="font-size:10px;color:var(--text-muted)">'
            f'{note}</div>')


def yours_cell(h, sub="calendar"):
    if h is None:
        return '<span class="nb-hours">—</span>'
    return (f'<span class="nb-hours">{fmt_h(h)}</span>'
            f'<div style="font-size:10px;color:var(--text-muted)">{e(sub)}</div>')


def yours_cell_sources(acct):
    """The 'Yours' cell with Certinia first: Certinia is the source of truth
    for Assist hours (the consultant's call, 20 Nov 2026, async work never
    touches the calendar), the daily-fresh calendar figure rides beneath it,
    and each is labelled by its source. Falls back to calendar-only when the
    utilisation pull carries nothing for the account."""
    cal = (acct.get("ledger") or {}).get("hours")
    cm = acct.get("certinia_mine_mtd")
    if cm is None:
        return yours_cell(cal, "calendar · " + human((acct.get("ledger") or {}).get("through")))
    # A shared-cap account's Certinia figure covers the whole group, so its
    # calendar counterpart is the group total, not the member's own side.
    gsh = acct.get("group_split_hours") or {}
    cal_fig = round(sum(gsh.values()), 2) if len(gsh) > 1 else cal
    sub = "Certinia · calendar " + (f"{fmt_h(cal_fig)}h" if cal_fig else "")
    return yours_cell(cm, sub)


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
            f'<td>{yours_cell_sources(acct)}</td>'
            f'<td><span class="nb-hours">{pool_prev}</span></td>'
            f'<td>{projected_cell(acct)}</td>'
            f'<td>{pace_cell(acct)}</td></tr>')
    else:
        streams, _ = streams_cell(acct)
        gsh = acct.get("group_split_hours") or {}
        gnames = acct.get("group_split_names") or {}
        if len(gsh) > 1:
            # Shared-cap accounts: one line per member of the subscription
            # (the consultant's call, 20 Nov 2026) — per-airline calendar
            # time in Yours and its own workstreams; the shared package
            # figures (SF, Prev, projection, pace) are the one package both
            # members consume, so they carry accurately on every line.
            shared = {"sf": sf_month_cell(acct),
                      "prev": sf_prev_cell(acct, prev_label),
                      "proj": projected_cell(acct),
                      "pace": pace_cell(acct)}
            gmk = acct.get("group_split_markers") or {}
            for mcode, mhours in gsh.items():
                mname = gnames.get(mcode, mcode)
                mstreams, _ = streams_cell({"markers": gmk.get(mcode) or {},
                                            "watch": []})
                rows.append(
                    f'<tr><td><div class="acct-name">{e(mname)}</div>'
                    f'<div class="acct-code">{e(mcode)}</div></td>'
                    f'<td>{mstreams}</td>'
                    f'<td>{shared["sf"]}</td>'
                    f'<td>{yours_cell(mhours, "calendar · " + human(acct.get("ledger", {}).get("through")))}</td>'
                    f'<td>{shared["prev"]}</td>'
                    f'<td>{shared["proj"]}</td>'
                    f'<td>{shared["pace"]}</td></tr>')
        else:
            sub = f'<div class="acct-code">{e(acct["code"])}</div>'
            rows.append(
                f'<tr><td><div class="acct-name">{e(acct["name"])}</div>'
                f'{sub}</td>'
                f'<td>{streams}</td>'
                f'<td>{sf_month_cell(acct)}</td>'
                f'<td>{yours_cell_sources(acct)}</td>'
                f'<td>{sf_prev_cell(acct, prev_label)}</td>'
                f'<td>{projected_cell(acct)}</td>'
                f'<td>{pace_cell(acct)}</td></tr>')
    note = ("Salesforce is total account consumption, all resources, as at its "
            "weekly export; 'Yours' is Certinia-submitted month-to-date (source of truth), the calendar figure beneath it, so the "
            "two columns carry their own dates. On a shared subscription the SF, "
            "Prev, projected and pace figures are the one package both members "
            "consume, so they carry on every line; 'Yours' is each airline's own "
            "calendar time. "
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
    """Ongoing tasks (the consultant's call, 20 Nov 2026): the work in
    flight — every card at or past In Progress, plus anything blocked, so
    the In Progress, Awaiting Response and Blocked/On Hold sections. Due-
    dated first (overdue flagged), then most recently moved. Falls back to
    the profile's open action rows when the account has no board cards —
    those rows are hand-curated and can go stale; the board cannot."""
    pipe_cards = [c for c in ((acct.get("pipeline") or {}).get("cards") or [])
                  if c.get("ongoing")]
    today = dt.date.today()
    if pipe_cards:
        def due_key(c):
            d = c.get("due") or ""
            return (0, d) if d else (1, "")
        pipe_cards.sort(key=due_key)
        # In Progress leads for every member, On Hold/blocked trails for
        # every member (the consultant's call, 20 Nov 2026); within each
        # stage, due-dated first then most recently moved.
        def stage_rank(c):
            sec = re.sub(r"^[^a-zA-Z0-9]+", "", (c.get("section") or ""))
            sec = sec.replace("-", " ").replace("/", " ").lower()
            return 1 if ("on hold" in sec or "blocked" in sec) else 0
        def stage_list(cards):
            # due-dated first (ascending), then undated by most recently
            # moved — the dated pass must FILTER, or the undated cards ride
            # it once and the undated pass again, doubling every one.
            return ([c for c in sorted(cards, key=lambda c: c.get("due") or "")
                     if c.get("due")]
                    + sorted([c for c in cards if not c.get("due")],
                             key=lambda c: c.get("modified") or "", reverse=True))
        ordered = (stage_list([c for c in pipe_cards if stage_rank(c) == 0])
                   + stage_list([c for c in pipe_cards if stage_rank(c) == 1]))
        multi = len({c.get("board_suffix") for c in pipe_cards}) > 1
        items = []
        for c in ordered:
            d = c.get("due") or ""
            sec = e(c.get("section") or "")
            due_txt = ""
            if d:
                try:
                    dd = dt.date.fromisoformat(d[:10])
                    flag = "🔴" if dd < today else "📅"
                    due_txt = f" · {flag} due {e(human(d))}"
                except ValueError:
                    due_txt = f" · due {e(d)}"
            when = f'<div class="task-when">{sec}{due_txt}</div>' if (sec or due_txt) else ""
            label = (f'<span class="inst-chip">{e(c.get("board_suffix", ""))}</span> '
                     if multi else "")
            items.append(f'<div class="task-item"><span class="task-icon">→</span>'
                         f'<div><div class="task-text">{label}{e(c["name"])}</div>{when}</div></div>')
        sub = (f' <span style="font-size:11px;color:var(--text-muted);'
               f'text-transform:none">in progress, awaiting and blocked · '
               f'{len(pipe_cards)} from the Asana board</span>')
        return card("Ongoing tasks", "".join(items), title_html=f"Ongoing tasks{sub}")
    if not pipe_cards:
        pipe_cards = [c for c in ((acct.get("pipeline") or {}).get("cards") or [])
                      if c.get("tier")]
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
    """New-format entries (13 Nov 2026, scanner ts build) render every
    key-point bullet as its own row: channel pill with the open link beside
    it on the top line, the note beneath flush left, full text (the held
    backup is the two-line clamp with expand, recorded in agent-roadmap.md).
    The card head carries no channel links: each row names its own channel,
    so the head link was duplicate (dropped 13 Nov 2026, Lexie's read).
    Legacy entries without points render headline-only as before."""
    lat = acct.get("latest")
    title_html = "Recent activity"
    if not lat:
        return card("", '<div class="activity-box">no _LATEST.md entry</div>',
                    title_html=title_html)
    head = lat["headline"]
    meta = lat.get("meta") or {}
    count = meta.get("count", "")
    date = f'Summary · {e(head["date"])}' + (f' · {e(count)}' if count else "")
    has_action = lat.get("has_action", False)
    points = lat.get("points") or []
    if points:
        rows = []
        for p in points:
            rows.append(
                f'<div class="activity-point">'
                f'<div class="activity-point-top">'
                f'<span class="activity-point-channel">{e(p.get("channel", ""))}</span>'
                f'<a class="activity-point-link" href="{e(p.get("link", ""))}">open ↗</a>'
                f'</div>'
                f'<div class="activity-point-text">{e(p.get("text", ""))}</div>'
                f'</div>')
        body = (f'<div class="activity-box"><div class="activity-date">{date}</div>'
                f'<div>{e(head["text"])}</div></div>'
                f'<div class="activity-points">{"".join(rows)}</div>')
        if has_action:
            blurb = e(lat.get("blurb", ""))
            body += (f'<div class="activity-action-row">'
                     f'<div class="activity-icon action">!</div>'
                     f'<div class="activity-blurb action">{blurb}</div></div>')
    elif has_action:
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
    channel link: a channel link on the radar head read as a duplicate of the
    activity card's (dropped at checkpoint 2, 9 Oct, Lexie's read on the live
    page), and the activity card head dropped its channel links on 13 Nov
    2026 because every point row now names its own channel."""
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
        ("pipeline", "Workstreams"),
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
  {risk_strip(acct)}
  {anchored(acct, "entitlements", entitlements_card(acct))}
  <div class="two-col">{team_card(acct)}{contacts_card(acct)}</div>
  {anchored(acct, "capacity", capacity_card(acct, month_label, prev_label, snap))}
  {per_resource_card(acct)}
  {ms_section}
  {anchored(acct, "pipeline", workstreams_pipeline_card(acct, snap))}
  {anchored(acct, "tasks", tasks_card(acct))}
  {anchored(acct, "activity", activity_card(acct))}
  {anchored(acct, "radar", radar_card(acct))}
</div>"""


# ---------------------------------------------------------------- portfolio tab

def stat_tile(label, value, meta, cls="", breakdown=""):
    return (f'<div class="stat-tile {cls}"><div class="slabel">{e(label)}</div>'
            f'<div class="sval">{e(value)}</div><div class="smeta">{e(meta)}</div>{breakdown}</div>')


def util_trend_svg(weekly, target):
    """Wide 8-week bar trend for the utilisation strip (Variant B, locked
    10 November 2026): per-week labels under every bar, the latest bar
    direct-labelled, native <title> tooltips on the .ms-bar hover pattern,
    one hue --blue, dashed target line in muted ink. Single series, so no
    legend: the strip's own label names it."""
    if not weekly:
        return ""
    # top=18 leaves room for the per-bar hours label above a full-height bar
    # (20 Nov 2026, the consultant's call: every bar carries its actual
    # billable hours, so a thin week is flagged at a glance without hovering).
    W, H, top, base, labels_y = 560, 104, 18, 78, 96

    def y(v):
        v = max(0, min(100, v))
        return top + (100 - v) / 100 * (base - top)

    n = len(weekly)
    slot = (W - 8) / n
    bw = slot - 6

    parts = [f'<svg viewBox="0 0 {W} {H}" style="width:100%;height:auto;display:block" '
             f'role="img" aria-label="Weekly billable percentage, last {n} weeks">']
    ty = y(target)
    parts.append(f'<line x1="2" x2="{W-2}" y1="{ty:.1f}" y2="{ty:.1f}" '
                 f'stroke="var(--text-muted)" stroke-width="1" stroke-dasharray="4 3"/>')
    parts.append(f'<text x="{W-2}" y="{max(19, ty-4):.1f}" text-anchor="end" '
                 f'font-size="10" fill="var(--text-muted)">{target}% target</text>')
    for i, wk in enumerate(weekly):
        pct = wk.get("pct") or 0
        # A zero-billable week (the current week before its timecard is
        # approved, the documented approval lag) draws as an outlined stub,
        # not a 3px sliver: present-and-zero must read differently from
        # missing.
        if pct <= 0:
            stub_h = 8.0
            x = 4 + slot * i
            cx = x + bw / 2
            parts.append(
                f'<rect class="ms-bar" x="{x:.1f}" y="{base - stub_h:.1f}" width="{bw:.1f}" '
                f'height="{stub_h:.1f}" rx="3" fill="none" stroke="var(--text-muted)" '
                f'stroke-width="1" stroke-dasharray="3 2">'
                f'<title>Wk {e(human(wk["week"]))}: {pct}% billable '
                f'({fmt_h(wk.get("billable"))} of {fmt_h(wk.get("denominator"))} capacity) · '
                f'this week&#x27;s timecard not yet approved in Certinia</title></rect>')
            parts.append(f'<text x="{cx:.1f}" y="{base - stub_h - 5:.1f}" text-anchor="middle" '
                         f'font-size="9.5" fill="var(--text-secondary)">0.00h</text>')
            parts.append(f'<text x="{cx:.1f}" y="{labels_y}" text-anchor="middle" font-size="9.5" '
                         f'fill="var(--text-muted)">{e(human(wk["week"]))}</text>')
            continue
        h = max(3.0, base - y(pct))
        x = 4 + slot * i
        cx = x + bw / 2
        parts.append(
            f'<rect class="ms-bar" x="{x:.1f}" y="{base - h:.1f}" width="{bw:.1f}" '
            f'height="{h:.1f}" rx="3" fill="var(--blue)">'
            f'<title>Wk {e(human(wk["week"]))}: {pct}% billable '
            f'({fmt_h(wk.get("billable"))} of {fmt_h(wk.get("denominator"))} capacity)</title></rect>')
        # the actual billable hours on top of every bar
        parts.append(f'<text x="{cx:.1f}" y="{base - h - 5:.1f}" text-anchor="middle" '
                     f'font-size="9.5" fill="var(--text-secondary)">{fmt_h(wk.get("billable"))}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{labels_y}" text-anchor="middle" font-size="9.5" '
                     f'fill="var(--text-muted)">{e(human(wk["week"]))}</text>')
    last = weekly[-1]
    last_pct = last.get("pct") or 0
    last_h = max(3.0, base - y(last_pct))
    last_cx = 4 + slot * (n - 1) + bw / 2
    parts.append(f'<text x="{last_cx:.1f}" y="{base - last_h - 16:.1f}" text-anchor="middle" '
                 f'font-size="11" fill="var(--text-secondary)">{last_pct}%</text>')
    parts.append("</svg>")
    return "".join(parts)


def util_state(p, target):
    """The strip's state line: 🟢 at/above target, 🟡 within 5, 🔴 more than 5
    under (locked 10 November 2026, same thresholds as the brief's fire
    rule)."""
    if p >= target:
        return "🟢", f"At/above the {target}% billable target"
    if p >= target - 5:
        return "🟡", f"Within 5 points of the {target}% target"
    return "🔴", f"{target - p} points under the {target}% target"


def util_breakdown_html(snap):
    """The strip's right column: the latest week's category split from the
    timecard CSV, which answers where the time went. The official figures in
    the strip's left column answer where she stands; the two questions stay
    on their own sources. Regrouped 20 November 2026 at the consultant's
    call: the split is presented billable vs non-billable, matching the
    rolling %'s basis, so the box says which side of the headline figure
    each category sits on. Billable = BoB accounts + non-BoB client work
    (incl. EAC); internal, admin, training and customer travel are
    non-billable; leave is excluded from the base entirely, neither side."""
    lw = (snap.get("utilisation") or {}).get("latest_week")
    if not lw:
        return ('<div style="font-size:11px;color:var(--text-muted)">the category split '
                'lands with the weekly timecard pull</div>')
    cats = lw.get("categories", {})
    bob = cats.get("own-accounts", 0.0)
    nb = cats.get("eac", 0.0) + cats.get("helping-others", 0.0)
    internal = (cats.get("admin", 0.0) + cats.get("internal", 0.0)
                + cats.get("training", 0.0) + cats.get("customer-travel", 0.0))
    bill_total = bob + nb
    lines = [f"<strong>Wk {human(lw['week'])} breakdown</strong>",
             "<strong>Billable</strong>",
             f"BoB: {fmt_h(bob)}",
             f"Non-BoB (incl. EAC): {fmt_h(nb)}",
             f"billable total: {fmt_h(bill_total)}",
             "<strong>Non-billable</strong>",
             f"Internal / Admin / Travel: {fmt_h(internal)}",
             "Leave is off the base, not counted as non-billable"]
    return ('<div style="font-size:11px;color:var(--text-muted);line-height:1.8">'
            + "<br>".join(lines) + "</div>")


def approval_flag_html(o):
    """Variant A of the approval-lag flag (Lexie's call, 10 November 2026,
    POC_approval-lag-flag.html): one footnote line at the bottom of the card.
    The figures stay exactly what Certinia says (approved timecards only);
    the flag names the submitted-but-unapproved billable time and the
    accounts holding it, so the gap is visible at the numbers it distorts.
    Empty when nothing is waiting, so it self-removes on approval."""
    lag = (o or {}).get("approval_lag") or {}
    h = lag.get("hours")
    if not h:
        return ""
    parts = [f"{e(c)} {fmt_h(v)}" for c, v in
             sorted(lag.get("by_account", {}).items(), key=lambda kv: -kv[1])]
    split = f" · {' · '.join(parts)}" if parts else ""
    return (f'<div style="border-top:1px solid var(--gridline);margin-top:12px;'
            f'padding-top:8px;font-size:11.5px;color:var(--warn-text)">'
            f'⏳ {fmt_h(h)} billable submitted, awaiting approval, not yet '
            f'counted{split}</div>')


def utilisation_strip(snap):
    """The utilisation strip (Variant B, locked 10 November 2026): the util
    card promoted to its own full-width strip above the tile row. Big
    rolling figure + state left, the wide 8-week bar trend centre, category
    breakdown right. Official basis only."""
    o = snap.get("official_utilisation") or {}
    label = "Consultant utilisation (official, rolling 8-wk)"
    if not o:
        return card(label, '<div class="activity-box">official Certinia CSV not yet '
                           'available; the daily pull runs inside the brief wrapper</div>')
    p = o.get("rolling_pct")
    target = o.get("target", 70)
    as_at = o.get("as_at", "—")
    if p is None:
        return card(label, f'<div class="activity-box">no capacity rows in the window · '
                           f'Certinia as at {e(as_at)}</div>')
    dot, state = util_state(p, target)
    left = (f'<div style="flex:0 0 150px">'
            f'<div style="font-size:40px;font-weight:600;line-height:1">{p}%</div>'
            f'<div style="font-size:12px;color:var(--text-secondary);margin-top:4px">'
            f'{dot} {e(state)}</div>'
            f'<div style="font-size:11px;color:var(--text-muted);margin-top:4px">'
            f'rolling {o.get("rolling_weeks", 8)} wks · {fmt_h(o.get("billable_hours"))} of '
            f'{fmt_h(o.get("denominator_hours"))} capacity · Certinia as at {e(as_at)}</div></div>')
    centre = (f'<div style="flex:1 1 340px;min-width:0;border-left:1px solid var(--gridline);'
              f'border-right:1px solid var(--gridline);padding:0 18px">'
              f'{util_trend_svg(o.get("weekly") or [], target)}</div>')
    right = f'<div style="flex:0 0 170px">{util_breakdown_html(snap)}</div>'
    body = (f'<div style="display:flex;gap:22px;align-items:stretch;flex-wrap:wrap">'
            f'{left}{centre}{right}</div>'
            f'{approval_flag_html(o)}')
    return card(label, body)


# The donut's six slices of the month's capacity, in ring order (relocked
# 11 November 2026, approved POC donut_colour_poc.html): client elapsed and
# booked first in the two blues, annual leave amber, then the elapsed greys,
# remaining last. Value keys read the official month block plus the donut-only
# approval-lag fold; a slice with no value (ad hoc rebuild without the
# calendar) is omitted rather than drawn empty.
DONUT_SLICES = [
    ("Client work (elapsed)", "#17457f", "elapsed_billable", ""),
    ("Client work booked", "#87bef5", "booked", ""),
    ("Annual leave", "#d97706", "leave_hours", ""),
    ("Internal & admin (elapsed)", "#4a4842", "elapsed_internal", ""),
    ("Held internal", "#b0ada6", "hold_hours", ""),
    ("Remaining", "#e1e0d9", "remaining", "dashed"),
]


def capacity_donut_card(snap):
    """The capacity donut card, left block of the portfolio tab's two-block
    tile row (~2.3 flex, locked 10 November 2026). Six slices of the month's
    capacity, centre carries the remaining figure, percentages only in the
    legend and only as shares of capacity. No sick callout: the ring starts
    at post-exclusion capacity, so excluded time never appears on it."""
    o = snap.get("official_utilisation") or {}
    m = o.get("month") or {}
    cap = m.get("capacity") or 0.0
    if not cap:
        return (f'<div class="stat-tile"><div class="slabel">Your capacity · this month</div>'
                f'<div class="activity-box">no official capacity rows for the month yet; '
                f'the daily pull runs inside the brief wrapper</div></div>')
    cx = 77.5
    circ = 2 * 3.141592653589793 * 58
    start = circ * 0.25  # the ring starts at 12 o'clock
    svg = [f'<svg viewBox="0 0 155 155" style="width:170px;height:170px;flex:0 0 auto" '
           f'role="img" aria-label="Month capacity by share">']
    svg.append(f'<circle cx="{cx}" cy="{cx}" r="58" fill="none" '
               f'stroke="var(--surface-1)" stroke-width="22"/>')
    # Donut-only approval-lag fold (approved 11 November 2026): the official
    # month block is approved-timecard only, so submitted client time lands in
    # elapsed_internal. For the ring, move it back where it belongs. The
    # official figures everywhere else are untouched.
    lag_h = (o.get("approval_lag") or {}).get("hours") or 0.0
    vals = dict(m)
    if lag_h:
        if vals.get("elapsed_billable") is not None:
            vals["elapsed_billable"] = round(vals["elapsed_billable"] + lag_h, 2)
        if vals.get("elapsed_internal") is not None:
            vals["elapsed_internal"] = round(vals["elapsed_internal"] - lag_h, 2)
    legend, cum = [], 0.0
    for name, colour, key, chip_style in DONUT_SLICES:
        v = vals.get(key)
        if v is None or v <= 0:
            continue
        arc = v / cap * circ
        # Seam fix (approved 11 November 2026): solid arcs draw 1px long so
        # each segment tucks under the next one drawn; remaining draws exact.
        draw = arc + (0.0 if chip_style == "dashed" else 1.0)
        off = start - cum
        pct = round(v / cap * 100)
        svg.append(f'<circle cx="{cx}" cy="{cx}" r="58" fill="none" stroke="{colour}" '
                   f'stroke-width="22" stroke-dasharray="{draw:.2f} {circ - draw:.2f}" '
                   f'stroke-dashoffset="{off:.2f}"><title>{e(name)}: {fmt_h(v)} '
                   f'({pct}% of capacity)</title></circle>')
        cum += arc
        chip = (f'style="background:#f4f4f1;border:1.5px dashed var(--text-muted)"'
                if chip_style == "dashed" else f'style="background:{colour};"')
        # Hold-basis label (11 Nov 2026 switch): one word on the slice whose
        # basis it is, so a mid-month calendar/rolling switch is visible on
        # the card, never a derivation paragraph.
        label = e(name)
        if key == "hold_hours" and m.get("hold_basis"):
            label += (f' <span style="color:var(--text-muted);font-weight:400">'
                      f'· {e(m["hold_basis"])}</span>')
        legend.append(f'<div class="pie-leg"><span class="chip" {chip}></span>'
                      f'<span class="pl-n">{label}</span><span class="pl-v">{fmt_h(v)}</span>'
                      f'<span class="pl-p">{pct}%</span></div>')
    rem = m.get("remaining")
    centre_val = fmt_h(rem) if rem is not None else "—"
    svg.append(f'<text x="{cx}" y="74" text-anchor="middle" font-size="19" font-weight="600" '
               f'fill="var(--text-primary)">{e(centre_val)}</text>')
    svg.append(f'<text x="{cx}" y="89" text-anchor="middle" font-size="9" '
               f'fill="var(--text-muted)">remaining</text>')
    svg.append("</svg>")
    note = ""
    if m.get("leave_hours") is None or m.get("booked") is None:
        note = ('<div class="hours-note" style="margin-top:8px">booked and leave need the '
                'month\'s calendar, present after a brief run; the missing slices are '
                'omitted, never guessed</div>')
    return (f'<div class="stat-tile tile-donut"><div class="slabel">Your capacity · this '
            f'month</div><div style="display:flex;align-items:center;gap:20px;flex-wrap:wrap;'
            f'margin-top:4px"><div style="flex:0 0 auto">{"".join(svg)}</div>'
            f'<div style="flex:1 1 150px;min-width:0">{"".join(legend)}{note}</div>'
            f'</div></div>')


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
    # Yours, Certinia first (source of truth for Assist hours, the
    # consultant's call 20 Nov 2026): submitted MTD as the figure, the
    # daily-fresh calendar figure as the subline, each labelled.
    cm = acct.get("certinia_mine_mtd")
    if cm is None:
        cm_fig, cm_sub = ledger.get("hours"), f"calendar to {human(ledger.get('through'))}"
    else:
        gsh = acct.get("group_split_hours") or {}
        cal = (round(sum(gsh.values()), 2) if len(gsh) > 1
               else ledger.get("hours"))
        cm_fig = cm
        cm_sub = ("Certinia · calendar "
                  + (f"{fmt_h(cal)}h to {human(ledger.get('through'))}" if cal else "—"))
    if yours_date_in_header:
        yours_cell = (f'<div style="font-size:12px;font-variant-numeric:tabular-nums;'
                      f'color:var(--text-secondary)">{fmt_h(cm_fig)}</div>')
    else:
        yours_cell = (f'<div style="font-size:12px;font-variant-numeric:tabular-nums;'
                      f'color:var(--text-secondary)">{fmt_h(cm_fig)}</div>'
                      + subline % e(cm_sub))
    sub = f'<div class="acct-code">{e(acct["code"])}' + (f' · {e(acct["sub"])}' if acct.get("sub") else '') + '</div>'
    # Shared-cap accounts (a cap_group): the per-member share of the group's
    # calendar MTD under the account name, calendar attribution only
    # (23 Oct 2026, the consultant's call: SF cannot split the one Certinia
    # project).
    if acct.get("group_split"):
        parts = " / ".join(f"{c} {v:g}%" for c, v in acct["group_split"].items())
        sub += (f'<div class="acct-code" style="color:var(--text-secondary)">'
                f'{e(parts)} · calendar attribution</div>')
    risk = acct.get("markers", {}).get("Top risk", "")
    # 12 Nov 2026 (Lexie's call): the overview column carries bullet one only,
    # no "+N more" and no count. The full block stays on the account tab and
    # in the profile, where the ranking is decided.
    # 19 Nov 2026 (Lexie's calls, POC iteration): the cell trims per
    # trim_cell with a 'more' cue, and the popover carries bullet one in
    # full; the Renewal cell gets the same treatment.
    risk_first = next((l.strip() for l in str(risk or "").split("\n") if l.strip()), "")
    renewal = acct.get("markers", {}).get("Renewal", "not recorded")
    # 19 Nov 2026, Lexie's call: the renewal cell is a plain snapshot, date
    # and term only, no cue and no popover (the Step 6-G marker rule now
    # carries the same shape, so conforming markers never need hovering).
    # One silent backstop: a marker past 60 characters trims with a plain
    # ellipsis, no "more", so drift shows as a cut cell instead of turning
    # the column back into paragraphs. The full text lives in the profile
    # and on the account tab's entitlements card.
    if renewal and renewal != "not recorded":
        r_disp, r_cut = trim_cell(renewal, lo=30, hi=60)
        r_txt = e(r_disp) + (" …" if r_cut else "")
        renewal_cell = (f'<td style="font-size:12px;color:var(--text-secondary">'
                        f'{r_txt}</td>')
    else:
        renewal_cell = (f'<td style="font-size:12px;color:var(--text-secondary)'
                        f'>{e(renewal)}</td>')
    return (f'<tr><td><div class="acct-name">{e(acct["name"])}</div>{sub}</td>'
            f'<td>{badge}</td><td>{sf_cell}</td><td>{yours_cell}</td>'
            f'{renewal_cell}'
            f'{tip_cell(risk_first, "risk-cell")}</tr>')


def nonbob_overview_rows(snap):
    """Non-BoB rows in their own table: hours are Lexie's Certinia time only
    (she is the resource), shown this month and last, never against a cap."""
    today = dt.date.fromisoformat(snap["today"])
    prev_m = today.replace(day=1) - dt.timedelta(days=1)
    keys = [prev_m.strftime("%Y-%m"), today.strftime("%Y-%m")]
    rows = []
    for nb in snap.get("nonbob", []):
        if not nb.get("live", True):
            continue  # closed/dormant entries never sit in the working table
        if nb.get("hours_text"):
            hours_txt = nb["hours_text"]
        else:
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
            f'{tip_cell(nb.get("risk", ""), "risk-cell")}</tr>')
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


def billable_utilisation_tile(snap):
    """Billable Utilisation KPI (26 Oct 2026, the consultant's call): billable
    hours submitted this month over the STANDARD working hours elapsed (7.5h
    per working day, holidays excluded, completed days only), against the 80%
    target. Overtime and travel never inflate the base, and an unlogged
    in-progress day never drags it down. A different question from the
    official utilisation strip: month-to-date submitted vs the standard day,
    not Certinia's approved rolling figure."""
    b = snap.get("billable_mtd") or {}
    if not b or b.get("pct") is None:
        return stat_tile("Billable Utilisation", "—",
                         "needs the Certinia utilisation refresh")
    p, t = b["pct"], b.get("target_pct") or 80
    cls = "good" if p >= t else "warn"
    days = b.get("working_days_elapsed")
    meta = (f"{fmt_h(b['billable_hours'])} billable of {b['standard_hours']:g}h standard · "
            f"{days} working days to {human(b.get('through') or '')} · target {t:g}%")
    return stat_tile("Billable Utilisation", f"{p:g}%", meta, cls)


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
    yours_hdr = f"Yours · {e(month_label)} (Certinia"
    if shared_through:
        yours_hdr += f", to {e(shared_through)}"
    yours_hdr += ")"
    rows = "".join(overview_row(a, month_label,
                                sf_date_in_header=shared_sf_at is not None,
                                yours_date_in_header=shared_through is not None)
                   for a in snap["accounts"])
    accounts_meta = " · ".join(codes)
    # Two rows since 10 November 2026 (the official-basis rebuild): the util
    # strip full-width on its own, then the two-block tile row, capacity
    # donut card at ~2.3 flex with a narrow stacked column beside it.
    tiles = (f'{utilisation_strip(snap)}'
             f'<div class="tile-row2">{capacity_donut_card(snap)}'
             f'<div class="tile-stack">'
             f'{billable_utilisation_tile(snap)}'
             f'{stat_tile("Active accounts", str(len(codes)), accounts_meta)}'
             f'{packs_tile(snap, prev_key, prev_due)}</div></div>')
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


def v_line(label, value, note=None, total=False):
    """One breakdown line of the flipped capacity card. Blank sublines are
    omitted, never left as gaps (locked 10 November 2026)."""
    note_html = f'<span class="v-note">{e(note)}</span>' if note else ""
    cls = "v-line v-total" if total else "v-line"
    return (f'<div class="{cls}"><span class="v-l">{e(label)}{note_html}</span>'
            f'<span class="v-v">{e(value)}</span></div>')


def your_capacity_card(snap):
    """The flipped capacity card (POC_capacity-flipped, locked 10 November
    2026, official basis): remaining capacity at the large size on top, the
    month's capacity smaller beneath with the derivation as its subline;
    right, one breakdown in two labelled groups whose headers carry their
    totals. Every figure is a share of Certinia's own capacity and the
    column sums to it: elapsed client work + elapsed internal = elapsed;
    held internal + annual leave + booked + remaining = left."""
    o = snap.get("official_utilisation") or {}
    m = o.get("month") or {}
    if not m:
        return card("Your capacity", '<div class="activity-box">official month block '
                                     'missing from the snapshot; the daily pull runs '
                                     'inside the brief wrapper</div>')
    ml = m.get("month", "")
    month_name = dt.date.fromisoformat(ml + "-01").strftime("%B") if ml else ""
    excl = m.get("excluded_hours") or 0.0
    if excl > 0:
        days = excl / 7.5
        days_txt = f"{days:g} day" + ("s" if days != 1 else "")
        excl_txt = f" · {fmt_h(excl)} excluded ({days_txt})"
    else:
        excl_txt = " · nothing excluded"
    derivation = (f"{fmt_h(m.get('calendar_hours'))} calendar{excl_txt}"
                  f" · holidays and Recharge already off")
    rem = m.get("remaining")
    hero_rem = fmt_h(rem) if rem is not None else "—"
    elapsed_cap = m.get("elapsed_capacity") or 0.0
    # Approval-lag fold, applied to this card 12 November 2026 at Lexie's
    # call: the same fold the donut has carried since 11 Nov. The official
    # month block is approved-timecard only, so submitted client time lands
    # in elapsed_internal; here it moves back where it belongs, with the
    # amount named in the Client work note and the ⏳ flag below the
    # breakdown still carrying the raw lag figure. The fold is zero once the
    # timecards approve, so the card then reads the same either way.
    lag_h = (o.get("approval_lag") or {}).get("hours") or 0.0
    ebill = m.get("elapsed_billable") or 0.0
    eint = m.get("elapsed_internal")
    if lag_h:
        ebill = round(ebill + lag_h, 2)
        if eint is not None:
            eint = round(eint - lag_h, 2)
    target = o.get("target", 70)
    pct = r0(ebill / elapsed_cap * 100) if elapsed_cap else 0
    bill_note = f"billable to date · {pct}% vs target {target}%"
    if lag_h:
        bill_note += f", incl. {fmt_h(lag_h)} awaiting approval"
    fmt_opt_h = lambda x: fmt_h(x) if x is not None else "—"
    hero = (f'<div class="cap-hero"><div class="hero-n">{e(hero_rem)}</div>'
            f'<div class="hero-l">remaining capacity</div>'
            f'<div class="hero-split"></div>'
            f'<div class="hero-n2">{fmt_h(m.get("capacity"))}</div>'
            f'<div class="hero-l2">capacity for the month</div>'
            f'<div class="hero-s">{e(derivation)}</div></div>')
    bd = (f'<div class="cap-bd">'
          f'<div class="grp-h">Elapsed · {fmt_h(elapsed_cap)}</div>'
          f'{v_line("Client work", fmt_h(ebill), note=bill_note)}'
          f'{v_line("Internal & admin", fmt_opt_h(eint))}'
          f'<div class="grp-h" style="margin-top:14px">Left · {fmt_h(m.get("left_hours"))}</div>'
          f'{v_line("Held internal", fmt_opt_h(m.get("hold_hours")), note=m.get("hold_basis"))}'
          f'{v_line("Annual leave", fmt_opt_h(m.get("leave_hours")))}'
          f'{v_line("Client work booked", fmt_opt_h(m.get("booked")), note="diary sessions, EAC and non-BoB included")}'
          f'{v_line("Remaining", hero_rem, note="for client work", total=True)}'
          f'</div>')
    body = f'<div class="cap-lr">{hero}{bd}</div>' + approval_flag_html(o)
    if m.get("leave_hours") is None or m.get("booked") is None:
        body += ('<div class="hours-note" style="margin-top:10px">booked and leave need the '
                 'month\'s calendar, present after a brief run; their rows read blank rather '
                 'than guessed, and remaining reads blank with them.</div>')
    return card(f"Your capacity · {month_name}", body)


def account_capacity_table(snap, month_label, prev_label):
    """Account capacity on the Capacity tab: Streams | Hours · month |
    Prev · month | Projected at month end, one row per account (ABC at pool
    level; the instance rows live on the ABC tab)."""
    rows = []
    for a in snap["accounts"]:
        streams, _ = streams_cell(a)
        # Shared-cap accounts (a cap_group): the per-member calendar split
        # under the code, the same line as the portfolio overview, so the
        # capacity tab answers who used the shared package (the consultant's
        # call, 20 Nov 2026).
        sub = (f'<div class="acct-code">{e(a["code"])}'
               + (f' · {e(a["sub"])}' if a.get("sub") else '') + '</div>')
        if a.get("group_split"):
            parts = " / ".join(f"{c} {v:g}%" for c, v in a["group_split"].items())
            sub += (f'<div class="acct-code" style="color:var(--text-secondary)">'
                    f'{e(parts)} · calendar attribution</div>')
        rows.append(
            f'<tr><td><div class="acct-name">{e(a["name"])}</div>'
            f'{sub}</td>'
            f'<td>{streams}</td>'
            f'<td>{sf_month_cell(a)}</td>'
            f'<td>{yours_cell_sources(a)}</td>'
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
        months = nb.get("util_months", {})
        today = dt.date.fromisoformat(snap["today"])
        cur_h = months.get(today.strftime("%Y-%m"))
        hours_txt = (nb.get("hours_text")
                     or f"{month_label} to date {fmt_h(cur_h) if cur_h is not None else '—'}")
        status = ("Live engagement" if nb.get("current_work_badge") == "live"
                  else "Wrapped up" if nb.get("current_work_badge") else "—")
        status_cls = "nb-hours" if status == "Live engagement" else "nb-hours ghost"
        nb_rows.append(
            f'<tr><td><div class="acct-name">{e(nb["name"])}</div>'
            f'<div class="acct-code">{e(nb["code"])}</div></td>'
            f'<td><span class="nb-hours-strong">{e(hours_txt)}</span></td>'
            f'<td><span class="{status_cls}">{e(status)}</span></td>'
            f'<td><span class="nb-hours">{e(nb.get("start_cell") or "—")}</span></td></tr>')
    outside = ""
    if nb_rows:
        # Section divider added 12 Oct 2026 at Lexie's call: the small label
        # alone did not read as a section break, so the outside-the-book block
        # now carries the same border the tables use.
        outside = (f'<div class="block-label" style="border-top:2px solid var(--gridline);'
                   f'margin-top:10px">Billable work outside the book · no package cap, '
                   f'the cap is the project owner\'s · figures are Lexie\'s own Certinia time</div>'
                   f'<table class="port-table"><thead><tr><th>Engagement</th>'
                   f'<th style="width:220px">Your time</th>'
                   f'<th style="width:140px">Status</th>'
                   f'<th style="width:170px">Start</th>'
                   f'</tr></thead><tbody>{"".join(nb_rows)}</tbody></table>')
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
    """The EAC tab (rebuilt 20 Nov 2026 at the consultant's call): one live
    engagement card carrying coverage, billing, Certinia hours, the board
    card, the objective and a How-it's-going section sourced from the board
    and Slack; the completed engagements as expandable one-line entries
    (client, coverage, dates, hours; the summary unfolds), so the history
    takes a line each until opened."""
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
            f'{e(eac.get("note", ""))}</strong></div>') if eac.get("note") else ""

    board_open = [c for c in (snap.get("asana") or {}).values()
                  if c.get("board") == (eac.get("asana_label") or "")
                  and not c.get("completed")]
    active = eac.get("active") or []

    def board_html(eng):
        matched = [b for b in board_open
                   if eng["title"].lower() in b["name"].lower()]
        if not matched:
            return ""
        rows = []
        for b in matched:
            when = (f"📅 due {human(b.get('due'))}" if b.get("due")
                    else (b.get("section") or ""))
            rows.append(f'<div class="task-item"><span class="task-icon">→</span>'
                        f'<div><div class="task-text">{e(b["name"])}</div>'
                        f'<div class="task-when">{e(when)}</div></div></div>')
        return ('<div style="margin-top:10px"><div style="font-size:11px;font-weight:600;'
                'text-transform:uppercase;letter-spacing:0.5px;color:var(--text-muted);'
                'margin-bottom:6px">Board</div>' + "".join(rows) + '</div>')

    def block(label, text, points=None):
        if not text:
            return ""
        pts = ""
        for pt in (points or []):
            pts += (f'<div class="task-item"><span class="task-icon">💬</span>'
                    f'<div><div class="task-text">{e(pt.get("text", ""))}</div>'
                    f'<div class="task-when"><a href="{e(pt.get("link", ""))}" '
                    f'style="color:var(--blue)">open in Slack ↗</a></div></div></div>')
        return (f'<div style="margin-top:10px"><div style="font-size:11px;font-weight:600;'
                f'text-transform:uppercase;letter-spacing:0.5px;color:var(--text-muted);'
                f'margin-bottom:6px">{e(label)}</div>'
                f'<div style="font-size:12px;color:var(--text-secondary);line-height:1.6">'
                f'{e(text)}</div>{pts}</div>')

    cards = []
    if active:
        cards.append('<div style="font-size:11px;font-weight:600;text-transform:uppercase;'
                     'letter-spacing:0.5px;color:var(--text-muted);margin:16px 0 4px">'
                     'Ongoing engagements</div>')
    for c in active:
        rows_l = [frow("Coverage", c.get("coverage") or ""),
                  frow("Billing", ", ".join(c.get("util_matches") or []) or "—")]
        rows_r = [frow("Hours (Certinia)",
                       fmt_h(c["logged_hours"])
                       if c.get("logged_hours") is not None else "—")]
        if c.get("ticket"):
            rows_r.append(frow("Ticket",
                               f'<a href="{e(c["ticket"])}" style="color:var(--blue);'
                               f'text-decoration:none">{e(c["ticket"].rsplit("/", 1)[-1])} ↗</a>',
                               raw=True))
        cards.append(card(c["title"],
                          f'<div class="two-col"><div>{"".join(rows_l)}</div>'
                          f'<div>{"".join(rows_r)}</div></div>'
                          + board_html(c)
                          + block("Objective", c.get("objective"))
                          + block("How it's going", c.get("status"),
                                  c.get("status_points")),
                          extra_head=open_profile_btn(c.get("profile_path"))))
    others = [b for b in board_open
              if not any(c["title"].lower() in b["name"].lower() for c in active)]
    if others:
        rows = "".join(
            f'<div class="task-item"><span class="task-icon">→</span>'
            f'<div><div class="task-text">{e(b["name"])}</div>'
            f'<div class="task-when">{e(b.get("section") or "")}</div></div></div>'
            for b in others)
        cards.append(card("Board · other open cards", rows))

    closed_html = ""
    if eac.get("closed"):
        items = []
        for c in eac["closed"]:
            dates = " · ".join(x for x in (human(c.get("start")),
                                           human(c.get("end"))) if x) or "dates not recorded"
            one = f"{c.get('client', '')} · {c.get('coverage', '')}"
            meta = f"{dates} · {c.get('hours', '—')}"
            items.append(
                f'<details style="margin:6px 0;border:1px solid var(--gridline);'
                f'border-radius:6px;padding:8px 12px;background:var(--surface-2)">'
                f'<summary style="cursor:pointer;font-size:13px;font-weight:600">'
                f'{e(one)}<span style="font-size:11px;color:var(--text-muted);'
                f'font-weight:400"> · {e(meta)}</span></summary>'
                f'<div style="font-size:12px;color:var(--text-secondary);'
                f'padding:8px 4px 2px;line-height:1.6">{e(c.get("summary", ""))}</div>'
                + (f'<div style="font-size:11px;padding:6px 4px 2px">Ticket: '
                   f'<a href="{e(c["ticket"])}" style="color:var(--blue);'
                   f'text-decoration:none">{e(c["ticket"].rsplit("/", 1)[-1])} ↗</a></div>'
                   if c.get("ticket") else "")
                + '</details>')
        closed_html = ('<div style="font-size:11px;font-weight:600;text-transform:uppercase;'
                       'letter-spacing:0.5px;color:var(--text-muted);margin:16px 0 4px">'
                       'Completed engagements · click to expand</div>' + "".join(items))

    placeholder = ""
    if not active:
        placeholder = ('<div style="padding:10px 14px;background:var(--surface-2);border:1px solid '
                       'var(--gridline);border-radius:6px;font-size:12px;color:var(--text-muted)">'
                       '<strong style="color:var(--text-secondary)">When a new EAC engagement is '
                       'active, it will appear here with:</strong> engagement status · sessions '
                       'scheduled/remaining · customer contact · open pre/post-session actions · '
                       'deliverables (Z2 ticket, follow-up email) · hours logged. No health rating, '
                       'no package cap, no monthly pack.</div>')
    return (f'<div id="eac" class="tab-panel">{header}{note}{"".join(cards)}'
            f'{closed_html}{placeholder}</div>')


def nonbob_tab(snap):
    cards = []
    intro = ('<div style="padding:10px 14px;margin-bottom:12px;font-size:12px;'
             'color:var(--text-muted);border-bottom:1px solid var(--gridline)">'
             'Accounts where you are an Assist resource but do not own the account. Hours count '
             'toward your 37.5h week and your billable % but not against your BoB cap.</div>')
    for nb in snap.get("nonbob", []):
        if not nb.get("live", True):
            continue  # closed entries render in the closed section below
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
        # Hours: a per-entry total override when the engagement wants
        # to-date rather than recent weeks; Customer / Account owner render
        # only when the engagement has them (internal programs have neither);
        # Decision makers is the internal-program equivalent.
        rows_l = [frow("Type", nb["type"])]
        if nb.get("billing"):
            rows_l.append(frow("Billing", nb["billing"]))
        rows_l.append(frow("Hours (Certinia)", nb.get("hours_text") or cert_txt, strong=True))
        rows_r = []
        if nb.get("customer"):
            rows_r.append(frow("Customer", nb["customer"]))
        if nb.get("start_date"):
            rows_l.insert(0, frow("Project start", nb["start_date"]))
        if nb.get("account_owner"):
            rows_r.append(frow("Account team", nb["account_owner"]))
        if nb.get("decision_makers"):
            rows_r.append(frow("Decision makers", nb["decision_makers"]))
        if not rows_r:
            rows_r = [frow("Customer", "—"), frow("Account owner", "—")]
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
    # Closed non-BoBs: involvement ended, profile kept. One muted row each,
    # after the live cards, so the tab shows current work and the closed list
    # stays reachable without competing with it.
    closed_rows = []
    for c in snap.get("nonbob_closed", []):
        closed_rows.append(
            f'<div style="padding:10px 14px;background:var(--surface-2);border:1px solid '
            f'var(--gridline);border-radius:6px;font-size:12px;color:var(--text-muted);'
            f'margin-top:8px"><div style="display:flex;justify-content:space-between;'
            f'align-items:center;gap:10px"><div><strong style="color:var(--text-secondary);'
            f'font-size:13px">{e(c["title"])}</strong>'
            f' <span style="white-space:nowrap">· {e(c.get("sub", ""))}</span></div>'
            f'{open_profile_btn(c.get("profile_path"))}</div>'
            f'<div style="margin-top:4px;line-height:1.5">{e(c.get("outcome", ""))}</div></div>')
    closed_html = ""
    if closed_rows:
        closed_html = (f'<div class="block-label" style="border-top:2px solid var(--gridline);'
                       f'margin-top:14px">Closed · involvement ended, profiles kept</div>'
                       + "".join(closed_rows))
    return (f'<div id="nonbob" class="tab-panel">{intro}{"".join(cards)}'
            f'{closed_html}</div>')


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
  // Pipeline card's notebook tabs (10 Nov 2026): switch panes inside the
  // card, never the page tab. Scoped to the card the button sits in.
  document.querySelectorAll(".ptab").forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      var wrap = btn.closest(".scard");
      wrap.querySelectorAll(".ptab").forEach(function (b) {{ b.classList.remove("on"); }});
      wrap.querySelectorAll(".tabpane").forEach(function (p) {{ p.style.display = "none"; }});
      btn.classList.add("on");
      wrap.querySelector('.tabpane[data-pane="' + btn.dataset.pkey + '"]').style.display = "";
    }});
  }});
</script>
<script>
  // Top risk cell popovers (19 Nov 2026, Lexie's calls from the POC
  // iteration, POC_top_risk_cells.html): the popover shows the cell's full
  // text as bullet lines, follows the cursor, and is script-built and
  // body-anchored so the scard container cannot clip it. Each cell's title
  // attribute moves to data-tip at load so no native tooltip double-fires.
  // The cursor stays a normal arrow: no help cursor anywhere. The tip splits
  // on newlines and on semicolons that sit OUTSIDE brackets (paren-aware,
  // off the ZIP cell: splitting inside a parenthetical list left unbalanced
  // brackets and fragments that read as nothing), so a long single bullet
  // breaks into readable bullet lines only where the semicolon genuinely
  // separates clauses. Each line's first letter is capitalised, because a
  // semicolon fragment is mid-sentence in the source and the popover lines
  // read as standalone bullets. The renewal cell carries no popover: it is
  // date and term only, per Lexie's call.
  (function(){{
    var tip = null;
    function splitTop(line){{
      var out = [], cur = '', depth = 0;
      for (var i = 0; i < line.length; i++){{
        var c = line[i];
        if (c === '(') depth++;
        else if (c === ')') depth = Math.max(0, depth - 1);
        if (c === ';' && depth === 0) {{ out.push(cur); cur = ''; continue; }}
        cur += c;
      }}
      out.push(cur);
      return out;
    }}
    function show(cell, ev){{
      hide();
      tip = document.createElement('div');
      tip.className = 'risk-pop';
      var lines = [];
      cell.getAttribute('data-tip').split('\\n').forEach(function(line){{
        splitTop(line).forEach(function(frag){{
          frag = frag.trim();
          if(frag) lines.push(frag.charAt(0).toUpperCase() + frag.slice(1));
        }});
      }});
      lines.forEach(function(l){{
        var d = document.createElement('div');
        d.className = 'risk-pop-line';
        d.textContent = l;
        tip.appendChild(d);
      }});
      document.body.appendChild(tip);
      move(ev);
    }}
    function move(ev){{
      if(!tip) return;
      var w = tip.offsetWidth, h = tip.offsetHeight;
      var x = Math.min(ev.clientX + 14, window.innerWidth - w - 12);
      var y = (ev.clientY + 20 + h > window.innerHeight) ? ev.clientY - h - 12 : ev.clientY + 20;
      tip.style.left = x + 'px'; tip.style.top = y + 'px';
    }}
    function hide(){{ if(tip){{ tip.remove(); tip = null; }} }}
    document.querySelectorAll('td.risk-cell[title]').forEach(function(td){{
      td.setAttribute('data-tip', td.getAttribute('title'));
      td.removeAttribute('title');
      td.addEventListener('mouseenter', function(ev){{ show(td, ev); }});
      td.addEventListener('mousemove', move);
      td.addEventListener('mouseleave', hide);
    }});
  }})();
</script>
</body>
</html>
"""
    Path(args.out).write_text(doc, encoding="utf-8")
    print(f"dashboard written: {args.out}")


if __name__ == "__main__":
    main()
