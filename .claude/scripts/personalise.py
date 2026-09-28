#!/usr/bin/env python3
"""Personalise a cloned Drax repo for a different consultant.

Swaps the original consultant's name, email and Slack channels across
every tracked file in .claude/. Run once after cloning, before filling
in the config templates. Lexie never runs this; her files already hold
her own values.

Use --dry-run to preview every replacement before anything is written.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLAUDE = ROOT / ".claude"
SELF = Path(__file__).resolve()

# file extensions to process
EXTS = (".md", ".py", ".json")

# The original consultant's project path, as it appears hardcoded in the
# helper scripts (post-to-slack.sh, run-daily-brief.sh). personalise swaps
# this for the adopter's actual repo root (ROOT, computed above), so the
# scripts work wherever the adopter put the repo. On the original
# consultant's own machine ROOT equals this string, so the swap is a no-op
# there (and she never runs personalise anyway).
ORIGINAL_PROJECT_PATH = "/Users/alexis.smith/Library/CloudStorage/GoogleDrive-alexis.smith@zendesk.com/My Drive/00 AVS Claude Code"


def build_replacements(name, full_name, email, assistant_channel, wip_channel, home=None):
    """Ordered so longer strings swap before their substrings."""
    reps = []
    # full project path first, before the email/username substrings inside it
    if str(ROOT) != ORIGINAL_PROJECT_PATH:
        reps.append((ORIGINAL_PROJECT_PATH, str(ROOT)))
    reps.extend([
        ('Alexis "Lexie" Smith', full_name),
        ("Alexis Smith", full_name),
        ("alexis.smith@zendesk.com", email),
        ("#lexie-customer-wips", f"#{wip_channel}"),
        ("lexie-customer-wips", wip_channel),
        ("#lexie-assistant", f"#{assistant_channel}"),
        ("lexie-assistant", assistant_channel),
        ("Lexie", name),
    ])
    if home:
        reps.append(("/Users/alexis.smith", home))
    return reps


LABELS = {
    'Alexis "Lexie" Smith': "the original consultant's full name",
    "Alexis Smith": "the original consultant's full name",
    "alexis.smith@zendesk.com": "the original consultant's email",
    "#lexie-customer-wips": "the customer-wip staging channel",
    "lexie-customer-wips": "the customer-wip staging channel",
    "#lexie-assistant": "the assistant Slack channel",
    "lexie-assistant": "the assistant Slack channel",
    "Lexie": "the original consultant's name",
    "/Users/alexis.smith": "the home folder path",
    "/Users/alexis.smith/Library/CloudStorage/GoogleDrive-alexis.smith@zendesk.com/My Drive/00 AVS Claude Code": "the project folder path",
}


def label_for(old, quiet):
    if quiet and old in LABELS:
        return LABELS[old]
    return repr(old)


def iter_files():
    for p in CLAUDE.rglob("*"):
        if not p.is_file():
            continue
        if p.suffix not in EXTS:
            continue
        if p == SELF:
            continue
        if ".bak" in p.name or p.name.endswith(".bak"):
            continue
        # skip the memory directory if it somehow sits under .claude
        if "memory" in p.parts:
            continue
        yield p


def ask(prompt, default=None):
    suffix = f" [{default}]" if default else ""
    return input(f"{prompt}{suffix}: ").strip() or (default or "")


def main():
    ap = argparse.ArgumentParser(description="Personalise a cloned Drax repo.")
    ap.add_argument("--dry-run", action="store_true", help="Print every replacement, write nothing.")
    ap.add_argument("--name", help='What replaces "Lexie" (e.g. Jane).')
    ap.add_argument("--full-name", help='What replaces "Alexis Smith" (e.g. Jane Doe).')
    ap.add_argument("--email", help="What replaces alexis.smith@zendesk.com.")
    ap.add_argument("--assistant-channel", help="What replaces lexie-assistant (without #).")
    ap.add_argument("--wip-channel", help="What replaces lexie-customer-wips (without #).")
    ap.add_argument("--home", help="Adopter's home path (replaces /Users/alexis.smith).")
    ap.add_argument("--yes", "-y", action="store_true", help="Skip confirmation.")
    ap.add_argument("--quiet-originals", action="store_true",
                    help="Print generic labels instead of the original values being replaced. "
                         "Use when the output is shown to the adopter, so the original consultant's "
                         "name, email, channels and home path are not displayed.")
    args = ap.parse_args()

    print("=== Drax personalise ===\n")
    name = args.name or ask('What replaces "Lexie"? (e.g. Jane)')
    full_name = args.full_name or ask('What replaces "Alexis Smith"? (e.g. Jane Doe)')
    email = args.email or ask("Email (replaces alexis.smith@zendesk.com)")
    assistant_channel = args.assistant_channel or ask("Assistant channel, without # (replaces lexie-assistant)")
    wip_channel = args.wip_channel or ask("Customer-wip staging channel, without # (replaces lexie-customer-wips)")
    home = args.home if args.home is not None else ask("Home path (replaces /Users/alexis.smith, e.g. /Users/jsmith). Press Enter to skip.")

    if not (name and full_name and email and assistant_channel and wip_channel):
        print("\nThe first five values are required. Stopping.")
        sys.exit(1)

    reps = build_replacements(name, full_name, email, assistant_channel, wip_channel, home or None)

    print(f"\nReplacements:")
    for old, new in reps:
        print(f"  {label_for(old, args.quiet_originals)}  ->  {new!r}")

    if args.dry_run:
        print("\nDRY RUN: nothing will be written.\n")
    else:
        if not args.yes and input("\nProceed? [y/N]: ").strip().lower() != "y":
            print("Stopped. Nothing written.")
            sys.exit(0)

    changed_files = 0
    total_replacements = 0

    for f in iter_files():
        rel = f.relative_to(ROOT)
        try:
            text = f.read_text()
        except UnicodeDecodeError:
            continue

        file_reps = 0
        for old, new in reps:
            if old in text:
                count = text.count(old)
                file_reps += count
                if args.dry_run:
                    print(f"  {rel}: {count} x  {label_for(old, args.quiet_originals)} -> {new!r}")
                text = text.replace(old, new)

        if file_reps:
            changed_files += 1
            total_replacements += file_reps
            if not args.dry_run:
                f.write_text(text)
                print(f"  {rel}: {file_reps} replacement(s)")

    mode = " (dry run, nothing written)" if args.dry_run else ""
    print(f"\nDone. {total_replacements} replacement(s) across {changed_files} file(s){mode}.")

    if not args.dry_run:
        identity = CLAUDE / ".consultant"
        existing = {}
        if identity.exists():
            try:
                existing = json.loads(identity.read_text())
            except (json.JSONDecodeError, ValueError):
                existing = {}
        existing.update({
            "name": name,
            "full_name": full_name,
            "email": existing.get("email", email),
            "sf_resource_name": existing.get("sf_resource_name", full_name),
            "sf_contact_id": existing.get("sf_contact_id", ""),
            "manager_profile": existing.get("manager_profile", ""),
            "eac_engagements": existing.get("eac_engagements", []),
            "extra_sources": existing.get("extra_sources", []),
        })
        identity.write_text(json.dumps(existing, indent=2) + "\n")
        print(f"\nWrote consultant identity to .claude/.consultant (used by /scaffold-account).")
        print("\nNext steps:")
        print("  1. Copy CLAUDE.md.template to CLAUDE.md and fill in your portfolio.")
        print("  2. Copy the config templates to their real filenames and fill in your values.")
        print("  3. Authenticate your MCP connections (Slack, Google Calendar, Salesforce, Asana).")
        print("  4. Run /scaffold-account when your first account lands.")


if __name__ == "__main__":
    main()
