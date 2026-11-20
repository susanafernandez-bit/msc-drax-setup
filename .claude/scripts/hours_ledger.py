#!/usr/bin/env python3
"""
Hours ledger: the stored, append-only record of Lexie's billable time per account.

WHY THIS EXISTS
On 29 July 2026 five daily-brief runs over the SAME closed days returned DEF July
month-to-date as 59.25h, ~60.75h, 62.75h, 62.75h and 54.50h. An 8.25h spread on days
that had already finished. That figure feeds the 3 August EBR right-size case, so a
number that moves cannot carry the argument.

The cause was not a bad rule. It was that the rules lived in prose across three skill
files and were re-applied by hand every run, so overlap resolution came out differently
each pass. Storing the answer without making the calculation mechanical would only have
frozen one arbitrary answer, which is worse: a stored figure is stable, and stability
reads as trustworthy.

So the split matches build_timesheet.py. This script owns the arithmetic (classify,
resolve overlaps, merge, round, store). The caller owns the judgement (which calendar to
read, what a Salesforce difference means, whether a block was actually worked).

ONCE A DAY IS STORED IT DOES NOT MOVE. That is the whole point, and it is enforced:
`append` refuses to rewrite a date already present unless --force is passed.

ONE GUARD --force DOES NOT OVERRIDE. A shared-account meeting (see split_rules in the
config) divides one block between two accounts, and every share has to land on a whole
quarter hour. When it will not divide, `append` refuses the day for ALL accounts and asks
Lexie which account takes the odd quarter. Set 6 Aug 2026 on her instruction: the other
guards protect a figure already stored, this one protects a figure that would be invented,
and a silent default would bill the same assumption to a client indefinitely.

A SECOND, SAME-KIND GUARD (23 Oct 2026): the ledger records FINISHED days only. `append`
refuses any --through that reaches today or later, and --force does not override it. This
closes the 20 Oct 2026 hole: a run with no --through defaulted to month-end and stored
22-30 Oct as forecasts from Tuesday's calendar, which then sat as locked "actuals" the
morning runs could never correct. `purge-future` is the cleaner for that class of entry.

THE STORE
One JSON file per account per month, next to that account's markdown ledgers:
    <account folder>/Monthly Ledgers/.store/YYYY-MM-<CODE>.json
JSON, not markdown, because the markdown ledger is a rendered report for humans and
re-parsing a hand-edited table is how a stored figure gets silently corrupted. The
markdown is generated FROM the store by `render`, never the reverse.

COMMANDS
    append  <events.json> --month YYYY-MM [--through YYYY-MM-DD] [--force] [--dry-run]
            Classify events and store any date not already held.
    render  --month YYYY-MM [--code DEF]
            Write the markdown ledger(s) from the store.
    read    --month YYYY-MM [--code DEF] [--through YYYY-MM-DD] [--json]
            Print stored totals. This is what the daily brief calls instead of recomputing.
    verify  <events.json> --month YYYY-MM [--code DEF]
            Recompute from the calendar and DIFF against the store without writing.
            Use to prove a change to the rules did not silently move a closed month.
    purge-future --month YYYY-MM [--from YYYY-MM-DD] [--reason "..."]
            Remove stored days dated on or after the cutoff (default: today). The
            brief runs this every morning as self-healing; --from is a reset and
            the audit entry records the reason.

events.json is the raw Google Calendar MCP output: a bare list, {"result": [...]},
or {"events": [...]} (the gateway's shape since 29 October 2026).
Multiple fetches can be concatenated; duplicate event ids are dropped.

Exit codes: 0 ok · 1 refused (guard tripped, nothing written) · 2 bad input/usage
"""

import argparse
import collections
import csv
import datetime as dt
import glob
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from email_age import region_holidays  # noqa: E402
from sf_milestone import current_milestone as _sf_current_milestone  # noqa: E402

# One region holiday list, owned by email_age.py/public_holidays.json. The
# forecast counts true working days, so a public holiday stops counting as work.
HOLIDAYS = region_holidays()

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CONFIG_PATH = os.path.join(HERE, "hours_ledger_config.json")
CONSULTANT_PATH = os.path.join(os.path.dirname(HERE), ".consultant")


def _load_consultant():
    """Read identity (email, Salesforce resource name) from .consultant."""
    try:
        with open(CONSULTANT_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, KeyError, json.JSONDecodeError):
        return {}


_CONSULTANT = _load_consultant()
LEXIE = _CONSULTANT.get("email", "")
SELF_RESOURCE = _CONSULTANT.get("sf_resource_name", "")

# A day whose events look truncated rather than genuinely empty. See guard 2.
MIN_EVENTS_FOR_A_WEEKDAY = 1


# ----------------------------------------------------------------------------
# config
# ----------------------------------------------------------------------------

def load_config():
    with open(CONFIG_PATH, encoding="utf-8") as fh:
        cfg = json.load(fh)
    for acct in cfg["accounts"]:
        terms = list(acct["names"]) + list(acct["aliases"])
        # Longest first so a full client name is reported rather than its short alias.
        terms.sort(key=len, reverse=True)
        acct["_patterns"] = [
            (t, re.compile(r"(?<![A-Za-z0-9])" + re.escape(t) + r"(?![A-Za-z0-9])", re.I))
            for t in terms
        ]
        acct["_alias_set"] = {a.lower() for a in acct["aliases"]}
        acct["_domains"] = {d.lower().lstrip("@") for d in acct.get("domains", [])}

    # The set of prefixes meaning worked, chargeable client time. `billable_prefix`
    # stays the single CAP-BEARING prefix, because only Assist Core has a monthly
    # package cap. Falls back to that one value so an older config still loads.
    cfg["_billable_prefixes"] = set(
        cfg.get("billable_prefixes") or [cfg["billable_prefix"]])

    # Split rules are validated here rather than at use, so a bad ratio fails loudly on
    # the next run instead of quietly posting the wrong hours to two accounts.
    codes = {a["code"] for a in cfg["accounts"]}
    for rule in cfg.get("split_rules", []):
        total = round(sum(rule["shares"].values()), 6)
        if total != 1.0:
            raise SystemExit("split rule %r shares sum to %s, must be 1.0"
                             % (rule["id"], total))
        for code in rule["shares"]:
            if code not in codes:
                raise SystemExit("split rule %r names unknown account %r"
                                 % (rule["id"], code))
        if len(rule["shares"]) < 2:
            raise SystemExit("split rule %r shares fewer than 2 accounts, so it is not a "
                             "split — use the alias table instead" % rule["id"])
        rule["_match"] = [m.lower() for m in rule["match_any"]]
    return cfg


# ----------------------------------------------------------------------------
# event classification
# ----------------------------------------------------------------------------

def parse_events(raw):
    """Accept a bare list, {"result": [...]}, {"events": [...]}, or a list of
    either. Dedupe on id. The gateway returned {"result": [...]} until
    29 October 2026, then {"events": [...]}; both are accepted so a gateway
    change never blocks the ledger append again."""
    out, seen = [], set()

    def add_all(items):
        for ev in items:
            key = ev.get("id") or json.dumps(ev, sort_keys=True)
            if key not in seen:
                seen.add(key)
                out.append(ev)

    if isinstance(raw, dict):
        raw = [raw]
    for chunk in raw:
        if (isinstance(chunk, dict) and "start" not in chunk
                and ("result" in chunk or "events" in chunk)):
            add_all(chunk.get("result") or chunk.get("events") or [])
        elif isinstance(chunk, dict):
            add_all([chunk])
        elif isinstance(chunk, list):
            add_all(chunk)
    return out


def event_times(ev):
    """Return (start, end) as naive local datetimes, or (None, None) for all-day.

    All-day events carry {"date": ...} with no time. Every one seen so far is a
    marker, not worked time (leave, working location, holidays), and giving one a
    duration would bill a whole day. They are dropped with a reason instead.
    """
    s, e = ev.get("start") or {}, ev.get("end") or {}
    if "dateTime" not in s or "dateTime" not in e:
        return None, None

    def conv(stamp):
        # "2026-07-20T05:30:00+10:00" -> naive local. Python 3.9's fromisoformat
        # cannot read a trailing "Z", so normalise it first.
        if stamp.endswith("Z"):
            stamp = stamp[:-1] + "+00:00"
        d = dt.datetime.fromisoformat(stamp)
        if d.tzinfo is not None:
            d = d.astimezone().replace(tzinfo=None) if False else d.replace(tzinfo=None)
        return d

    # Note: the offset is kept as written, not converted. Every event carries the
    # offset of the timezone it was created in, and Lexie's calendar is AEST. An
    # event written +10:00 IS 5:30am her time; shifting it to UTC and back would be
    # a no-op at best and an off-by-one-day at worst near midnight.
    return conv(s["dateTime"]), conv(e["dateTime"])


def split_prefix(title):
    """'C | DEF OCR' -> ('C', 'DEF OCR'). No prefix -> (None, title)."""
    t = (title or "").strip()
    if "|" not in t:
        return None, t
    head, rest = t.split("|", 1)
    head = head.strip()
    # A prefix is a short token, not a sentence. 'Client x Zendesk | Go Live'
    # has a pipe but no prefix.
    if head and len(head) <= 4 and " " not in head:
        return head.upper(), rest.strip()
    return None, t


def rsvp_status(ev):
    """Lexie's response, or None when the event has no attendee list."""
    for att in (ev.get("attendees") or []):
        if att.get("self") or att.get("email") == LEXIE:
            return att.get("responseStatus")
    return None


