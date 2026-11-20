#!/usr/bin/env python3
"""Fill the per-account item-ID custom field on Asana board cards.

The dashboard's Workstreams/Pipeline and Tasks cards only see cards whose
item-ID custom field carries a value (the profile's Live now markers then
reference the same ID per workstream, e.g. '[Asana HUPID-3]'). The fields
were created 28 September 2026 but no card ever received a value, so every
board read returns zero cards and the client tabs' card sections render
empty (found again 20 November 2026).

This script walks each configured account board, lists every card, and
assigns <IDFIELD>-<n> to cards whose field is empty, n continuing from the
board's highest existing number. Cards are ordered by last-modified so the
assignment is deterministic. Existing values are never changed.

DRY-RUN by default: prints the plan. --apply performs the writes (PUT
per card, Asana API). Writes land on boards that can be client-facing:
apply only on the consultant's call.

Exit codes: 0 ok · 1 nothing to do / config problem
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asana_create  # noqa: E402  call/fetch_tasks/load_config, one auth path

CONFIG_PATH = Path.home() / ".claude" / "asana-config.json"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true",
                    help="perform the writes (default: dry-run, print only)")
    ap.add_argument("--label", help="limit to one board label (e.g. HUP)")
    a = ap.parse_args()

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    projects = cfg.get("projects", {})
    id_fields = cfg.get("id_fields", {})
    token = cfg.get("token", "")
    if not token or token.startswith("PASTE_"):
        print("🔴 token is a placeholder in ~/.claude/asana-config.json")
        return 1

    total, done = 0, 0
    for label, gid in projects.items():
        if a.label and label != a.label:
            continue
        idf = id_fields.get(label)
        if not idf:
            print(f"⏭️  {label}: no id_fields entry, skipped")
            continue
        field_gid = idf.get("field_gid") if isinstance(idf, dict) else idf
        # Value convention (scaffold): <IDFIELD>-<n>, e.g. HUPID-3, matching
        # the profile markers' '[Asana HUPID-3]' references.
        prefix = (idf.get("prefix") if isinstance(idf, dict) else None) \
            or (label + "ID")
        if not field_gid:
            print(f"⏭️  {label}: id_fields entry has no field_gid, skipped")
            continue
        cards = asana_create.fetch_tasks(token, str(gid), None)
        if not cards:
            print(f"⚠️  {label}: board read returned no cards")
            continue
        existing = []
        missing = []
        for c in cards:
            if c.get("item_id"):
                existing.append(c)
            else:
                missing.append(c)
        if not missing:
            print(f"✅ {label}: all {len(cards)} card(s) already carry an item ID")
            continue
        n = 0
        for c in existing:
            m = re.search(r"(\d+)$", c["item_id"])
            if m:
                n = max(n, int(m.group(1)))
        print(f"\n{label}: {len(missing)} card(s) without an ID "
              f"(highest existing: {prefix}-{n})")
        missing.sort(key=lambda c: (c.get("modified_at") or "", c["gid"]))
        for c in missing:
            n += 1
            val = f"{prefix}-{n}"
            print(f"  {'DRY: ' if not a.apply else ''}{val} <- {c['name'][:60]}")
            total += 1
            if a.apply:
                st, resp = asana_create.call(
                    "PUT", f"tasks/{c['gid']}",
                    token, {"data": {"custom_fields": {field_gid: val}}})
                if st == 200:
                    done += 1
                else:
                    print(f"    🔴 HTTP {st}: {json.dumps(resp)[:120]}")
    print(f"\n{('Wrote ' + str(done) + ' of ' + str(total)) if a.apply else ('Planned: ' + str(total))}"
          " card ID(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
