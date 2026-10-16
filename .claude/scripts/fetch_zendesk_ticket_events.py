#!/usr/bin/env python3
"""
Fetch Zendesk ticket events via the Incremental Ticket Event Export API.

Returns a stream of every field change on every ticket in the window. Group
moves appear as group_id change events, so the group path per ticket can be
reconstructed. Heavier than the ticket pull, so kept as a separate script.

Prompts for credentials or reads from .env in the current folder (same format
as fetch_zendesk_config.py: ZENDESK_CLIENT_ID, ZENDESK_CLIENT_SECRET,
ZENDESK_SUBDOMAIN, a confidential OAuth client with the 'read' scope).
Authenticates with a short-lived OAuth access token (Bearer header). API
tokens are being removed by Zendesk: creation stops 27 October 2026.
GET only, cannot change anything in an instance.

Usage:
    python3 fetch_zendesk_ticket_events.py            # 1 day
    python3 fetch_zendesk_ticket_events.py --days 7

Output: ./ticket_data_<subdomain>/ticket_events.json
Security: delete .env and delete the OAuth client in Admin Center when the
analysis is complete.
"""

import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests


def load_env():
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


def _scalar(v):
    if isinstance(v, list):
        return v[0] if v else None
    return v


def pull_events(headers, subdomain, start_time, out_dir, max_pages=30):
    url = f"https://{subdomain}.zendesk.com/api/v2/incremental/ticket_events.json"
    next_params = {"start_time": start_time}
    all_events = []
    group_moves = []
    seen = set()
    page = 1
    capped = False

    while url and page <= max_pages:
        data = get_json(url, headers, next_params)
        if data is None:
            break
        events = data.get("ticket_events", [])
        all_events.extend(events)
        print(f"  page {page}: {len(events)} events (running total {len(all_events)})")
        for ev in events:
            eid = ev.get("id")
            ca = ev.get("created_at")
            key = (eid, ca)
            if key in seen:
                continue
            seen.add(key)
            # group changes live in child_events: a child event carrying a
            # "group_id" key (the new group), with "previous_value" holding
            # the old group (null if set on creation). event_type is "Change"
            # or "Create". No top-level "changes" array on this endpoint.
            for ce in ev.get("child_events", []) or []:
                if isinstance(ce, dict) and "group_id" in ce:
                    group_moves.append({
                        "ticket_id": ev.get("ticket_id"),
                        "created_at": ca,
                        "from": _scalar(ce.get("previous_value")),
                        "to": ce.get("group_id"),
                    })
        np_url = data.get("next_page")
        if np_url:
            url = np_url
            next_params = None
        else:
            url = None
        page += 1
    if url:
        capped = True

    # save a raw sample for structure inspection
    if all_events:
        sample_path = out_dir / "ticket_events_sample.json"
        sample_path.write_text(json.dumps(all_events[:20], indent=2))
        print(f"  saved raw sample (first 20 events) to {sample_path.name}")
        # diagnostic: what keys and change types are present
        first = all_events[0]
        print(f"  diagnostic — first event keys: {sorted(first.keys())}")
        child_types = {}
        change_fields = set()
        for ev in all_events[:500]:
            for ch in ev.get("changes", []) or []:
                if isinstance(ch, dict):
                    change_fields.add(ch.get("field_name"))
            for ce in ev.get("child_events", []) or []:
                if isinstance(ce, dict):
                    et = ce.get("event_type")
                    child_types[et] = child_types.get(et, 0) + 1
        print(f"  diagnostic — changes field_names (first 500 events): {sorted(change_fields) or 'none'}")
        print(f"  diagnostic — child_event types (first 500 events): {child_types or 'none'}")

    path = out_dir / "ticket_events.json"
    path.write_text(json.dumps({"pull_window_start": start_time,
                                 "total_events": len(all_events),
                                 "group_moves": group_moves}, indent=2))
    print(f"\n  saved {len(all_events)} events and {len(group_moves)} group moves "
          f"to {path.name}" + (" (CAPPED)" if capped else ""))

    if group_moves:
        # resolve group IDs to names from the config pull if present
        group_names = {}
        cfg = Path(f"zendesk_config_{subdomain}/groups.json")
        if cfg.exists():
            try:
                for g in json.loads(cfg.read_text()):
                    if isinstance(g, dict) and "id" in g:
                        group_names[g["id"]] = g.get("name", str(g["id"]))
            except (json.JSONDecodeError, OSError):
                pass

        def label(gid):
            if gid is None:
                return "(unassigned)"
            gn = group_names.get(gid)
            return f"{gn} ({gid})" if gn else str(gid)

        transitions = {}
        tickets_moved = set()
        for m in group_moves:
            transitions[(m["from"], m["to"])] = transitions.get((m["from"], m["to"]), 0) + 1
            tickets_moved.add(m["ticket_id"])
        print(f"\n  {len(group_moves)} group moves across {len(tickets_moved)} tickets")
        print(f"  top group-to-group moves:")
        for (frm, to), n in sorted(transitions.items(), key=lambda x: -x[1])[:20]:
            print(f"    {label(frm)} -> {label(to)}: {n}")
    else:
        print("\n  no group_id changes found in the window")


def main():
    ap = argparse.ArgumentParser(description="Fetch Zendesk ticket events (group paths).")
    ap.add_argument("--days", type=float, default=1, help="time window in days (default 1)")
    ap.add_argument("--max-pages", type=int, default=30, help="page cap (default 30, use 1 for a quick diagnostic)")
    args = ap.parse_args()

    client_id, client_secret, subdomain = load_env()
    access_token = get_access_token(subdomain, client_id, client_secret)
    headers = {"Authorization": f"Bearer {access_token}"}

    start_time = int((datetime.now(tz=timezone.utc) - timedelta(days=args.days)).timestamp())
    out_dir = Path(f"ticket_data_{subdomain}")
    out_dir.mkdir(exist_ok=True)

    print(f"\nSubdomain: {subdomain}")
    print(f"Window: {args.days} day(s) (from {datetime.fromtimestamp(start_time, tz=timezone.utc).isoformat()})")
    print(f"Output: {out_dir}/\n")

    pull_events(headers, subdomain, start_time, out_dir, max_pages=args.max_pages)


if __name__ == "__main__":
    main()
