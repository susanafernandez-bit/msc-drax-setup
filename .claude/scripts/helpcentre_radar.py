#!/usr/bin/env python3
"""
Pull Zendesk product announcements for the daily brief's Product Update Radar
(Step 1d), straight from the public help centre, and return only the few lines
the radar actually needs.

Why this exists. Until 11 August 2026 the radar's second source was the
#announcements-product Slack channel. Measured across 29 recorded reads of that
channel, it returned 95,000 to 101,000 characters per read, and on 16 of those 29
the harness judged the payload too big for the conversation, spilled it to a file
and handed back a 2,348-character receipt carrying only the FIRST 2KB. So on most
mornings the radar was judging the day from roughly the first two messages in the
channel while looking exactly like a complete read. That is the failure this
replaces: not the cost, the silent truncation. The cost was the other half, a
measured mean of 17,456 characters per read landing in the conversation.

This script does the reading OUTSIDE the conversation and returns the answer:
about 200 characters per announcement for the list, plus an optional ~320
character excerpt each. Measured on the 4 announcements published between 7 and
11 August 2026: 823 characters returned against 636,311 read. Same pattern as
hours_ledger.py, email_age.py, harvest_tasks.py and scaffold_brief.py.

The excerpt matters more than it looks. Announcement titles are often too vague
to tell whether a client is affected ("Announcing more granular OAuth client
scopes"), so the article has to be opened to judge it. Opening it in the
conversation costs the full body: measured mean 7,139 characters across the six
most recent announcements, worst case 16,490. The body already arrives inside
this same API response, so the excerpt is free here and costs ~4% of an in-
conversation read. That is why the z2-help-center MCP is NOT used for this step,
despite being the obvious-looking tool: its search is relevance-ranked rather
than date-ranked, it has no call that lists a section's articles, and a test on
11 August 2026 returned nothing newer than October 2025 for the query
"announcing". It also needs auth, which a public endpoint does not, and it
returned "token expired" mid-test while plain HTTP kept working. Fine for reading
one known article by hand; wrong for an unattended 8:45am run.

What this does NOT replace: the email leg of Step 1d. `newsletter@internalnote.com`
is not a Zendesk help centre source, so that dedicated sender query stays.

Windows are absolute instants, not calendar dates. The cutoff is `now - N hours`
with both sides in UTC, so it matches the email leg exactly and an announcement
cannot be counted twice across two consecutive runs.

Usage
-----
Normal weekday (24h window):
    python3 helpcentre_radar.py

Monday (back to Friday):
    python3 helpcentre_radar.py --monday

Explicit window:
    python3 helpcentre_radar.py --hours 72
    python3 helpcentre_radar.py --since 2026-08-07

Machine-readable, for another script:
    python3 helpcentre_radar.py --json

Exit codes
----------
0  ran, whether or not anything was published in the window
2  could not reach the help centre, or it returned something unusable.
   Step 1d treats this the same way it treats a Slack auth failure: note the
   source was unavailable and run the radar on emails only. Never guess.
"""

import argparse
import datetime as dt
import html
import json
import re
import sys
import urllib.error
import urllib.request

# Announcements, under the "Announcements" category (4405298749210) on
# support.zendesk.com. This is the section the product teams publish to and the
# one the Slack channel was mirroring.
DEFAULT_SECTION = "4405298833818"

# Also known, deliberately NOT included by default: 4405298889242 (Developer
# updates). It carries API and framework changes that matter to a minority of
# radar rows, and adding it doubles the read for a source the radar has never
# used. Pass --section to include it when a specific question needs it.

BASE = "https://support.zendesk.com/api/v2/help_center/en-us/sections/{sid}/articles.json"
PER_PAGE = 100

# Bound the read. 3 pages x 100 = 300 articles, which at the observed publishing
# rate (299 articles in the section's lifetime) is the whole section. The cap
# exists so a malformed cutoff cannot walk the API forever, not to limit results.
MAX_PAGES = 3

EXCERPT_CHARS = 320
TIMEOUT_SECS = 30


def strip_html(raw):
    """Article body to plain text. Good enough to judge relevance, not to publish."""
    if not raw:
        return ""
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    return re.sub(r"\s+", " ", t).strip()


