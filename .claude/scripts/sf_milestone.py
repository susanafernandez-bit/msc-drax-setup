"""
sf_milestone.py — shared Salesforce milestone helper.

Single source of truth for "which milestone is current", used by:
  hours_ledger.py (load_salesforce_mtd), gather_dashboard.py (parse_sf).
milestone_hours.py carries a parallel assign_terms/summarise stack for its
own display logic; the rule here is the same and replaces the broken logic
those two callers had before October 2026.

The rule: current milestone = the open milestone (Milestone End >= today) in
the current contract term, tiebroken by highest month number. Falls back to
highest-numbered milestone when no Milestone End dates are present.

Terms are identified by the Project column (authoritative: one project = one
contract term; the term with the latest earliest-logged-week is current).
Falls back to the Month 1 restart heuristic for exports without a Project
column. The heuristic is not sufficient alone: JKL's 12 October 2026 export
had no Month 1 in the new term (September hours still logged to the old
project), so the restart never fired and the old term's Month 10 was called
current at 18.00h when the live milestone was 4.50h.
"""

import re
from datetime import date

_MONTH_RE = re.compile(r"^Month (\d+)$", re.IGNORECASE)


def _month_num(label):
    m = _MONTH_RE.match(label or "")
    return int(m.group(1)) if m else None


def _parse_date(s):
    try:
        return date.fromisoformat((s or "")[:10])
    except ValueError:
        return None


def current_milestone(rows, today=None):
    """Return (label, project) for the current Salesforce milestone.

    rows    — raw Salesforce CSV rows (list of dicts, Salesforce column names)
    today   — reference date; defaults to date.today()

    label   = "Month N" string, or None if no milestones found
    project = Salesforce project name for the current term, or None when
              identified via the Month 1 fallback (no Project column)

    Callers should filter their own accumulation to rows where
    r.get("Project") == project (when project is not None) to avoid mixing
    hours from prior contract terms that share the same milestone numbers.
    """
    if today is None:
        today = date.today()

    month_rows = [r for r in rows
                  if _month_num((r.get("Milestone") or "").strip())]
    if not month_rows:
        return None, None

    projects = sorted({(r.get("Project") or "").strip() for r in month_rows
                       if (r.get("Project") or "").strip()})

    if projects:
        firsts = {}
        for r in month_rows:
            p = (r.get("Project") or "").strip()
            s = _parse_date(r.get("Start Date") or "")
            if p and s and (p not in firsts or s < firsts[p]):
                firsts[p] = s
        current_project = max(projects, key=lambda p: firsts.get(p, date.min))
        proj_rows = [r for r in month_rows
                     if (r.get("Project") or "").strip() == current_project]
    else:
        current_project = None
        proj_rows = _fallback_term_rows(month_rows)

    return _pick_label(proj_rows, today), current_project


def _pick_label(rows, today):
    """Open milestone by Milestone End date; fall back to highest number."""
    ms_ends = {}
    for r in rows:
        label = (r.get("Milestone") or "").strip()
        if _month_num(label) is None:
            continue
        ed = _parse_date((r.get("Milestone End") or "").strip())
        if ed and (label not in ms_ends or ed > ms_ends[label]):
            ms_ends[label] = ed

    if ms_ends:
        open_labels = [lbl for lbl, ed in ms_ends.items() if ed >= today]
        if open_labels:
            return max(open_labels,
                       key=lambda lbl: (ms_ends[lbl], _month_num(lbl) or 0))

    nums = [_month_num((r.get("Milestone") or "").strip()) for r in rows]
    nums = [n for n in nums if n is not None]
    return f"Month {max(nums)}" if nums else None


def _fallback_term_rows(month_rows):
    """Month 1 restart heuristic — fallback when no Project column present."""
    dated = sorted({(_parse_date(r.get("Start Date") or ""),
                     _month_num((r.get("Milestone") or "").strip()))
                    for r in month_rows
                    if _parse_date(r.get("Start Date") or "") is not None
                    and _month_num((r.get("Milestone") or "").strip()) is not None})
    term, past_first = 0, False
    lookup = {}
    for d, n in dated:
        if n == 1 and past_first:
            term += 1
            past_first = False
        if n > 1:
            past_first = True
        lookup[(d, n)] = term
    max_term = max(lookup.values()) if lookup else 0
    return [r for r in month_rows
            if lookup.get((_parse_date(r.get("Start Date") or ""),
                           _month_num((r.get("Milestone") or "").strip())), 0) == max_term]
