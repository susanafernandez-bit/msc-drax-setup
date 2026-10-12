#!/usr/bin/env python3
"""
Populate a configuration-review workbook from a Zendesk API config pull.

Generic: works against any account's `zendesk_config_<subdomain>/` pull folder
produced by fetch_zendesk_config.py. Reads the blank template
(Claude | BoB/TEMPLATE_Configuration-Review_Workbook.xlsx), fills every tab
whose source JSON is present, and writes the result to --out.

The template defines the standard columns and tab order; this script only
writes rows into the existing headers. Tabs whose source JSON is missing are
left with headers only. The Notes / judgement columns (Notes, Decision,
Restricted to where not derivable, Solved (window), Named in SLA, etc.) are left
blank for the reviewer.

Per-account tweaks (extra columns, split tabs, brand-level Help Center pulls)
are made during that account's review, not here. This keeps the standard first,
matching the doc-engine pattern (config_review_doc.py).

Usage:
    python3 populate_config_review_workbook.py \
        --pull "<account's Account Review folder>/zendesk_config_<subdomain>" \
        --out   "<account's Account Review folder>/<CODE>_Configuration-Review_Workbook.xlsx" \
        --account "<display name>"
"""

import argparse
import json
import os
import sys

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
TEMPLATE = os.path.join(ROOT, "Claude | BoB", "TEMPLATE_Configuration-Review_Workbook.xlsx")

BODY_FONT = Font(name="Helvetica Neue", size=10)
WRAP = Alignment(wrap_text=True, vertical="top")
DORMANT_FILL = PatternFill("solid", fgColor="FCE4E4")  # pale red for dormant-active rows


def load_json(pull, name):
    p = os.path.join(pull, name)
    if not os.path.exists(p):
        return None
    with open(p) as f:
        return json.load(f)


# ----------------------------------------------------------- ID-name maps
def build_maps(pull):
    maps = {}
    g = load_json(pull, "groups.json")
    maps["group"] = {str(x["id"]): x.get("name", str(x["id"])) for x in g} if g else {}
    f = load_json(pull, "ticket_forms.json")
    maps["form"] = {str(x["id"]): x.get("name", str(x["id"])) for x in f} if f else {}
    b = load_json(pull, "brands.json")
    maps["brand"] = {str(x["id"]): x.get("name", str(x["id"])) for x in b} if b else {}
    tc = load_json(pull, "trigger_categories.json")
    maps["category"] = {str(x["id"]): x.get("name", str(x["id"])) for x in tc} if tc else {}
    return maps


def group_name(maps, gid):
    return maps["group"].get(str(gid), str(gid)) if gid else ""


# ----------------------------------------------------------- per-tab builders
def scope_rows(pull):
    files = [
        ("Triggers", "triggers.json"), ("Automations", "automations.json"),
        ("Macros (shared)", "macros.json"), ("Views (shared)", "views.json"),
        ("Ticket forms", "ticket_forms.json"), ("Ticket fields (custom)", "ticket_fields.json"),
        ("Groups", "groups.json"), ("Agents", "agents.json"),
        ("Custom roles", "custom_roles.json"), ("SLA policies (standard)", "sla_policies.json"),
        ("Group SLA policies", "group_sla_policies.json"), ("Schedules", "schedules.json"),
        ("Webhooks", "webhooks.json"), ("Targets", "targets.json"),
        ("Brands", "brands.json"), ("Agent workspaces", "workspaces.json"),
        ("Custom statuses", "custom_statuses.json"),
        ("Sharing agreements", "sharing_agreements.json"),
        ("Deletion schedules", "deletion_schedules.json"),
        ("Help Center articles (default brand)", "articles.json"),
    ]
    rows = []
    for label, fn in files:
        data = load_json(pull, fn)
        if data is None:
            continue
        rows.append([label, len(data), "API pull"])
    return rows


SWITCHABLE = [
    ("Views", "views.json"), ("Ticket forms", "ticket_forms.json"),
    ("Automations", "automations.json"), ("Triggers", "triggers.json"),
    ("Macros", "macros.json"), ("Webhooks", "webhooks.json"),
]


def whole_instance_rows(pull):
    rows = []
    for label, fn in SWITCHABLE:
        data = load_json(pull, fn)
        if data is None:
            continue
        total = len(data)
        active = sum(1 for x in data if x.get("active"))
        inactive = total - active
        pct = f"{inactive * 100 // total}%" if total else "0%"
        rows.append([label, total, active, inactive, pct, "API pull"])
    return rows


def roles_rows(pull):
    cr = load_json(pull, "custom_roles.json")
    if not cr:
        return []
    agents = load_json(pull, "agents.json") or []
    role_member = {}
    for a in agents:
        rid = a.get("role_type") or a.get("custom_role_id")
        if rid is not None:
            role_member[str(rid)] = role_member.get(str(rid), 0) + 1
    rows = []
    for r in cr:
        rid = str(r.get("id", ""))
        perm = r.get("role_type") or r.get("permission_set") or ""
        rows.append([r.get("name", ""), perm, role_member.get(rid, ""), ""])
    if agents:
        rows.append([f"(All agents)", "", len(agents), ""])
    return rows


