#!/usr/bin/env python3
"""Scaffold a new Assist account into Drax.

Interactive by default. Builds the Phase 1 folder tree and starter files,
copies a per-account Slack summary skill, and appends the account to
hours_ledger_config.json. Prints a checklist of the manual edits that
need account context or judgement.

Use --dry-run to see every action without writing anything. This is the
way to test against a throwaway account first.

Proven-on-QRS checklist: see memory 'adding-an-account-to-drax'. This
script automates Phase 1 and the clean appends; the rest stay manual.
"""

import argparse
import json
import os
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLAUDE_DIR = ROOT / ".claude"
BOB = ROOT / "Claude | BoB"
SKILLS = CLAUDE_DIR / "skills"
SCRIPTS = CLAUDE_DIR / "scripts"
LEDGER_CONFIG = SCRIPTS / "hours_ledger_config.json"
TEMPLATE_SKILL = SKILLS / "_template-account-summary" / "SKILL.md"
CONSULTANT_ID = CLAUDE_DIR / ".consultant"


def read_consultant():
    """Return (name, full_name) from .claude/.consultant, or (None, None)."""
    if not CONSULTANT_ID.exists():
        return None, None
    text = CONSULTANT_ID.read_text()
    # JSON since 12 Oct 2026; the old key=value line format is still parsed as a
    # fallback so an adopter's older file keeps working.
    try:
        data = json.loads(text)
        return data.get("name"), data.get("full_name")
    except ValueError:
        pass
    data = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip()
    return data.get("name"), data.get("full_name")


def ask(prompt, default=None):
    suffix = f" [{default}]" if default else ""
    val = input(f"{prompt}{suffix}: ").strip()
    return val or (default or "")


def confirm(prompt):
    return input(f"{prompt} [y/N]: ").strip().lower() == "y"


# ---------- starter content ----------

PROFILE_TEMPLATE = """# Account Profile: {name} ({code})

**Assist Health: rating not recorded** · _new account, added {today}_ · history: [Health Notes/{quarter}.md](<../../../Claude | Admin/Health Notes/{quarter}.md>)

**Live now:** [not yet known] · _as at {today}_
**Emerging:** [not yet known] · _as at {today}_
**Top risk:**
- [not yet known]
· _as at {today}_
**Renewal:** [not yet known] · _as at {today}_
**Entitlements:** [not yet known] · _as at {today}_
**Zendesk team:** AE [not yet known] · CSM [not yet known] · _as at {today}_
**Key contacts:** [not yet known] · _as at {today}_

> _Profile built {today}. Replace this block with the handover summary once the knowledge transfer has happened. Anything marked `[not yet known]` is genuinely unknown._

> **The rating is deliberately not green.** An unrecorded rating reads as unknown everywhere it is used; assuming green is how a struggling account gets no risk section in the health notes.

---

## Assist Engagement

_{today}_ — rating not recorded

_First session pending. Replace this block after the first WIP: one icon, one why-sentence, then a Watch list with named owners and dates._

---

## 1. Company Overview

* **Industry:** [not yet known]
* **Legal entity on the contract:** [not yet known]
* **Locations:** [not yet known]
* **Our Engagement:** Assist Core. [28] hours per month (the contract's figure; 28 is the standard), hours do not carry over.

---

## 2. Key Stakeholders

**Client Team:**
* [not yet known]

**Zendesk Team:**
* **Lexie Smith** — Managed Services Consultant (Assist), from {today}
* **CSM:** [not yet known]
* **AE:** [not yet known]

**The named primary contact matters contractually.** Assist requires one customer-side contact with admin access who coordinates their side. Establish who that is early.

---

## 3. Specific Preferences & Rules

**Z2 ticket search keys** (fill in at the handover; the lookup method is in the scaffold's manual checklist):

- Production org: [not yet known] (numeric ID, plus the `subdomain.zendesk.com-accountID` name)
- Secondary orgs the account's tickets sit under, if any: [not yet known]
- Primary admin requester: [not yet known] (name or email)
- Search method: run `organization:<org id> <keyword>` and `requester:<admin email or domain> <keyword>` in parallel. Tickets do not always sit under the production org, and the requester-domain search is what finds those

* **Terminology:** [not yet known]
* **Timezone:** [not yet known]
* **How they contact Assist:** [not yet known]

---

## 4. Technical Environment & Team Structure

**Plan & Entitlements:**

| Item | Value |
|---|---|
| Suite / Support plan tier | [not yet known] |
| Agent seats | [not yet known] |
| Subscription renewal | [not yet known] |
| ARR | [not yet known] |

**Instances / brands:** [not yet known]

---

## 5. Current Projects & Status

_No projects recorded yet. Populate after the first WIP and discovery._

---

## 6. Active Risks & Issues

- [not yet known]

---

## Hours History

_No Salesforce export yet. Once the first export lands, read it with `python3 .claude/scripts/milestone_hours.py --code {code}`, not by hand._

---

## 7. Recent Decisions Log

_None yet._

---

## 8. Wins & Progress

_None recorded. Wins get tagged to the five Assist Foundational Goals: Foundational Excellence, Agent Efficiencies, Communication Channels, Self Service & Deflection, Data & Insights._

---

## 9. Business Context & Strategic Priorities

[not yet known]

---

## 10. Recent Activity (Last 2 Weeks)

_None yet._

---

## 11. Next Actions & Follow-ups

- [ ] **Hold the first WIP and confirm the cadence** · Owner: Lexie
- [ ] **Get access to the customer-facing Asana board and read it end to end** · Owner: Lexie
- [ ] **Set the Assist Health rating after the first session** · Owner: Lexie

---

_Last major profile update: {today_written}_

_Product announcements checked: never (account added {today_written})._
"""