def attendee_domains(ev):
    """External attendee domains, lowercased. Zendesk's own and room resources dropped.

    Room bookings are attendees too and their domain is resource.calendar.google.com,
    so they have to go or every room-booked meeting would look like it had an external
    party in it.
    """
    out = set()
    for att in (ev.get("attendees") or []):
        email = (att.get("email") or "").lower()
        if "@" not in email:
            continue
        dom = email.rsplit("@", 1)[1]
        if dom == "zendesk.com" or dom.endswith("resource.calendar.google.com"):
            continue
        out.add(dom)
    return out


def classify(ev, cfg):
    """Decide what one event is. Returns a dict, never raises.

    Order matters and mirrors the skill prose:
      1. structural drops (all-day, cancelled, working-location/OOO types)
      2. non-billable PREFIX  <- before the account name, always
      3. exclude keywords
      4. RSVP, for invited events only
      5. SPLIT rules, before the account match  <- see the note at step 5
      6. account match on name OR project alias
      7. account match on ATTENDEE DOMAIN, only if the title matched nothing
    """
    title = ev.get("summary") or ""
    start, end = event_times(ev)
    res = {
        "id": ev.get("id"),
        "title": title.strip(),
        "start": start,
        "end": end,
        "code": None,
        "billable": False,
        "reason": None,
        "matched_on": None,
        "kind": None,
        "split": None,
    }

    if (ev.get("status") or "").lower() == "cancelled":
        res["reason"] = "cancelled event"
        return res
    if ev.get("event_type") in cfg["exclude_event_types"]:
        res["reason"] = "event type %s" % ev.get("event_type")
        return res
    if start is None:
        res["reason"] = "all-day event (marker, not worked time)"
        return res
    if end <= start:
        res["reason"] = "zero or negative duration"
        return res

    prefix, body = split_prefix(title)

    # 2. Prefix wins over the account name.
    if prefix and prefix in cfg["nonbillable_prefixes"]:
        res["reason"] = cfg["nonbillable_prefixes"][prefix]
        res["kind"] = prefix
        return res

    # 3a. Absence keywords catch UNPREFIXED absence blocks only ('[client]
    #     is off', 'lunch', a bare 'travel' day). A billable 'C |'/'EAC |'
    #     prefix is Lexie's own statement that the block is client work, and
    #     it wins, same principle as booking_notices below. This was a real
    #     bug, found 9 Nov 2026 while force-refreshing the fixed calendar:
    #     an onsite week (early Nov 2026) billed to the timesheet while the
    #     ledger dropped its prefixed travel and onsite blocks, plus one
    #     prefixed travel-request block (0.50h), on the 'travel' keyword.
    #     Non-billable prefixes never reach here (step 2 already returned),
    #     so this guard only affects billable-prefixed titles, which is
    #     exactly the intent.
    low = title.lower()
    if prefix not in cfg["_billable_prefixes"]:
        for kw in cfg["exclude_keywords"]:
            if kw in low:
                res["reason"] = "excluded keyword %r" % kw
                return res

    # 3b. Booking notices are NOT absence markers. "(Do Not Book)" tells colleagues to
    #     keep off the block; it says nothing about whether the time was worked. So a
    #     'C |' prefix overrides it, on the same principle that the prefix beats the
    #     account name: the prefix is Lexie's own statement of what the block is.
    #     Unprefixed, it still excludes — a bare protective block is not client work.
    #     This was a real bug: 'C | JKL WIP Prep (Do Not Book)' (29 Jul, 0.5h) was
    #     dropped as if it were a lunch marker, and the reconciliation then blamed an
    #     uncalendared block for a difference the classifier had caused. Fixed 3 Aug 2026.
    if prefix not in cfg["_billable_prefixes"]:
        for kw in cfg.get("booking_notices", []):
            if kw in low:
                res["reason"] = "booking notice %r, no billable prefix" % kw
                return res

    # 4. RSVP applies to INVITED events only. Lexie's own blocks have no RSVP and
    #    are real worked time; dropping them for lacking "accepted" was a real bug.
    status = rsvp_status(ev)
    organiser_self = bool((ev.get("organizer") or {}).get("self"))
    if status is not None and not organiser_self and status != "accepted":
        res["reason"] = "not accepted (RSVP %s)" % status
        return res

    # 4b. 'tentative' excludes even when Lexie ORGANISED it. The organiser_self
    #     escape above exists for her solo blocks, which carry no RSVP at all
    #     (status is None) — it was never meant to keep a meeting she explicitly
    #     marked "maybe". Lexie books meetings for other people to attend, so an
    #     event she created and did not join is a normal case, not an oddity.
    #     This was a real bug (found 10 Aug 2026): a client WIP block
    #     (0.5h) was organised by her, marked tentative, and existed so a
    #     colleague could meet the client — she was not in it. It billed to the
    #     client in the month the account moved to another consultant. A 'C |' prefix +
    #     attendees + tentative is
    #     the signature: she set it up and did not attend.
    if status == "tentative":
        res["reason"] = "tentative RSVP (\"maybe\") — not attended"
        return res

    # 5. Split rules, and they MUST come before the account loop. That loop returns on
    #    the first account whose name appears, and the config order decides which that is,
    #    so a shared block naming two accounts would have gone 100% to whichever
    #    sat first in the config, with nothing flagged. A shared block belongs to
    #    two accounts by rule, not to
    #    whichever one happens to be listed first.
    for rule in cfg.get("split_rules", []):
        if not any(m in low for m in rule["_match"]):
            continue
        # A split ALSO requires the title to NAME every account it splits between, on the
        # same word boundaries as the alias table. The meeting-family name alone is not
        # enough: the same meeting-family title with either account's name in it is
        # a real single-account title from the Salesforce exports, and splitting
        # those would move approved hours off the account they were billed to. Confirmed
        # by Lexie 6 Aug 2026: she organises the series, so the title is the control.
        named = all(
            any(pat.search(title) for _, pat in account_by_code(cfg, code)["_patterns"])
            for code in rule["shares"]
        )
        if not named:
            continue
        res["billable"] = True
        # Grouped under the first share code purely so overlap resolution has somewhere to
        # put it. day_rows then re-emits it as one row per account, so this is never the
        # code it ends up billed to.
        res["code"] = sorted(rule["shares"])[0]
        res["matched_on"] = rule["id"]
        res["kind"] = "split"
        res["split"] = {"id": rule["id"], "shares": dict(rule["shares"])}
        return res

    # 6. Account match. Search the whole title: a client name can sit after the pipe.
    #
    #    ACTIVE ACCOUNTS ARE TRIED FIRST, inactive ones only if none matched. Added
    #    17 Aug 2026. Until then this was one pass in config order, so a handed-over
    #    account listed above a live one won any contested title: a handed-over
    #    account carried an alias of a live account's project, so a block titled for
    #    the live account billed to the handed-over one with nothing flagged.
    #    Removing that alias fixed the instance; this
    #    fixes the class, because config order is not a statement of precedence.
    #
    #    Inactive accounts are still matched in the second pass rather than skipped.
    #    They must be: their history is re-read every time a past month is re-run, and
    #    a handed-over account's months before the transfer are still the consultant's
    #    to report. Skipping them would turn every historical client block into
    #    "C-prefixed but no account matched" and move
    #    approved hours off the account they were billed to.
    for want_active in (True, False):
        for acct in cfg["accounts"]:
            if bool(acct.get("active")) is not want_active:
                continue
            for term, pat in acct["_patterns"]:
                if pat.search(title):
                    res["code"] = acct["code"]
                    res["billable"] = True
                    res["matched_on"] = term
                    res["kind"] = ("alias" if term.lower() in acct["_alias_set"]
                                   else "name")
                    return res

    # 7. Attendee domain, and ONLY once the title has matched nothing. A meeting full of
    #    the customer's own staff is client work whatever it is called, and Lexie does not
    #    write the titles on meetings she is invited to.
    #
    #    This was a real bug (found 24 Aug 2026 by Lexie): a roadmap session ran 90
    #    minutes with six of the customer's own staff as attendees and a description
    #    naming the customer x Zendesk. No prefix, no account name, so it fell through
    #    to "no account name or alias in title" and 1.5h of client time was filed as
    #    an Internal Meeting. Same reasoning that already makes a title reading
    #    '[Internal] Bi-weekly Client Account Team Sync' billable: the words in the
    #    title are not Lexie's.
    #
    #    Deliberately LAST. It cannot override a non-billable prefix (step 2 already
    #    returned) and it cannot override a title that named an account, so a
    #    Training-prefixed client block stays Training and a block titled for one
    #    account with another's guests stays the titled account's. Active
    #    accounts before inactive, for the same reason as step 6.
    #
    #    A domain matching MORE THAN ONE account is never guessed at. It cannot happen on
    #    today's config, but a shared parent domain or a future split rule could do it, and
    #    silently picking the first would be the exact failure step 5 exists to prevent.
    doms = attendee_domains(ev)
    if doms:
        for want_active in (True, False):
            hits = [a for a in cfg["accounts"]
                    if bool(a.get("active")) is want_active and (a["_domains"] & doms)]
            if len(hits) > 1:
                res["reason"] = ("attendee domain %s matches %s — AMBIGUOUS, assign by hand"
                                 % (sorted(doms), sorted(a["code"] for a in hits)))
                res["kind"] = "ambiguous_domain"
                return res
            if hits:
                acct = hits[0]
                res["code"] = acct["code"]
                res["billable"] = True
                res["matched_on"] = sorted(acct["_domains"] & doms)[0]
                res["kind"] = "domain"
                return res

    if prefix in cfg["_billable_prefixes"]:
        # A billable prefix with no recognisable account. Never guessed at, and never
        # silently dropped either: this is exactly how an alias goes missing from the
        # config. Extended to every billable prefix on 17 Aug 2026, when 'EAC' was
        # added: before that an 'EAC | UVW' block fell through to "no account name or
        # alias in title" and left the weekly total without even a warning, which is
        # the silent-drop failure this branch exists to prevent.
        res["reason"] = ("%s-prefixed but no account matched — CHECK THE ALIAS TABLE"
                         % prefix)
        res["kind"] = "unmatched_client"
        return res

    res["reason"] = "no account name or alias in title"
    return res


