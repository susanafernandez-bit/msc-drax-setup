#!/usr/bin/env python3
"""build_manifest.py — the generated list of everything in the shared repo.

WHY THIS EXISTS
The repo is packaged for adopters, and an adopter (or the consultant, checking
the share boundary before a release) needs to know two things the catalogue
does not answer: what exactly ships, and what each file becomes on an adopter's
machine. A hand-written list of files drifts within a few commits, and a stale
manifest is worse than none because it reads as authoritative. So the manifest
is generated from `git ls-files` and fails when a tracked file is not claimed
by a section rule, so a new file cannot ship unlisted.

DESIGN
- Sections are claimed by prefix rules, first match wins. A new file under an
  existing folder is claimed by its section; a new top-level area is not, and
  the build fails until a rule is added. That is the staleness guard.
- Every `.template` / `.template.json` file lands in the materialised table
  with its real filename derived by stripping the suffix. `SPECIAL_BECOMES`
  carries the exceptions where the real file is not the suffix-stripped path.
- NOTES is the one hand-maintained part: a short line per file. A missing note
  is a warning, never a silent blank — the row prints with an explicit
  "(no note yet)" so the gap is visible in the committed doc.

RUN
  python3 .claude/scripts/build_manifest.py           # write docs/manifest.md
  python3 .claude/scripts/build_manifest.py --check   # report only, exit 1 on unclaimed files

Regenerate and commit alongside any change to the tracked file set.
"""

import argparse
import subprocess
import sys

OUT_PATH = "docs/manifest.md"

# Where a template's real file is NOT the suffix-stripped path.
SPECIAL_BECOMES = {
    ".claude/settings.template.json": ".claude/settings.local.json",
    ".claude/scripts/com.drax.daily-brief.plist.template":
        "~/Library/LaunchAgents/com.drax.daily-brief.plist (installed by /setup)",
    ".claude/scripts/dashboard_config.json.template":
        ".claude/scripts/dashboard_config.json",
    ".claude/scripts/hours_ledger_config.template.json":
        ".claude/scripts/hours_ledger_config.json",
    ".claude/scripts/public_holidays.json.template":
        ".claude/scripts/public_holidays.json",
    ".claude/slack-webhook-config.template.json":
        ".claude/slack-webhook-config.json",
}

