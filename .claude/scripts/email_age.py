#!/usr/bin/env python3
"""
Age an awaiting-reply email in BUSINESS time, not wall-clock time.

Why this exists. The daily brief banded 🚨 items on calendar days, so a Friday
evening email crossed into 🟡 by Sunday afternoon without a single working hour
passing, and every Monday brief read as a backlog. Raised and scoped 3 Aug 2026,
built 4 Aug 2026 after the 4 Aug brief showed Charles Pereira as 🔴 4.7 days when
only 2.5 business days had passed.

The two figures are deliberately kept apart, because the old single column
conflated two different questions:

  calendar_days  = how long the person has actually been waiting. Truthful in real
                   time. The client's clock is not business days, so this is never
                   suppressed.
  business_days  = how overdue this is on Lexie. Only working hours count, so
                   weekends, the region's public holidays and after-hours arrivals do not
                   inflate it. THE BAND COLOUR IS BUILT ON THIS ONE.

Bands (unchanged from the original rule, only the clock changed):
  🟢 <1 business day · 🟡 1 to <3 · 🔴 3+

Config lives in public_holidays.json next to this file. Holidays and the working
day are edited there, never in skill prose, so the two cannot drift apart.

Usage
-----
Single item:
    python3 email_age.py "2026-07-30 15:04"
    python3 email_age.py "2026-07-30T15:04" --now "2026-08-04 11:00"

Batch (what the brief uses), JSON on stdin:
    echo '[{"label":"Charles","received":"2026-07-30 15:04"}]' | python3 email_age.py --json

Add --verbose to a single item to see the working hours day by day, which is how a
suspicious figure gets checked rather than trusted.
"""

import datetime
import json
import os
import sys

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public_holidays.json")

# 🟢 below the first, 🟡 up to the second, 🔴 at or above the second.
# Business days, not calendar days.
GREEN_BELOW = 1.0
RED_AT = 3.0


def load_config(path=CONFIG):
    with open(path) as f:
        cfg = json.load(f)
    holidays = {
        datetime.date.fromisoformat(d): name
        for d, name in cfg["holidays"].items()
        if not d.startswith("_")
    }
    wd = cfg["working_day"]
    start = datetime.time.fromisoformat(wd["start"])
    end = datetime.time.fromisoformat(wd["end"])
    if end <= start:
        raise ValueError("working_day end must be after start in %s" % path)
    return holidays, start, end


def region_holidays(path=CONFIG):
    """The configured region's public holiday date set alone, for the other
    weekday counters (hours_ledger.py forecast, verify_brief.py). One holiday
    list, one owner: this file and public_holidays.json. The December
    refresh-and-spot-check ritual stays here with it."""
    holidays, _, _ = load_config(path)
    return holidays


def parse_when(text):
    """Accept '2026-07-30 15:04' or '2026-07-30T15:04'. Date alone means 9am."""
    t = str(text).strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(t, fmt)
        except ValueError:
            continue
    raise ValueError("cannot parse timestamp %r (want YYYY-MM-DD HH:MM)" % text)


def is_working_day(d, holidays):
    return d.weekday() < 5 and d not in holidays


def working_hours_between(start_dt, end_dt, holidays, day_start, day_end):
    """Working hours elapsed, and the per-day breakdown for auditing.

    An arrival outside working hours contributes nothing on that day, so a 5:41pm
    Friday email starts aging at Monday's open. That is the whole point of the fix.
    """
    day_len = (
        datetime.datetime.combine(datetime.date.min, day_end)
        - datetime.datetime.combine(datetime.date.min, day_start)
    ).total_seconds() / 3600.0

    if end_dt <= start_dt:
        return 0.0, [], day_len

    total = 0.0
    breakdown = []
    d = start_dt.date()
    while d <= end_dt.date():
        if is_working_day(d, holidays):
            open_dt = datetime.datetime.combine(d, day_start)
            close_dt = datetime.datetime.combine(d, day_end)
            lo = max(open_dt, start_dt)
            hi = min(close_dt, end_dt)
            hours = max(0.0, (hi - lo).total_seconds() / 3600.0)
            if hours > 0:
                total += hours
                breakdown.append((d, round(hours, 2), ""))
        else:
            why = holidays.get(d) or d.strftime("%A")
            breakdown.append((d, 0.0, why))
        d += datetime.timedelta(days=1)
    return total, breakdown, day_len


def band(business_days):
    if business_days < GREEN_BELOW:
        return "🟢"
    if business_days < RED_AT:
        return "🟡"
    return "🔴"


def age(received, now, holidays, day_start, day_end):
    total, breakdown, day_len = working_hours_between(
        received, now, holidays, day_start, day_end
    )
    business_days = total / day_len
    calendar_days = (now - received).total_seconds() / 86400.0
    return {
        "received": received.strftime("%a %-d %b %-I:%M%p").replace("AM", "am").replace("PM", "pm"),
        "business_days": round(business_days, 1),
        "business_hours": round(total, 1),
        "calendar_days": round(calendar_days, 1),
        "band": band(business_days),
        "cell": "%s %.1f business days (%.1f calendar)"
        % (band(business_days), business_days, calendar_days),
        "_breakdown": breakdown,
    }


def main():
    argv = sys.argv[1:]
    holidays, day_start, day_end = load_config()

    now = None
    if "--now" in argv:
        i = argv.index("--now")
        now = parse_when(argv[i + 1])
        del argv[i : i + 2]
    verbose = "--verbose" in argv
    argv = [a for a in argv if a != "--verbose"]

    if now is None:
        now = datetime.datetime.now().replace(microsecond=0)

    if "--json" in argv:
        items = json.load(sys.stdin)
        out = []
        for it in items:
            r = age(parse_when(it["received"]), now, holidays, day_start, day_end)
            r.pop("_breakdown")
            r["label"] = it.get("label", "")
            out.append(r)
        out.sort(key=lambda r: -r["business_days"])
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return

    if not argv:
        print(__doc__.strip())
        sys.exit(2)

    r = age(parse_when(argv[0]), now, holidays, day_start, day_end)
    print("Received:       %s" % r["received"])
    print("Now:            %s" % now.strftime("%a %d %b %H:%M"))
    print("Business:       %.1f days (%.1f working hours)" % (r["business_days"], r["business_hours"]))
    print("Calendar:       %.1f days" % r["calendar_days"])
    print("Band:           %s" % r["band"])
    print("Dashboard cell: %s" % r["cell"])
    if verbose:
        print("\nDay by day:")
        for d, hours, why in r["_breakdown"]:
            note = "  ← %s, not a working day" % why if why else ""
            print("  %s  %4.2f h%s" % (d.strftime("%a %d %b"), hours, note))


if __name__ == "__main__":
    main()