# ----------------------------------------------------------------------------
# overlap, merge, round
# ----------------------------------------------------------------------------

def resolve_overlaps(items):
    """Count each clock-minute once, per account.

    Deterministic, which is the fix for the drifting figure. Minute-level sweep:
    build the set of minutes each surviving event covers, then give any contested
    minute to exactly one event by a fixed precedence.

    Precedence, highest first:
      1. an accepted meeting (has attendees) over a solo focus/config block
      2. the more specific title (matched on the account NAME over a bare alias)
      3. the longer event
      4. the event id, so a tie is still resolved the same way every run
    """
    def rank(it):
        has_attendees = 1 if it.get("_has_attendees") else 0
        specific = 1 if it.get("kind") == "name" else 0
        return (-has_attendees, -specific, -(it["end"] - it["start"]).total_seconds(),
                str(it.get("id") or ""))

    ordered = sorted(items, key=rank)
    claimed = set()
    for it in ordered:
        minutes = int((it["end"] - it["start"]).total_seconds() // 60)
        base = it["start"]
        mine = set()
        for m in range(minutes):
            stamp = base + dt.timedelta(minutes=m)
            if stamp not in claimed:
                claimed.add(stamp)
                mine.add(stamp)
        it["_minutes"] = sorted(mine)
    return [it for it in ordered if it["_minutes"]]


def merge_and_round(items):
    """Merge back-to-back same-account blocks, then round each to the nearest quarter.

    round(minutes / 15) * 0.25, matching weekly-timesheet exactly so the two always
    reconcile. Merging happens per account and never across accounts: merging unlike
    clients and rounding the combined block drops time and makes the tables disagree.

    Rounding AFTER merging is deliberate. Three abutting 10-minute blocks are half an
    hour of continuous work, not three zeros.
    """
    if not items:
        return []

    # Rebuild contiguous runs from the claimed minutes, so a block that lost its
    # middle to an overlapping meeting becomes two runs rather than one long one.
    runs = []
    for it in items:
        mins = it["_minutes"]
        run_start = mins[0]
        prev = mins[0]
        for m in mins[1:]:
            if (m - prev).total_seconds() == 60:
                prev = m
                continue
            runs.append((run_start, prev + dt.timedelta(minutes=1), it))
            run_start = prev = m
        runs.append((run_start, prev + dt.timedelta(minutes=1), it))

    runs.sort(key=lambda r: (r[0], r[1]))

    merged = []
    for start, end, it in runs:
        # A split block stays standalone. It has to be rounded on its own span before it
        # can be halved, and absorbing an abutting solo block would round the pair and
        # leave nothing clean to divide.
        split_id = (it.get("split") or {}).get("id")
        joinable = (merged and merged[-1]["end"] == start
                    and merged[-1]["split_id"] == split_id)
        if joinable:
            merged[-1]["end"] = end
            merged[-1]["events"].append(it)
        else:
            merged.append({"start": start, "end": end, "events": [it],
                           "split_id": split_id})

    for blk in merged:
        mins = (blk["end"] - blk["start"]).total_seconds() / 60.0
        blk["hours"] = round(mins / 15.0) * 0.25
    return [b for b in merged if b["hours"] > 0]


class UnevenSplit(Exception):
    """A shared block that will not divide into loggable quarter-hours.

    Raised rather than resolved, on Lexie's instruction (6 Aug 2026): "if it does, flag
    it first with me". The alternative was a tie-break rule, always giving the odd
    quarter to one account, and she called that too much of an assumption. It is: the
    account that took more of a session is a judgement only the person in the room can
    make, and a silent default would quietly bill it the same way forever.

    In practice this should be rare. The series is 30 minutes (0.25 each) and stretches
    to 60 (0.5 each). It is 45- and 75-minute blocks that do not divide.
    """

    def __init__(self, hours, shares, parts, leftover):
        self.hours, self.shares = hours, shares
        self.parts, self.leftover = parts, leftover
        super().__init__(
            "%.2fh does not divide %s into quarter-hours: %s leaves %.2fh unallocated"
            % (hours, "/".join("%d%%" % round(f * 100) for _, f in sorted(shares.items())),
               ", ".join("%s %.2f" % (c, h) for c, h in sorted(parts.items())), leftover))


def split_hours(hours, shares):
    """Divide one rounded block between the accounts that share it.

    Each share must land on a whole quarter-hour, because a quarter hour is the smallest
    figure that can be logged. 30 min -> 0.25 each. 60 min -> 0.5 each. A 45-minute block
    rounds to 0.75h and halves to 0.375, which is not loggable, so it raises UnevenSplit
    for Lexie to decide rather than being resolved here.
    """
    out = {}
    for code, frac in sorted(shares.items()):
        out[code] = round(math.floor(round(hours * frac, 6) / 0.25) * 0.25, 2)
    leftover = round(hours - sum(out.values()), 2)
    if leftover > 0.001 or any(h <= 0 for h in out.values()):
        raise UnevenSplit(hours, shares, out, leftover)
    return out


# Prep/post/notes blocks are meeting-time even with no attendees: they are tied
# to a client session. Used by the forecast's meeting-vs-ad-hoc split only.
MEETING_KEYWORDS = ("prep", "post", "notes", "review", "recap")


def block_is_meeting(blk):
    """A billable block is meeting-time if any of its events has attendees, or any
    title carries a prep/post/notes/review/recap keyword. The rest is ad-hoc."""
    for e in blk["events"]:
        if e.get("_has_attendees"):
            return True
        title = (e.get("title") or "").lower()
        if any(k in title for k in MEETING_KEYWORDS):
            return True
    return False


def day_rows(events, cfg, with_kind=False):
    """Classify a day's events and return (rows, dropped, warnings, blocked) for that day.

    A split event produces one row PER account it is shared with. It is grouped under one
    of its codes for overlap purposes (so a solo block sitting under the meeting still
    loses its contested minutes), but it is never merged into a neighbouring block:
    merging would round the combined span and there would be nothing left to halve.

    `blocked` holds shared blocks that would not divide into quarter-hours. They are NOT
    stored and NOT guessed at: the day is refused so Lexie decides the odd quarter. That
    is stricter than the rest of this script deliberately, because the alternative is
    billing an assumption to a client for as long as nobody notices.

    `with_kind` (for the forecast) tags each row with a `meeting` boolean so the caller
    can split meeting vs ad-hoc time. Stored rows are unchanged when it is False.
    """
    classified = [classify(ev, cfg) for ev in events]
    for c, ev in zip(classified, events):
        c["_has_attendees"] = bool(ev.get("attendees"))

    warnings = [
        "%s — %s" % (c["title"], c["reason"])
        for c in classified if c.get("kind") == "unmatched_client"
    ]
    blocked = []
    dropped = [
        {"title": c["title"], "reason": c["reason"]}
        for c in classified if not c["billable"]
    ]

    rows = []
    by_code = collections.defaultdict(list)
    for c in classified:
        if c["billable"]:
            by_code[c["code"]].append(c)

    for code, items in by_code.items():
        for blk in merge_and_round(resolve_overlaps(items)):
            titles, seen = [], set()
            for e in blk["events"]:
                if e["title"] not in seen:
                    seen.add(e["title"])
                    titles.append(e["title"])
            row = {
                "code": code,
                "start": blk["start"].strftime("%H:%M"),
                "end": blk["end"].strftime("%H:%M"),
                "hours": blk["hours"],
                "activity": " / ".join(titles),
                "matched_on": sorted({e["matched_on"] for e in blk["events"]}),
            }
            if with_kind:
                row["meeting"] = block_is_meeting(blk)

            split = blk["events"][0].get("split") if blk["split_id"] else None
            if not split:
                rows.append(row)
                continue

            # One shared block, one row per account, each carrying its own share and
            # saying so in the activity text. The other account is named on the row so
            # the ledger explains itself without needing this config open beside it.
            try:
                parts = split_hours(blk["hours"], split["shares"])
            except UnevenSplit as exc:
                blocked.append({
                    "title": row["activity"],
                    "start": row["start"], "end": row["end"],
                    "hours": blk["hours"], "rule": split["id"],
                    "detail": str(exc),
                })
                continue
            for share_code, hours in sorted(parts.items()):
                others = sorted(c for c in parts if c != share_code)
                rows.append(dict(row, code=share_code, hours=hours,
                                 activity="%s (split with %s, %d%% of %.2fh)"
                                 % (row["activity"], ", ".join(others),
                                    round(split["shares"][share_code] * 100),
                                    blk["hours"])))
    rows.sort(key=lambda r: (r["code"], r["start"]))
    return rows, dropped, warnings, blocked


# ----------------------------------------------------------------------------
# store
# ----------------------------------------------------------------------------

def store_path(cfg, code, month):
    acct = account_by_code(cfg, code)
    return os.path.join(ROOT, acct["folder"], "Monthly Ledgers", ".store",
                        "%s-%s.json" % (month, code))


def title_mentions(acct, title):
    """Does this title name the account (or one of its aliases)?

    Used only to decide which EXCLUDED events belong on which account's ledger. An
    exclusion is worth showing where it could plausibly have been billed to that
    account: `T | DEF OCR` belongs on DEF's ledger as a visible decision, whereas
    `Home` belongs on nobody's. Without this filter every ledger listed every other
    account's exclusions, which made the table noise instead of an audit trail.
    """
    return any(pat.search(title or "") for _, pat in acct["_patterns"])


def account_by_code(cfg, code):
    for a in cfg["accounts"]:
        if a["code"] == code.upper():
            return a
    raise SystemExit("unknown account code %r — add it to hours_ledger_config.json" % code)


def load_store(cfg, code, month):
    path = store_path(cfg, code, month)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return {"code": code, "month": month, "days": {}, "audit": []}


def save_store(cfg, code, month, store):
    path = store_path(cfg, code, month)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=2, sort_keys=True)
    os.replace(tmp, path)          # atomic: never leaves a half-written ledger


