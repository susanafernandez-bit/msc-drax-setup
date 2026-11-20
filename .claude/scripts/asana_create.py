#!/usr/bin/env python3
"""Asana card creation for /process-wip.

GUARDRAIL: this script has no delete subcommand and never will. Never call the
Asana DELETE /tasks/{gid} endpoint by any means (inline Python, curl, or
otherwise) without Lexie's explicit permission. Deletion is irreversible in
Asana and the board is client-facing. Added 11 September 2026 on Lexie's call.

Subcommands:
  list <label>                          Print cards on a board with their item ID, GID, name, state
  create <label> --name "..." [--notes "..."]
                                        Create a new card, auto-assigning the next sequential item ID
  comment <label> --item-id XYZID-14 --text "..."
                                        Add a comment to the card matching that item ID

<label> is a key in ~/.claude/asana-config.json -> projects (e.g. XYZ, TEST).
The item-ID field (e.g. XYZID) is configured per project under id_fields, and is
the stable cross-system reference: card-name matching is avoided because a renamed
card silently stops matching. The confirmation step happens in chat before this
script is called. Never prints the token."""

import argparse
import json
import os
import sys
import time
import urllib.request
import urllib.error

CONFIG_PATH = os.path.expanduser("~/.claude/asana-config.json")
API = "https://app.asana.com/api/1.0"


def load_config(label):
    with open(CONFIG_PATH) as f:
        c = json.load(f)
    token = c.get("token", "")
    if not token or token.startswith("PASTE_"):
        sys.exit("Token is a placeholder in ~/.claude/asana-config.json")
    project = c.get("projects", {}).get(label)
    if not project:
        sys.exit(f"No project mapped for label '{label}' in ~/.claude/asana-config.json")
    id_field = c.get("id_fields", {}).get(label)
    create_defaults = c.get("create_defaults", {}).get(label)
    return token, str(project), id_field, create_defaults


def call(method, path, token, body=None):
    url = f"{API}/{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())
    except Exception as e:
        return None, {"error": str(e)}


def fetch_tasks(token, proj, id_field, status_field_gid=None, project_field_gid=None):
    """Return list of {gid, name, completed, item_id, status, initiative,
    section, modified_at} for all tasks on the board. Status is the board's
    Status custom field enum, when the board has one; section is the board
    section (column) the card sits in, the organisation boards that do not
    fill the Status field actually use (20 Nov 2026); initiative is the
    board's Project custom field (its own name and gid per board, e.g. 'GYG
    PX Project'), an enum on every board configured so far; modified_at is
    the last time the card changed in any way."""
    # memberships need the explicit sub-field path: bare 'memberships' and
    # 'memberships.all' return empty objects on this API version.
    fields = ("name,completed,custom_fields,modified_at,due_on,"
              "memberships.section,memberships.section.name")
    # Paginate: the API caps at 100 tasks a page, and boards over 100 cards
    # (PRA has 136) silently lost the rest before this loop.
    out = []
    field_gid = id_field.get("field_gid") if id_field else None
    offset = ""
    while True:
        status, data = call(
            "GET", f"projects/{proj}/tasks?limit=100&opt_fields={fields}{offset}", token)
        if status != 200:
            print(f"Failed to read board {proj}: HTTP {status}")
            print(json.dumps(data, indent=2))
            return []
        for t in data.get("data", []):
            item_id = ""
            card_status = ""
            initiative = ""
            section = ""
            for cf in t.get("custom_fields", []):
                if field_gid and cf.get("gid") == field_gid:
                    item_id = cf.get("text_value") or ""
                if status_field_gid and cf.get("gid") == status_field_gid:
                    ev = cf.get("enum_value") or {}
                    card_status = ev.get("name") or ""
                if project_field_gid and cf.get("gid") == project_field_gid:
                    ev = cf.get("enum_value") or {}
                    initiative = ev.get("name") or cf.get("text_value") or ""
            for mb in t.get("memberships") or []:
                sec = (mb.get("section") or {})
                if sec.get("name") and sec.get("name") not in ("Untitled section",):
                    section = sec["name"]
            out.append({"gid": t["gid"], "name": t["name"],
                        "completed": t.get("completed", False), "item_id": item_id,
                        "status": card_status, "initiative": initiative,
                        "section": section, "due": t.get("due_on") or "",
                        "modified_at": t.get("modified_at", ""),
                        "project": proj})
        nxt = (data.get("next_page") or {}).get("offset")
        if not nxt:
            break
        offset = f"&offset={nxt}"
    return out


