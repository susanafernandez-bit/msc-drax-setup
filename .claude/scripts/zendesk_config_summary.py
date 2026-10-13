#!/usr/bin/env python3
"""
Summarise a Zendesk configuration pull.

Reads the JSON files produced by fetch_zendesk_config.py and prints compact
summaries instead of raw records, so an account review can be worked without
whole config files landing in the conversation.

Built: 24 August 2026
Reason: Stage B1 and Stage C of the Zip account review. Zip has 1,419 triggers,
        3,168 macros and 1,646 ticket fields. Reading those files directly is
        the single largest cost in the review, and almost all of it is waste:
        the analysis needs a line per rule, not the full record.

Five modes:
    --counts        Every object type with a record count and, where the object
                    has an active flag, the active/inactive split. This is the
                    mode that answers "how many are there really". It also prints
                    the figure the Admin Centre shows for macros, views and ticket
                    fields, which is lower than the API total and is the one to
                    quote to a customer. See cmd_counts_ui_note.
    --summarise     One compact line per record. Triggers and both SLA types
                    have purpose-built renderers; other types fall back to a
                    generic one.
    --reconcile     Compare a Chrome extension export CSV against the pull by
                    record ID, and report what each source can and cannot see.
    --sla-audit     Three checks ACROSS SLA policies that the Zendesk interface
                    does not surface: unreachable policies, duplicate filters and
                    groups covered by no policy.
    --sla-consistency
                    One verdict per policy, reading INSIDE each one: priority
                    gaps, a metric running on two clocks, no customer-facing
                    target, exclusion-only filters, dead references.

Usage:
    python3 zendesk_config_summary.py <pull_dir> --counts
    python3 zendesk_config_summary.py <pull_dir> --summarise triggers
    python3 zendesk_config_summary.py <pull_dir> --summarise triggers --detail
    python3 zendesk_config_summary.py <pull_dir> --summarise triggers --inactive
    python3 zendesk_config_summary.py <pull_dir> --summarise triggers --category "Initial category"
    python3 zendesk_config_summary.py <pull_dir> --summarise triggers --grep "ticket_form_id"
    python3 zendesk_config_summary.py <pull_dir> --summarise sla_policies --detail
    python3 zendesk_config_summary.py <pull_dir> --reconcile triggers <export.csv>
    python3 zendesk_config_summary.py <pull_dir> --sla-audit sla_policies
    python3 zendesk_config_summary.py <pull_dir> --sla-audit group_sla_policies
    python3 zendesk_config_summary.py <pull_dir> --sla-consistency sla_policies

Why --sla-audit exists:
    SLA policies evaluate in position order and the FIRST match wins. Nothing in
    the Zendesk admin interface shows that, so a policy can be present, correct
    and completely unreachable because a broader one sits above it. On Zip, two
    of 32 policies were unreachable and neither was visible on screen.

Names inside filters:
    Filters store IDs, not names, so 'group_id is 22999735' is unactionable on
    its own. --summarise and --sla-audit resolve group, brand, form and custom
    field dropdown IDs to names from the same pull, and print (UNRESOLVED) where
    an ID has no match, which is itself worth seeing: it means the filter points
    at something that no longer exists.

Why the active/inactive split matters, and the reason --counts exists:
    The Chrome extension export is ACTIVE ONLY. It says so nowhere. On Zip that
    means the export shows 930 triggers where the instance holds 1,419, and the
    483 inactive ones are invisible in it. Any proportion quoted off the export
    has an active-only denominator whether or not the author knew that.

Note on usage figures:
    Triggers, automations and macros carry 1h/24h/7d/30d usage sideloads from
    the pull (fire count, tickets processed, use count respectively), surfaced
    as a 30d tag on the base line and all four windows in --detail. Views and
    SLA policies carry no usage sideload. No last-fired timestamp is returned
    by any of them, so last-activity dates still come from the Chrome extension
    export only. Do not blend API and export figures in one sentence: label
    each with its source.
"""

import argparse
import csv
import json
import sys
from pathlib import Path


# Zendesk does not express "is this on" the same way on every endpoint. Most
# objects carry a boolean `active`. Webhooks carry a string `status` of "active"
# or "inactive" and no `active` field at all. Reading only `active` returns None
# on every webhook, which a truthiness test then reports as inactive, so all 45
# of Zip's webhooks were reported inactive when 32 are live. Caught 24 August
# 2026 against the instance. Every active check in this file goes through these
# two helpers so a third convention can be added in one place.
def has_active_flag(rec):
    """True if this record expresses an on/off state at all."""
    return "active" in rec or "status" in rec


def is_active(rec):
    """The record's on/off state, whichever field carries it."""
    if "active" in rec:
        return bool(rec["active"])
    if "status" in rec:
        return str(rec["status"]).lower() == "active"
    return False


# Usage sideloads the pull requests for triggers, automations and macros.
# Zendesk returns four rolling windows: 1h, 24h, 7d, 30d. A record that has
# never fired in a window still carries the key with a value of 0, so the
# presence of usage_30d is the reliable test for "this record has usage data".
# Views and SLA policies carry no usage sideload, so these return "" for them.
USAGE_KEYS = ("usage_1h", "usage_24h", "usage_7d", "usage_30d")


