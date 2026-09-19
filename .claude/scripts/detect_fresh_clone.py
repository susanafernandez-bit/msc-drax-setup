#!/usr/bin/env python3
"""Session-start check: is this a fresh Drax clone that needs setup?

Prints an instruction for Claude to act on if CLAUDE.md is missing
(the template ships as CLAUDE.md.template, not CLAUDE.md). Prints
nothing once setup is complete, so the wizard never re-triggers.

Why a detector and not a direct skill call: a session-start hook runs
a shell command, not a skill. The cleanest bridge is for the script to
print a plain-language instruction that Claude reads at session start
and then offers to run /setup.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLAUDE_MD = ROOT / "CLAUDE.md"
TEMPLATE = ROOT / "CLAUDE.md.template"

# If CLAUDE.md exists, setup is done (or the owner already has their own).
# If only the template exists, this is a fresh clone.
if not CLAUDE_MD.exists() and TEMPLATE.exists():
    print(
        "FRESH CLONE DETECTED: CLAUDE.md is missing and only CLAUDE.md.template "
        "is present. This looks like a freshly cloned Drax repo that has not been "
        "set up yet. Offer to run the /setup skill to personalise the files, install "
        "dependencies and helper scripts, and connect Slack, Google Calendar, Apple "
        "Mail and Salesforce. Do not start setup without asking first."
    )