# Nearly every announcement opens with a small table of rollout dates, then the
# summary paragraph, then a table of contents. Flattened naively, the excerpt
# comes back as "Announced on Rollout starts Rollout ends August 10, 2026 August
# 11, 2026 August 21, 2026 Zendesk is introducing..." — the dates lose their
# labels and the summary gets pushed out of the excerpt budget. So the dates are
# lifted into their own field and the table is removed before excerpting.
ROLLOUT_LABELS = ("announced on", "rollout starts", "rollout ends", "rollout on")


def rollout_dates(raw):
    """The leading rollout table as 'Label: date' pairs, or '' if there isn't one."""
    if not raw:
        return ""
    m = re.search(r"<table.*?</table>", raw, flags=re.S | re.I)
    if not m:
        return ""
    rows = re.findall(r"<tr.*?</tr>", m.group(0), flags=re.S | re.I)
    if len(rows) < 2:
        return ""
    def cells(row):
        return [strip_html(c) for c in re.findall(r"<t[dh].*?</t[dh]>", row, flags=re.S | re.I)]
    labels, values = cells(rows[0]), cells(rows[1])
    if not labels or not any(l.lower() in ROLLOUT_LABELS for l in labels):
        return ""
    pairs = [
        f"{l}: {v}"
        for l, v in zip(labels, values)
        if l and v and l.lower() in ROLLOUT_LABELS
    ]
    return " · ".join(pairs)


def body_prose(raw):
    """Body with the rollout table and the table-of-contents list removed."""
    if not raw:
        return ""
    t = re.sub(r"<figure.*?</figure>", " ", raw, flags=re.S | re.I)
    t = re.sub(r"<table.*?</table>", " ", t, flags=re.S | re.I)
    # The table-of-contents paragraph plus its <ul> of in-page anchor links. The
    # lead-in wording varies ("This article contains the following topics:",
    # "This announcement includes the following sections:") and the text is often
    # wrapped in a <span> inside the <p>, so match on the phrase itself rather
    # than on the tag structure.
    t = re.sub(
        r"<p\b[^>]*>(?:(?!</p>).)*?\bfollowing\s+(?:topics|sections)\b.*?</p>\s*<ul\b.*?</ul>",
        " ",
        t,
        flags=re.S | re.I,
    )
    return t


def excerpt(raw, limit):
    """Leading plain text, cut on a word boundary so it reads as a sentence."""
    if limit <= 0:
        return ""          # --excerpt-chars 0 means titles only, not an empty ellipsis
    t = strip_html(raw)
    if len(t) <= limit:
        return t
    cut = t[:limit]
    sp = cut.rfind(" ")
    if sp > limit * 0.6:
        cut = cut[:sp]
    return cut.rstrip(" .,;:") + "..."


def parse_ts(s):
    """Help centre timestamps are ISO 8601 UTC, e.g. 2026-08-10T04:12:33Z."""
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch_page(sid, page):
    url = BASE.format(sid=sid) + (
        f"?sort_by=created_at&sort_order=desc&per_page={PER_PAGE}&page={page}"
    )
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECS) as r:
        raw = r.read().decode("utf-8", errors="replace")
    return raw, json.loads(raw)


def collect(sid, cutoff, limit_excerpt, max_items):
    """Walk pages newest-first, stopping as soon as a page ends older than the cutoff."""
    chars_read = 0
    items = []
    pages = 0
    truncated_by_cap = False

    for page in range(1, MAX_PAGES + 1):
        raw, data = fetch_page(sid, page)
        chars_read += len(raw)
        pages = page
        arts = data.get("articles") or []
        if not arts:
            break

        oldest_on_page = None
        for a in arts:
            created = parse_ts(a.get("created_at"))
            if created is None:
                continue
            oldest_on_page = created
            if created < cutoff:
                continue
            if a.get("draft"):
                continue
            body = a.get("body")
            items.append(
                {
                    "date": created.date().isoformat(),
                    "created_at": a.get("created_at"),
                    "title": (a.get("title") or "").strip(),
                    "url": a.get("html_url"),
                    "rollout": rollout_dates(body) if limit_excerpt else "",
                    "excerpt": excerpt(body_prose(body), limit_excerpt),
                }
            )

        # Page order is newest-first, so once the page's oldest article predates
        # the cutoff there is nothing left to find.
        if oldest_on_page is not None and oldest_on_page < cutoff:
            break
        if not data.get("next_page"):
            break
    else:
        truncated_by_cap = True

    items.sort(key=lambda x: x["created_at"] or "", reverse=True)
    if max_items and len(items) > max_items:
        items = items[:max_items]
        truncated_by_cap = True

    return items, chars_read, pages, truncated_by_cap


