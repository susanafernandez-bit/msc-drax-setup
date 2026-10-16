#!/usr/bin/env python3
"""
Fetch Zendesk ticket data via API for account-review analysis.

Prompts for credentials or reads from .env in the current folder (same format
as fetch_zendesk_config.py: ZENDESK_CLIENT_ID, ZENDESK_CLIENT_SECRET,
ZENDESK_SUBDOMAIN, a confidential OAuth client with the 'read' scope).
Authenticates with a short-lived OAuth access token (Bearer header). API
tokens are being removed by Zendesk: creation stops 27 October 2026.
GET only, so it cannot change anything in an instance.

Three pulls, all scoped to a time window (default 1 day):
  - incremental: cursor-based incremental ticket export with metric_sets
                  sideloaded (group_stations, reopens, assignee_stations,
                  reply/wait/resolution times, etc.)
  - skips:       recent ticket skips, filtered to the window client-side
                  (the endpoint has no time filter; we pull recent and filter)
  - search:      tickets created in the window, for volume and group breakdown

Usage:
    python3 fetch_zendesk_tickets.py              # all three, 1 day
    python3 fetch_zendesk_tickets.py --days 7     # all three, 7 days
    python3 fetch_zendesk_tickets.py --only incremental
    python3 fetch_zendesk_tickets.py --only skips,search --days 1

Output: ./ticket_data_<subdomain>/<name>.json
Security: delete .env and delete the OAuth client in Admin Center when the
analysis is complete.
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests


def load_env():
    """Load credentials from .env, or prompt for them."""
    env_file = Path(".env")
    if env_file.exists():
        env = {}
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
        required = ["ZENDESK_CLIENT_ID", "ZENDESK_CLIENT_SECRET", "ZENDESK_SUBDOMAIN"]
        if all(k in env for k in required):
            print("✓ Credentials loaded from .env")
            return env["ZENDESK_CLIENT_ID"], env["ZENDESK_CLIENT_SECRET"], env["ZENDESK_SUBDOMAIN"]
        print(".env found but incomplete. Enter credentials:\n")

    print("No .env found. Enter credentials:\n")
    print("Create a confidential OAuth client first:")
    print("Admin Center > Apps and integrations > APIs > OAuth clients")
    print("Allowed scopes: read\n")
    client_id = input("OAuth client ID: ").strip()
    client_secret = input("Client secret: ").strip()
    subdomain = input("Subdomain (e.g. 'amaysimaustralia'): ").strip()

    save = input("\nSave credentials to .env for future runs? (y/n): ").strip().lower()
    if save == "y":
        env_file.write_text(
            f"ZENDESK_CLIENT_ID={client_id}\nZENDESK_CLIENT_SECRET={client_secret}\n"
            f"ZENDESK_SUBDOMAIN={subdomain}\n"
        )
        print("✓ Credentials saved to .env")
    return client_id, client_secret, subdomain


def get_access_token(subdomain, client_id, client_secret):
    """Exchange the OAuth client's ID and secret for a short-lived access token."""
    url = f"https://{subdomain}.zendesk.com/oauth/tokens"
    data = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
        "scope": "read",
        "expires_in": 3600,
    }
    try:
        response = requests.post(url, data=data, timeout=60)
    except requests.exceptions.RequestException as exc:
        sys.exit(f"✗ Could not reach {url}: {exc}")

    if response.status_code == 400:
        sys.exit("✗ Token request rejected (400). Check the client ID and secret, and "
                 "that the OAuth client allows the 'read' scope.")
    if response.status_code != 200:
        sys.exit(f"✗ Token request failed ({response.status_code}): {response.text[:200]}")

    access_token = response.json().get("access_token")
    if not access_token:
        sys.exit(f"✗ No access token in the response: {response.text[:200]}")
    return access_token


def get_json(url, headers, params=None, retries=0):
    try:
        r = requests.get(url, headers=headers, params=params, timeout=120)
    except requests.exceptions.RequestException as exc:
        print(f"  ✗ {exc}")
        return None
    if r.status_code == 401:
        sys.exit("✗ Authentication failed. Check the OAuth client ID, secret and subdomain.")
    if r.status_code == 429:
        if retries >= 3:
            print("  ✗ Rate limited three times. Skipping.")
            return None
        wait = int(r.headers.get("Retry-After", 60))
        print(f"  … rate limited, waiting {wait}s")
        time.sleep(wait)
        return get_json(url, headers, params, retries + 1)
    if r.status_code in (403, 404):
        print(f"  – not available ({r.status_code}), skipped")
        return None
    if r.status_code != 200:
        print(f"  ✗ Error {r.status_code}: {r.text[:200]}")
        return None
    return r.json()