def month_bounds(month):
    y, m = (int(x) for x in month.split("-"))
    first = dt.date(y, m, 1)
    last = dt.date(y + (m == 12), (m % 12) + 1, 1) - dt.timedelta(days=1)
    return first, last


def weekdays_in(first, last):
    d, out = first, []
    while d <= last:
        if d.weekday() < 5 and d not in HOLIDAYS:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


# ----------------------------------------------------------------------------
# append
# ----------------------------------------------------------------------------

def cmd_append(args, cfg):
    with open(args.events, encoding="utf-8") as fh:
        events = parse_events(json.load(fh))
    if not events:
        print("🔴 REFUSED: no events parsed from %s. Nothing written." % args.events)
        return 1

    first, last = month_bounds(args.month)
    today = dt.date.today()
    yesterday = today - dt.timedelta(days=1)
    # Default is yesterday, NOT month-end: the ledger records finished days only.
    # Until 23 Oct 2026 the default was month-end, so a run that omitted --through
    # stored the rest of the month as forecasts (set 20 Oct, caught 23 Oct).
    through = dt.date.fromisoformat(args.through) if args.through else yesterday
    if through > last:
        through = last

    # ---- GUARD 0: finished days only, and --force does not override --------
    # A stored entry for a day that has not finished is a figure that would be
    # invented, and Guard 1 would then defend it forever: no later append can
    # move a stored day. Same class as the uneven-split guard, set 23 Oct 2026
    # after the 20 Oct run stored 22-30 Oct from Tuesday's calendar.
    if through >= today:
        print("🔴 REFUSED: --through %s reaches %s. The ledger records finished days"
              % (through, "today, which has not finished" if through == today
                 else "dates that have not happened yet"))
        print("   only, and a stored future day can never be corrected by a later")
        print("   run (Guard 1 defends it). Store through yesterday (the default)")
        print("   or earlier. Nothing written.")
        return 1

    # Bucket by date, dropping anything outside the window.
    by_date = collections.defaultdict(list)
    outside = 0
    for ev in events:
        s, _ = event_times(ev)
        if s is None:
            # All-day events have no time; attribute by start date so they can still
            # be reported as dropped rather than vanishing.
            raw = (ev.get("start") or {}).get("date")
            # The gateway sometimes puts a full timestamp in the date field
            # (seen 30 Oct 2026: "2026-10-02T00:00:00Z" on an all-day event).
            # Slice to the date part so fromisoformat cannot choke on it.
            d = dt.date.fromisoformat(raw[:10]) if raw else None
        else:
            d = s.date()
        if d is None or not (first <= d <= through):
            outside += 1
            continue
        by_date[d].append(ev)

    # ---- GUARD 2: refuse a read that looks incomplete -----------------------
    # A day with genuinely no events is normal (leave, weekend). A RUN of empty
    # weekdays in the middle of a month with events either side is a truncated
    # fetch, and writing it stores zeros as fact. Checked before anything is written.
    wd = [d for d in weekdays_in(first, through)]
    empty = [d for d in wd if len(by_date.get(d, [])) < MIN_EVENTS_FOR_A_WEEKDAY]
    interior_empty = []
    if wd:
        with_events = [d for d in wd if d not in empty]
        if with_events:
            lo, hi = min(with_events), max(with_events)
            interior_empty = [d for d in empty if lo < d < hi]

    if interior_empty:
        runs, run = [], [interior_empty[0]]
        for d in interior_empty[1:]:
            if (d - run[-1]).days <= 3:
                run.append(d)
            else:
                runs.append(run)
                run = [d]
        runs.append(run)
        longest = max(len(r) for r in runs)
        if longest >= 3 and not args.force:
            print("🔴 REFUSED: %d consecutive weekdays inside the month have no events "
                  "at all.\n   %s\n   That pattern is a truncated calendar fetch, not an "
                  "empty diary. Nothing written.\n   Re-fetch the full month unfiltered, "
                  "or pass --force if the gap is real (leave)."
                  % (longest, ", ".join(str(d) for d in interior_empty)))
            return 1

    # ---- GUARD 2b: refuse a fetch missing the most recent weekday ----------
    # Guard 2 catches a GAP of empty weekdays between days that have events.
    # It does not catch a TRUNCATED fetch that cuts off the tail. The 3 Sept
    # 2026 run handed the ledger a calendar with events on 1 September and
    # nothing on 2 September, so the last weekday in the window was empty. That
    # is not an interior gap (there is nothing after it for it to sit between),
    # so Guard 2 let it through and a one-day week was stored as fact. A working
    # day with zero timed events is essentially always a fetch failure rather
    # than an empty diary, because the calendar always holds at least the daily
    # brief block and the standup, so an empty last weekday is the signature of
    # a fetch that ended too early. --force overrides, for the rare genuine
    # case (a public holiday with every block deleted).
    if wd and not args.force:
        last_wd = wd[-1]
        if len(by_date.get(last_wd, [])) < MIN_EVENTS_FOR_A_WEEKDAY:
            print("🔴 REFUSED: the most recent weekday in the window (%s) has no "
                  "events at all." % last_wd)
            print("   The calendar always holds at least the daily brief block and "
                  "the standup on a working day, so an empty last weekday is a "
                  "truncated fetch, not an empty diary. Nothing written.")
            print("   Re-fetch the full month through %s, or pass --force if the "
                  "day was genuinely empty (e.g. a public holiday)." % through)
            return 1

    # ---- classify every day ------------------------------------------------
    per_code = collections.defaultdict(dict)
    all_warnings = []
    all_blocked = []
    for d in sorted(by_date):
        rows, dropped, warnings, blocked = day_rows(by_date[d], cfg)
        all_warnings += ["%s: %s" % (d, w) for w in warnings]
        all_blocked += [dict(b, date=d.isoformat()) for b in blocked]
        codes = {r["code"] for r in rows}
        for code in codes:
            per_code[code][d.isoformat()] = {
                "rows": [r for r in rows if r["code"] == code],
                "dropped": dropped,
                "total": round(sum(r["hours"] for r in rows if r["code"] == code), 2),
            }
        # A day with a calendar read but no billable time for an account is still a
        # KNOWN day. Recording it stops it being re-read forever as a gap.
        for acct in cfg["accounts"]:
            if acct["code"] not in codes:
                per_code[acct["code"]].setdefault(d.isoformat(), {
                    "rows": [], "dropped": dropped, "total": 0.0})

    # ---- GUARD 3: a shared block that will not divide is Lexie's call ------
    # Stops BEFORE anything is written, and --force does not override it. The other
    # guards protect a figure that is already stored; this one protects a figure that
    # would be invented. Set 6 Aug 2026: Lexie's instruction was to flag it rather than
    # default the odd quarter to one account.
    if all_blocked:
        print("🔴 REFUSED: %d shared-account block(s) will not divide into quarter-hours."
              % len(all_blocked))
        for b in all_blocked:
            print("   %s %s-%s  %s" % (b["date"], b["start"], b["end"], b["title"]))
            print("      %s" % b["detail"])
        print("   Nothing written, for ANY account, so the day is not half-stored.")
        print("   Decide which account takes the odd quarter hour, then either retitle")
        print("   the block to a single account or log those hours by hand.")
        return 1

    codes = [args.code.upper()] if args.code else [a["code"] for a in cfg["accounts"]]
    summary = []
    for code in codes:
        store = load_store(cfg, code, args.month)
        days = per_code.get(code, {})

        # ---- GUARD 1: a stored day never moves ----------------------------
        collisions = sorted(set(days) & set(store["days"]))
        changed = [d for d in collisions
                   if abs(store["days"][d]["total"] - days[d]["total"]) > 0.001]

        if collisions and not args.force:
            skipped = len(collisions)
            for d in collisions:
                days.pop(d)
            if changed:
                summary.append((code, 0, skipped, changed))
            else:
                summary.append((code, 0, skipped, []))

        added = sorted(days)
        if args.dry_run:
            tot = round(sum(v["total"] for v in days.values()), 2)
            print("   [dry-run] %-4s would add %2d day(s), %6.2fh" % (code, len(added), tot))
            continue

        if added:
            for d, payload in days.items():
                store["days"][d] = payload
            store["audit"].append({
                "action": "append",
                "dates": added,
                "through": through.isoformat(),
                "forced": bool(args.force),
            })
            save_store(cfg, code, args.month, store)

        if not (collisions and not args.force):
            summary.append((code, len(added), 0, changed if args.force else []))
        elif added:
            summary[-1] = (code, len(added), summary[-1][2], summary[-1][3])

    if args.dry_run:
        print("\nDry run. Nothing written.")
        return 0

    print("Ledger append · %s · through %s" % (args.month, through))
    print()
    for code, added, skipped, changed in summary:
        store = load_store(cfg, code, args.month)
        tot = round(sum(v["total"] for v in store["days"].values()), 2)
        bits = ["%2d day(s) added" % added]
        if skipped:
            bits.append("%d already stored, left untouched" % skipped)
        print("  %-4s %-45s stored total %6.2fh" % (code, ", ".join(bits), tot))
        if changed:
            print("       ⚠️  recompute DIFFERS from the stored figure on: %s"
                  % ", ".join(changed))
            print("       The stored value stands. Run `verify` to see the difference.")

    if outside:
        print("\n  %d event(s) outside the window, ignored." % outside)
    if all_warnings:
        print("\n⚠️  C-prefixed events that matched no account. Either the alias table")
        print("   needs the project adding, or these are not client work:")
        for w in sorted(set(all_warnings)):
            print("     - %s" % w)
    return 0