def main():
    ap = argparse.ArgumentParser(
        description="Zendesk help centre announcements for the daily brief radar (Step 1d)."
    )
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--hours", type=float, help="Lookback window in hours (default 24).")
    g.add_argument("--since", help="Absolute cutoff, YYYY-MM-DD (interpreted as UTC midnight).")
    ap.add_argument(
        "--monday",
        action="store_true",
        help="Use the Monday window (72h, back to Friday). Set this from the run's own "
        "weekday logic rather than letting the script guess.",
    )
    ap.add_argument("--section", default=DEFAULT_SECTION, help="Help centre section ID.")
    ap.add_argument(
        "--excerpt-chars",
        type=int,
        default=EXCERPT_CHARS,
        help=f"Excerpt length per article (default {EXCERPT_CHARS}). 0 for titles only.",
    )
    ap.add_argument(
        "--max",
        type=int,
        default=0,
        help="Cap the number of announcements returned. 0 (default) means no cap; a "
        "silent cap is worse than a long list, so any cap applied is reported.",
    )
    ap.add_argument("--json", action="store_true", help="Emit JSON instead of text.")
    ap.add_argument("--verbose", action="store_true", help="Show what was read versus returned.")
    args = ap.parse_args()

    now = dt.datetime.now(dt.timezone.utc)
    if args.since:
        try:
            d = dt.date.fromisoformat(args.since)
        except ValueError:
            print(f"ERROR: --since must be YYYY-MM-DD, got {args.since!r}", file=sys.stderr)
            return 2
        cutoff = dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc)
        window_desc = f"since {args.since}"
    else:
        hours = args.hours if args.hours else (72.0 if args.monday else 24.0)
        cutoff = now - dt.timedelta(hours=hours)
        window_desc = f"last {hours:g}h"

    try:
        items, chars_read, pages, capped = collect(
            args.section, cutoff, max(0, args.excerpt_chars), max(0, args.max)
        )
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as e:
        print(
            f"ERROR: could not reach the help centre ({e}). Step 1d: note that the "
            f"help centre source was unavailable and run the radar on emails only.",
            file=sys.stderr,
        )
        return 2
    except (ValueError, json.JSONDecodeError) as e:
        print(
            f"ERROR: help centre returned unusable data ({e}). Step 1d: note the source "
            f"was unavailable and run the radar on emails only.",
            file=sys.stderr,
        )
        return 2

    if args.json:
        out = json.dumps(
            {
                "section": args.section,
                "window": window_desc,
                "cutoff_utc": cutoff.isoformat(),
                "count": len(items),
                "capped": capped,
                "announcements": items,
            },
            indent=2,
        )
        print(out)
        if args.verbose:
            print(
                f"\n[read {chars_read:,} chars over {pages} page(s), returned {len(out):,}]",
                file=sys.stderr,
            )
        return 0

    lines = [f"Zendesk help centre announcements ({window_desc}): {len(items)}"]
    if not items:
        lines.append("(nothing published in the window)")
    for it in items:
        lines.append("")
        lines.append(f"{it['date']} | {it['title']}")
        lines.append(f"  {it['url']}")
        if it.get("rollout"):
            lines.append(f"  {it['rollout']}")
        if it["excerpt"]:
            lines.append(f"  {it['excerpt']}")
    if capped:
        lines.append("")
        lines.append(
            f"NOTE: list was capped, so this is not everything published in the window."
        )
    out = "\n".join(lines)
    print(out)

    if args.verbose:
        saved = chars_read - len(out)
        print(
            f"\n[read {chars_read:,} chars over {pages} page(s) outside the conversation, "
            f"returned {len(out):,}. {saved:,} chars kept out of context.]",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