def usage_30d(rec):
    """The 30-day count as an int, or None when the record has no usage sideload."""
    v = rec.get("usage_30d")
    return int(v) if v is not None else None


def usage_tag(rec):
    """Compact 30-day tag for a base line, e.g. '  30d=42'. Empty if no sideload."""
    v = usage_30d(rec)
    return f"  30d={v}" if v is not None else ""


def usage_detail(rec):
    """All four windows on one line, for --detail output. Empty if no sideload."""
    if usage_30d(rec) is None:
        return ""
    parts = [f"{k.replace('usage_', '')}={rec.get(k, 0)}" for k in USAGE_KEYS]
    return "     usage: " + " · ".join(parts)


# Object types that carry an active flag, so the split is meaningful.
HAS_ACTIVE = {
    "triggers",
    "automations",
    "macros",
    "views",
    "ticket_forms",
    "webhooks",
}

SLA_TYPES = {"sla_policies", "group_sla_policies"}

# Printed in this order rather than alphabetically, so the routing objects that
# matter most in a review come first.
TYPE_ORDER = [
    "triggers",
    "automations",
    "views",
    "groups",
    "group_memberships",
    "sla_policies",
    "group_sla_policies",
    "trigger_categories",
    "macros",
    "ticket_forms",
    "ticket_fields",
    "user_fields",
    "organization_fields",
    "workspaces",
    "custom_roles",
    "custom_statuses",
    "account_settings",
    "brands",
    "support_addresses",
    "schedules",
    "tags",
    "apps",
    "webhooks",
    "targets",
    "dynamic_content",
    "agents",
    "locales",
    "sharing_agreements",
    "deletion_schedules",
    "articles",
    "sections",
    "categories",
]


def load(pull_dir, name):
    """Load one object type. Returns a list, or a single-item list for
    account_settings, which the API returns as one object rather than a list."""
    path = Path(pull_dir) / f"{name}.json"
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        return [data]
    return data


def category_names(pull_dir):
    cats = load(pull_dir, "trigger_categories") or []
    return {str(c.get("id")): c.get("name", "?") for c in cats}


def section_names(pull_dir):
    """ID to Help Center section name, for resolving section_id in articles."""
    secs = load(pull_dir, "sections") or []
    return {str(s.get("id")): s.get("name", "?") for s in secs}


def build_lookup(pull_dir):
    """ID to human name, for resolving the numeric values inside filters.

    Zendesk filters store IDs, not names. Without this an SLA filter reads
    'group_id is 22999735', which nobody can act on. Custom field dropdown
    values are the hard case: the filter holds the option ID, and the option
    names live inside ticket_fields, so they are resolved from there.
    """
    lk = {"group": {}, "brand": {}, "form": {}, "field": {}, "option": {}}

    for g in load(pull_dir, "groups") or []:
        lk["group"][str(g.get("id"))] = g.get("name", "?")
    for b in load(pull_dir, "brands") or []:
        lk["brand"][str(b.get("id"))] = b.get("name", "?")
    for f in load(pull_dir, "ticket_forms") or []:
        lk["form"][str(f.get("id"))] = f.get("raw_name") or f.get("name", "?")
    for f in load(pull_dir, "ticket_fields") or []:
        fid = str(f.get("id"))
        lk["field"][fid] = f.get("raw_title") or f.get("title", "?")
        for o in (f.get("custom_field_options") or []):
            lk["option"][str(o.get("id"))] = o.get("name", "?")
    return lk


def resolve(field, value, lk):
    """Render one filter value with its name alongside, where a name exists."""
    if isinstance(value, list):
        return " + ".join(resolve(field, v, lk) for v in value)

    v = str(value)
    table = None
    if field == "group_id":
        table = "group"
    elif field == "brand_id":
        table = "brand"
    elif field == "ticket_form_id":
        table = "form"
    elif field.startswith("custom_fields_"):
        table = "option"

    if table and v in lk[table]:
        return f"{v} ({lk[table][v]})"
    if table:
        return f"{v} (UNRESOLVED)"
    return v


def render_filter(filt, lk):
    out = []
    for label, key in (("ALL", "all"), ("ANY", "any")):
        items = (filt or {}).get(key) or []
        if not items:
            continue
        parts = []
        for c in items:
            field = c.get("field", "?")
            name = field
            if field.startswith("custom_fields_"):
                fid = field.replace("custom_fields_", "")
                name = f"{lk['field'].get(fid, fid)}"
            parts.append(f"{name} {c.get('operator','?')} "
                         f"{resolve(field, c.get('value',''), lk)}")
        out.append(f"     {label}: " + " ; ".join(parts))
    if not out:
        out.append("     (no filter: applies to every ticket)")
    return out


def render_metrics(metrics):
    """Group targets by metric so a three-tier policy reads as three tiers
    rather than a flat list of nine rows."""
    by_metric = {}
    for m in metrics or []:
        by_metric.setdefault(m.get("metric", "?"), []).append(m)
    lines = []
    for metric, rows in by_metric.items():
        bits = []
        for r in sorted(rows, key=lambda x: ["low", "normal", "high", "urgent"].index(
                x.get("priority", "low")) if x.get("priority") in
                ("low", "normal", "high", "urgent") else 9):
            mins = r.get("target")
            bh = "bh" if r.get("business_hours") else "cal"
            bits.append(f"{r.get('priority','?')}={mins}m/{bh}")
        lines.append(f"     {metric}: " + "  ".join(bits))
    if not lines:
        lines.append("     NO TARGETS SET")
    return lines