# ----------------------------------------------------------------------------
# purge-future
# ----------------------------------------------------------------------------

def cmd_purge_future(args, cfg):
    """Remove stored days dated on or after a cutoff (default: today).

    A stored entry for a day that has not finished is a forecast that Guard 1
    will defend as if it were an actual, so the class has to be removable. Two
    uses, one rule:
      - the daily brief calls this with no --from every morning, so any future-
        dated entry self-heals by the next run;
      - a --from further back is a RESET, for entries stored before their day
        finished (the 20 Oct 2026 run). The audit entry carries the reason so
        the removal is as traceable as the original write.
    Past-dated entries below the cutoff are never touched: those are Guard 1
    and --force territory, which is Lexie's call, not a rule's.
    """
    cutoff = dt.date.fromisoformat(getattr(args, "from")) if getattr(args, "from") else dt.date.today()
    codes = [args.code.upper()] if args.code else [a["code"] for a in cfg["accounts"]]
    reason = args.reason or "daily self-clean: no finished day may sit dated in the future"

    summary = []
    for code in codes:
        store = load_store(cfg, code, args.month)
        doomed = sorted(d for d in store["days"]
                        if dt.date.fromisoformat(d) >= cutoff)
        if not doomed:
            continue
        for d in doomed:
            store["days"].pop(d)
        store["audit"].append({
            "action": "purge-future",
            "dates": doomed,
            "cutoff": cutoff.isoformat(),
            "reason": reason,
        })
        save_store(cfg, code, args.month, store)
        summary.append((code, doomed))

    if not summary:
        print("Purge-future · %s · cutoff %s: nothing to remove."
              % (args.month, cutoff))
        return 0

    print("Purge-future · %s · cutoff %s" % (args.month, cutoff))
    for code, doomed in summary:
        print("  %-4s removed %d day(s): %s" % (code, len(doomed),
                                                ", ".join(doomed)))
    print("  Reason: %s" % reason)
    print("  Those days re-store from the calendar on the next append (brief Step 1b).")
    return 0


# ----------------------------------------------------------------------------
# read
# ----------------------------------------------------------------------------

def is_eac(acct):
    """True for an Expert Access engagement rather than an Assist Core account.

    EAC time is real and chargeable and belongs in the 37.5-hour week, but it never
    counts against the monthly package cap: Expert Access is a separate purchase with its own
    Salesforce project. So it is stored and reported like any account and excluded
    from every cap figure. Added 17 August 2026.

    The entitlement is not simply a smaller monthly budget, which is why there is no
    per-account budget field. An EAC cap is 2 or 2.5 hours for the LIFETIME of the
    engagement, so a monthly percentage cannot express it: a discovery session in
    August and the guidance in September would each read as comfortably inside 2.5
    while the engagement was actually spent. That figure is tracked by hand in the
    engagement profile's hours log, which is the only place it means anything.
    """
    return (acct or {}).get("kind") == "eac"


def cap_group_of(acct):
    return (acct or {}).get("cap_group")


def cap_group_codes(cfg, code):
    """Active codes sharing code's cap_group (including code). A combined
    Assist Core subscription, e.g. two airlines logged under one Certinia
    project, shares a single monthly cap, so every cap figure is computed over
    the group. Accounts without a cap_group return [code] and behave as before."""
    acct = account_by_code(cfg, code)
    g = cap_group_of(acct)
    if not g:
        return [code]
    return [a["code"] for a in cfg["accounts"]
            if a.get("active") and a.get("cap_group") == g]


def group_budget(cfg, group_codes, default):
    """One budget for the whole cap_group: the member with an explicit
    monthly_budget_hours, else the global default. Never the sum, because a
    combined subscription buys one package, not one per account."""
    for gc in group_codes:
        b = (account_by_code(cfg, gc) or {}).get("monthly_budget_hours")
        if b is not None:
            return b
    return default


def cmd_read(args, cfg):
    # EAC engagements are NOT filtered out here. The time is real and Lexie needs to
    # see it; what it must not carry is a percentage of 28, and that is handled at the
    # display instead (is_eac -> pct None, printed as n/a). Filtering here was tried
    # first on 17 Aug 2026 and was wrong: it hid stored EAC hours completely, which is
    # the same silent-drop this whole change set exists to remove.
    codes = [args.code.upper()] if args.code else [a["code"] for a in cfg["accounts"]
                                                   if a.get("active")]
    through = dt.date.fromisoformat(args.through) if args.through else None
    global_budget = cfg["monthly_budget_hours"]

    out = {}
    for code in codes:
        acct_entry = account_by_code(cfg, code)
        budget = (acct_entry or {}).get("monthly_budget_hours", global_budget)
        store = load_store(cfg, code, args.month)
        days = store["days"]
        if through:
            days = {d: v for d, v in days.items() if dt.date.fromisoformat(d) <= through}
        total = round(sum(v["total"] for v in days.values()), 2)
        dated = sorted(d for d, v in days.items() if v["total"] > 0)
        grp = cap_group_of(acct_entry)
        group_codes = cap_group_codes(cfg, code) if grp else None
        # Combined total across the cap_group (a shared cap). Non-grouped
        # accounts: group_total == total.
        if grp:
            group_total = 0.0
            for gc in group_codes:
                gstore = load_store(cfg, gc, args.month)
                gdays = gstore["days"]
                if through:
                    gdays = {d: v for d, v in gdays.items()
                             if dt.date.fromisoformat(d) <= through}
                group_total += sum(v["total"] for v in gdays.values())
            group_total = round(group_total, 2)
            budget = group_budget(cfg, group_codes, global_budget)
        else:
            group_total = total
        out[code] = {
            "total": total,
            "budget": budget,
            "is_eac": is_eac(acct_entry),
            "cap_group": grp,
            "group_codes": group_codes,
            "group_total": group_total,
            # pct is against the cap_group total (a combined subscription), not
            # the single account, so a shared cap reports combined usage.
            # None for an EAC engagement, and deliberately not 0: a caller must not be
            # able to read "0% of cap" off a figure that has no monthly cap at all.
            "pct_of_budget": (None if is_eac(acct_entry)
                              else (round(100.0 * group_total / budget, 1) if budget else None)),
            "days_stored": len(days),
            "days_with_time": len(dated),
            "first_billable_day": dated[0] if dated else None,
            "last_billable_day": dated[-1] if dated else None,
        }

    if args.json:
        print(json.dumps(out, indent=2, sort_keys=True))
        return 0

    print("Stored ledger · %s%s" % (args.month, (" · through %s" % through) if through else ""))
    print()
    print("  %-5s %9s %9s  %s" % ("Acct", "Stored", "% of cap", "Days"))
    for code, v in out.items():
        pct = "     n/a" if v["is_eac"] else "%8s" % v["pct_of_budget"]
        print("  %-5s %8.2fh %s%s  %d stored, %d with time"
              % (code, v["total"], pct, " " if v["is_eac"] else "%",
                 v["days_stored"], v["days_with_time"]))
    if any(v["is_eac"] for v in out.values()):
        print()
        print("  n/a = Expert Access engagement. Counts towards the 37.5-hour week,")
        print("  never against a package cap. Its own 2h or 2.5h entitlement is per")
        print("  engagement, not per month, and is tracked in the engagement profile.")
    print()
    print("  Basis: Lexie's calendar-derived time only. NOT the client-facing figure,")
    print("  which is all resources, by Milestone, from Salesforce.")
    return 0


# ----------------------------------------------------------------------------
# verify
# ----------------------------------------------------------------------------