LATEST_TEMPLATE = """# {name} Slack Summaries - Latest Updates

> **Quick View**: Newest first. Recent entries (last 14 days) show full detail; older entries compress to highlights. Full deep-dive record lives in `_ARCHIVE.md`.

---
"""

ARCHIVE_TEMPLATE = """# {name} Slack Summaries - Full Archive

> Complete detail record, newest first. Nothing is ever removed. For the scannable view see `_LATEST.md`.

---
"""

INITIATIVES_TEMPLATE = """# {code} Asana Initiatives

**Board:** [board name and GID, captured when the account's Asana board is known]
**Identifier:** the board's custom-ID field ({code}ID), registered in ~/.claude/asana-config.json when the board is wired.
**Purpose:** the full card inventory and its mapping to the account profile. The profile carries live workstreams with their {code}ID tags; this file carries everything, including cards that are exploration, parked or pending a keep / close / park decision.
**Maintenance:** refresh with `python3 .claude/scripts/asana_create.py list {code}`.

## Live initiatives (mapped to the profile)

| {code}ID | Card | Profile section |
|---|---|---|

## Cleanup candidates (open, not mapped to the profile)

| {code}ID | Card | Keep / Close / Park |
|---|---|---|

## Rules for this file

- A card earns a profile section while it is live work with narrative; it drops back to this file when it is exploration, parked or closed.
- The profile's Live now and Emerging markers carry the {code}ID tags for the dashboard's board-status lookup; Section 5 headings carry them for navigation.
- Closing a card never breaks anything: the {code}ID is the reference, not the card name.
"""


# ---------- phase 1: folders + starter files ----------

def folder_tree(folder_num, name, code):
    # Sibling "CB_[CODE] | Category" folders directly under the numbered
    # account folder, matching every existing account and the paths the
    # ledger config writes. Found wrong on the first real account add,
    # 23 October 2026: the original built a single "CB_CODE |" container
    # one level deeper.
    base = BOB / f"{folder_num} CB | {name}"
    cat = lambda s: base / f"CB_{code} | {s}"
    return base, [
        cat("Profile") / "Slack Summaries",
        cat("Meeting Notes") / f"{code}_Meeting Prep",
        cat("Meeting Notes") / f"{code}_Processed Notes",
        cat("Meeting Notes") / f"{code}_Source Notes",
        cat("Hours Reports") / f"{code}_Salesforce Exports",
        cat("Hours Reports") / "Monthly Ledgers" / ".store",
        cat("Hours Reports") / "Weekly Reports",
        cat("Playbacks"),
        cat("Presentations"),
        cat("Projects"),
    ]