def pull_incremental(headers, subdomain, start_time, out_dir, max_pages=15):
    """Cursor-based incremental ticket export with metric_sets sideloaded."""
    url = f"https://{subdomain}.zendesk.com/api/v2/incremental/tickets/cursor.json"
    next_params = {"start_time": start_time, "include": "metric_sets"}
    all_tickets = []
    all_metric_sets = []
    page = 1
    capped = False

    while url and page <= max_pages:
        data = get_json(url, headers, next_params)
        if data is None:
            break
        tickets = data.get("tickets", [])
        all_tickets.extend(tickets)
        ms = data.get("metric_sets")
        if isinstance(ms, list):
            all_metric_sets.extend(ms)
        print(f"  page {page}: {len(tickets)} tickets (running total {len(all_tickets)})")
        meta = data.get("meta") or {}
        links = data.get("links") or {}
        # this endpoint uses end_of_stream + after_url at top level, not
        # has_more + links.next. Handle both formats.
        end_of_stream = data.get("end_of_stream")
        if end_of_stream is None:
            end_of_stream = not (meta.get("has_more") or False)
        next_url = links.get("next") or data.get("after_url") or meta.get("after_url")
        after_cursor = meta.get("after_cursor") or data.get("after_cursor")
        if page == 1:
            print(f"  diagnostic — top-level keys: {sorted(data.keys())}")
            print(f"  diagnostic — end_of_stream={end_of_stream}, next_url={'yes' if next_url else 'no'}, after_cursor={'yes' if after_cursor else 'no'}")
        if not end_of_stream:
            if next_url:
                url = next_url
                next_params = None
            elif after_cursor:
                url = f"https://{subdomain}.zendesk.com/api/v2/incremental/tickets/cursor.json"
                next_params = {"cursor": after_cursor, "include": "metric_sets"}
            else:
                url = None
        else:
            url = None
        page += 1
    if url:
        capped = True

    out = {"pull_window_start": start_time, "tickets": all_tickets}
    if all_metric_sets:
        out["metric_sets"] = all_metric_sets
    path = out_dir / "incremental_tickets.json"
    path.write_text(json.dumps(out, indent=2))
    print(f"  saved {len(all_tickets)} tickets to {path.name}" + (" (CAPPED)" if capped else ""))

    # summary
    stations_by_ticket = {}
    if all_metric_sets:
        for m in all_metric_sets:
            tid = m.get("ticket_id")
            gs = m.get("group_stations")
            if tid is not None and gs is not None:
                stations_by_ticket[tid] = m
    else:
        for t in all_tickets:
            ms = t.get("metric_set")
            if isinstance(ms, dict) and ms.get("group_stations") is not None:
                stations_by_ticket[t["id"]] = ms

    metrics = list(stations_by_ticket.values())
    if metrics:
        gs = [m.get("group_stations", 0) for m in metrics]
        asg = [m.get("assignee_stations", 0) for m in metrics]
        ro = [m.get("reopens", 0) for m in metrics]
        rp = [m.get("replies", 0) for m in metrics]
        print(f"  metric_sets: {len(metrics)} tickets")
        print(f"    group_stations avg {sum(gs)/len(gs):.2f}, max {max(gs)}")
        print(f"    assignee_stations avg {sum(asg)/len(asg):.2f}, max {max(asg)}")
        print(f"    reopens: {sum(ro)} across {sum(1 for r in ro if r)} tickets")
        print(f"    replies: {sum(rp)} across {len(rp)} tickets, avg {sum(rp)/len(rp):.2f}")
        dist = {}
        for v in gs:
            dist[v] = dist.get(v, 0) + 1
        print("    group_stations distribution:")
        for k in sorted(dist):
            print(f"      {k} groups: {dist[k]} tickets")
    else:
        print("  no metric_sets sideloaded")


def pull_skips(headers, subdomain, start_time, out_dir, max_pages=5):
    """Recent ticket skips, filtered to the window client-side."""
    url = f"https://{subdomain}.zendesk.com/api/v2/skips"
    all_skips = []
    page = 1

    while url and page <= max_pages:
        params = {"page[size]": 100, "sort_order": "desc"} if page == 1 else None
        data = get_json(url, headers, params)
        if data is None:
            break
        skips = data.get("skips", [])
        all_skips.extend(skips)
        print(f"  page {page}: {len(skips)} skips (running total {len(all_skips)})")
        meta = data.get("meta") or {}
        links = data.get("links") or {}
        if meta.get("has_more") and links.get("next"):
            url = links["next"]
        else:
            url = None
        page += 1

    window_dt = datetime.fromtimestamp(start_time, tz=timezone.utc)
    in_window = []
    for s in all_skips:
        ca = s.get("created_at") or ""
        if ca:
            try:
                dt = datetime.fromisoformat(ca.replace("Z", "+00:00"))
                if dt >= window_dt:
                    in_window.append(s)
            except ValueError:
                pass
    path = out_dir / "ticket_skips.json"
    path.write_text(json.dumps({"pull_window_start": start_time,
                                 "skips_in_window": in_window,
                                 "total_recent_pulled": len(all_skips)}, indent=2))
    print(f"  saved {len(in_window)} skips in window to {path.name} "
          f"(of {len(all_skips)} recent pulled)")
    if not all_skips:
        print("  NOTE: no skip data returned. The account likely does not use "
              "Play/Guided mode, so skips cannot detect cherry-picking here.")


