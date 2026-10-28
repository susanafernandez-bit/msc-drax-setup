#!/usr/bin/env python3
"""
Regenerate public_holidays.json for the adopter's region from a COMET export.

Why this exists. The brief counts business days per the adopter's confirmed
working region, and hand-building one holiday list per state or country does
not scale to a team. COMET, Zendesk's internal calendar, already carries every
country's public holidays with the region in the event title, e.g.
"Australia Holiday (Queensland only): King's Birthday" and
"Australia Holiday (Victoria Only): Melbourne Cup Day". This script turns an
export of those events into the one holiday file everything else reads.

The raw export is fetched in-session, not here: the calendar connection is MCP,
available to the skills but not to standalone scripts. The setup wizard and the
December refresh call calendar_list_events on COMET (query "Holiday", spanning
roughly the next 15 months), save the JSON to a file, then run this script
over it.

Usage
-----
    python3 holiday_sync.py --raw comet_raw.json --region NSW
    python3 holiday_sync.py --raw comet_raw.json --region VIC --out public_holidays.json
    python3 holiday_sync.py --regions            # list known region keys

The working_day block is preserved from the existing output file (or defaulted
to 09:00-17:30 on a fresh setup). Hand edits survive only until the next sync
overwrites them: the December ritual is a spot-check of this script's output
against the region's official list, not a hand-maintained list.
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(HERE, "public_holidays.json")

# Region key -> (country to match in the COMET title, state/province names that
# qualify a region-specific event). An empty list means the key matches the
# country's national holidays only. Keep in step with detect_region.py, which
# maps timezones onto these same keys.
REGIONS = {
    "NSW": ("Australia", ["New South Wales"]),
    "VIC": ("Australia", ["Victoria"]),
    "QLD": ("Australia", ["Queensland"]),
    "WA": ("Australia", ["Western Australia"]),
    "SA": ("Australia", ["South Australia"]),
    "TAS": ("Australia", ["Tasmania"]),
    "NT": ("Australia", ["Northern Territory"]),
    "ACT": ("Australia", ["Australian Capital Territory", "Canberra"]),
    "NZ": ("New Zealand", []),
    "Philippines": ("Philippines", []),
    "Singapore": ("Singapore", []),
    "Indonesia": ("Indonesia", []),
    "Malaysia": ("Malaysia", []),
    "Thailand": ("Thailand", []),
    "Vietnam": ("Vietnam", []),
    "Taiwan": ("Taiwan", []),
    "Japan": ("Japan", []),
    "South Korea": ("South Korea", []),
    "India": ("India", []),
    "United States": ("United States", []),
    "Canada": ("Canada", []),
    "Mexico": ("Mexico", []),
    "Brazil": ("Brazil", []),
    "Argentina": ("Argentina", []),
    "Colombia": ("Colombia", []),
    "Chile": ("Chile", []),
    "United Kingdom": ("United Kingdom", []),
    "Ireland": ("Ireland", []),
    "France": ("France", []),
    "Germany": ("Germany", []),
    "Netherlands": ("Netherlands", []),
    "Spain": ("Spain", []),
    "Portugal": ("Portugal", []),
    "Italy": ("Italy", []),
    "Poland": ("Poland", []),
    "Sweden": ("Sweden", []),
    "Denmark": ("Denmark", []),
    "Norway": ("Norway", []),
    "Finland": ("Finland", []),
    "Serbia": ("Serbia", []),
    "Israel": ("Israel", []),
    "Turkey": ("Turkey", []),
    "South Africa": ("South Africa", []),
    "UAE": ("United Arab Emirates", []),
}


def _norm(text):
    """Case-fold and drop a trailing 's' so 'Philippine' matches 'Philippines'
    (COMET uses both spellings) without false positives elsewhere."""
    return text.lower().strip().rstrip("s")


def parse_event(ev):
    """Return (scope_text, holiday_name) for a COMET holiday event, else None.

    The title grammar is '<Country> [<region parens>] Holiday: <Name>', with the
    region sometimes before the word Holiday ('Canada (Regional: British
    Columbia) Holiday: ...') and sometimes after it ('Australia Holiday
    (Queensland only): ...'). The holiday name never carries a colon, so the
    first colon after the word Holiday ends the scope.
    """
    title = (ev.get("summary") or "").strip()
    m = re.search(r"\bHoliday\b", title)
    if not m:
        return None
    colon = title.find(":", m.end())
    if colon == -1:
        return None
    return title[:colon], title[colon + 1:].strip()


def event_matches(ev, country, subregions):
    parsed = parse_event(ev)
    if parsed is None:
        return False
    scope, name = parsed
    if _norm(country) not in _norm(scope):
        return False
    parens = re.findall(r"\(([^)]*)\)", scope)
    if not parens:
        return True  # national: applies to every region of the country
    if not subregions:
        return False  # region-specific event, and this key has no subregion
    scope_norm = _norm(scope)
    return any(_norm(sub) in scope_norm for sub in subregions)


def build_holidays(raw, region_key):
    country, subregions = REGIONS[region_key]
    if isinstance(raw, dict):
        # The gateway wrapped fetches in {"result": [...]} until 29 October
        # 2026, then {"events": [...]}; both are accepted.
        if "result" in raw:
            events = raw["result"]
        elif "events" in raw:
            events = raw["events"]
        else:
            events = []
    else:
        events = raw
    holidays = {}
    for ev in events:
        # All-day events only: a timed event is a work event (Town Hall,
        # training), never a public holiday, even if its title says Holiday.
        start = (ev.get("start") or {})
        if "date" not in start:
            continue
        if not event_matches(ev, country, subregions):
            continue
        holidays[start["date"]] = parse_event(ev)[1]
    return dict(sorted(holidays.items()))


def load_working_day(out_path):
    default = {"start": "09:00", "end": "17:30"}
    if not os.path.exists(out_path):
        return default
    with open(out_path) as f:
        existing = json.load(f)
    return existing.get("working_day", default)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", help="COMET events export JSON (from calendar_list_events)")
    ap.add_argument("--region", help="region key, see --regions")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--regions", action="store_true", help="list known region keys and exit")
    args = ap.parse_args()

    if args.regions:
        for key in sorted(REGIONS):
            print(key)
        return

    if not args.raw or not args.region:
        ap.error("--raw and --region are required (run with --regions to list keys)")
    if args.region not in REGIONS:
        ap.error("unknown region %r; run with --regions to list keys" % args.region)

    with open(args.raw) as f:
        raw = json.load(f)

    holidays = build_holidays(raw, args.region)
    if not holidays:
        sys.exit("no holiday events matched region %r in %s; check the export "
                 "window and the region key before trusting an empty list" % (args.region, args.raw))

    out = {
        "_comment": [
            "Public holidays for this workspace, from Zendesk's COMET calendar,",
            "filtered to the region below. Regenerated by holiday_sync.py; hand",
            "edits survive only until the next sync. Each December, refresh the",
            "export and re-run the sync, then spot-check the output against the",
            "region's official list: COMET is hand-maintained and only as good as",
            "its maintainers. The working day is set here, not in skill prose.",
            "",
            "The region never follows travel. Working from another location",
            "changes nothing: days actually taken off are calendar entries, and",
            "the brief runs on demand when the workday starts.",
        ],
        "region": args.region,
        "holidays": holidays,
        "working_day": load_working_day(args.out),
    }
    with open(args.out, "w") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print("%d holidays for %s written to %s (%s to %s)" % (
        len(holidays), args.region, args.out,
        next(iter(holidays)), next(reversed(holidays))))
    for d, name in holidays.items():
        print("  %s  %s" % (d, name))


if __name__ == "__main__":
    main()
