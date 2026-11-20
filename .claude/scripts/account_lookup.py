#!/usr/bin/env python3
"""Resolve an account code or name to its folder and profile, from the trees.

The folder trees own this fact. This script reads them directly so no skill,
config or table needs to hold a second copy of a profile path. A hand-maintained
copy is what went stale in the z3n account table (AG listed months after
handover, KTI missing entirely), which is why this exists.

Three trees, one fixed pattern each:
  Claude | BoB/NN CB | Client/CB_[CODE] | ...
  Claude | NonBoB/NN NB | Client/NB_[CODE] | ...
  Claude | EAC/NN EAC | CLIENT/EAC_[CODE] | ...

Usage:
  python3 .claude/scripts/account_lookup.py GYG          resolve a code
  python3 .claude/scripts/account_lookup.py "Praemium"   resolve a name
  python3 .claude/scripts/account_lookup.py --all        list every account
  python3 .claude/scripts/account_lookup.py --audit      verify the pattern, fail loudly
  ... --json                                            machine-readable

Exit codes:
  0  resolved (or --all listed, or --audit clean)
  1  no account matches the argument, or --audit found pattern faults
  2  structural problem (a tree missing, or no account folders found at all)

The --audit mode is the loud version of the silent failure this script exists
for: a folder that breaks the CB_/NB_/EAC_ pattern is invisible to every
lookup (an account quietly stops resolving, exactly the KTI gap), so the audit
names every fault and exits 1. The daily health check runs it; nothing edits
folders on its own, the fix is always Lexie's rename.

Structural notes (a folder that breaks the pattern) print to stderr and do not
fail the lookup, because naming enforcement is the drax-health check's job.
This script reports them so they are visible, but a single odd folder must not
make every other account unresolvable.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

TREES = [
    # (tree folder, folder tag in "NN CB | Name", subfolder prefix, kind label)
    ("Claude | BoB", "CB", "CB_", "BoB (Assist Core)"),
    ("Claude | NonBoB", "NB", "NB_", "NonBoB"),
    ("Claude | EAC", "EAC", "EAC_", "EAC"),
]

PROFILE_SUFFIXES = ("-account-profile.md", "-engagement-profile.md")


def scan():
    """Walk the three trees and return one record per account folder."""
    accounts = []
    notes = []
    found_any_folder = False

    for tree_folder, tag, prefix, kind in TREES:
        tree_path = ROOT / tree_folder
        if not tree_path.is_dir():
            notes.append(f"tree missing: {tree_folder}")
            continue

        for entry in sorted(tree_path.iterdir()):
            if not entry.is_dir():
                continue
            # Folder shape: "NN CB | Client Name"
            parts = entry.name.split("|", 1)
            if len(parts) != 2 or parts[0].strip()[-len(tag):] != tag:
                notes.append(f"unrecognised folder name in {tree_folder}: {entry.name}")
                continue
            name = parts[1].strip()

            # The code lives on the subfolders: CB_[CODE] | Profile etc.
            codes = set()
            profile_dir = None
            for sub in sorted(entry.iterdir()):
                if not sub.is_dir():
                    continue
                sub_parts = sub.name.split("|", 1)
                if len(sub_parts) != 2:
                    continue
                sub_prefix = sub_parts[0].strip()
                if sub_prefix.startswith(prefix):
                    codes.add(sub_prefix[len(prefix):])
                if sub_parts[1].strip() == "Profile":
                    profile_dir = sub

            if not codes:
                notes.append(f"no {prefix}[CODE] subfolder in: {entry.name}")
                continue
            if len(codes) > 1:
                notes.append(
                    f"multiple codes in {entry.name}: {', '.join(sorted(codes))}"
                )
            found_any_folder = True
            accounts.append(
                {
                    "code": sorted(codes)[0],
                    "name": name,
                    "tree": tree_folder,
                    "kind": kind,
                    "folder": f"{tree_folder}/{entry.name}",
                    "profile_dir": profile_dir,
                    "_path": entry,
                }
            )

    if accounts:
        accounts.sort(key=lambda a: (a["tree"], a["code"]))
    return accounts, notes, found_any_folder


def find_profile(rec):
    """The one profile file in the Profile folder, or None with a reason."""
    pdir = rec["profile_dir"]
    if pdir is None:
        return None, "no Profile subfolder"
    candidates = [
        p.name
        for p in sorted(pdir.iterdir())
        if p.is_file() and p.name.endswith(PROFILE_SUFFIXES)
    ]
    if not candidates:
        return None, "no *-account-profile.md / *-engagement-profile.md in Profile"
    code_prefix = rec["code"].lower() + "-"
    matching = [c for c in candidates if c.lower().startswith(code_prefix)]
    if len(matching) == 1:
        return matching[0], None
    if len(matching) > 1:
        return matching[0], f"multiple profile files match the code: {', '.join(matching)}"
    return candidates[0], f"profile file does not match the code: {candidates[0]}"


def resolve(argument, accounts):
    """Case-insensitive match on code first, then on the folder name."""
    needle = argument.strip().lower()
    for rec in accounts:
        if rec["code"].lower() == needle:
            return rec, None
    # Name match: exact folder name, then substring (Praemium, PacBlue, TNG DIGITAL)
    for rec in accounts:
        if rec["name"].lower() == needle:
            return rec, None
    substring_hits = [rec for rec in accounts if needle in rec["name"].lower()]
    if len(substring_hits) == 1:
        return substring_hits[0], None
    if len(substring_hits) > 1:
        return None, "ambiguous name, matches: " + ", ".join(
            f"{r['code']} ({r['name']})" for r in substring_hits
        )
    return None, None


def render(rec, as_json=False):
    profile_file, profile_note = find_profile(rec)
    profile = None
    if profile_file:
        profile = f"{rec['folder']}/{rec['profile_dir'].name}/{profile_file}"
    out = {
        "code": rec["code"],
        "name": rec["name"],
        "tree": rec["tree"],
        "kind": rec["kind"],
        "folder": rec["folder"],
        "profile": profile,
    }
    if profile_note:
        out["profile_note"] = profile_note
    if as_json:
        return out
    lines = [
        f"{rec['code']} — {rec['name']} ({rec['kind']})",
        f"Folder:  {rec['folder']}",
    ]
    lines.append(
        f"Profile: {profile}" if profile else f"Profile: not found — {profile_note}"
    )
    if profile_note and profile:
        lines.append(f"Note: {profile_note}")
    return "\n".join(lines)


def audit(accounts, notes):
    """Every pattern fault, named. Returns a list of fault strings."""
    faults = list(notes)
    for rec in accounts:
        _profile, profile_note = find_profile(rec)
        if profile_note:
            faults.append(f"{rec['folder']}: {profile_note}")
    return faults


def main():
    args = sys.argv[1:]
    as_json = "--json" in args
    do_audit = "--audit" in args
    args = [a for a in args if a not in ("--json", "--audit")]

    accounts, notes, found_any = scan()

    if do_audit:
        faults = audit(accounts, notes)
        if faults:
            print(f"{len(faults)} pattern fault{'s' if len(faults) != 1 else ''}:")
            for f in faults:
                print(f"  ✗ {f}")
            return 1
        print(f"all {len(accounts)} account folders follow the CB_/NB_/EAC_ pattern")
        return 0

    for note in notes:
        print(f"note: {note}", file=sys.stderr)

    if not found_any:
        print("structural problem: no account folders found in any tree", file=sys.stderr)
        return 2

    if not args or args[0] == "--all":
        if as_json:
            print(json.dumps([render(r, True) for r in accounts], indent=2))
        else:
            for rec in accounts:
                print(render(rec))
                print()
        return 0

    if len(args) > 1:
        print("usage: account_lookup.py [CODE or NAME] [--all] [--json]", file=sys.stderr)
        return 2

    rec, ambiguity = resolve(args[0], accounts)
    if ambiguity:
        print(ambiguity, file=sys.stderr)
        return 1
    if rec is None:
        print(
            f"no account matches '{args[0]}'. Known codes: "
            + ", ".join(r["code"] for r in accounts),
            file=sys.stderr,
        )
        return 1
    if as_json:
        print(json.dumps(render(rec, True), indent=2))
    else:
        print(render(rec))
    return 0


if __name__ == "__main__":
    sys.exit(main())
