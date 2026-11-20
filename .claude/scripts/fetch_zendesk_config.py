#!/usr/bin/env python3
"""
Fetch Zendesk configuration via API.

Pulls the account's configuration from a Zendesk instance and saves each object
type as its own JSON file. 38 endpoints across three groups, `--list` to see them.

Built: 20 August 2026
Reason: Chrome extension inverts negated operators (is_not -> is), breaking
        config analysis. API returns correct operators.
Updated: 21 August 2026
        - Added 13 endpoints (views, macros, groups, group memberships, custom
          roles, apps, schedules, user fields, organisation fields, dynamic
          content, support addresses, brands, agents). Group memberships and
          custom roles cover the two known gaps in Julie Mathevet's Chrome
          extension export.
        - Added 11 more for full account reviews: trigger categories, group SLA
          policies, custom statuses, tags, account settings, workspaces,
          webhooks, targets, locales, sharing agreements, deletion schedules.
        - Response keys are now detected rather than trusted. Zendesk's
          reference pages collapse their example responses, so the wrapper key
          for several endpoints cannot be read from the documentation. The
          expected key is a hint and the fallback is reported in the output.
        - Account settings returns one object, not a list, so it has its own
          fetch path.
        - Fixed pagination: passing page[size] switches Zendesk to CURSOR
          pagination, which returns links.next / meta.has_more instead of
          next_page. The old code only read next_page, so any endpoint with
          more than 100 records stopped silently at 100.
        - A single endpoint failing (403 on an Enterprise-only endpoint, for
          example) now skips that endpoint instead of killing the whole run.
        - 429 rate limits now wait and retry rather than exiting.
Updated: 10 September 2026
        - Added 3 Help Center endpoints (articles, sections, categories) in a
          "helpcenter" group. The ticketing endpoints are the "ticketing" group.
          --only and --skip accept group names as well as endpoint names, so
          --skip helpcenter keeps a config-only pull lean and --only helpcenter
          pulls just the KB layer. articles includes full body HTML and pulls
          the default brand only; a multi-brand account needs a per-brand_id
          run or the search endpoint with multibrand=true.
Updated: 6 October 2026
        - Added 4 omnichannel routing endpoints in a "routing" group:
          routing_queues (GET /api/v2/queues), routing_queue_defs
          (GET /api/v2/queues/definitions), capacity_rules
          (GET /api/v2/capacity/rules) and unified_agent_statuses
          (GET /api/v2/agent_availabilities/agent_statuses). All GET only.
          These read the OCR configuration: queues and their conditions,
          capacity rules with per-agent email and messaging capacities, and
          the unified/custom agent statuses. They 403/404 cleanly on accounts
          without OCR, and an empty queue list usually means OCR is on but no
          custom queues exist yet. The routing settings themselves (whether
          OCR is enabled, assignment method, reassign-through-queues) have no
          API; that state still needs the Admin Centre or the instance.
          Response wrapper keys for these four are hints, not verified:
          find_key() falls back as usual. Pagination on the unified statuses
          endpoint is cursor-based with page[before]/page[after]; the
          standard page[size]=100 cursor path covers it. Untested against a
          live instance until the first TNGD pull.
Updated: 16 October 2026
        - Authentication moved from API token to OAuth. Zendesk is phasing out
          API tokens: new token creation stops 27 October 2026 and all tokens
          stop working 30 April 2027 (Help Centre article 10782665392538).
          The script now exchanges a confidential OAuth client's ID and secret
          for a short-lived access token (grant_type=client_credentials,
          scope 'read', 1-hour expiry) and sends it as a Bearer header. The
          OAuth client is created once per review in Admin Center >
          Apps and integrations > APIs > OAuth clients and deleted when the
          analysis is complete.
Updated: 27 October 2026
        - Added 2 Help Center endpoints to the helpcenter group: user_segments
          (visibility restrictions, who can see which sections) and
          content_tags (Guide content tags, which the articles payload's
          content_tag_ids reference). Both are small config lists with no
          customer data; an empty list is itself a review finding (no
          visibility restrictions, no AI tagging). Translations were
          considered and left out: no account-wide endpoint exists, only
          per-article calls, so a multilingual audit stays a per-review
          decision rather than a default pull.

Usage:
    python3 fetch_zendesk_config.py
    python3 fetch_zendesk_config.py --list
    python3 fetch_zendesk_config.py --only triggers,macros,views
    python3 fetch_zendesk_config.py --skip agents
    python3 fetch_zendesk_config.py --only helpcenter
    python3 fetch_zendesk_config.py --skip helpcenter
    python3 fetch_zendesk_config.py --only routing

    Prompts for credentials or reads from .env in the current folder.
    Output: ./zendesk_config_<subdomain>/<name>.json

Security:
    - GET requests only. This script cannot change anything in the instance.
    - Credentials can be saved to .env for reuse. .env belongs in .gitignore.
    - Delete .env and delete the OAuth client in Admin Center when the
      analysis is complete, so the client secret can't be reused.
    - agents.json holds staff names and email addresses (personal data).
      Everything else is configuration only. Use --skip agents if not needed.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import requests


# name, endpoint, expected JSON key, extra params, shape, note
#
# The expected key is a hint, not a contract. Zendesk's reference pages collapse
# their example responses, so several of these keys could not be verified from
# the documentation. find_key() falls back to the first list in the response and
# says so in the output, which is why a wrong hint is survivable.
#
# Shape is "list" for a collection or "object" for a single record
# (account settings is the only object).
ENDPOINTS = [
    ("triggers",            "/api/v2/triggers.json",                  "triggers",            {"page[size]": 100, "include": "usage_1h,usage_24h,usage_7d,usage_30d"}, "list",   "business rules on ticket create/update (sideloads fire counts: usage_1h/24h/7d/30d)"),
    ("trigger_categories",  "/api/v2/trigger_categories",             "trigger_categories",  {"page[size]": 100}, "list",   "trigger category names, joins to category_id in triggers"),
    ("automations",         "/api/v2/automations.json",               "automations",         {"page[size]": 100, "include": "usage_1h,usage_24h,usage_7d,usage_30d"}, "list",   "time-based rules (sideloads tickets processed: usage_1h/24h/7d/30d)"),
    ("ticket_forms",        "/api/v2/ticket_forms",                   "ticket_forms",        None,                "list",   "forms and their field order"),
    ("ticket_fields",       "/api/v2/ticket_fields",                  "ticket_fields",       None,                "list",   "all ticket fields, system and custom"),
    ("custom_statuses",     "/api/v2/custom_statuses",                "custom_statuses",     None,                "list",   "custom ticket statuses, active and inactive"),
    ("sla_policies",        "/api/v2/slas/policies.json",             "sla_policies",        None,                "list",   "SLA policies, filters and targets"),
    ("group_sla_policies",  "/api/v2/group_slas/policies",            "sla_policies",        None,                "list",   "group SLA policies (Enterprise, admin only)"),
    ("views",               "/api/v2/views.json",                     "views",               {"page[size]": 100}, "list",   "views, shared and personal visible to you"),
    ("macros",              "/api/v2/macros.json",                    "macros",              {"page[size]": 100, "include": "usage_1h,usage_24h,usage_7d,usage_30d"}, "list",   "macros, shared and your own personal ones (sideloads use counts: usage_1h/24h/7d/30d; gated to Support Professional / Suite Growth+)"),
    # workspaces and targets reject page[size] with a 400 (verified 21 August 2026,
    # "page must be an integer"), so they are left on offset pagination.
    ("workspaces",          "/api/v2/workspaces",                     "workspaces",          None,                "list",   "contextual workspaces (Enterprise)"),
    ("groups",              "/api/v2/groups.json",                    "groups",              {"page[size]": 100}, "list",   "agent groups"),
    ("group_memberships",   "/api/v2/group_memberships.json",         "group_memberships",   {"page[size]": 100}, "list",   "which agents are in which groups (user_id + group_id)"),
    ("custom_roles",        "/api/v2/custom_roles.json",              "custom_roles",        None,                "list",   "custom agent roles (Enterprise only)"),
    ("apps",                "/api/v2/apps/installations.json",        "installations",       None,                "list",   "installed apps and their settings"),
    ("webhooks",            "/api/v2/webhooks",                       "webhooks",            {"page[size]": 100}, "list",   "webhooks, where triggers send data externally"),
    ("targets",             "/api/v2/targets",                        "targets",             None,                "list",   "targets. URL and branded targets stopped working Oct 2024, email targets still live"),
    ("schedules",           "/api/v2/business_hours/schedules.json",  "schedules",           None,                "list",   "business hours schedules and holidays"),
    ("user_fields",         "/api/v2/user_fields.json",               "user_fields",         {"page[size]": 100}, "list",   "custom user fields"),
    ("organization_fields", "/api/v2/organization_fields",            "organization_fields", {"page[size]": 100}, "list",   "custom organisation fields"),
    ("dynamic_content",     "/api/v2/dynamic_content/items.json",     "items",               {"page[size]": 100}, "list",   "dynamic content items and variants"),
    ("support_addresses",   "/api/v2/recipient_addresses.json",       "recipient_addresses", {"page[size]": 100}, "list",   "support email addresses"),
    ("brands",              "/api/v2/brands.json",                    "brands",              {"page[size]": 100}, "list",   "brands"),
    ("locales",             "/api/v2/locales",                        "locales",             None,                "list",   "translation locales available to the account"),
    ("sharing_agreements",  "/api/v2/sharing_agreements",             "sharing_agreements",  None,                "list",   "ticket sharing agreements with other accounts"),
    ("deletion_schedules",  "/api/v2/deletion_schedules",             "deletion_schedules",  None,                "list",   "data retention / deletion schedules (admin only)"),
    ("tags",                "/api/v2/tags",                           "tags",                {"page[size]": 100}, "list",   "the 20,000 most-used tags of the last 60 days"),
    ("account_settings",    "/api/v2/account/settings",               "settings",            None,                "object", "every account-level setting in one object"),
    ("agents",              "/api/v2/users.json",                     "users",               {"page[size]": 100, "role[]": ["agent", "admin"]}, "list", "agents and admins (CONTAINS PERSONAL DATA)"),
    # Help Center (Guide). Group: helpcenter. Select with --only helpcenter,
    # skip with --skip helpcenter. articles pulls the default brand only; a
    # multi-brand account needs a separate run per brand_id, or use the search
    # endpoint with multibrand=true for a cross-brand keyword search.
    ("articles",            "/api/v2/help_center/articles",           "articles",            {"page[size]": 100}, "list",   "Help Center articles (default brand, includes body HTML)"),
    ("sections",            "/api/v2/help_center/sections",           "sections",            {"page[size]": 100}, "list",   "Help Center sections"),
    ("categories",          "/api/v2/help_center/categories",         "categories",          {"page[size]": 100}, "list",   "Help Center categories"),
    # Added 27 October 2026 for account reviews: visibility segments (who can
    # see which sections) and content tags (AI knowledge clustering; the
    # articles payload carries content_tag_ids that point at this list).
    # user_segments is Guide Team+ (403 on plans without it, skipped cleanly);
    # content_tags is Guide API rather than help_center path, but the wrapper
    # key and cursor pagination behave the same. Both verified against the
    # developer docs' OpenAPI spec 27 October 2026; untested live until the
    # next review pull.
    ("user_segments",       "/api/v2/help_center/user_segments",     "user_segments",       {"page[size]": 100}, "list",   "Help Center visibility segments (who can see which sections)"),
    ("content_tags",        "/api/v2/guide/content_tags",            "content_tags",        {"page[size]": 100}, "list",   "Guide content tags (AI knowledge clustering, joins to content_tag_ids on articles)"),
    # Omnichannel routing. Group: routing. Select with --only routing, skip
    # with --skip routing. Read-only views of the OCR configuration. An empty
    # routing_queues list usually means OCR is on with no custom queues yet;
    # 403/404 means the account has no OCR or the token lacks the admin role.
    # The routing settings themselves (on/off, assignment method,
    # reassign-through-queues) have no API.
    # Verified live on a customer instance, 12 October 2026: /api/v2/queues rejects
    # the page[size] cursor param with a 400 ("page must be an integer"), so it
    # runs on plain offset pagination with no params; /api/v2/queues/definitions
    # returns an object under "definitions", not a list, so it is fetched as an
    # object; /api/v2/capacity/rules returns a bare top-level list with no
    # wrapper, handled in fetch().
    ("routing_queues",      "/api/v2/queues",                          "queues",              None,                "list", "OCR routing queues: conditions, priority order, primary/secondary groups"),
    ("routing_queue_defs",  "/api/v2/queues/definitions",              "definitions",         None,                "object", "queue condition/action definitions (operators and value metadata)"),
    ("capacity_rules",      "/api/v2/capacity/rules",                  "capacity_rules",      {"page[size]": 100}, "list", "OCR capacity rules: per-rule email and messaging capacities"),
    ("unified_agent_statuses", "/api/v2/agent_availabilities/agent_statuses", "agent_statuses", {"page[size]": 100}, "list", "default and custom unified agent statuses"),
]

PII_ENDPOINTS = {"agents"}

HELP_CENTER = {"articles", "sections", "categories", "user_segments", "content_tags"}
ROUTING = {"routing_queues", "routing_queue_defs", "capacity_rules", "unified_agent_statuses"}

GROUPS = {
    "ticketing":  [e[0] for e in ENDPOINTS if e[0] not in HELP_CENTER and e[0] not in ROUTING],
    "routing":    [e[0] for e in ENDPOINTS if e[0] in ROUTING],
    "helpcenter": [e[0] for e in ENDPOINTS if e[0] in HELP_CENTER],
}

# Keys that are pagination scaffolding, never the payload
META_KEYS = {"meta", "links", "next_page", "previous_page", "count", "before_url",
             "after_url", "before_cursor", "after_cursor"}


def load_env():
    """Load credentials from .env file if it exists."""
    env_file = Path(".env")
    if not env_file.exists():
        return None

    env = {}
    with open(env_file) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                env[key] = value

    required = ["ZENDESK_CLIENT_ID", "ZENDESK_CLIENT_SECRET", "ZENDESK_SUBDOMAIN"]
    if all(key in env for key in required):
        return env
    return None


def save_env(client_id, client_secret, subdomain):
    """Save credentials to .env file."""
    env_content = f"""ZENDESK_CLIENT_ID={client_id}