def build_phase1(folder_num, name, code, dry):
    base, dirs = folder_tree(folder_num, name, code)
    today = date.today().isoformat()
    quarter = f"{today[:4]}-Q{(int(today[5:7]) - 1) // 3 + 1}"
    # The staleness check reads the profile marker and wants a written-out
    # date, not an ISO one; an ISO date in the marker fails check 8.
    today_written = date.fromisoformat(today).strftime("%d %B %Y").lstrip("0")
    actions = []

    for d in dirs:
        actions.append(f"mkdir  {d.relative_to(ROOT)}")
        if not dry:
            d.mkdir(parents=True, exist_ok=True)

    # starter files
    slack_dir = dirs[0]
    latest = slack_dir / "_LATEST.md"
    archive = slack_dir / "_ARCHIVE.md"
    profile = dirs[0].parent / f"{code.lower()}-account-profile.md"

    files = [
        (latest, LATEST_TEMPLATE.format(name=name)),
        (archive, ARCHIVE_TEMPLATE.format(name=name)),
        (profile, PROFILE_TEMPLATE.format(name=name, code=code, today=today, today_written=today_written, quarter=quarter)),
        (dirs[0].parent / f"{code.lower()}-asana-initiatives.md",
         INITIATIVES_TEMPLATE.format(code=code)),
    ]
    for path, content in files:
        actions.append(f"write  {path.relative_to(ROOT)}")
        if not dry:
            path.write_text(content)

    return base, actions


# ---------- phase 2: summary skill ----------

def build_summary_skill(code, name, channel_name, dry):
    target = SKILLS / f"{code.lower()}-summary"
    skill_file = target / "SKILL.md"
    actions = []

    # The genericised template (the shared-repo path) is the single source. It
    # uses tokens [ACCOUNT], [CODE], [channel], [CONSULTANT], [CONSULTANT_FULL].
    # The consultant identity comes from .claude/.consultant, written by
    # personalise.py; with no identity file the consultant tokens are left as
    # placeholders for the adopter to fill.

    if TEMPLATE_SKILL.exists():
        text = TEMPLATE_SKILL.read_text()
        consultant, consultant_full = read_consultant()
        # rewrite the frontmatter: the template ships as a non-invocable
        # template; the copied skill must be invocable with the right name.
        frontmatter = (
            "---\n"
            f"name: {code.lower()}-summary\n"
            f"description: Generate a summary of #{channel_name} Slack channel activity\n"
            "user-invocable: true\n"
            "---"
        )
        if text.startswith("---"):
            _, _, body = text.partition("---\n")
            body = body.split("---", 1)[1]
            text = frontmatter + body
        text = text.replace("[ACCOUNT]", name)
        text = text.replace("[CODE]", code)
        text = text.replace("[code]", code.lower())
        text = text.replace("[channel]", channel_name)
        if consultant:
            text = text.replace("[CONSULTANT]", consultant)
            text = text.replace("[CONSULTANT_FULL]", consultant_full or consultant)
            source = "from _template-account-summary"
        else:
            # leave consultant tokens as placeholders; adopter fills via /personalise
            source = "from _template-account-summary (consultant placeholders left — run /personalise)"
        actions.append(f"mkdir  {target.relative_to(ROOT)}")
        actions.append(f"write  {skill_file.relative_to(ROOT)} ({source})")
        if not dry:
            target.mkdir(parents=True, exist_ok=True)
            skill_file.write_text(text)
        return actions

    actions.append("SKIP   no summary-skill template found (_template-account-summary/SKILL.md)")
    return actions


# ---------- mechanical append: hours_ledger_config.json ----------