def summarise_sla(p, lk, detail):
    line = f"#{p.get('position','?')} {p.get('id')}  {p.get('title','')}"
    if not detail:
        return line
    out = [line]
    out += render_filter(p.get("filter"), lk)
    out += render_metrics(p.get("policy_metrics"))
    out.append(f"     updated {(p.get('updated_at') or '?')[:10]}")
    return "\n".join(out)


def cmd_counts(pull_dir):
    print(f"Pull: {pull_dir}")
    print()
    print(f"{'Object type':<24}{'Count':>8}{'Active':>9}{'Inactive':>10}")
    print("-" * 51)

    missing = []
    for name in TYPE_ORDER:
        recs = load(pull_dir, name)
        if recs is None:
            missing.append(name)
            continue

        # account_settings is one object of setting groups, so the useful count
        # is the number of groups rather than 1.
        if name == "account_settings":
            count = f"{len(recs[0])} grp"
            print(f"{name:<24}{count:>8}{'—':>9}{'—':>10}")
            continue

        total = len(recs)
        if name in HAS_ACTIVE:
            active = sum(1 for r in recs if is_active(r))
            print(f"{name:<24}{total:>8}{active:>9}{total - active:>10}")
        else:
            print(f"{name:<24}{total:>8}{'—':>9}{'—':>10}")

    if missing:
        print()
        print("Not in this pull: " + ", ".join(missing))

    print()
    print("Counts are the API pull. Triggers, automations and macros also carry 30-day usage; views and SLA policies do not.")

    cmd_counts_ui_note(pull_dir)


# The API returns records the Admin Centre list does not show, so three of the
# counts above are higher than what the customer sees on their own screen. This
# block prints the figure to quote instead. Caught on Zip, 24 August 2026, when
# the instance showed 3,019 macros against a pull of 3,168: personal macros,
# built by an agent for themselves, are returned by the API and absent from the
# Admin Centre list. A customer-facing count that contradicts their own screen
# costs the credibility of every other figure alongside it.
def cmd_counts_ui_note(pull_dir):
    lines = []

    for name in ("macros", "views"):
        recs = load(pull_dir, name)
        if not recs:
            continue
        personal = [r for r in recs if (r.get("restriction") or {}).get("type") == "User"]
        if not personal:
            continue
        shared = len(recs) - len(personal)
        active_personal = sum(1 for r in personal if is_active(r))
        lines.append(
            f"  {name:<16}{shared:>8} shared   "
            f"({len(personal)} personal, {active_personal} of them active)"
        )

    fields = load(pull_dir, "ticket_fields")
    if fields:
        system = sum(1 for f in fields if f.get("type") in SYSTEM_FIELD_TYPES)
        if system:
            lines.append(f"  {'ticket_fields':<16}{len(fields) - system:>8} custom   ({system} system)")

    if not lines:
        return

    print()
    print("What the Admin Centre shows, which is what to quote to the customer:")
    print("\n".join(lines))
    print("  Personal macros and views are absent from the Admin Centre lists.")
    print("  Say so where a raw API total is used internally.")


# Zendesk's own fields, present on every instance and not built by the customer.
# The Admin Centre separates them from custom fields, so a field count that
# includes them does not match what an admin sees.
SYSTEM_FIELD_TYPES = {
    "subject", "description", "status", "tickettype",
    "priority", "group", "assignee",
}


# Notification actions carry the whole email body, which is hundreds of words of
# no analytical value and would undo the point of this script. Values are cut to
# this many characters, with the cut marked so nothing looks complete when it is
# not. Raise it with --width when a specific value genuinely needs reading.
VALUE_WIDTH = 60


def clip(val, width):
    s = " ".join(str(val).split())  # collapse newlines, which break the one-line format
    if len(s) <= width:
        return s
    return s[:width] + f"…[+{len(s) - width}]"


def render_condition(c, width=VALUE_WIDTH):
    field = c.get("field", "?")
    op = c.get("operator", "?")
    val = clip(c.get("value", ""), width)
    return f"{field} {op} {val}".strip()


def render_action(a, width=VALUE_WIDTH):
    field = a.get("field", "?")
    val = a.get("value", "")
    if isinstance(val, list):
        val = " / ".join(str(v) for v in val)
    return f"{field}={clip(val, width)}"


def summarise_trigger(t, cats, detail, width=VALUE_WIDTH):
    flag = "A" if is_active(t) else "i"
    cat = cats.get(str(t.get("category_id")), t.get("category_id") or "?")
    pos = t.get("position", "?")
    line = f"{t.get('id')} [{flag}] {cat} #{pos}  {t.get('title', '')}{usage_tag(t)}"
    if not detail:
        return line

    conds = t.get("conditions") or {}
    out = [line]
    for label, key in (("ALL", "all"), ("ANY", "any")):
        items = conds.get(key) or []
        if items:
            out.append(f"     {label}: "
                       + " ; ".join(render_condition(c, width) for c in items))
    acts = t.get("actions") or []
    if acts:
        out.append("     DO:  " + " ; ".join(render_action(a, width) for a in acts))
    u = usage_detail(t)
    if u:
        out.append(u)
    out.append(f"     updated {(t.get('updated_at') or '?')[:10]}")
    return "\n".join(out)