def sibling_project_gids(label, id_field):
    """Return project GIDs of every board sharing this label's id_field field_gid,
    including this label's own. The custom-ID field is shared across boards (e.g. all
    five ABC boards share ABCID), so an item ID is unique across the whole set and a
    card may live on a sibling board, not the one named by the label. XYZID and ABCID
    are different fields, so an XYZ search stays within XYZ and an ABC search stays
    within the five ABC boards."""
    if not id_field:
        return None
    with open(CONFIG_PATH) as f:
        c = json.load(f)
    target = id_field["field_gid"]
    gids = []
    for lbl, cfg in c.get("id_fields", {}).items():
        if isinstance(cfg, dict) and cfg.get("field_gid") == target:
            proj = c.get("projects", {}).get(lbl)
            if proj:
                gids.append(str(proj))
    return gids


def cmd_list(args):
    token, proj, id_field, defaults = load_config(args.label)
    sfg = (defaults or {}).get("status_field_gid")
    pfg = (defaults or {}).get("project_field_gid")
    tasks = fetch_tasks(token, proj, id_field, status_field_gid=sfg,
                        project_field_gid=pfg)
    if getattr(args, "json", False):
        print(json.dumps(tasks, indent=1))
        return
    print(f"{len(tasks)} cards on {args.label} board (GID {proj})")
    for t in sorted(tasks, key=lambda x: x["completed"]):
        mark = "x" if t["completed"] else " "
        iid = t["item_id"] or "(none)"
        st = t["status"] or "-"
        init = t["initiative"] or "-"
        mod = (t["modified_at"] or "")[:10]
        print(f"[{mark}] {iid:12}  {t['gid']}  {t['name']}  |  {st}  |  {init}  |  moved {mod}")


def cmd_create(args):
    token, proj, id_field, defaults = load_config(args.label)
    # The item-ID field is an Asana auto-generated custom ID field, so it cannot
    # be set manually (the API rejects it with cannot_manually_create_or_update_custom_id_field).
    # Asana assigns the next ID itself when the task enters the project. Create without
    # setting it, then read it back. The Status field is a regular enum and can be set.
    data_payload = {"name": args.name, "notes": args.notes or "", "projects": [proj]}
    if defaults and defaults.get("status_field_gid") and defaults.get("new_status_enum_gid"):
        data_payload["custom_fields"] = {
            defaults["status_field_gid"]: defaults["new_status_enum_gid"]
        }
    status, data = call("POST", "tasks", token, body={"data": data_payload})
    if status not in (200, 201):
        print(f"Create failed: HTTP {status}")
        print(json.dumps(data, indent=2))
        sys.exit(1)
    task = data.get("data", {})
    gid = task.get("gid")
    assigned_id = ""
    if id_field:
        for attempt in range(3):
            st, d2 = call("GET", f"tasks/{gid}?opt_fields=custom_fields", token)
            if st == 200:
                for cf in d2.get("data", {}).get("custom_fields", []):
                    if cf.get("gid") == id_field["field_gid"]:
                        assigned_id = cf.get("text_value") or ""
            if assigned_id:
                break
            time.sleep(1.5)
    label = f"  ({assigned_id}, " if assigned_id else "  ("
    print(f"Created card: {task.get('name')}{label}GID {gid})")
    print(f"View: https://app.asana.com/0/{proj}/{gid}")


def cmd_comment(args):
    token, proj, id_field, _ = load_config(args.label)
    if not id_field:
        sys.exit(f"No id_fields configured for '{args.label}'.")
    siblings = sibling_project_gids(args.label, id_field) or [proj]
    tasks = []
    for p in siblings:
        tasks.extend(fetch_tasks(token, p, id_field))
    match = [t for t in tasks if t["item_id"] == args.item_id]
    if not match:
        sys.exit(f"No card with item ID {args.item_id} across {args.label} and its sibling boards. Run 'list {args.label}' to check.")
    if len(match) > 1:
        sys.exit(f"Multiple cards carry item ID {args.item_id}. Resolve the duplicate before commenting.")
    card = match[0]
    status, data = call("POST", f"tasks/{card['gid']}/stories", token, body={"data": {"text": args.text}})
    if status not in (200, 201):
        print(f"Comment failed: HTTP {status}")
        print(json.dumps(data, indent=2))
        sys.exit(1)
    print(f"Comment added to {args.item_id} ({card['name']}, GID {card['gid']})")


def main():
    p = argparse.ArgumentParser(description="Asana card creation for /process-wip")
    sub = p.add_subparsers(dest="cmd", required=True)

    pl = sub.add_parser("list", help="List cards on a board")
    pl.add_argument("label")
    pl.add_argument("--json", action="store_true",
                    help="machine-readable output: one JSON array of cards with status and modified_at")
    pl.set_defaults(func=cmd_list)

    pc = sub.add_parser("create", help="Create a new card with the next item ID")
    pc.add_argument("label")
    pc.add_argument("--name", required=True)
    pc.add_argument("--notes", default="")
    pc.set_defaults(func=cmd_create)

    pm = sub.add_parser("comment", help="Add a comment to a card by item ID")
    pm.add_argument("label")
    pm.add_argument("--item-id", required=True, help="e.g. XYZID-14")
    pm.add_argument("--text", required=True)
    pm.set_defaults(func=cmd_comment)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