# One short line per tracked file. Missing entries print as "(no note yet)"
# so the gap is visible rather than silent.
NOTES = {
    # repo scaffolding
    ".gitignore": "The share boundary: what ships versus what stays personal",
    "README.md": "The repo front door: pickup modes and where to start",
    "docs/before-you-start.md": "What an adopter needs in place before /setup",
    "docs/catalogue.md": "The borrow-mode list: what each piece does and needs",
    "docs/manifest.md": "This file",
    ".claude/scheduled_tasks.json": "Scheduled task definitions for Claude Code",

    # templates (config + root)
    "CLAUDE.md.template": "The operating instructions; personalised by /personalise",
    ".claude/DRAX_CONFIG.md.template": "Capability index, keep as-is or tailor",
    ".claude/PROSE_RULES.md.template": "How anything a client reads gets written",
    ".claude/.consultant.template": "Your email, Certinia resource name, SF Contact ID",
    ".claude/settings.template.json": "Claude Code permissions and settings",
    ".claude/slack-webhook-config.template.json": "Webhook for the locked Slack posting helper",
    ".claude/scripts/hours_ledger_config.template.json": "Hours prefixes, accounts and budgets",
    ".claude/scripts/week_pace.py": "Weekly 37.5h pace and projection tally for the brief and ad hoc hours questions",
    ".claude/skills/week-pace/SKILL.md.template": "The /week-pace slash command: thin wrapper on week_pace.py",
    ".claude/scripts/dashboard_config.json.template": "Dashboard account registry, one entry per account",
    ".claude/scripts/public_holidays.json.template": "Region holiday list, filled by holiday_sync",
    ".claude/scripts/com.drax.daily-brief.plist.template": "The launchd job for the scheduled 8:45am brief",

    # agent templates
    ".claude/agents/slack-scanner.md.template": "Channel summariser agent",
    ".claude/agents/transcript-scanner.md.template": "Transcript reader agent",
    ".claude/agents/product-radar-scanner.md.template": "Product-radar reader agent",

    # registry templates
    "Claude | Admin/slack-channels.md.template": "Channel registry, one row per monitored channel",
    "Claude | Admin/DELIVERABLES.md.template": "Deliverables ledger, one column per account",
    "Claude | Admin/client-interests.md.template": "The product radar's interest map",

    # method templates
    "Claude | Admin/project-delivery-method.md.template": "Project lifecycle map: stages, outputs, on-demand templates",

    # skill templates
    ".claude/skills/menu/SKILL.md.template": "Generic skill menu",
    ".claude/skills/check-mail/SKILL.md.template": "Email triage rules; fill in client domains",
    ".claude/skills/daily-brief/SKILL.md.template": "Generic brief procedure",
    ".claude/skills/daily-brief/BRIEF_TEMPLATE.md.template": "Generic brief layout; fill in account codes",
    ".claude/skills/process-wip/skill.md.template": "Generic WIP procedure",
    ".claude/skills/process-wip/USAGE.md.template": "WIP skill usage notes",
    ".claude/skills/process-eac/SKILL.md.template": "Generic EAC session procedure",
    ".claude/skills/process-internal/skill.md.template": "Generic internal-meeting procedure",
    ".claude/skills/session-recap/SKILL.md.template": "Generic recap procedure",
    ".claude/skills/meeting-prep/skill.md.template": "Generic prep procedure",
    ".claude/skills/z3n/skill.md.template": "Generic Zendesk consulting procedure",
    ".claude/skills/z3n/knowledge/README.md.template": "Knowledge base index, starter",
    ".claude/skills/z3n/knowledge/guides/admin-centre-deep-links.md.template":
        "Admin Centre URL shapes; verify each on the account before linking",
    ".claude/skills/account-review/skill.md.template": "Generic account-review procedure",
    ".claude/skills/harvest/skill.md.template": "Generic harvest procedure",
    ".claude/skills/hours-report/skill.md.template": "Generic hours-report procedure",
    ".claude/skills/hours-check/SKILL.md.template": "Generic hours-check procedure",
    ".claude/skills/weekly-timesheet/skill.md.template": "Generic timesheet procedure",
    ".claude/skills/weekly-timesheet/payload.template.json": "Timesheet workbook payload, filled per week",
    ".claude/skills/drax-health/skill.md.template": "Generic health-check procedure",
    ".claude/skills/draft-email/skill.md.template": "Generic email-draft procedure",
    ".claude/skills/draft-recommendation/SKILL.md.template": "Generic recommendation procedure",
    ".claude/skills/monthly-pack/skill.md.template": "Generic monthly-pack procedure",
    "Claude | BoB/ACCOUNT-REVIEW-METHOD.md.template": "The account-review rulebook",

    # scripts
    ".claude/scripts/README.md": "The scripts folder's own guide",
    ".claude/scripts/build_manifest.py": "Generates docs/manifest.md from git ls-files; unclaimed files fail the build",
    ".claude/scripts/requirements.txt": "Python dependencies for the scripts",
    ".claude/scripts/dashboard_style.css": "The dashboard's stylesheet",
    ".claude/scripts/asana_create.py": "Asana card create and list",
    ".claude/scripts/asana_test.py": "Asana connection test",
    ".claude/scripts/brief_utilisation.py": "Utilisation figures for the brief",
    ".claude/scripts/build_config_review.py": "Generic HTML/PDF review-document builder",
    ".claude/scripts/build_config_review_workbook_template.py": "Builds the review workbook template",
    ".claude/scripts/certinia_timecard.py": "Certinia timecard draft write from the weekly workbook",
    ".claude/scripts/check_pdf_links.swift": "Verifies links survive the PDF render",
    ".claude/scripts/check_profile_dates.py": "Profile staleness marker check",
    ".claude/scripts/check_rolling_files.py": "Rolling-file freshness check",
    ".claude/scripts/config_review_doc.py": "Per-review doc build, md to html to pdf",
    ".claude/scripts/date_anchor.py": "The date stamp the hooks print",
    ".claude/scripts/detect_fresh_clone.py": "Setup wizard's fresh-clone detector",
    ".claude/scripts/detect_region.py": "Working-region detection from the Mac timezone",
    ".claude/scripts/email_age.py": "Business-day email aging",
    ".claude/scripts/fetch_zendesk_config.py": "OAuth config pull for account reviews",
    ".claude/scripts/fetch_zendesk_ticket_events.py": "Ticket events pull for reviews",
    ".claude/scripts/fetch_zendesk_tickets.py": "Ticket pull for reviews",
    ".claude/scripts/gather_dashboard.py": "Dashboard data gather",
    ".claude/scripts/harvest_tasks.py": "Open-task harvest from the declared sources",
    ".claude/scripts/helpcentre_radar.py": "Help-centre staleness radar",
    ".claude/scripts/holiday_sync.py": "COMET holiday sync into the region file",
    ".claude/scripts/hours_ledger.py": "The hours ledger engine",
    ".claude/scripts/html_to_pdf.sh": "PDFKit render with link preservation",
    ".claude/scripts/milestone_hours.py": "Per-milestone hours from the SF exports",
    ".claude/scripts/pages_extract.py": "Pages (.pages) text extraction",
    ".claude/scripts/personalise.py": "The name, email and channel swap engine",
    ".claude/scripts/populate_config_review_workbook.py": "Fills the review workbook from the pull",
    ".claude/scripts/post-to-slack.sh": "The locked Slack posting helper",
    ".claude/scripts/read_pdf.swift": "PDF text extraction",
    ".claude/scripts/read_pdf_attrs.swift": "PDF attribute reads",
    ".claude/scripts/read_pptx.py": "PowerPoint text extraction",
    ".claude/scripts/read_spreadsheet.py": "xlsx and csv reader",
    ".claude/scripts/refresh_personal_utilisation.py": "Your Certinia utilisation pull",
    ".claude/scripts/refresh_salesforce_hours.py": "All-resources hours per account via the SF CLI",
    ".claude/scripts/render_brief_html.py": "Brief md to browser HTML",
    ".claude/scripts/render_dashboard.py": "Dashboard HTML render",
    ".claude/scripts/run-daily-brief.sh": "The headless brief wrapper",
    ".claude/scripts/scaffold_account.py": "New-account folder and config scaffolding",
    ".claude/scripts/scaffold_brief.py": "Brief markdown scaffold",
    ".claude/scripts/set_default_app.swift": "Default-application helper",
    ".claude/scripts/sf_milestone.py": "Current-milestone helper, shared by the hours scripts",
    ".claude/scripts/sweep_completed.py": "Completed rows sweep to the archive",
    ".claude/scripts/transcribe_audio.py": "Meeting recording transcription",
    ".claude/scripts/verify_brief.py": "The brief self-check",
    ".claude/scripts/zdeck.py": "Presentation builder, retired for new decks, kept for history",
    ".claude/scripts/zendesk_config_summary.py": "Compact config summariser with SLA audits",

    # skills that ship live
    ".claude/skills/setup/SKILL.md": "The adoption wizard, full or borrow mode",
    ".claude/skills/personalise/SKILL.md": "The personalise skill, front end to personalise.py",
    ".claude/skills/scaffold-account/SKILL.md": "Add a new account to the portfolio",
    ".claude/skills/_template-account-summary/SKILL.md":
        "Per-account summary skill template, read by scaffold_account.py",
    ".claude/skills/monthly-pack/pack_template.html": "Branded pack HTML template",
    ".claude/skills/monthly-pack/pack_chart.py": "The pack's chart builder",
    ".claude/skills/weekly-timesheet/build_timesheet.py": "Timesheet workbook builder",
    ".claude/skills/z3n/knowledge/guides/chat-eol-and-messaging-migration.md":
        "Starter knowledge-base example, generalised",

    # branding
    "Claude | Admin/Admin | Templates/playback-brand.css": "Brand sheet for packs and playbacks",
    "Claude | Admin/Admin | Templates/fonts/Geist-400.woff2": "Brand font",
    "Claude | Admin/Admin | Templates/fonts/Geist-500.woff2": "Brand font",
    "Claude | Admin/Admin | Templates/fonts/GeistMono-400.woff2": "Brand font",
    "Claude | Admin/Admin | Templates/fonts/GeistMono-500.woff2": "Brand font",
    "Claude | Admin/Admin | Templates/fonts/InterTight-400.woff2": "Brand font",
    "Claude | Admin/Admin | Templates/fonts/InterTight-600.woff2": "Brand font",
    "Claude | Admin/Admin | Templates/fonts/InterTight-700.woff2": "Brand font",

    # BoB methodology
    "Claude | BoB/TEMPLATE_Configuration-Review.md": "Blank configuration review doc",
    "Claude | BoB/TEMPLATE_Client-Facing-Deliverable.md": "Generic client-facing deliverable layout",
}