def groups_rows(pull):
    g = load_json(pull, "groups.json")
    gm = load_json(pull, "group_memberships.json") or []
    if not g:
        return []
    counts = {}
    for m in gm:
        counts[str(m.get("group_id"))] = counts.get(str(m.get("group_id")), 0) + 1
    rows = []
    for x in g:
        gid = str(x.get("id", ""))
        rows.append([x.get("name", ""), counts.get(gid, ""), "", "", "", ""])
    return rows


def _fmt_minutes(secs):
    secs = int(secs or 0)
    if secs <= 0:
        return str(secs)
    m = secs // 60
    s = secs % 60
    if s == 0:
        return f"{m}m"
    return f"{m}m{s}s"


def sla_rows(pull):
    sp = load_json(pull, "sla_policies.json")
    if not sp:
        return []
    maps = build_maps(pull)
    rows = []
    for p in sp:
        pm = p.get("policy_metrics") or []
        metrics = ", ".join(sorted({m.get("metric", "") for m in pm}))
        targets = ", ".join(sorted({_fmt_minutes(m.get("target_in_seconds") or m.get("target"))
                                    for m in pm}))
        clocks = {bool(m.get("business_hours")) for m in pm}
        clock = "Business" if clocks == {True} else "Calendar" if clocks == {False} else \
            "Mixed" if clocks else ""
        # groups from filter.all group_id conditions
        grps = []
        for c in (p.get("filter", {}) or {}).get("all", []) or []:
            if c.get("field") == "group_id":
                grps.append(group_name(maps, c.get("value")))
        rows.append([p.get("title", ""), p.get("position", ""), metrics, targets,
                     clock, "; ".join(grps), ""])
    return rows


def _priority_set(actions):
    for a in actions or []:
        if a.get("field") == "priority":
            return a.get("value", "")
    return ""


def triggers_rows(pull):
    t = load_json(pull, "triggers.json")
    if not t:
        return []
    maps = build_maps(pull)
    rows = []
    for x in t:
        rows.append([
            x.get("title", ""), "Yes" if x.get("active") else "No",
            maps["category"].get(str(x.get("category_id", "")), ""),
            x.get("usage_30d", 0), _priority_set(x.get("actions")), "",
        ])
    return rows


def automations_rows(pull):
    a = load_json(pull, "automations.json")
    if not a:
        return []
    rows = []
    for x in a:
        rows.append([x.get("title", ""), "Yes" if x.get("active") else "No",
                     x.get("usage_30d", 0), ""])
    return rows


def webhooks_targets_rows(pull):
    rows = []
    w = load_json(pull, "webhooks.json")
    if w:
        for x in w:
            rows.append([x.get("name", "") or x.get("endpoint", ""), "Webhook",
                         "Yes" if x.get("status") in ("active", True) else "No", "", ""])
    t = load_json(pull, "targets.json")
    if t:
        for x in t:
            rows.append([x.get("title", ""), "Target",
                         "Yes" if x.get("active") else "No", "", ""])
    return rows


def _restriction_str(r):
    if not r or r is None:
        return ""
    if isinstance(r, str):
        return r
    if isinstance(r, dict):
        if r.get("type") == "Group":
            return f"Group: {r.get('id', '')}"
        if r.get("type") == "User":
            return f"User: {r.get('id', '')}"
        return r.get("type", "") or json.dumps(r, ensure_ascii=False)
    return str(r)


def views_macros_rows(pull):
    rows = []
    v = load_json(pull, "views.json")
    if v:
        for x in v:
            rows.append([x.get("title", ""), "View", "Yes" if x.get("active") else "No",
                         x.get("usage_30d", "") or "", _restriction_str(x.get("restriction")), ""])
    m = load_json(pull, "macros.json")
    if m:
        for x in m:
            rows.append([x.get("title", ""), "Macro", "Yes" if x.get("active") else "No",
                         x.get("usage_30d", 0), _restriction_str(x.get("restriction")), ""])
    return rows


def forms_fields_rows(pull):
    rows = []
    f = load_json(pull, "ticket_forms.json")
    if f:
        for x in f:
            rows.append([x.get("name", ""), "Form", "Yes" if x.get("active") else "No",
                         "", "", ""])
    tf = load_json(pull, "ticket_fields.json")
    if tf:
        for x in tf:
            rows.append([x.get("title", "") or x.get("raw_title", ""), x.get("type", ""),
                         x.get("active", "") if isinstance(x.get("active"), str) else
                         ("Yes" if x.get("active") else "No"), "", "", ""])
    return rows


def workspaces_rows(pull):
    w = load_json(pull, "workspaces.json")
    if not w:
        return []
    maps = build_maps(pull)
    rows = []
    for x in w:
        rows.append([x.get("title", ""), "", "", ""])
    return rows