def append_ledger_config(folder_num, name, code, domain, dry):
    if not LEDGER_CONFIG.exists():
        return [f"SKIP   {LEDGER_CONFIG.name} not found"]
    actions = []
    folder = f"Claude | BoB/{folder_num} CB | {name}/CB_{code} | Hours Reports"
    profile_path = f"Claude | BoB/{folder_num} CB | {name}/CB_{code} | Profile/{code.lower()}-account-profile.md"
    names = [name, name.lower(), code]
    entry = {
        "code": code,
        "name": name,
        "active": True,
        "folder": folder,
        "salesforce_account_id": "",
        "profile_path": profile_path,
        "names": names,
        "aliases": [],
        "domains": [domain] if domain else [],
    }

    if dry:
        data = json.loads(LEDGER_CONFIG.read_text())
        actions.append(f"would append to {LEDGER_CONFIG.name}: {json.dumps(entry, ensure_ascii=False)}")
        # sanity: check for duplicate code
        existing = {a.get("code") for a in data.get("accounts", [])}
        if code in existing:
            actions.append(f"WARN   code {code} already exists in {LEDGER_CONFIG.name}")
        return actions

    data = json.loads(LEDGER_CONFIG.read_text())
    existing = {a.get("code") for a in data.get("accounts", [])}
    if code in existing:
        return [f"SKIP   code {code} already exists in {LEDGER_CONFIG.name}, not appended"]
    data["accounts"].append(entry)
    LEDGER_CONFIG.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    actions.append(f"append {code} to {LEDGER_CONFIG.name}")
    return actions


# ---------- manual checklist ----------