# Section rules: (title, intro, [prefixes]). First match wins.
SECTIONS = [
    ("Repo scaffolding",
     "The repo's own front door and docs. Adopters read these; nothing is materialised from them.",
     [".gitignore", "README.md", "docs/", ".claude/scheduled_tasks.json"]),
    ("Templates the setup wizard materialises",
     "Every file here becomes a real file on the adopter's machine when `/setup` runs. "
     "The real files are personal (account lists, portfolio paths, provenance), which is "
     "why the repo only ever holds the generic template. `.gitignore` enforces the same "
     "boundary from the other side.",
     ["CLAUDE.md.template", ".claude/.consultant.template", ".claude/settings.template.json",
      ".claude/DRAX_CONFIG.md.template", ".claude/PROSE_RULES.md.template",
      ".claude/slack-webhook-config.template.json",
      ".claude/agents/", ".claude/skills/", "Claude | Admin/", "Claude | BoB/",
      ".claude/scripts/hours_ledger_config.template.json",
      ".claude/scripts/dashboard_config.json.template",
      ".claude/scripts/public_holidays.json.template",
      ".claude/scripts/com.drax.daily-brief.plist.template"]),
    ("Skills that ship live",
     "Generic skills and assets with nothing to fill in; they work as-is.",
     [".claude/skills/"]),
    ("The scripts engine",
     "The machinery the skills drive. The catalogue's Scripts section describes the set; "
     "each row here is the one-line version.",
     [".claude/scripts/"]),
    ("Branding and deliverable assets",
     "The brand sheet and fonts the monthly pack and playbacks render from.",
     ["Claude | Admin/Admin | Templates/"]),
]


