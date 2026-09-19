#!/usr/bin/env python3
"""One-off test: confirm the Asana token works by creating a single
throwaway task in the personal TEST board, then reporting it back.
Deletes nothing. Run from anywhere; reads ~/.claude/asana-config.json."""

import json
import os
import sys
import urllib.request
import urllib.error

CONFIG_PATH = os.path.expanduser("~/.claude/asana-config.json")
API = "https://app.asana.com/api/1.0"


def load_config():
    with open(CONFIG_PATH) as f:
        c = json.load(f)
    token = c.get("token", "")
    project = c.get("projects", {}).get("TEST", "")
    if not token or token.startswith("PASTE_"):
        sys.exit("Token is a placeholder. Paste a real token into ~/.claude/asana-config.json")
    if not project or str(project).startswith("PASTE_"):
        sys.exit("TEST project ID is a placeholder. Set it in ~/.claude/asana-config.json")
    return token, str(project)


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


def main():
    token, project_gid = load_config()

    # 1. Verify the project is readable with this token.
    status, data = call("GET", f"projects/{project_gid}", token)
    if status != 200:
        print(f"Could not read project {project_gid}: HTTP {status}")
        print(json.dumps(data, indent=2))
        sys.exit(1)
    print(f"Project readable: {data.get('data',{}).get('name','?')}  (GID {project_gid})")

    # 2. Create one throwaway task in it.
    status, data = call("POST", "tasks", token, body={
        "data": {
            "name": "TEST, delete me",
            "notes": "Created by Drax asana_test.py to confirm the token works. Safe to delete.",
            "projects": [project_gid],
        }
    })
    if status not in (200, 201):
        print(f"Task creation failed: HTTP {status}")
        print(json.dumps(data, indent=2))
        sys.exit(1)
    task = data.get("data", {})
    print(f"Task created: {task.get('name')}  (GID {task.get('gid')})")
    print(f"View: https://app.asana.com/0/{project_gid}/{task.get('gid')}")


if __name__ == "__main__":
    main()