ZENDESK_CLIENT_SECRET={client_secret}
ZENDESK_SUBDOMAIN={subdomain}
"""
    with open(".env", "w") as f:
        f.write(env_content)
    print("\n✓ Credentials saved to .env")


def check_gitignore():
    """Check if .env is in .gitignore."""
    gitignore = Path(".gitignore")
    if not gitignore.exists():
        print("\n⚠️  WARNING: No .gitignore found. Create one and add '.env' to it.")
        return

    with open(gitignore) as f:
        if ".env" not in f.read():
            print("\n⚠️  WARNING: .env not in .gitignore. Add it to prevent committing credentials.")


def get_credentials():
    """Get OAuth client credentials from .env or prompt user."""
    env = load_env()

    if env:
        print("✓ Credentials loaded from .env")
        return env["ZENDESK_CLIENT_ID"], env["ZENDESK_CLIENT_SECRET"], env["ZENDESK_SUBDOMAIN"]

    print("No .env file found. Enter credentials:\n")
    print("Create a confidential OAuth client first:")
    print("Admin Center > Apps and integrations > APIs > OAuth clients")
    print("Allowed scopes: read\n")
    client_id = input("OAuth client ID: ").strip()
    client_secret = input("Client secret: ").strip()
    subdomain = input("Subdomain (e.g., 'acme'): ").strip()

    save = input("\nSave credentials to .env for future runs? (y/n): ").strip().lower()
    if save == "y":
        save_env(client_id, client_secret, subdomain)
        check_gitignore()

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


def next_url(data):
    """
    Return the URL for the next page, or None.

    Zendesk uses two pagination styles:
      - cursor  (triggered by page[size]): links.next, stop when meta.has_more is false
      - offset  (the older style):         next_page, stop when it is null
    """
    meta = data.get("meta")
    links = data.get("links")
    if isinstance(meta, dict) and isinstance(links, dict):
        if meta.get("has_more"):
            return links.get("next")
        return None

    return data.get("next_page")


def find_key(data, expected):
    """
    Return the response key holding the payload.

    Prefers the expected key. Falls back to the first list in the response that
    is not pagination scaffolding, because several endpoints' wrapper keys are
    not visible in Zendesk's documentation. Returns (key, used_fallback).
    """
    if isinstance(data.get(expected), list):
        return expected, False

    for candidate, value in data.items():
        if candidate in META_KEYS:
            continue
        if isinstance(value, list):
            return candidate, True

    return None, False


def fetch_object(endpoint, key, headers, subdomain, params=None):
    """Fetch a single-object endpoint (account settings). Returns a dict or None."""
    url = f"https://{subdomain}.zendesk.com{endpoint}"

    try:
        response = requests.get(url, headers=headers, params=params, timeout=60)
    except requests.exceptions.RequestException as exc:
        print(f"  ✗ {exc}")
        return None

    if response.status_code == 401:
        print("\n✗ Authentication failed. Check the OAuth client ID, secret and subdomain.")
        sys.exit(1)

    if response.status_code in (403, 404):
        print(f"  – not available on this instance ({response.status_code}), skipped")
        return None

    if response.status_code != 200:
        print(f"  ✗ Error {response.status_code}: {response.text[:200]}")
        return None

    data = response.json()
    payload = data.get(key)
    if isinstance(payload, dict):
        return payload

    print(f"  note: expected key '{key}' not found, saving the whole response")
    return data


def fetch(endpoint, key, headers, subdomain, params=None, label=""):
    """
    Fetch every page from an endpoint. Returns a list, or None if the endpoint
    is unavailable on this instance (403/404) so the run can continue.
    """
    url = f"https://{subdomain}.zendesk.com{endpoint}"
    all_items = []
    page = 1
    retries = 0

    while url:
        try:
            response = requests.get(
                url,
                headers=headers,
                params=params if page == 1 else None,
                timeout=60,
            )
        except requests.exceptions.Timeout:
            print("  ✗ Request timed out. Check your network connection.")
            return None
        except requests.exceptions.ConnectionError:
            print("  ✗ Connection error. Check your network connection.")
            return None

        if response.status_code == 401:
            print("\n✗ Authentication failed. Check the OAuth client ID, secret and subdomain.")
            sys.exit(1)

        if response.status_code == 429:
            if retries >= 3:
                print("  ✗ Rate limited three times. Skipping.")
                return None
            wait = int(response.headers.get("Retry-After", 60))
            retries += 1
            print(f"  … rate limited, waiting {wait}s then retrying")
            time.sleep(wait)
            continue

        if response.status_code in (403, 404):
            print(f"  – not available on this instance ({response.status_code}), skipped")
            return None

        if response.status_code != 200:
            print(f"  ✗ Error {response.status_code}: {response.text[:200]}")
            return None

        data = response.json()
        # capacity rules returns a bare top-level list with no wrapper
        # object, so there is no key to find and no pagination to follow
        if isinstance(data, list):
            all_items.extend(data)
            print(f"  {len(data)} items (bare list response, single page)")
            return all_items
        actual_key, used_fallback = find_key(data, key)
        if actual_key is None:
            print(f"  ✗ No list found in the response. Keys: {list(data.keys())}")
            return None
        if used_fallback and page == 1:
            print(f"  note: expected key '{key}' not present, reading '{actual_key}'")

        items = data[actual_key]
        all_items.extend(items)
        if page > 1 or next_url(data):
            print(f"  page {page}: {len(items)} (running total {len(all_items)})")

        url = next_url(data)
        page += 1

    return all_items


def expand_names(tokens):
    """Expand group names to their endpoint names. Endpoint names pass through."""
    result = []
    for token in tokens:
        if token in GROUPS:
            result.extend(GROUPS[token])
        else:
            result.append(token)
    return result


def main():
    names = [e[0] for e in ENDPOINTS]

    parser = argparse.ArgumentParser(description="Fetch Zendesk configuration via API (GET only).")
    parser.add_argument("--only", help="Comma-separated list of endpoints or groups to fetch")
    parser.add_argument("--skip", help="Comma-separated list of endpoints or groups to leave out")
    parser.add_argument("--brand-id", help="Brand ID for Help Center endpoints (pull brands first to find IDs)")
    parser.add_argument("--list", action="store_true", help="List available endpoints and exit")
    args = parser.parse_args()

    if args.list:
        print("\nAvailable endpoints:\n")
        for name, _endpoint, _key, _params, _shape, note in ENDPOINTS:
            group = "helpcenter" if name in HELP_CENTER else ("routing" if name in ROUTING else "ticketing")
            print(f"  {name:<20} {note}  [{group}]")
        print(f"\nGroups: {', '.join(GROUPS.keys())}")
        print("  --only helpcenter    pull articles, sections, categories, user segments, content tags")
        print("  --skip helpcenter    pull everything except Help Center")
        print("  --only ticketing     pull all config endpoints, no Help Center, no routing")
        print("  --only routing       pull OCR queues, queue definitions, capacity rules, statuses")
        print("  --brand-id ID        pull Help Center for one brand (run --only brands first)")
        print()
        return

    selected = ENDPOINTS
    if args.only:
        raw = [n.strip() for n in args.only.split(",") if n.strip()]
        unknown = [n for n in raw if n not in names and n not in GROUPS]
        if unknown:
            print(f"\n✗ Unknown endpoint or group(s): {', '.join(unknown)}")
            print(f"  Endpoints: {', '.join(names)}")
            print(f"  Groups: {', '.join(GROUPS.keys())}\n")
            sys.exit(1)
        wanted = expand_names(raw)
        selected = [e for e in ENDPOINTS if e[0] in wanted]
    if args.skip:
        raw = [n.strip() for n in args.skip.split(",") if n.strip()]
        unknown = [n for n in raw if n not in names and n not in GROUPS]
        if unknown:
            print(f"\n✗ Unknown endpoint or group(s): {', '.join(unknown)}")
            print(f"  Endpoints: {', '.join(names)}")
            print(f"  Groups: {', '.join(GROUPS.keys())}\n")
            sys.exit(1)
        dropped = set(expand_names(raw))
        selected = [e for e in selected if e[0] not in dropped]

    if args.brand_id:
        selected = [
            (name, endpoint, key, {**(params or {}), "brand_id": args.brand_id}, shape, note)
            if name in HELP_CENTER else (name, endpoint, key, params, shape, note)
            for name, endpoint, key, params, shape, note in selected
        ]

    if not selected:
        print("\n✗ Nothing left to fetch.\n")
        sys.exit(1)

    print("\n=== Zendesk Configuration Fetch ===\n")

    client_id, client_secret, subdomain = get_credentials()
    access_token = get_access_token(subdomain, client_id, client_secret)
    headers = {"Authorization": f"Bearer {access_token}"}

    print(f"\nFetching {len(selected)} endpoint(s) from {subdomain}.zendesk.com")
    if args.brand_id:
        print(f"Help Center brand_id: {args.brand_id}")
    print()

    results = {}
    skipped = []

    for name, endpoint, key, params, shape, _note in selected:
        print(f"{name}...")
        if shape == "object":
            payload = fetch_object(endpoint, key, headers, subdomain, params)
        else:
            payload = fetch(endpoint, key, headers, subdomain, params, name)

        if payload is None:
            skipped.append(name)
            continue

        results[name] = payload
        unit = "setting groups" if shape == "object" else ""
        print(f"  ✓ {len(payload)} {unit}".rstrip() + "\n")

    if not results:
        print("\n✗ Nothing fetched. Check the credentials and the token's permissions.\n")
        sys.exit(1)

    output_dir = Path(f"zendesk_config_{subdomain}")
    output_dir.mkdir(exist_ok=True)

    print(f"\nSaving to: {output_dir.absolute()}\n")
    for name, payload in sorted(results.items()):
        filepath = output_dir / f"{name}.json"
        with open(filepath, "w") as f:
            json.dump(payload, f, indent=2)
        size_kb = filepath.stat().st_size / 1024
        flag = "  ← personal data" if name in PII_ENDPOINTS else ""
        unit = "setting groups" if isinstance(payload, dict) else "records"
        print(f"  {name}.json  {len(payload)} {unit}, {size_kb:,.0f} KB{flag}")

    if skipped:
        print(f"\nSkipped (not available or errored): {', '.join(skipped)}")

    print("\n⚠️  SECURITY REMINDER:")
    print("  1. Delete .env when the analysis is complete")
    print("  2. Delete the OAuth client in Admin Center > Apps and integrations >")
    print("     APIs > OAuth clients, so the client secret can't be reused")
    print("  3. agents.json holds staff names and emails. Everything else is")
    print("     configuration only, no customer data.")
    print()


if __name__ == "__main__":
    main()