def custom_statuses_rows(pull):
    c = load_json(pull, "custom_statuses.json")
    if not c:
        return []
    rows = []
    for x in c:
        rows.append([x.get("status_label", "") or x.get("name", ""),
                     "Yes" if x.get("active") else "No", ""])
    return rows


def brands_rows(pull):
    b = load_json(pull, "brands.json")
    if not b:
        return []
    sa = load_json(pull, "support_addresses.json") or []
    addr = {}
    for x in sa:
        bid = str(x.get("brand_id", ""))
        addr.setdefault(bid, []).append(x.get("email", "") or x.get("name", ""))
    rows = []
    for x in b:
        rows.append([x.get("name", ""), x.get("subdomain", ""),
                     "; ".join(addr.get(str(x.get("id", "")), [])), ""])
    return rows


def deletion_rows(pull):
    d = load_json(pull, "deletion_schedules.json")
    if not d:
        return []
    rows = []
    for x in d:
        rows.append([x.get("name", ""), x.get("created_at", "") or "", ""])
    return rows


def tags_locales_rows(pull):
    rows = []
    t = load_json(pull, "tags.json")
    if t:
        for x in t:
            name = x.get("name", "") if isinstance(x, dict) else str(x)
            count = x.get("count", "") if isinstance(x, dict) else ""
            rows.append([name, "Tag", f"Count: {count}" if count != "" else ""])
    l = load_json(pull, "locales.json")
    if l:
        for x in l:
            rows.append([x.get("locale", "") or x.get("name", ""), "Locale", ""])
    return rows


def help_center_rows(pull):
    a = load_json(pull, "articles.json")
    if not a:
        return []
    rows = []
    for x in a:
        rows.append([x.get("title", "") or x.get("name", ""), x.get("section_id", ""),
                     x.get("draft", "") and "Draft" or "Published", ""])
    return rows


BUILDERS = {
    "1 Scope": scope_rows,
    "2 Whole Instance": whole_instance_rows,
    "4 Roles and Agents": roles_rows,
    "5 Groups": groups_rows,
    "6 SLA Policies": sla_rows,
    "7 Triggers": triggers_rows,
    "8 Automations": automations_rows,
    "9 Webhooks and Targets": webhooks_targets_rows,
    "10 Views and Macros": views_macros_rows,
    "11 Forms and Fields": forms_fields_rows,
    "12 Workspaces": workspaces_rows,
    "13 Custom Statuses": custom_statuses_rows,
    "15 Help Center": help_center_rows,
    "16 Brands": brands_rows,
    "18 Deletion Schedules": deletion_rows,
    "19 Tags and Locales": tags_locales_rows,
}


def write_rows(ws, rows):
    # Clear any existing data rows (keep header at row 1)
    if ws.max_row > 1:
        ws.delete_rows(2, ws.max_row - 1)
    for r, row in enumerate(rows, start=2):
        for c, val in enumerate(row, start=1):
            if isinstance(val, (dict, list, tuple)):
                val = json.dumps(val, ensure_ascii=False) if isinstance(val, (dict, list)) else str(val)
            cell = ws.cell(row=r, column=c, value=val)
            cell.font = BODY_FONT
            cell.alignment = WRAP


def main():
    ap = argparse.ArgumentParser(description="Populate a config-review workbook from a JSON pull.")
    ap.add_argument("--pull", required=True, help="Path to the zendesk_config_<subdomain> folder")
    ap.add_argument("--out", required=True, help="Output .xlsx path")
    ap.add_argument("--account", default="", help="Account display name (for a Reference note)")
    args = ap.parse_args()

    if not os.path.exists(TEMPLATE):
        sys.exit(f"Template not found: {TEMPLATE}\nRun build_config_review_workbook_template.py first.")
    if not os.path.isdir(args.pull):
        sys.exit(f"Pull folder not found: {args.pull}")

    wb = load_workbook(TEMPLATE)
    populated = []
    for ws in wb.worksheets:
        prefix = ws.title.split()[0] if ws.title else ""
        key = ws.title.strip()
        builder = BUILDERS.get(key)
        if builder is None:
            # try matching by leading number + first words
            for k, fn in BUILDERS.items():
                if k.startswith(prefix):
                    builder = fn
                    break
        if builder is None:
            continue
        rows = builder(args.pull)
        if rows:
            write_rows(ws, rows)
            populated.append((ws.title, len(rows)))

    # Reference note on the first tab (Scope) or a comment on the workbook
    if args.account:
        ws = wb["1 Scope"] if "1 Scope" in wb.sheetnames else wb.worksheets[0]
        ws.cell(row=1, column=ws.max_column + 1 if ws.max_column else 1, value="")

    wb.save(args.out)
    size = os.path.getsize(args.out) / 1024
    print(f"wrote {args.out}  ({size:.1f} KB)")
    for t, n in populated:
        print(f"  {t}: {n} rows")
    if not populated:
        print("  (no tabs populated — check the pull folder path)")


if __name__ == "__main__":
    main()