def summarise_generic(r, detail):
    """Fallback renderer for object types not yet given their own. Prints the
    fields most records share and nothing else, so it stays compact."""
    bits = [str(r.get("id", "?"))]
    if has_active_flag(r):
        bits.append("[A]" if is_active(r) else "[i]")
    name = r.get("title") or r.get("name") or r.get("raw_title") or ""
    bits.append(str(name))
    bits.append(usage_tag(r))
    line = " ".join(bits).rstrip()
    if detail:
        extra = {k: v for k, v in r.items()
                 if k not in ("id", "url", "title", "name", "raw_title",
                                  "active", "status", *USAGE_KEYS)
                 and not isinstance(v, (list, dict))}
        if extra:
            line += "\n     " + " ; ".join(f"{k}={v}" for k, v in extra.items())
        u = usage_detail(r)
        if u:
            line += "\n" + u
    return line


def summarise_article(r, secs, detail, width=VALUE_WIDTH):
    """One compact line per Help Center article. Body HTML is never printed.

    The visibility flag is on the base line rather than detail because the most
    common review question is which articles end users can see, and on PBE
    that is the exact issue: internal articles became customer-visible.
    """
    bits = [str(r.get("id", "?"))]
    bits.append("[D]" if r.get("draft") else "[P]")
    seg = r.get("user_segment_id")
    bits.append("public" if seg is None else "restricted")
    bits.append(r.get("title") or "")
    sec = secs.get(str(r.get("section_id")), "")
    if sec:
        bits.append(f"in:{sec}")
    line = " ".join(bits)
    if detail:
        extra = []
        url = r.get("html_url")
        if url:
            extra.append(f"url={url}")
        if seg is not None:
            extra.append(f"segment={seg}")
        upd = r.get("updated_at")
        if upd:
            extra.append(f"updated={upd[:10]}")
        if r.get("promoted"):
            extra.append("promoted")
        author = r.get("author_id")
        if author is not None:
            extra.append(f"author={author}")
        brand = r.get("brand_id")
        if brand is not None:
            extra.append(f"brand={brand}")
        if extra:
            line += "\n     " + " ; ".join(extra)
    return line


def cmd_summarise(pull_dir, name, args):
    recs = load(pull_dir, name)
    if recs is None:
        sys.exit(f"No {name}.json in {pull_dir}")

    cats = category_names(pull_dir) if name == "triggers" else {}
    lk = build_lookup(pull_dir) if name in SLA_TYPES else {}
    secs = section_names(pull_dir) if name == "articles" else {}

    # SLA policies apply in position order, first match wins, so they are only
    # readable sorted that way.
    if name in SLA_TYPES:
        recs = sorted(recs, key=lambda r: r.get("position") or 0)

    # Filters
    if args.active:
        recs = [r for r in recs if is_active(r)]
    if args.inactive:
        recs = [r for r in recs if not is_active(r)]
    if args.category:
        want = args.category.lower()
        recs = [r for r in recs
                if want in str(cats.get(str(r.get("category_id")), "")).lower()]
    if args.grep:
        want = args.grep.lower()
        recs = [r for r in recs if want in json.dumps(r).lower()]

    shown = recs[: args.limit] if args.limit else recs

    for r in shown:
        if name == "triggers":
            print(summarise_trigger(r, cats, args.detail, args.width))
        elif name in SLA_TYPES:
            print(summarise_sla(r, lk, args.detail))
        elif name == "articles":
            print(summarise_article(r, secs, args.detail, args.width))
        else:
            print(summarise_generic(r, args.detail))

    print()
    if args.limit and len(recs) > args.limit:
        print(f"{len(shown)} of {len(recs)} matching shown (--limit {args.limit}).")
    else:
        print(f"{len(recs)} matching.")
    if name == "articles":
        print("[D] draft, [P] published. public = visible to all, restricted = limited to a segment.")
    else:
        print("[A] active, [i] inactive. Triggers, automations and macros show 30d usage; views and SLA policies carry none.")