def is_template(path):
    return path.endswith(".template") or path.endswith(".template.json")


def becomes(path):
    if path in SPECIAL_BECOMES:
        return SPECIAL_BECOMES[path]
    if path.endswith(".template.json"):
        return path[: -len(".template.json")] + ".json"
    return path[: -len(".template")]


def git_files():
    out = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True)
    return sorted(f for f in out.stdout.splitlines() if f)


def claim(files):
    """Assign every file to a section. Returns (sections, unclaimed)."""
    sections = {title: [] for title, _, _ in SECTIONS}
    unclaimed = []
    for f in files:
        if is_template(f):
            title = SECTIONS[1][0]
        else:
            title = next((t for t, _, prefixes in SECTIONS
                          if any(f == p or f.startswith(p) for p in prefixes)), None)
        if title is None:
            unclaimed.append(f)
        else:
            sections[title].append(f)
    return sections, unclaimed


def render(sections, unclaimed):
    lines = [
        "# Drax repo manifest",
        "",
        "Generated by `.claude/scripts/build_manifest.py` from `git ls-files`. "
        "Do not hand-edit: regenerate and commit alongside any change to the tracked "
        "file set. A tracked file that no section claims fails the build, so a new "
        "file cannot ship unlisted. What each piece *does* is the catalogue's job "
        "([docs/catalogue.md](catalogue.md)); this list is only what ships and what "
        "each file becomes on an adopter's machine.",
        "",
    ]
    if unclaimed:
        lines.append("## UNCLAIMED FILES (add a section rule or note)")
        lines += ["- `%s`" % f for f in unclaimed]
        lines.append("")
    for title, intro, _ in SECTIONS:
        rows = sections[title]
        if not rows:
            continue
        lines += ["## " + title, "", intro, ""]
        if title == SECTIONS[1][0]:
            lines += ["| Template | Becomes | What it is |", "|---|---|---|"]
            for f in rows:
                note = NOTES.get(f, "(no note yet)")
                lines.append("| `%s` | `%s` | %s |" % (f, becomes(f), note))
        else:
            lines += ["| File | What it is |", "|---|---|"]
            for f in rows:
                note = NOTES.get(f, "(no note yet)")
                lines.append("| `%s` | %s |" % (f, note))
        lines.append("")
    # note-less files across all sections, for the honest-gap line
    noteless = [f for rows in sections.values() for f in rows if f not in NOTES]
    if noteless:
        lines += ["> %d file(s) carry no note yet; they are listed so the gap is visible "
                  "rather than hidden." % len(noteless), ""]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="report unclaimed and note-less files; exit 1 on unclaimed")
    args = ap.parse_args()

    files = git_files()
    sections, unclaimed = claim(files)
    noteless = [f for rows in sections.values() for f in rows if f not in NOTES]

    if args.check:
        for f in unclaimed:
            print("UNCLAIMED: %s" % f)
        for f in noteless:
            print("no note:   %s" % f)
        print("%d files, %d unclaimed, %d without notes" % (len(files), len(unclaimed), len(noteless)))
        sys.exit(1 if unclaimed else 0)

    if unclaimed:
        print("Refusing to write: unclaimed files (add a section rule):")
        for f in unclaimed:
            print("  " + f)
        sys.exit(1)

    text = render(sections, unclaimed)
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        fh.write(text)
    print("wrote %s (%d files, %d without notes)" % (OUT_PATH, len(files), len(noteless)))


if __name__ == "__main__":
    main()