def manual_checklist(folder_num, name, code, channel_name, channel_id, entity, instances):
    folder = f"Claude | BoB/{folder_num} CB | {name}"
    rows = [
        (".claude/scripts/hours_ledger_config.json",
         f"Fill in salesforce_account_id for {code} (find it with: sf data query --query \"SELECT Id, Name FROM Account WHERE Name LIKE '%<partial>%'\" --target-org prod). "
         f"profile_path is already set."),
        ("First account only: files without shipped templates",
         "The setup wizard materialises slack-channels.md, DELIVERABLES.md and client-interests.md "
         "from their templates, so those exist from day one. Health Notes/ and the agent roadmap "
         "(if kept) have no templates: create the quarter file at its first entry and the roadmap "
         "at its first build rather than expecting either to exist."),
        ("Claude | Admin/slack-channels.md",
         f"Add one row: channel #{channel_name} (ID {channel_id}), type "
         f"'public (internal)' for a Zendesk-only channel or 'private (shared with the "
         f"customer)' for one the customer reads along (the type is reading context, skills "
         f"derive scanner behaviour from it), output path "
         f"{folder}/CB_{code} | Profile/Slack Summaries"),
        ("Claude | Admin/DELIVERABLES.md (health notes table)",
         f"Add a {code} column before 'Submitted to spreadsheet', add the current month's row if "
         f"it is missing, mark prior months n/a (account not held). Current month stays blank (due)."),
        ("Claude | Admin/DELIVERABLES.md (Value Playback tables)",
         f"Add {code} to every table: a column in the monthly pack tracker, a column in the "
         f"quarterly roll-up, a row in the account-level state table, and a column in the hours "
         f"consumption table."),
        ("Claude | Admin/Health Notes/{quarter}.md",
         f"Add a baseline entry for {code}. Create the quarter file if it does not exist yet."),
        ("CLAUDE.md (portfolio table)",
         f"Add a row: {name} | {code} | `{folder_num} CB | {name}` | state, handover note."),
        ("CLAUDE.md (account count line above the table)",
         f"Update the count if it says 'Five accounts' or similar."),
        ("Claude | Admin/client-interests.md",
         f"Add the client's roadmap interests once known from the handover. Create the file at "
         f"this row if it is the first account."),
        (".claude/scripts/dashboard_config.json (the dashboard account registry)",
         f"Add a {code} entry (code, name, sub, util_matches from the Certinia project name, "
         f"cadence). Paths are not configured there: the dashboard resolves folder, profile, "
         f"Salesforce Exports and _LATEST.md from the folder trees via account_lookup.py, so the "
         f"tree folders this scaffold just built are all the path setup there is. A missing entry "
         f"means the account never appears on the portfolio dashboard."
         + (f" This account runs more than one Zendesk instance, so also add an instances "
            f"list: {'; '.join(f'{c} = {n}' for c, n in instances)}. "
            if instances else
            " If the account runs more than one Zendesk instance, also add an instances "
            "list, one entry per instance; instance names usually surface at the "
            "knowledge transfer, so this can wait until then. ")
         + "Each instance entry takes a short code, its name, and tokens matching how that "
         "instance is named in calendar bookings and the profile's Live now / Emerging "
         "lines, because the dashboard matches hours and workstreams to an instance by "
         "those tokens. An instance with nothing active shows as quiet on Assist, so list "
         "every instance the client owns, active or not."),
        (".claude/skills/daily-brief/SKILL.md",
         f"Add a new-account paragraph (reading rules for an account with no profile history "
         f"yet) and the client domains line once the domain is known. Nothing else: the skill "
         f"names no accounts anywhere since 20 November 2026. It reads channels from "
         f"slack-channels.md, resolves accounts through account_lookup.py, and derives the "
         f"wins-harvest account set from the registry's client rows, so a new account appears "
         f"in all of those the moment its registry row and folder exist."),
        (".claude/skills/daily-brief/BRIEF_TEMPLATE.md",
         "Nothing needed: the template is account-agnostic since the 7 October 2026 redesign, "
         "and the brief reads accounts from the DELIVERABLES.md columns and the channel registry."),
        (".claude/skills/hours-report",
         "Nothing needed: the skill resolves accounts through account_lookup.py (converted "
         "20 November 2026), so the folder tree this scaffold just built is the whole setup."),
        (".claude/skills/meeting-prep",
         "Nothing needed: same lookup conversion, 20 November 2026. The two account-list "
         "spots it used to need are gone."),
        (".claude/skills/process-wip",
         "Nothing needed: same lookup conversion, 20 November 2026."),
        (".claude/skills/weekly-timesheet", f"Add {code} to the account list, with the Certinia project name."),
        (".claude/skills/z3n (new-account caveat)",
         f"Add a short new-account caveat paragraph stating which entitlements are confirmed "
         f"and which are not, so feature answers never assume an unpurchased product. The "
         f"account-code list and profile path table it used to need are gone since "
         f"20 November 2026: z3n resolves through account_lookup.py."),
        (".claude/DRAX_CONFIG.md (2 spots)", f"Add {code} where accounts are listed."),
        (".claude/agent-roadmap.md, if kept (count sweep)",
         "Sweep prose for hard-coded portfolio counts ('four accounts', skill lists). Nothing "
         "checks it. The roadmap does not ship, so a fresh clone has no file to sweep."),
    ]
    if entity:
        rows.append(("Salesforce project name",
                     f"Confirm the legal-entity project string for {code} is '{entity}'. "
                     f"A customer can have two projects; never derive from a pattern."))
    rows.append(("Asana board and {code}ID wiring",
                 f"When the account's Asana board is known (usually at the knowledge transfer), add it to ~/.claude/asana-config.json "
                 f"under projects as `{code}`, and, once the client-side custom-ID field exists, register its GID and prefix under "
                 f"id_fields (`create_defaults` only where the board has a Status field). Then fill in the board header in "
                 f"`{code.lower()}-asana-initiatives.md` and map the live initiatives to the profile. Pattern set 27 October 2026, PRA the pilot."))
    rows.append(("Account profile Section 3 (Z2 ticket search keys)",
                 "Look up the client's Zendesk (Z2) org record and fill in the block. Search organizations by name; "
                 "where several same-named records come back (most usually deleted or merged, and nothing marks the live one), "
                 "take a ticket known to belong to the client, read its organization_id, and confirm by matching the org's "
                 "Salesforce Account ID field against the Salesforce account ID. Record the primary admin requester too."))
    return rows


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser(description="Scaffold a new Assist account into Drax.")
    ap.add_argument("--dry-run", action="store_true", help="Print every action, write nothing.")
    ap.add_argument("--code", help="Account code (e.g. ABC). Skips the prompt.")
    ap.add_argument("--name", help="Account name (e.g. Acme). Skips the prompt.")
    ap.add_argument("--folder-num", help="Folder number (e.g. 08). Skips the prompt.")
    ap.add_argument("--channel-name", help="Slack channel name without # (e.g. cx-acme).")
    ap.add_argument("--channel-id", help="Slack channel ID.")
    ap.add_argument("--domain", help="Customer email domain (optional).")
    ap.add_argument("--entity", help="Salesforce legal entity / project name (optional).")
    ap.add_argument("--instances", default="", help=(
        "Multi-instance accounts: comma-separated CODE=Full Name pairs, "
        "e.g. 'GE=Guest Experience,RS=Restaurant Solutions'. Empty if single-instance "
        "or not yet known (instance names usually surface at the knowledge transfer)."))
    ap.add_argument("--yes", "-y", action="store_true", help="Skip the confirmation prompt.")
    args = ap.parse_args()

    print("=== Drax account scaffold ===\n")
    code = (args.code or ask("Account code (uppercase, e.g. ABC)")).upper()
    name = args.name or ask("Account name (e.g. Acme)")
    folder_num = args.folder_num or ask("Folder number (e.g. 08)")
    channel_name = args.channel_name or ask("Slack channel name without # (e.g. cx-acme)")
    channel_id = args.channel_id or ask("Slack channel ID (e.g. C123ABC45DE)")
    domain = args.domain if args.domain is not None else ask("Customer email domain (optional, press Enter to skip)")
    entity = args.entity if args.entity is not None else ask("Salesforce legal entity / project name (optional, press Enter to skip)")

    instances = []
    for pair in (args.instances or "").split(","):
        if "=" in pair:
            ic, iname = pair.split("=", 1)
            instances.append((ic.strip(), iname.strip()))

    if not (code and name and folder_num and channel_name):
        print("\nCode, name, folder number and channel name are all required. Stopping.")
        sys.exit(1)

    print(f"\nCode: {code}  Name: {name}  Folder: {folder_num}  Channel: #{channel_name}")
    if args.dry_run:
        print("DRY RUN: nothing will be written.\n")
    else:
        if not args.yes and not confirm("Proceed?"):
            print("Stopped. Nothing written.")
            sys.exit(0)

    all_actions = []

    print("--- Phase 1: folders + starter files ---")
    base, a = build_phase1(folder_num, name, code, args.dry_run)
    all_actions.extend(a)
    for x in a:
        print(f"  {x}")

    print("\n--- Phase 2: Slack summary skill ---")
    a = build_summary_skill(code, name, channel_name, args.dry_run)
    all_actions.extend(a)
    for x in a:
        print(f"  {x}")

    print("\n--- Mechanical append: hours_ledger_config.json ---")
    a = append_ledger_config(folder_num, name, code, domain, args.dry_run)
    all_actions.extend(a)
    for x in a:
        print(f"  {x}")

    print("\n--- Manual edits remaining (need account context or judgement) ---")
    quarter = f"{date.today().year}-Q{(date.today().month - 1) // 3 + 1}"
    for target, what in manual_checklist(folder_num, name, code, channel_name, channel_id, entity, instances):
        print(f"  {target}")
        print(f"    {what}")

    print(f"\nDone. {len(all_actions)} automated action(s)" + (" (dry run, nothing written)." if args.dry_run else "."))
    print("Four things need no work: check_rolling_files.py, check_profile_dates.py, "
          "hours_ledger.py and drax-health discover accounts from the folders and config.")


if __name__ == "__main__":
    main()