def cmd_reconcile(pull_dir, name, csv_path):
    recs = load(pull_dir, name)
    if recs is None:
        sys.exit(f"No {name}.json in {pull_dir}")

    api_all = {str(r["id"]) for r in recs if "id" in r}
    api_active = {str(r["id"]) for r in recs if is_active(r) and "id" in r}
    api_inactive = api_all - api_active

    # utf-8-sig because the extension writes a BOM, which otherwise corrupts the
    # first column name and makes the ID column unfindable.
    with open(csv_path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        sys.exit(f"{csv_path} has no rows")

    id_col = next((c for c in rows[0] if c.strip().lower() == "id"), None)
    if not id_col:
        sys.exit(f"No ID column in {csv_path}. Columns: {list(rows[0])}")

    csv_ids = {r[id_col].strip() for r in rows if r.get(id_col, "").strip()}

    print(f"Reconciling {name}")
    print(f"  API pull: {pull_dir}")
    print(f"  Export:   {csv_path}")
    print()
    print(f"  API total                          {len(api_all):>6}")
    print(f"  API active                         {len(api_active):>6}")
    print(f"  API inactive                       {len(api_inactive):>6}")
    print(f"  Export rows                        {len(rows):>6}")
    print(f"  Export unique IDs                  {len(csv_ids):>6}")
    print()
    print(f"  Export IDs found in the pull       {len(csv_ids & api_all):>6}")
    print(f"    of those, active in the pull     {len(csv_ids & api_active):>6}")
    print(f"    of those, inactive in the pull   {len(csv_ids & api_inactive):>6}")
    print(f"  Export IDs absent from the pull    {len(csv_ids - api_all):>6}")
    print(f"  Active in pull, absent from export {len(api_active - csv_ids):>6}")
    print(f"  Inactive in pull, never in export  {len(api_inactive - csv_ids):>6}")
    print()

    # The verdict, stated rather than left to the reader.
    if not (csv_ids - api_all) and len(csv_ids & api_inactive) < 0.05 * len(csv_ids):
        print("  Verdict: the export is ACTIVE ONLY.")
        print("  Every export ID exists in the pull, and effectively all of them")
        print("  are active there. The gap between the two counts is the inactive")
        print("  records, which the export cannot see.")
        print()
        print("  Consequence: any proportion quoted off the export has an")
        print("  active-only denominator. State it as 'of N active' or recompute")
        print("  against the pull.")
    else:
        print("  Verdict: not a clean active-only split. Read the rows above.")


def filter_signature(filt):
    """A comparable form of a filter: the ALL and ANY condition sets, order
    removed. Two policies with the same signature are the same test."""
    def norm(items):
        out = []
        for c in items or []:
            v = c.get("value")
            v = tuple(sorted(str(x) for x in v)) if isinstance(v, list) else str(v)
            out.append((c.get("field", ""), c.get("operator", ""), v))
        return frozenset(out)
    return (norm((filt or {}).get("all")), norm((filt or {}).get("any")))


def cmd_sla_audit(pull_dir, name):
    """Three checks the Zendesk admin UI does not surface anywhere.

    SLA policies are evaluated in position order and the FIRST match wins, so a
    policy can be present, correct and completely unreachable because a broader
    one sits above it. That is invisible in the interface, which lists policies
    without telling you which ones can never fire.
    """
    recs = load(pull_dir, name)
    if recs is None:
        sys.exit(f"No {name}.json in {pull_dir}")
    lk = build_lookup(pull_dir)
    recs = sorted(recs, key=lambda r: r.get("position") or 0)

    print(f"SLA audit: {name}")
    print(f"  Pull: {pull_dir}")
    print(f"  {len(recs)} policies, evaluated in position order, first match wins.")
    print()

    # 1. Unreachable policies.
    # Sound only for ALL-only filters: if an earlier policy's ALL conditions are
    # a subset of a later one's, every ticket matching the later also matches the
    # earlier, so the earlier claims it first. A policy with ANY conditions is
    # skipped rather than guessed at.
    print("1. UNREACHABLE POLICIES")
    print("   A policy below is shadowed by an earlier one that matches everything")
    print("   it matches. It can never apply.")
    print()
    found = 0
    for i, later in enumerate(recs):
        lf = later.get("filter") or {}
        if lf.get("any"):
            continue
        lall = filter_signature(lf)[0]
        for earlier in recs[:i]:
            ef = earlier.get("filter") or {}
            if ef.get("any"):
                continue
            eall = filter_signature(ef)[0]
            if eall <= lall:
                found += 1
                kind = "identical to" if eall == lall else "broader than"
                print(f"   #{later.get('position')} {later.get('title')}")
                print(f"       shadowed by #{earlier.get('position')} "
                      f"{earlier.get('title')}  ({kind} it)")
                break
    if not found:
        print("   None.")
    print(f"   {found} unreachable.")
    print()

    # 2. Duplicate filters.
    print("2. POLICIES SHARING AN IDENTICAL FILTER")
    print("   Same test, different targets. Only the first by position applies.")
    print()
    groups = {}
    for r in recs:
        groups.setdefault(filter_signature(r.get("filter")), []).append(r)
    dupes = {k: v for k, v in groups.items() if len(v) > 1}
    if not dupes:
        print("   None.")
    for sig, members in dupes.items():
        print(f"   {len(members)} policies:")
        for m in members:
            print(f"       #{m.get('position')} {m.get('title')}")
        for ln in render_filter(members[0].get("filter"), lk):
            print("    " + ln.strip())
        for m in members:
            for ln in render_metrics(m.get("policy_metrics")):
                print(f"       #{m.get('position')} {ln.strip()}")
        print()

    # 3. Group coverage.
    print("3. GROUP COVERAGE")
    print("   Which groups are named in a policy filter, and which are named in none.")
    print()
    named = set()
    no_group_cond = []
    for r in recs:
        f = r.get("filter") or {}
        hits = set()
        for c in (f.get("all") or []) + (f.get("any") or []):
            if c.get("field") == "group_id" and c.get("operator") in (
                    "is", "includes", "value"):
                v = c.get("value")
                for x in (v if isinstance(v, list) else [v]):
                    hits.add(str(x))
        if hits:
            named |= hits
        else:
            no_group_cond.append(r)

    all_groups = {str(g.get("id")): g.get("name", "?")
                  for g in (load(pull_dir, "groups") or [])}
    unnamed = {k: v for k, v in all_groups.items() if k not in named}

    print(f"   Groups in the instance          {len(all_groups)}")
    print(f"   Named in at least one policy    {len(named & set(all_groups))}")
    print(f"   Named in no policy              {len(unnamed)}")
    print()
    if unnamed:
        print("   Named in no policy:")
        for gid, gname in sorted(unnamed.items(), key=lambda x: x[1].lower()):
            print(f"       {gid}  {gname}")
        print()
    orphan = named - set(all_groups)
    if orphan:
        print("   Group IDs in a filter that no longer exist as a group:")
        for gid in sorted(orphan):
            print(f"       {gid}")
        print()
    if no_group_cond:
        print(f"   {len(no_group_cond)} policies name no group at all, so they are")
        print("   not group-scoped and can catch tickets from any group:")
        for r in no_group_cond:
            print(f"       #{r.get('position')} {r.get('title')}")
        print()

    print("   A group named in no policy is only uncovered if no ungrouped policy")
    print("   above catches its tickets first. Read this section with section 1.")


# --------------------------------------------------------------------------
# --sla-consistency: one verdict per policy.
#
# --sla-audit looks ACROSS policies, for shadowing and coverage. This looks
# INSIDE each one, for the ways a single policy can be internally inconsistent
# with how Zendesk behaves. Built 24 August 2026 to Lexie's design for Zip:
# the customer-facing output is a high-level picture, then a per-policy pass
# naming what looks wrong in each. Every check is mechanical and every one is
# stated as what it is rather than as a fault, because several of these have
# legitimate reasons and only Zip knows which.
#
# The four priorities Zendesk offers. A metric with a target on some of them and
# not others leaves the missing ones with no clock at all, which is the single
# most common thing that reads as an SLA "not working".
PRIORITIES = ["low", "normal", "high", "urgent"]

# Metrics the requester can perceive, versus metrics that only describe internal
# handling. A policy holding nothing from the first set measures the team but
# promises the customer nothing, which is a design question rather than a fault.
# A resolution metric counts as customer-facing: the requester experiences the
# ticket being resolved even though they never see the clock.
CUSTOMER_FACING_METRICS = {
    "first_reply_time", "next_reply_time", "periodic_update_time",
    "requester_wait_time", "pausable_update_time",
    "total_resolution_time", "first_resolution_time",
}
INTERNAL_METRICS = {"agent_work_time", "group_ownership_time"}

# Readable metric names for output: the raw identifiers (first_reply_time) are
# API vocabulary and read as internal shorthand wherever a customer sees them.
METRIC_LABELS = {
    "first_reply_time": "first reply time",
    "next_reply_time": "next reply time",
    "periodic_update_time": "periodic update",
    "requester_wait_time": "requester wait time",
    "pausable_update_time": "pausable update",
    "total_resolution_time": "total resolution time",
    "first_resolution_time": "first resolution time",
    "agent_work_time": "agent work time",
    "group_ownership_time": "group ownership time",
}


def metric_label(metric):
    return METRIC_LABELS.get(metric, str(metric).replace("_", " "))

# Targets outside these bounds are printed for a human to judge. Not faults:
# a five-minute target is legitimate on a chat queue and absurd on a disputes
# queue, and configuration cannot tell the two apart.
TARGET_LOW_MINUTES = 15
TARGET_HIGH_MINUTES = 60 * 24 * 30  # 30 days

# Fields that narrow a policy to a slice of tickets rather than naming who owns
# them. A policy whose only positive conditions are group and brand, with the
# rest exclusions, is a catch-all: anything new added to the excluded fields
# falls into it silently.
SCOPING_FIELDS = {"group_id", "brand_id"}

NEGATIVE_OPERATORS = {"is_not", "not_includes", "not_present", "excludes"}


def sla_policy_checks(rec, lk, name="sla_policies"):
    """Every internal inconsistency in one policy, as a list of (code, text).
    Order is the order they are worth reading, not severity."""
    out = []
    # A group SLA policy can only measure group_ownership_time. Zendesk offers it
    # nothing else, so NO-CUSTOMER-TARGET would fire on every one of them and
    # report the product as a fault. Stated once by the caller instead.
    is_group_type = name == "group_sla_policies"
    metrics = rec.get("policy_metrics") or []
    filt = rec.get("filter") or {}
    conds = (filt.get("all") or []) + (filt.get("any") or [])

    if not metrics:
        out.append(("NO-TARGETS", "The policy sets no targets at all, so it "
                                  "measures nothing even when it matches."))
        return out

    # 1. Priority gaps, per metric.
    by_metric = {}
    for m in metrics:
        by_metric.setdefault(m.get("metric"), {})[m.get("priority")] = m
    for metric, per_pri in sorted(by_metric.items()):
        missing = [p for p in PRIORITIES if p not in per_pri]
        if missing and len(missing) < len(PRIORITIES):
            out.append(("PRIORITY-GAP",
                        f"{metric_label(metric)} has a target for "
                        f"{', '.join(p for p in PRIORITIES if p in per_pri)} "
                        f"but not {', '.join(missing)}. A ticket at "
                        f"{missing[0]} priority has no {metric_label(metric)} clock."))

    # 2. Clock mixing, within one metric and across the policy.
    for metric, per_pri in sorted(by_metric.items()):
        clocks = {p: bool(m.get("business_hours")) for p, m in per_pri.items()}
        if len(set(clocks.values())) > 1:
            bh = [p for p in PRIORITIES if clocks.get(p) is True]
            cal = [p for p in PRIORITIES if clocks.get(p) is False]
            out.append(("CLOCK-SPLIT",
                        f"{metric_label(metric)} runs on business hours for "
                        f"{', '.join(bh)} and calendar hours for "
                        f"{', '.join(cal)}. Same metric, same policy, two clocks."))
    all_clocks = {bool(m.get("business_hours")) for m in metrics}
    if len(all_clocks) > 1:
        bh_metrics = sorted({m.get("metric") for m in metrics if m.get("business_hours")})
        cal_metrics = sorted({m.get("metric") for m in metrics if not m.get("business_hours")})
        both = set(bh_metrics) & set(cal_metrics)
        out.append(("CLOCK-MIXED",
                    "Business hours on " + ", ".join(metric_label(m) for m in bh_metrics) +
                    "; calendar hours on " + ", ".join(metric_label(m) for m in cal_metrics) +
                    ("." if not both else
                     f". {', '.join(metric_label(m) for m in sorted(both))} appears on both sides.")))

    # 3. What the policy promises the customer.
    present = set(by_metric)
    if not (present & CUSTOMER_FACING_METRICS) and not is_group_type:
        out.append(("NO-CUSTOMER-TARGET",
                    "Measures only " + ", ".join(metric_label(m) for m in sorted(present)) +
                    ", which is internal handling time. The policy sets no "
                    "target the requester can perceive."))
    elif "first_reply_time" not in present and not is_group_type:
        out.append(("NO-FIRST-REPLY",
                    "No first reply time target. Tickets this policy catches "
                    "have no measured time to first response."))

    # 4. Targets worth a human eye.
    for m in metrics:
        t = m.get("target")
        if t is None:
            continue
        if t < TARGET_LOW_MINUTES:
            out.append(("SHORT-TARGET",
                        f"{metric_label(m.get('metric'))} at {m.get('priority')} priority is "
                        f"{t} minutes "
                        f"{'business hours' if m.get('business_hours') else 'calendar'}."))
        elif t > TARGET_HIGH_MINUTES:
            out.append(("LONG-TARGET",
                        f"{metric_label(m.get('metric'))} at {m.get('priority')} priority is "
                        f"{t} minutes, {round(t / 1440)} days."))

    # 5. Filter shape.
    negatives = [c for c in conds if c.get("operator") in NEGATIVE_OPERATORS]
    positives = [c for c in conds
                 if c.get("operator") not in NEGATIVE_OPERATORS
                 and c.get("field") not in SCOPING_FIELDS]
    if negatives and not positives:
        out.append(("EXCLUSION-ONLY",
                    f"Defined by {len(negatives)} exclusions and no positive "
                    "condition beyond group or brand. It is the catch-all for "
                    "its group, so anything new added to those fields falls "
                    "into it and takes these targets."))
    if not conds:
        out.append(("NO-FILTER", "No conditions at all. It matches every ticket "
                                 "that reaches its position."))

    # 6. A MEET ANY block that can never be false.
    #
    # A single-value field cannot hold two values at once, so "field is_not A OR
    # field is_not B" is true for every ticket in existence: any ticket fails at
    # most one of the two. The block reads as a narrowing condition in the
    # interface and narrows nothing, so the policy is really just its ALL block.
    # This is the check most worth having, because it is impossible to see by
    # reading the admin screen and it changes what a policy actually catches.
    any_conds = filt.get("any") or []
    by_field = {}
    for c in any_conds:
        if c.get("operator") in NEGATIVE_OPERATORS:
            by_field.setdefault(c.get("field"), set()).add(
                str(c.get("value")) if not isinstance(c.get("value"), list)
                else tuple(sorted(str(x) for x in c.get("value"))))
    for fld, vals in by_field.items():
        if len(vals) > 1:
            out.append(("ANY-ALWAYS-TRUE",
                        f"The MEET ANY block holds {len(vals)} 'is not' conditions "
                        f"on {fld}, each with a different value. A ticket can only "
                        "fail one of them, so the block is true for every ticket "
                        "and narrows nothing. The policy is effectively its MEET "
                        "ALL conditions alone."))
            break

    # 7. A MEET ANY condition the MEET ALL block already guarantees.
    # Same effect, different cause: if one branch of the OR is already required,
    # the OR is satisfied on every ticket that got this far.
    all_sig = {(c.get("field"), c.get("operator"),
                tuple(sorted(str(x) for x in c["value"]))
                if isinstance(c.get("value"), list) else str(c.get("value")))
               for c in (filt.get("all") or [])}
    for c in any_conds:
        sig = (c.get("field"), c.get("operator"),
               tuple(sorted(str(x) for x in c["value"]))
               if isinstance(c.get("value"), list) else str(c.get("value")))
        if sig in all_sig:
            out.append(("ANY-REDUNDANT",
                        f"{c.get('field')} {c.get('operator')} appears in both the "
                        "MEET ALL and the MEET ANY block. The MEET ALL copy is "
                        "already required, so the MEET ANY block is satisfied on "
                        "every ticket and narrows nothing."))
            break

    # 8. IDs pointing at something that no longer exists.
    for c in conds:
        fld, val = c.get("field"), c.get("value")
        for x in (val if isinstance(val, list) else [val]):
            key = {"group_id": "group", "brand_id": "brand",
                   "ticket_form_id": "form"}.get(fld)
            if key and str(x) not in lk.get(key, {}):
                out.append(("DEAD-REFERENCE",
                            f"{fld} {x} matches no {key} in the instance, so the "
                            "condition points at something deleted."))
    return out


def cmd_sla_consistency(pull_dir, name):
    recs = load(pull_dir, name)
    if recs is None:
        sys.exit(f"No {name}.json in {pull_dir}")
    lk = build_lookup(pull_dir)
    recs = sorted(recs, key=lambda r: r.get("position") or 0)

    results = [(r, sla_policy_checks(r, lk, name)) for r in recs]

    print(f"SLA consistency: {name}")
    print(f"  Pull: {pull_dir}")
    print(f"  {len(recs)} policies, each read on its own for internal consistency.")
    print("  This is not --sla-audit. That looks across policies for shadowing;")
    print("  this looks inside each one. Run both.")
    print()

    clean = [r for r, ch in results if not ch]
    flagged = [(r, ch) for r, ch in results if ch]

    print(f"  Nothing to raise   {len(clean)}")
    print(f"  Something to raise {len(flagged)}")
    print()

    counts = {}
    for _, ch in results:
        for code, _ in ch:
            counts[code] = counts.get(code, 0) + 1
    print("  BY CHECK, counting policies not occurrences")
    per_policy = {}
    for r, ch in results:
        for code, _ in ch:
            per_policy.setdefault(code, set()).add(r.get("id"))
    for code in sorted(per_policy, key=lambda c: -len(per_policy[c])):
        print(f"    {code:<22}{len(per_policy[code]):>4} policies"
              f"   ({counts[code]} occurrences)")
    print()

    print("  PER POLICY")
    print()
    for r, ch in results:
        head = f"  #{r.get('position')} {r.get('title')}"
        if not ch:
            print(head + "   — nothing to raise")
            continue
        print(head)
        for ln in render_filter(r.get("filter"), lk):
            print("     " + ln.strip())
        for code, text in ch:
            print(f"     [{code}] {text}")
        print()

    if clean:
        print("  Policies with nothing to raise, listed so the pass looks complete:")
        for r in clean:
            print(f"     #{r.get('position')} {r.get('title')}")
        print()

    if name == "group_sla_policies":
        print("  A group SLA policy can only measure group_ownership_time, so none of")
        print("  these can carry a customer-facing target. That is the product, not a")
        print("  finding, and NO-CUSTOMER-TARGET is suppressed here for that reason.")
        print()

    print("  None of these is asserted as a fault. Several have legitimate")
    print("  reasons and only the customer knows which, so each one goes to them")
    print("  as a question about intent.")


def main():
    p = argparse.ArgumentParser(
        description="Summarise a Zendesk configuration pull without reading it whole.")
    p.add_argument("pull_dir", help="Folder written by fetch_zendesk_config.py")
    p.add_argument("--counts", action="store_true",
                   help="Record counts per object type with active/inactive split")
    p.add_argument("--summarise", metavar="TYPE",
                   help="One compact line per record of TYPE")
    p.add_argument("--reconcile", nargs=2, metavar=("TYPE", "CSV"),
                   help="Compare an extension export CSV against the pull by ID")
    p.add_argument("--sla-audit", metavar="TYPE",
                   help="sla_policies or group_sla_policies: find unreachable "
                        "policies, duplicate filters and uncovered groups")
    p.add_argument("--sla-consistency", metavar="TYPE",
                   help="sla_policies or group_sla_policies: read each policy on "
                        "its own for priority gaps, mixed clocks and filter shape")
    p.add_argument("--detail", action="store_true",
                   help="With --summarise, add conditions, actions and dates")
    p.add_argument("--active", action="store_true", help="Active records only")
    p.add_argument("--inactive", action="store_true", help="Inactive records only")
    p.add_argument("--category", help="Filter triggers by category name, substring")
    p.add_argument("--grep", help="Filter to records whose JSON contains this string")
    p.add_argument("--limit", type=int, help="Show at most this many")
    p.add_argument("--width", type=int, default=VALUE_WIDTH,
                   help=f"Characters per value before clipping (default {VALUE_WIDTH})")
    args = p.parse_args()

    if not Path(args.pull_dir).is_dir():
        sys.exit(f"Not a folder: {args.pull_dir}")

    if args.counts:
        cmd_counts(args.pull_dir)
    elif args.summarise:
        cmd_summarise(args.pull_dir, args.summarise, args)
    elif args.reconcile:
        cmd_reconcile(args.pull_dir, args.reconcile[0], args.reconcile[1])
    elif args.sla_audit:
        cmd_sla_audit(args.pull_dir, args.sla_audit)
    elif args.sla_consistency:
        cmd_sla_consistency(args.pull_dir, args.sla_consistency)
    else:
        p.print_help()


if __name__ == "__main__":
    main()
