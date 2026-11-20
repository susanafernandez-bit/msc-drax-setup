#!/usr/bin/env python3
"""week_pace.py — the 37.5-hour week, computed rather than hand-summed.

Answers the ad hoc question "how am I tracking for 37.5h this week" and the
brief's Step 1b Part 1 (weekly pace) from the same code path. Applies the
weekly-timesheet categorisation rules: RSVP and tentative exclusions, prefix
precedence over account names, alias matching (active accounts first, read
from hours_ledger_config.json), the plain-titled internal-meeting fallback,
overlap resolution (each clock-minute once, billable over non-billable,
meetings over focus blocks), lunch-gap merging that sums actual worked
minutes, and quarter-hour rounding per merged block.

Input: raw Google Calendar list_events JSON saved to a file (the same fetch
shape the daily brief uses; /tmp/brief_calendar.json works as-is because this
script filters to the requested week). Usage:

    python3 .claude/scripts/week_pace.py --json /tmp/brief_calendar.json
    python3 .claude/scripts/week_pace.py --json /tmp/week.json --week-start 2026-11-09

Week defaults to the Monday of today. Completed days are Monday through
yesterday; today's surviving bookings and future booked weekdays feed the
projection. The three-row brief table still needs a human fill step; this
prints every figure that table holds plus the projection.
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "hours_ledger_config.json").read_text())

# Title exclusions the config keywords do not cover (weekly-timesheet skill).
HARD_EXCLUDE_TITLES = ("pls don't book here", "personal", "kid time")
LUNCH_MARKERS = ("pls don't book here", "lunch", "🍱")


def parse_dt(s):
    return datetime.fromisoformat(s)


def load_events(path):
    data = json.loads(Path(path).read_text())
    return data.get("events", data if isinstance(data, list) else [])


def account_tokens():
    """All name/alias tokens, active accounts first so a live account claims
    a title before a handed-over one (active-first rule, 17 Aug 2026)."""
    active, inactive = [], []
    for a in CONFIG.get("accounts", []):
        toks = [a.get("name", "")] + a.get("names", []) + a.get("aliases", [])
        (active if a.get("active") else inactive).extend(t for t in toks if t)
    return active + inactive


def is_excluded_title(title, event_type):
    t = title.lower()
    if "🍱" in title or any(x in t for x in HARD_EXCLUDE_TITLES):
        return True
    if any(x in t for x in (k.lower() for k in CONFIG.get("exclude_keywords", []))):
        return True
    et = (event_type or "").lower()
    if et in ("workinglocation", "outofoffice", "birthday"):
        return True
    return False


def classify(title, attendees, tokens):
    """Returns (category, billable) or (None, None) for uncategorisable.
    category: 'NB' non-billable block, 'BILL' client work, 'INT' internal
    meeting (plain-titled fallback)."""
    t = title.strip()
    nb = set(CONFIG.get("nonbillable_prefixes", {}).keys())
    bp = set(CONFIG.get("billable_prefixes", []))
    if " | " in t:
        pref = t.split(" | ")[0].strip()
        if pref in nb:
            return "NB", False
        if pref in bp:
            return "BILL", True
    for tok in tokens:
        if tok.lower() in t.lower():
            return "BILL", True
    if attendees:
        return "INT", False
    return None, None


def surviving_and_flagged(events):
    """Split events into kept, dropped-with-flag (tentative C| or unaccepted
    client-named invites), and silently dropped (lunch, declined, etc.)."""
    tokens = account_tokens()
    kept, flagged = [], []
    for e in events:
        title = e.get("summary", "").strip()
        et = e.get("eventType", "DEFAULT")
        if is_excluded_title(title, et):
            continue
        atts = e.get("attendees", [])
        me = [a for a in atts if a.get("self")]
        status = me[0].get("responseStatus") if me else None
        if status and status != "accepted":
            reason = {"tentative": "tentative", "declined": "declined",
                      "needsAction": "not accepted yet"}.get(status, status)
            if status == "tentative" and title.startswith(("C |", "EAC |")) and atts:
                flagged.append(f"{title} (tentative; a C|-prefixed block you booked but may not have attended)")
            elif any(tok.lower() in title.lower() for tok in tokens):
                flagged.append(f"{title} ({reason}; client-named, counts as zero until you accept)")
            continue
        if not me and not e.get("organizer", {}).get("self"):
            continue  # on a calendar she neither organises nor attends
        cat, bill = classify(title, atts, tokens)
        if cat is None:
            flagged.append(f"{title} (uncategorisable: no prefix, no account match, no attendees)")
            continue
        kept.append((parse_dt(e["start"]["dateTime"]), parse_dt(e["end"]["dateTime"]),
                     cat, bill, bool(atts), title))
    return kept, flagged


def day_tally(kept, excluded_minutes, d0, d1):
    """Minute-map the day, resolve overlaps, merge same-category runs across
    lunch-only gaps summing ACTUAL minutes (never the gap), round per block."""
    mins = {}
    for s, en, cat, bill, is_meeting, title in kept:
        if en <= d0 or s >= d1:
            continue
        cur = max(s, d0)
        end = min(en, d1)
        pr = (1 if is_meeting else 0, 1 if bill else 0)
        while cur < end:
            old = mins.get(cur)
            if old is None or pr > old[0]:
                mins[cur] = (pr, cat)
            cur += timedelta(minutes=1)
    runs, cur_cat, cur_start = [], None, None
    cur = d0
    while cur < d1:
        c = mins.get(cur, (None, None))[1]
        if c != cur_cat:
            if cur_cat is not None:
                runs.append([cur_start, cur, cur_cat])
            cur_cat, cur_start = c, cur
        cur += timedelta(minutes=1)
    if cur_cat is not None:
        runs.append([cur_start, d1, cur_cat])

    def lunch_only(gap_start, next_start):
        n = int((next_start - gap_start).total_seconds() // 60)
        return n >= 0 and all((gap_start + timedelta(minutes=i)) in excluded_minutes
                              for i in range(n))

    blocks = []
    for r_start, r_end, cat in runs:
        if cat is None:
            continue
        actual = int((r_end - r_start).total_seconds() // 60)
        if blocks and blocks[-1][2] == cat and lunch_only(blocks[-1][1], r_start):
            blocks[-1][1] = r_end
            blocks[-1][3] += actual
            continue
        blocks.append([r_start, r_end, cat, actual])
    bill = sum(round(b[3] / 15) * 0.25 for b in blocks if b[2] == "BILL")
    nb = sum(round(b[3] / 15) * 0.25 for b in blocks if b[2] != "BILL")
    return bill, nb, blocks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", required=True, help="saved list_events JSON")
    ap.add_argument("--week-start", help="YYYY-MM-DD Monday; defaults to this week")
    ap.add_argument("--cap", type=float, default=37.5)
    args = ap.parse_args()

    events = load_events(args.json)
    if not events:
        print("No events in the file."); return 1
    tz = parse_dt(events[0]["start"]["dateTime"]).tzinfo
    today = datetime.now(tz).date()
    if args.week_start:
        monday = datetime.strptime(args.week_start, "%Y-%m-%d").date()
    else:
        monday = today - timedelta(days=today.weekday())

    kept, flagged = surviving_and_flagged(events)
    excluded_minutes = set()
    for e in events:
        title = e.get("summary", "").strip().lower()
        et = (e.get("eventType") or "").lower()
        if any(m in title for m in LUNCH_MARKERS) or et == "outofoffice":
            cur = parse_dt(e["start"]["dateTime"])
            while cur < parse_dt(e["end"]["dateTime"]):
                excluded_minutes.add(cur); cur += timedelta(minutes=1)

    names = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    days = {}
    for i, nm in enumerate(names):
        d0 = datetime.combine(monday + timedelta(days=i), datetime.min.time(), tzinfo=tz)
        days[i] = day_tally(kept, excluded_minutes, d0, d0 + timedelta(days=1))

    completed = [i for i in range(5) if (monday + timedelta(days=i)) < today and (monday + timedelta(days=i)).weekday() < 5]
    print(f"Week {monday.isoformat()} to {(monday + timedelta(days=4)).isoformat()} (UTC{tz.utcoffset(None)})")
    for i, nm in enumerate(names):
        b, nb, _ = days[i]
        print(f"{nm}: {b + nb:.2f} total  {b:.2f} billable  {nb:.2f} non-billable")

    if not completed:
        print("New week, no completed days yet.")
    else:
        tot = sum(days[i][0] + days[i][1] for i in completed)
        bill = sum(days[i][0] for i in completed)
        target = len(completed) * 7.5
        diff = tot - target
        icon = "🟢 on track" if abs(diff) <= 0.5 else ("🔵 ahead" if diff > 0 else "🟡 behind")
        last = names[completed[-1]]
        if tot == 0:
            # Guard added 17 Nov 2026: a week whose completed days hold no logged
            # hours (e.g. sick leave with an empty calendar) zeroed the billable
            # share denominator and crashed the summary line before it printed.
            print(f"Completed ({names[completed[0]]}–{last}): 0.00 total logged, no billable share "
                  f"to compute; target {target:.2f} by {last} → {diff:+.2f} {icon}")
        else:
            print(f"Completed ({names[completed[0]]}–{last}): {tot:.2f} total, {bill:.2f} billable "
                  f"({(bill / tot * 100):.0f}%), target {target:.2f} by {last} → {diff:+.2f} {icon}")

    ti = (today - monday).days
    if 0 <= ti < 5:
        b, nb, _ = days[ti]
        print(f"Today booked: {b + nb:.2f} ({b:.2f} billable, {nb:.2f} non-billable)")
    booked_future = sum(days[i][0] + days[i][1] for i in range(5) if i > ti)
    done = sum(days[i][0] + days[i][1] for i in completed)
    booked_today = (days[ti][0] + days[ti][1]) if 0 <= ti < 5 else 0.0
    proj = done + booked_today + booked_future
    print(f"Week projected with current bookings: {proj:.2f} / {args.cap} ({proj - args.cap:+.2f})")
    if flagged:
        print("Flags:")
        for f in flagged:
            print(f"  - {f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