def cmd_verify(args, cfg):
    with open(args.events, encoding="utf-8") as fh:
        events = parse_events(json.load(fh))
    first, last = month_bounds(args.month)

    by_date = collections.defaultdict(list)
    for ev in events:
        s, _ = event_times(ev)
        if s is None:
            continue
        if first <= s.date() <= last:
            by_date[s.date()].append(ev)

    fresh = collections.defaultdict(dict)
    blocked = []
    for d in sorted(by_date):
        rows, _, _, day_blocked = day_rows(by_date[d], cfg)
        blocked += [dict(b, date=d.isoformat()) for b in day_blocked]
        for code in {r["code"] for r in rows}:
            fresh[code][d.isoformat()] = round(
                sum(r["hours"] for r in rows if r["code"] == code), 2)

    # verify writes nothing, so an undividable block is reported and the day carries on
    # being compared. It WILL show as drift on both accounts, which is the honest answer:
    # the recompute genuinely cannot reproduce those hours without a decision.
    if blocked:
        print("⚠️  %d shared-account block(s) will not divide into quarter-hours, so the"
              % len(blocked))
        print("   recompute excludes them and the days below will show as drift:")
        for b in blocked:
            print("     %s %s-%s  %.2fh  %s" % (b["date"], b["start"], b["end"],
                                                b["hours"], b["title"]))
        print()

    codes = [args.code.upper()] if args.code else [a["code"] for a in cfg["accounts"]]
    drift = 0
    for code in codes:
        store = load_store(cfg, code, args.month)
        stored = {d: v["total"] for d, v in store["days"].items() if v["total"] > 0}
        recomputed = fresh.get(code, {})
        if not stored and not recomputed:
            continue

        diffs = []
        for d in sorted(set(stored) | set(recomputed)):
            a, b = stored.get(d, 0.0), recomputed.get(d, 0.0)
            if abs(a - b) > 0.001:
                diffs.append((d, a, b))

        st, rc = round(sum(stored.values()), 2), round(sum(recomputed.values()), 2)
        mark = "🟢" if not diffs else "🔴"
        print("%s %-4s stored %6.2fh · recomputed %6.2fh · %d day(s) differ"
              % (mark, code, st, rc, len(diffs)))
        for d, a, b in diffs:
            print("     %s  stored %5.2f  recomputed %5.2f  (%+.2f)" % (d, a, b, b - a))
        drift += len(diffs)

    print()
    if drift:
        print("🔴 %d day(s) differ. The store was NOT changed." % drift)
        print("   A difference is not automatically the store being wrong: it can also be")
        print("   a calendar event edited after the fact. Check the day before forcing.")
        return 1
    print("🟢 Store matches a fresh recompute exactly. Nothing to do.")
    return 0


# ----------------------------------------------------------------------------
# salesforce source (for the forecast's spent-so-far)
# ----------------------------------------------------------------------------
# The cap sits against the Salesforce Milestone, not the calendar month, and
# the package is shared across all Assist resources. So the forecast's
# spent-so-far reads the per-account CSV that refresh_salesforce_hours.py
# writes, splits your time from other resources, and uses the current
# Milestone. The calendar store (you only, daily) stays as the fallback when
# no Salesforce CSV exists yet.

SF_MONTH_RE = re.compile(r"^Month\s+(\d+)$")
SF_RESOURCE_SELF = SELF_RESOURCE


def salesforce_csv_path(cfg, code):
    acct = account_by_code(cfg, code)
    if acct is None:
        return None
    folder = os.path.join(ROOT, acct["folder"], "%s_Salesforce Exports" % code)
    if not os.path.isdir(folder):
        return None
    files = sorted(glob.glob(os.path.join(folder, "%s_Salesforce_as_at_*.csv" % code)))
    return files[-1] if files else None