def pull_search(headers, subdomain, start_time, out_dir):
    """Tickets created in the window: total count plus first page for breakdown."""
    since = datetime.fromtimestamp(start_time, tz=timezone.utc).strftime("%Y-%m-%d")
    url = f"https://{subdomain}.zendesk.com/api/v2/search.json"
    query = f"type:ticket created>{since}"
    params = {"query": query, "per_page": 100}
    data = get_json(url, headers, params)
    if data is None:
        return
    total = data.get("count", 0)
    results = data.get("results", [])
    path = out_dir / "search_tickets_created.json"
    path.write_text(json.dumps({"query": query, "total_count": total,
                                 "sample_results": results}, indent=2))
    print(f"  total tickets created since {since}: {total}")
    print(f"  saved first {len(results)} to {path.name}")
    groups = {}
    for t in results:
        gid = t.get("group_id")
        groups[gid] = groups.get(gid, 0) + 1
    if groups:
        print(f"  group breakdown (first {len(results)} tickets):")
        for gid, n in sorted(groups.items(), key=lambda x: -x[1]):
            print(f"    group {gid}: {n}")


def pull_views_count(headers, subdomain, out_dir):
    """Ticket counts per active view, via views/count_many. Loads active view
    IDs from the config pull's views.json. Shows which active views hold no
    tickets (dead views)."""
    cfg = Path(f"zendesk_config_{subdomain}/views.json")
    if not cfg.exists():
        print("  no views.json in config pull, skipping")
        return
    views = json.loads(cfg.read_text())
    active = [v for v in views if isinstance(v, dict) and v.get("active") and "id" in v]
    if not active:
        print("  no active views in config pull")
        return
    id_to_name = {v["id"]: v.get("title") or v.get("raw_title") or str(v["id"]) for v in active}
    ids = [v["id"] for v in active]

    # count_many accepts comma-separated IDs, max 20 per call.
    results = []
    for i in range(0, len(ids), 20):
        batch = ids[i:i + 20]
        url = f"https://{subdomain}.zendesk.com/api/v2/views/count_many.json"
        params = {"ids": ",".join(str(x) for x in batch)}
        data = get_json(url, headers, params)
        if data is None:
            continue
        results.extend(data.get("view_counts", []))
        time.sleep(1)  # be gentle on the rate limit

    counts = []
    for vc in results:
        vid = vc.get("view_id")
        counts.append({
            "view_id": vid,
            "name": id_to_name.get(vid, str(vid)),
            "count": vc.get("value", 0),
            "fresh": vc.get("fresh", False),
        })

    path = out_dir / "views_counts.json"
    path.write_text(json.dumps(counts, indent=2))
    print(f"  saved {len(counts)} view counts to {path.name}")

    with_tickets = [c for c in counts if (c["count"] or 0) > 0]
    empty = [c for c in counts if not (c["count"] or 0)]
    print(f"  {len(with_tickets)} active views hold tickets, {len(empty)} hold none")
    print(f"  top 15 by ticket count:")
    for c in sorted(counts, key=lambda x: -(x["count"] or 0))[:15]:
        print(f"    {(c['count'] or 0):>6}  {c['name']}")
    if empty:
        print(f"  active views holding no tickets ({len(empty)}):")
        for c in sorted(empty, key=lambda x: x["name"])[:20]:
            print(f"          0  {c['name']}")
        if len(empty) > 20:
            print(f"    ...and {len(empty) - 20} more")


def main():
    ap = argparse.ArgumentParser(description="Fetch Zendesk ticket data for review.")
    ap.add_argument("--days", type=float, default=1, help="time window in days (default 1)")
    ap.add_argument("--only", default="", help="comma-separated: incremental,skips,search,views")
    ap.add_argument("--max-pages", type=int, default=0, help="page cap for incremental (0 = use script default 15)")
    args = ap.parse_args()

    client_id, client_secret, subdomain = load_env()
    access_token = get_access_token(subdomain, client_id, client_secret)
    headers = {"Authorization": f"Bearer {access_token}"}

    modes = [m.strip() for m in args.only.split(",")] if args.only else ["incremental", "skips", "search"]

    start_time = int((datetime.now(tz=timezone.utc) - timedelta(days=args.days)).timestamp())
    out_dir = Path(f"ticket_data_{subdomain}")
    out_dir.mkdir(exist_ok=True)

    print(f"\nSubdomain: {subdomain}")
    print(f"Window: {args.days} day(s) (from {datetime.fromtimestamp(start_time, tz=timezone.utc).isoformat()})")
    print(f"Output: {out_dir}/")
    print(f"Modes: {', '.join(modes)}\n")

    for mode in modes:
        print(f"=== {mode} ===")
        if mode == "incremental":
            mp = args.max_pages if args.max_pages > 0 else 15
            pull_incremental(headers, subdomain, start_time, out_dir, max_pages=mp)
        elif mode == "skips":
            pull_skips(headers, subdomain, start_time, out_dir)
        elif mode == "search":
            pull_search(headers, subdomain, start_time, out_dir)
        elif mode == "views":
            pull_views_count(headers, subdomain, out_dir)
        else:
            print(f"  unknown mode: {mode}")
        print()


if __name__ == "__main__":
    main()