def load_salesforce_mtd(cfg, code):
    """Read the latest Salesforce CSV for an account, identify the current
    Month-N milestone, and return {milestone, mine, others, total, as_of} or
    None if no CSV / no Month-N rows."""
    path = salesforce_csv_path(cfg, code)
    if path is None:
        return None
    with open(path, encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    today = dt.date.today()
    month_rows = []
    for r in rows:
        ms = (r.get("Milestone") or "").strip()
        if not SF_MONTH_RE.match(ms):
            continue
        try:
            ed = dt.date.fromisoformat((r.get("End Date") or "")[:10])
        except ValueError:
            continue
        if ed > today:
            continue  # don't count future-dated timecards as spent
        r["_end"] = ed
        month_rows.append(r)
    if not month_rows:
        return None
    # Current milestone via shared helper (sf_milestone.py). Uses Project
    # column as authoritative term key so renewals with no Month 1 logged
    # (JKL's September 2026 case) are handled correctly. Passes the full rows
    # list (not month_rows) so the helper sees Milestone End dates on rows
    # that may not yet have timecard entries.
    current, current_project = _sf_current_milestone(rows, today)
    if current is None:
        return None
    mine = others = 0.0
    as_of = dt.date.min
    for r in month_rows:
        if r["Milestone"].strip() != current:
            continue
        if current_project and (r.get("Project") or "").strip() != current_project:
            continue
        h = float(r.get("Total Hours") or 0)
        if h <= 0:
            continue
        if r["_end"] > as_of:
            as_of = r["_end"]
        if (r.get("Resource") or "").strip() == SF_RESOURCE_SELF:
            mine += h
        else:
            others += h
    return {"milestone": current, "mine": round(mine, 2),
            "others": round(others, 2), "total": round(mine + others, 2),
            "as_of": as_of.isoformat() if as_of > dt.date.min else None,
            "milestone_end": _milestone_end(rows, current)}


def _milestone_end(rows, current):
    """The Target Date of the current milestone, read from the CSV's
    Milestone End column. Falls back to None if absent."""
    ends = []
    for r in rows:
        if (r.get("Milestone") or "").strip() != current:
            continue
        v = (r.get("Milestone End") or "").strip()[:10]
        if v and v not in ("", "None"):
            try:
                ends.append(dt.date.fromisoformat(v))
            except ValueError:
                continue
    return max(ends).isoformat() if ends else None


# ----------------------------------------------------------------------------
# forecast
# ----------------------------------------------------------------------------
# Level 3 projection: split MTD into meeting vs ad-hoc, add known remaining
# (firm, from the calendar) and an ad-hoc run-rate (soft), project month-end
# against the monthly package cap. The MTD TOTAL is read from the store (stable); the
# meeting/ad-hoc split is reclassified from the calendar because the store
# does not carry it. Optional --extra CODE=NH lets /hours-check ask "what if
# I add N hours to this client". See SKILL.md Step 1b for the spec.

AHEAD_AMBER_PTS = 15  # committed % of cap this far ahead of the month's elapsed % is amber
OTHERS_EST_STALE_DAYS = 14  # others_future_est older than this is flagged stale, never dropped


def _month_end_colour(proj, budget, elapsed_frac=0.0):
    """Set 12 Oct 2026, Lexie's call: red over the cap; amber 15+ points
    ahead of the month's progress; green otherwise. The old 80%/100% bands
    read a late 95%-of-cap month as amber when it was at pace, not ahead."""
    if proj is None:
        return "—"
    if proj <= 0:
        return "⚪"
    if proj > budget:
        return "🔴"
    if (proj / budget - elapsed_frac) * 100 >= AHEAD_AMBER_PTS:
        return "🟡"
    return "🟢"


def _pace_colour(pct):
    if pct < 100:
        return "🟢"
    if pct <= 150:
        return "🟡"
    return "🔴"


def cmd_forecast(args, cfg):
    with open(args.events, encoding="utf-8") as fh:
        events = parse_events(json.load(fh))
    first, last = month_bounds(args.month)
    today = dt.date.today()
    yesterday = today - dt.timedelta(days=1)
    through = dt.date.fromisoformat(args.through) if args.through else yesterday
    if through > last:
        through = last

    # Bucket events by date within the month.
    by_date = collections.defaultdict(list)
    for ev in events:
        s, _ = event_times(ev)
        if s is None:
            raw = (ev.get("start") or {}).get("date")
            # The gateway sometimes puts a full timestamp in the date field
            # (seen 30 Oct 2026: "2026-10-02T00:00:00Z" on an all-day event).
            # Slice to the date part so fromisoformat cannot choke on it.
            d = dt.date.fromisoformat(raw[:10]) if raw else None
        else:
            d = s.date()
        if d is None or not (first <= d <= last):
            continue
        by_date[d].append(ev)

    all_wd = weekdays_in(first, last)
    elapsed_wd = [d for d in all_wd if d <= through]
    wd_total = len(all_wd)
    wd_elapsed = len(elapsed_wd)
    # remaining_wd is bounded per account by the milestone end (when the
    # Salesforce CSV carries it) instead of the calendar month-end, so the
    # forward window is exact rather than approximate.

    codes = ([args.code.upper()] if args.code
             else [a["code"] for a in cfg["accounts"] if a.get("active")])
    global_budget = cfg["monthly_budget_hours"]

    extra = {}
    if args.extra:
        for part in args.extra.split(","):
            c, n = part.split("=")
            extra[c.strip().upper()] = float(n)

    # Cache day_rows with_kind per date so the per-code loops don't reclassify.
    classified = {}
    for d, evs in by_date.items():
        rows, _, _, _ = day_rows(evs, cfg, with_kind=True)
        classified[d] = rows

    out = []
    for code in codes:
        acct = account_by_code(cfg, code)
        if acct is None:
            continue
        eac = is_eac(acct)
        budget = acct.get("monthly_budget_hours", global_budget)
        grp = cap_group_of(acct)
        group_codes = cap_group_codes(cfg, code)
        if grp:
            # One budget for the whole cap_group, never the sum: a combined
            # subscription buys one package.
            budget = group_budget(cfg, group_codes, global_budget)

        # `mine` = Lexie's time, daily-fresh from the calendar store (the
        # controllable figure she watches), summed over the cap_group when the
        # subscription is shared. `others` = other Assist resources on the same
        # Milestone, from the weekly Salesforce CSV (the only source that sees
        # them). `base_total` = mine + others (the shared package).
        mine = 0.0
        for gc in group_codes:
            store = load_store(cfg, gc, args.month)
            mine += sum(v["total"] for d, v in store["days"].items()
                        if dt.date.fromisoformat(d) <= through)
        mine = round(mine, 2)
        sf = None
        for gc in group_codes:
            # First member with a Salesforce figure wins: a shared Certinia
            # project reports the group's others in one place, so later members
            # must not re-add it.
            sf = load_salesforce_mtd(cfg, gc)
            if sf is not None:
                break
        if sf is not None:
            others = sf["others"]
            milestone = sf["milestone"]
            sf_as_of = sf["as_of"]
            source = "salesforce-others"
        else:
            others = 0.0
            milestone = None
            sf_as_of = None
            source = "calendar-only"
        base_total = round(mine + others, 2)

        # Forward window: bounded by the milestone end (exact, when
        # the Salesforce CSV carries it) instead of the calendar month-end.
        ms_end = (dt.date.fromisoformat(sf["milestone_end"])
                if sf and sf.get("milestone_end") else last)
        remaining_wd = [d for d in all_wd if d >= today and d <= ms_end]
        wd_remaining = len(remaining_wd)

        # MTD meeting/ad-hoc split from the calendar (Lexie's pattern). Used
        # only for the ad-hoc run-rate, not for the spent total.
        mtd_meeting = mtd_adhoc = 0.0
        for d in elapsed_wd:
            for r in classified.get(d, []):
                if r["code"] not in group_codes:
                    continue
                if r.get("meeting"):
                    mtd_meeting += r["hours"]
                else:
                    mtd_adhoc += r["hours"]
        mtd_meeting = round(mtd_meeting, 2)
        mtd_adhoc = round(mtd_adhoc, 2)
        # Recon: calendar-Lexie split vs `mine` (both Lexie's time).
        recon_off = abs(round(mtd_meeting + mtd_adhoc, 2) - mine) > 0.5

        # Known remaining (firm): future billable events, today -> month-end.
        known_remaining = 0.0
        for d in remaining_wd:
            for r in classified.get(d, []):
                if r["code"] in group_codes:
                    known_remaining += r["hours"]
        known_remaining = round(known_remaining, 2)

        # Spike: billable hours in the last 7 days.
        spike_since = today - dt.timedelta(days=7)
        week_delta = 0.0
        for d, rows in classified.items():
            if d < spike_since or d > through:
                continue
            for r in rows:
                if r["code"] in group_codes:
                    week_delta += r["hours"]
        week_delta = round(week_delta, 2)
        spike = week_delta > 4.0

        # Others' future estimate (Lexie's judgement, stored in the ledger
        # config per account): the one forward figure no calendar of ours can
        # see. Labelled and dated wherever it is used; stale past 14 days but
        # never dropped, because a labelled old estimate beats a silent zero.
        # Not applicable to EAC (no cap to project against).
        est = acct.get("others_future_est") or {}
        if grp:
            # One stored estimate for the shared milestone: the first grouped
            # member that carries one. A per-member sum would double-count one
            # team's remaining time.
            for gc in group_codes:
                e = (account_by_code(cfg, gc) or {}).get("others_future_est")
                if e:
                    est = e
                    break
        est_h = float(est.get("hours") or 0.0)
        est_note = est.get("note") or ""
        est_as_at = est.get("as_at") or ""
        est_stale = False
        if est_h and est_as_at and not eac:
            try:
                est_age = (today - dt.date.fromisoformat(est_as_at)).days
                est_stale = est_age > OTHERS_EST_STALE_DAYS
            except ValueError:
                est_stale = True  # unparseable date reads as stale, not fresh
        if eac:
            est_h = 0.0

        # Projection: spent-so-far (all resources if SF, else Lexie only) +
        # Lexie's booked future + Lexie's ad-hoc run-rate + others' estimate.
        # Computed for every non-EAC account; the guard below only decides
        # whether it is shown.
        if eac:
            projected = adhoc_est = adhoc_rate = None
        else:
            adhoc_rate = mtd_adhoc / wd_elapsed if wd_elapsed else 0.0
            adhoc_est = adhoc_rate * wd_remaining
            projected = round(base_total + known_remaining + adhoc_est + est_h, 2)

        extra_h = extra.get(code, 0.0)
        projected_extra = round(projected + extra_h, 2) if projected is not None else None

        expected_by_now = budget * (wd_elapsed / wd_total) if wd_total else 0.0
        pace_pct = round(mine / expected_by_now * 100, 1) if expected_by_now else 0.0
        pace_all_pct = round(base_total / expected_by_now * 100, 1) if expected_by_now else 0.0

        # Display guard, set 12 Oct 2026 at Lexie's call: a projection shows
        # the moment it clears the cap or runs 15+ points ahead of the month,
        # any day of the month, because the floor only grows, so an early
        # over-projection is a warning, never noise. A low floor only means
        # the work has not been booked yet (the SF export lags a week), so
        # low projections still wait for mid-month. Replaces the flat
        # 6-elapsed-day gate, which hid one account at 109% on day 8.
        elapsed_frac = (wd_elapsed / wd_total) if wd_total else 0.0
        if eac or projected is None:
            early_guard = True
        else:
            ahead_pts = (projected / budget - elapsed_frac) * 100
            early_guard = not (projected >= budget
                               or ahead_pts >= AHEAD_AMBER_PTS
                               or elapsed_frac >= 0.5)

        out.append({
            "code": code, "is_eac": eac,
            "cap_group": grp, "group_codes": (group_codes if grp else None),
            "mine": mine, "others": others, "base_total": base_total,
            "milestone": milestone, "milestone_end": (sf["milestone_end"] if sf else None),
            "sf_as_of": sf_as_of, "source": source,
            "mtd_meeting": mtd_meeting, "mtd_adhoc": mtd_adhoc,
            "known_remaining": known_remaining, "adhoc_est": round(adhoc_est, 2) if adhoc_est is not None else None,
            "projected": projected, "projected_extra": projected_extra,
            "others_est_hours": est_h or None, "others_est_note": est_note or None,
            "others_est_as_at": est_as_at or None, "others_est_stale": est_stale or None,
            "extra_hours": extra_h or None, "week_delta": week_delta, "spike": spike,
            "recon_off": recon_off, "early_guard": early_guard,
            "month_end_colour": _month_end_colour(projected, budget, elapsed_frac),
            "month_end_colour_extra": _month_end_colour(projected_extra, budget, elapsed_frac),
            "pace_pct": pace_pct, "pace_colour": _pace_colour(pace_pct),
            "pace_all_pct": pace_all_pct, "pace_all_colour": _pace_colour(pace_all_pct),
            "budget": budget,
        })

    if args.json:
        print(json.dumps({"month": args.month, "through": through.isoformat(),
                          "working_days": {"total": wd_total, "elapsed": wd_elapsed,
                                           "remaining": wd_remaining},
                          "mid_month": wd_elapsed * 2 >= wd_total, "clients": out}, indent=2))
        return 0

    print("Forecast · %s · through %s · %d of %d working days elapsed"
          % (args.month, through, wd_elapsed, wd_total))
    print()
    print("  %-5s %7s %7s %7s %7s %7s %7s  %-2s %-2s  %s"
          % ("Acct", "mine", "others", "mtg", "adhoc", "known", "adhEst", "ME", "Pc", "Spike"))
    for v in out:
        if v["is_eac"]:
            print("  %-5s %6.1fh  (EAC — no package cap, not projected)" % (v["code"], v["mine"]))
            continue
        if v["early_guard"]:
            print("  %-5s %6.1fh  too early to project" % (v["code"], v["mine"]))
            continue
        print("  %-5s %5.1fh %5.1fh %5.1fh %5.1fh %5.1fh %5.1fh  %s %s  %s"
              % (v["code"], v["mine"], v["others"], v["mtd_meeting"], v["mtd_adhoc"],
                 v["known_remaining"], v["adhoc_est"],
                 v["month_end_colour"], v["pace_colour"],
                 "spike %.1fh" % v["week_delta"] if v["spike"] else "—"))
        if v["recon_off"]:
            print("        ⚠️ calendar split (%.1fh) ≠ mine (%.1fh) — re-append"
                  % (v["mtd_meeting"] + v["mtd_adhoc"], v["mine"]))
        if v["extra_hours"]:
            base = v["projected"]
            print("        +%.1fh → %.1fh %s (without: %.1fh %s)"
                  % (v["extra_hours"], v["projected_extra"], v["month_end_colour_extra"],
                     base, v["month_end_colour"]))
        if v["others_est_hours"]:
            print("        incl. estimate: %.1fh others' remaining (%s, as at %s%s)"
                  % (v["others_est_hours"], v["others_est_note"], v["others_est_as_at"],
                     ", may be stale" if v["others_est_stale"] else ""))
    print()
    print("  mine = Lexie's time (controllable); others = other Assist resources on the")
    print("  same Milestone. projected = all resources spent + Lexie's booked future + ad-hoc")
    print("  run-rate + others' stored estimate (when one is recorded). ME = month-end vs")
    print("  monthly cap (⚪ none · 🔴 >cap · 🟡 15+ pts ahead of the month · 🟢 at/behind pace;")
    print("  shown any day once over or ahead, otherwise from mid-month)")
    print("  Pc = pace of `mine` vs expected-by-now (🟢 <100%% · 🟡 100–150%% · 🔴 >150%%)")
    if any(v["source"] == "salesforce-others" for v in out):
        as_ofs = [v["sf_as_of"] for v in out if v["sf_as_of"]]
        note = "as of %s" % max(as_ofs) if as_ofs else "last refresh"
        print("  Basis: `mine` from the calendar store (Lexie, daily-fresh); `others` from")
        print("  Salesforce (current Milestone, %s); forward from the calendar (Lexie's" % note)
        print("  booked + ad-hoc run-rate) plus others' future from Lexie's stored estimate")
        print("  (others_future_est in hours_ledger_config.json; her judgement, labelled")
        print("  and dated, never silently folded in). Milestone end read from Salesforce")
    else:
        print("  Basis: no Salesforce CSV found — `mine` and `others` both from the calendar")
        print("  store (Lexie only). Run refresh_salesforce_hours.py for the others figure.")
    return 0


# ----------------------------------------------------------------------------
# render
# ----------------------------------------------------------------------------

MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def cmd_render(args, cfg):
    codes = [args.code.upper()] if args.code else [a["code"] for a in cfg["accounts"]]
    budget = cfg["monthly_budget_hours"]
    y, m = (int(x) for x in args.month.split("-"))
    wrote = []

    for code in codes:
        store = load_store(cfg, code, args.month)
        if not store["days"]:
            continue
        acct = account_by_code(cfg, code)
        days = store["days"]
        total = round(sum(v["total"] for v in days.values()), 2)
        dated = sorted(d for d, v in days.items() if v["total"] > 0)
        if not dated:
            continue

        L = []
        L.append("# %s Hours Ledger: %s %d" % (code, MONTHS[m - 1], y))
        L.append("")
        L.append("**Account**: %s" % acct["name"])
        L.append("**Period**: %s to %s" % (dated[0], dated[-1]))
        if is_eac(acct):
            L.append("**Expert Access engagement.** No monthly budget: this time never "
                     "counts against the package cap. The entitlement is per engagement, "
                     "not per month, and is tracked in the engagement profile's hours log.")
        else:
            L.append("**Monthly Budget**: %.0f hours" % budget)
        L.append("**Basis**: Lexie's calendar-derived time only. Salesforce account totals "
                 "also include Technical Architects and other sourced resources.")
        L.append("")
        L.append("> **Generated from the stored ledger** "
                 "(`Monthly Ledgers/.store/%s-%s.json`) by "
                 "`.claude/scripts/hours_ledger.py`. Do not hand-edit this file: it is "
                 "rewritten from the store, so an edit here is lost on the next render "
                 "and does not change the figure. Correct the store instead. Stored days "
                 "do not move between runs, which is the point of it."
                 % (args.month, code))
        L.append("")
        L.append("---")
        L.append("")
        L.append("## Monthly Summary")
        L.append("")
        L.append("| Metric | Hours |")
        L.append("|---|---|")
        L.append("| **Total billable** | **%.2fh** |" % total)
        if not is_eac(acct):
            L.append("| Monthly Budget | %.1fh |" % budget)
            if total > budget:
                L.append("| Hours Over Budget | +%.2fh |" % (total - budget))
            else:
                L.append("| Hours Remaining | %.2fh |" % (budget - total))

            running, reached = 0.0, None
            for d in dated:
                running += days[d]["total"]
                if reached is None and running >= budget:
                    reached = d
            if reached:
                L.append("| Budget Reached | %s |" % reached)
        L.append("")
        L.append("---")
        L.append("")
        L.append("## Detailed Transaction Log")
        L.append("")
        L.append("| Date | Time | Activity | Hours | Running | Matched on |")
        L.append("|---|---|---|---|---|---|")

        running = 0.0
        for d in dated:
            for r in days[d]["rows"]:
                running += r["hours"]
                flag = ""
                if not is_eac(acct) and running >= budget and running - r["hours"] < budget:
                    flag = " ⚠️ **BUDGET REACHED**"
                L.append("| %s | %s–%s | %s%s | %.2f | %.2f | %s |"
                         % (dt.date.fromisoformat(d).strftime("%d %b"),
                            r["start"], r["end"],
                            r["activity"].replace("|", "\\|"), flag,
                            r["hours"], running, ", ".join(r["matched_on"])))
        L.append("| | | **TOTAL** | **%.2f** | | |" % total)
        L.append("")
        L.append("---")
        L.append("")

        # The reconciliation is the one part of this file that is NOT derived from the
        # calendar: it is a human judgement about why two systems differ. It lives in the
        # store (`"reconciliation"`) so a re-render cannot silently delete it. Without
        # this, running `render` again would wipe the audit trail that justifies the
        # figure, which is the opposite of what a stored ledger is for.
        if store.get("reconciliation"):
            L.append("## Salesforce Reconciliation")
            L.append("")
            L.append(store["reconciliation"].strip())
            L.append("")
            L.append("---")
            L.append("")

        L.append("## Method")
        L.append("")
        # This paragraph is the ledger describing its own rule, so it has to match
        # classify() exactly. It said "an ACTIVE project alias" from the start while no
        # such filter existed, which is part of why the DEF `OCR` collision went unseen
        # for a fortnight. Corrected 17 Aug 2026: active accounts are now genuinely
        # tried first, but an inactive account still matches when no live one does, and
        # that nuance belongs in the sentence rather than in a claim the code cannot keep.
        L.append("- Billable = a `C |` or `EAC |` prefix, or the account name, or a "
                 "project alias, with no `T |`/`A |`/`IM |`/`IP |`/`TR |`/`P |` prefix. "
                 "The prefix always wins over the account name. Where a title could match "
                 "two accounts, the **active** one takes it; a handed-over account is "
                 "matched only when no live account does, so its past months still "
                 "re-run correctly. Alias table: "
                 "`.claude/scripts/hours_ledger_config.json`.")
        L.append("- Calendar read unfiltered across the full 24 hours of every day. This "
                 "matters: the 20 July go-live started at 05:30.")
        L.append("- Invited meetings count only where Lexie's RSVP is `accepted`. Her own "
                 "blocks have no RSVP and always count.")
        L.append("- Overlaps resolved to the minute before rounding, so each clock-minute "
                 "is billed once. Deterministic, so repeat runs agree.")
        L.append("- Back-to-back same-account blocks merged, then rounded to the nearest "
                 "quarter-hour (`round(minutes / 15) * 0.25`), matching `weekly-timesheet`.")
        L.append("- Blocks billed as scheduled. No time shaved for a meeting opening early.")
        L.append("")
        L.append("### Excluded")
        L.append("")
        L.append("Only exclusions naming this account, so the table stays an audit trail "
                 "of decisions rather than every marker in the calendar.")
        L.append("")
        L.append("| Date | Activity | Reason |")
        L.append("|---|---|---|")
        seen = set()
        rows_written = 0
        for d in sorted(days):
            for x in days[d].get("dropped", []):
                key = (d, x["title"], x["reason"])
                if key in seen or not x["title"]:
                    continue
                if not title_mentions(acct, x["title"]):
                    continue
                seen.add(key)
                rows_written += 1
                L.append("| %s | %s | %s |"
                         % (dt.date.fromisoformat(d).strftime("%d %b"),
                            x["title"].replace("|", "\\|"), x["reason"]))
        if not rows_written:
            L.append("| — | Nothing excluded that named this account | — |")
        L.append("")

        out = os.path.join(ROOT, acct["folder"], "Monthly Ledgers",
                           "%s-%s-Hours-Ledger.md" % (args.month, code))
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write("\n".join(L))
        wrote.append((code, total, out))

    if not wrote:
        print("Nothing stored for %s. Run `append` first." % args.month)
        return 1
    for code, total, path in wrote:
        print("  %-4s %7.2fh  %s" % (code, total, os.path.relpath(path, ROOT)))
    return 0


# ----------------------------------------------------------------------------

def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("append", help="classify events and store unseen days")
    a.add_argument("events")
    a.add_argument("--month", required=True)
    a.add_argument("--through")
    a.add_argument("--code")
    a.add_argument("--force", action="store_true",
                   help="overwrite stored days / ignore the completeness guard")
    a.add_argument("--dry-run", action="store_true")

    r = sub.add_parser("read", help="print stored totals")
    r.add_argument("--month", required=True)
    r.add_argument("--code")
    r.add_argument("--through")
    r.add_argument("--json", action="store_true")

    v = sub.add_parser("verify", help="diff the store against a fresh recompute")
    v.add_argument("events")
    v.add_argument("--month", required=True)
    v.add_argument("--code")

    d = sub.add_parser("render", help="write the markdown ledger from the store")
    d.add_argument("--month", required=True)
    d.add_argument("--code")

    f = sub.add_parser("forecast",
                       help="project month-end billable vs the monthly package cap (Level 3)")
    f.add_argument("events")
    f.add_argument("--month", required=True)
    f.add_argument("--through")
    f.add_argument("--code")
    f.add_argument("--extra",
                   help="what-if hours to add, CODE=NH (e.g. ABC=4), comma-separated")
    f.add_argument("--json", action="store_true")

    pf = sub.add_parser("purge-future",
                        help="remove stored days dated on or after a cutoff (default today)")
    pf.add_argument("--month", required=True)
    pf.add_argument("--from",
                    help="cutoff date YYYY-MM-DD (default: today). Further back = reset.")
    pf.add_argument("--code")
    pf.add_argument("--reason", help="recorded in the audit entry (required etiquette for a reset)")

    args = p.parse_args()
    cfg = load_config()
    return {"append": cmd_append, "read": cmd_read,
            "verify": cmd_verify, "render": cmd_render,
            "forecast": cmd_forecast,
            "purge-future": cmd_purge_future}[args.cmd](args, cfg)


if __name__ == "__main__":
    sys.exit(main())
