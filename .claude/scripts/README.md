# Scripts Catalog

Utility scripts supporting Drax capabilities. Grouped by purpose.

**Created**: 20 August 2026

---

## Data Readers

### read_pptx.py
Extracts text from PowerPoint (.pptx) files, slide by slide.

**Usage:**
```bash
python3 read_pptx.py file.pptx
```

**Returns:** Slide-by-slide text including titles, body text, notes and tables.

**Reusable:** Yes, any .pptx file.

---

### read_spreadsheet.py
Reads Excel (.xlsx) and CSV files.

**Usage:**
```bash
python3 read_spreadsheet.py file.xlsx
```

**Note:** .gsheet files are pointers, download as .xlsx first.

**Reusable:** Yes, any spreadsheet.

---

### read_pdf.swift
Extracts text from PDF files using Swift PDFKit.

**Usage:**
```bash
swift read_pdf.swift file.pdf
```

**Why:** Built-in PDF Read tool fails on this Mac (no poppler).

**Reusable:** Yes, any PDF.

---

### fetch_zendesk_config.py
Fetches an instance's configuration via the Zendesk API, one JSON file per object type. GET requests only, so it cannot change anything in the instance.

**Usage:**
```bash
python3 fetch_zendesk_config.py
python3 fetch_zendesk_config.py --list                       # show endpoints
python3 fetch_zendesk_config.py --only triggers,macros       # subset
python3 fetch_zendesk_config.py --skip agents                # leave one out
# Prompts for email, API token, subdomain, or reads from .env if it exists
```

**Covers 29 endpoints**, all Ticketing API: triggers, trigger categories, automations, ticket forms, ticket fields, custom statuses, SLA policies, group SLA policies, views, macros, workspaces, groups, group memberships, custom roles, apps, webhooks, targets, schedules, user fields, organisation fields, dynamic content, support addresses, brands, locales, sharing agreements, deletion schedules, tags, account settings, agents.

**Not covered:** Help Centre, Talk, WFM, QA and skill-based routing. Reasoning and effort in `Claude | Admin/agent-roadmap.md` under "the config fetch beyond Ticketing".

**Covers two gaps in Julie Mathevet's Chrome extension export**, which does custom roles only at a high level and omits team members and group memberships. See `Claude | Admin/consultant-toolkit.md`.

**`account_settings` returns one object, not a list**, so it has its own fetch path and its file is a single JSON object.

**Response keys are detected, not trusted.** Zendesk's reference pages collapse their example responses, so the wrapper key for several endpoints cannot be read from the documentation. The script prefers the expected key and falls back to the first non-pagination list in the response, printing a note when it does.

**Outputs:** `zendesk_config_<subdomain>/<name>.json` in the folder you run it from, with correct operator data (fixes the Chrome extension negation bug).

**Reusable:** Yes, any Zendesk instance with a valid API token.

**Security:** Uses .env for credentials, never commits to git. Delete .env and revoke the token when done. `agents.json` holds staff names and emails, everything else is configuration only. Use `--skip agents` where personal data is not needed.

**Pairs with:** `zendesk_config_summary.py`, which reads the output. Use that rather than opening the JSON files.

---

### zendesk_config_summary.py
Reads the JSON files `fetch_zendesk_config.py` produces and prints compact summaries, so an account review can be worked without whole config files landing in the conversation.

**Usage:**
```bash
python3 zendesk_config_summary.py <pull_dir> --counts
python3 zendesk_config_summary.py <pull_dir> --summarise triggers
python3 zendesk_config_summary.py <pull_dir> --summarise triggers --detail
python3 zendesk_config_summary.py <pull_dir> --summarise triggers --inactive
python3 zendesk_config_summary.py <pull_dir> --summarise triggers --category "Initial category"
python3 zendesk_config_summary.py <pull_dir> --summarise triggers --grep ticket_form_id
python3 zendesk_config_summary.py <pull_dir> --summarise sla_policies --detail
python3 zendesk_config_summary.py <pull_dir> --reconcile triggers <export.csv>
python3 zendesk_config_summary.py <pull_dir> --sla-audit sla_policies
python3 zendesk_config_summary.py <pull_dir> --sla-audit group_sla_policies
python3 zendesk_config_summary.py <pull_dir> --sla-consistency sla_policies
python3 zendesk_config_summary.py <pull_dir> --sla-consistency group_sla_policies
```

**Why it exists:** reading the raw JSON is the single largest cost in an account review and almost all of it is waste. Zip has 1,419 triggers, 3,168 macros and 1,646 ticket fields, and the analysis needs a line per rule rather than the full record. **Never open the JSON files directly, use this.**

**Five modes.** `--counts` gives every object type with its record count and, where the object has an active flag, the active/inactive split. `--summarise` gives one compact line per record, with `--detail` adding conditions, actions and the last-updated date. `--reconcile` compares a Chrome extension export CSV against the pull by record ID and states the verdict. `--sla-audit` runs three checks across `sla_policies` or `group_sla_policies`. `--sla-consistency` reads each policy on its own and gives it a verdict.

**`--counts` also prints what the Admin Centre shows, and that is the figure to quote to a customer.** The API returns records the admin lists do not: **personal macros and views**, the ones an agent builds for themselves and carrying `restriction.type == "User"`, and the **Zendesk system ticket fields**. So a raw count is higher than what the customer sees on their own screen. On Zip that is 3,168 macros against 3,019, 903 views against 898, and 1,646 fields against 1,639 custom. It was caught because Lexie opened the instance while reviewing a draft slide, which is the only reason it did not reach the customer. **A customer-facing count that contradicts their own screen costs the credibility of every other figure alongside it**, so use the shared or custom figure in anything shared and say so where a raw total is used internally.

**Values are clipped to 60 characters** by default, raise with `--width`. Notification actions carry the whole email body, which is hundreds of words of no analytical value and would undo the point of the script. A clip is marked `…[+N]` so nothing looks complete when it is not.

**Triggers and both SLA types have purpose-built renderers**, other types fall back to a generic one that prints ID, active flag and title. Adding a renderer per type takes a few minutes and belongs in the review that needs it.

**Filters store IDs, not names**, so `group_id is 22999735` is unactionable on its own. `--summarise` and `--sla-audit` resolve group, brand, ticket form and custom field dropdown IDs to names from the same pull. Where an ID has no match it prints `(UNRESOLVED)`, which is worth seeing on its own: it means the filter points at something that no longer exists.

**Why `--sla-audit` exists.** SLA policies evaluate in position order and the **first match wins**, and nothing in the Zendesk admin interface shows that. So a policy can be present, correct and completely unreachable because a broader one sits above it, with nothing on screen to say so. The three checks are:
- **Unreachable policies.** An earlier policy whose conditions are a subset of a later one's claims every ticket the later would have matched. Sound only for filters with no MEET ANY block, so policies with one are skipped rather than guessed at.
- **Identical filters.** Same test, different targets. Prints each policy's targets side by side so the intent behind the split is visible.
- **Group coverage.** Which groups are named in a policy filter and which are named in none, plus the policies that name no group at all, because those can catch tickets from anywhere and have to be read alongside the first check.

On Zip this found two unreachable policies out of 32 and 19 groups of 33 named in no policy, neither of which was visible in the interface.

**Why `--sla-consistency` exists, and how it differs.** `--sla-audit` looks **across** policies for shadowing and coverage. `--sla-consistency` looks **inside** each one and gives every policy a verdict, so the pass is complete rather than a selection of the interesting ones. Added 24 August 2026 to Lexie's design for the Zip readout: the customer-facing output is the high-level picture first, then a per-policy pass naming what looks wrong in each against how Zendesk actually behaves. The checks:
- **ANY-ALWAYS-TRUE.** A MEET ANY block holding two or more `is not` conditions on the same single-select field is true for every ticket, because a ticket holds one value and can fail at most one condition. The block narrows nothing and the policy is really only its MEET ALL conditions. **This is the check most worth having**, because the admin screen lists conditions without evaluating them, so an always-true block looks identical to a working one.
- **ANY-REDUNDANT.** A condition present in both the MEET ALL and the MEET ANY block. The MEET ALL copy is already required, so the OR is satisfied on every ticket that reaches the policy.
- **PRIORITY-GAP.** A metric with a target on some priorities and not others, which leaves the missing ones with no clock. The most common cause of an SLA that appears not to work.
- **CLOCK-SPLIT** and **CLOCK-MIXED.** One metric running on business hours for some priorities and calendar hours for others, and business and calendar hours mixed across the policy.
- **NO-CUSTOMER-TARGET** and **NO-FIRST-REPLY.** Targets only on internal metrics, or no time to first response. **Suppressed on `group_sla_policies`**, which can only measure `group_ownership_time`, so firing it there would report the product as a fault on all fourteen.
- **SHORT-TARGET**, **LONG-TARGET**, **EXCLUSION-ONLY**, **NO-TARGETS**, **NO-FILTER**, **DEAD-REFERENCE.**

**Nothing it reports is asserted as a fault**, and the output says so. Several checks have legitimate answers only the customer knows, so each goes to them as a question about intent. On Zip: 28 of 32 standard and 5 of 14 group policies had something to raise, of which two were logic faults and the rest were design questions.

**The finding that justified `--reconcile`:** the Chrome extension export is **active only, and it says so nowhere**. On Zip it showed 930 triggers where the instance holds 1,419, so 483 inactive ones were invisible and every proportion quoted off it had an active-only denominator. Run `--reconcile` before trusting any figure carried over from an extension-based analysis.

**The API carries no usage figures at all**, on triggers, automations, views or SLA policies. Fire counts and last-activity dates exist only in the extension export. So this script says what a rule does and never how often it runs. **Do not blend the two in one sentence**, label each figure with its source.

**Reusable:** Yes, any pull from any instance. Read-only, it never writes to the pull.

**Handles both pagination styles.** Passing `page[size]` switches Zendesk to cursor pagination (`links.next` / `meta.has_more`); without it, endpoints return `next_page`. Reading only one of the two silently truncates large endpoints at 100 records.

**Endpoints that are not available on an instance** (custom roles needs Enterprise, apps needs admin) return 403 or 404 and are skipped and reported, not treated as a failure.

**Added:** 20 August 2026, built for the Zip config workbook data quality issue. Extended from 5 to 18 endpoints and pagination fixed, 21 August 2026, tested on `z3n-queenelexie`. Extended to 29 the same day for full account reviews. All 29 tested against live instances and returning the expected structure, and the full set has been run once end to end on a production instance.

**No usage data anywhere in the output.** Triggers, macros, views and SLA policies return their logic, position, active flag and dates, and no fire counts. Fire counts and last-activity dates come only from the Chrome extension export, so the two sources are complementary and every claim built on them needs to say which one it came from.

---

## Brief Automation

### email_age.py
Calculates email age in business days (excludes weekends + NSW holidays).

**Usage:**
```bash
python3 email_age.py
```

**Called by:** daily-brief skill, Step 2a.

**Reusable:** No, wired into brief.

---

### harvest_tasks.py
Pulls open actions from five sources: account profiles, ADMIN_TASKS.md, INT_Kevin Profile.md, DELIVERABLES.md, and open EAC engagement profiles.

**Usage:**
```bash
python3 harvest_tasks.py
python3 harvest_tasks.py --archived-since 2026-08-01  # Read completions
```

**Called by:** daily-brief skill, Step 2d.

**Reusable:** No, Drax-specific sources.

---

### verify_brief.py
Validates daily brief output against format rules, checks for common faults.

**Usage:**
```bash
python3 verify_brief.py
```

**Called by:** daily-brief skill, final step.

**Reusable:** No, Drax-specific format.

---

### scaffold_brief.py
Generates brief structure when full run fails.

**Usage:**
```bash
python3 scaffold_brief.py
```

**Called by:** daily-brief skill error handler.

**Reusable:** No, Drax-specific.

---

### check_rolling_files.py
Checks rolling files (profiles, summaries) for staleness.

**Called by:** daily-brief skill.

**Reusable:** No, Drax-specific paths.

---

### check_profile_dates.py
Checks account profiles for outdated timestamp references.

**Usage:**
```bash
python3 check_profile_dates.py
```

**Reusable:** No, account profile format specific.

---

### helpcentre_radar.py
**RETIRED 14 August 2026.** Help centre product announcements now swept ad hoc from profile stamps.

---

## Hours & Ledgers

### hours_ledger.py
Manages billable hours ledger per account, monthly totals.

**Usage:**
```bash
python3 hours_ledger.py --help
```

**Config:** `hours_ledger_config.json`

**Called by:** hours-report skill.

**Reusable:** No, Drax-specific accounts and rules.

---

### milestone_hours.py
Reads Salesforce hours exports, groups by Milestone.

**Usage:**
```bash
python3 milestone_hours.py export.xlsx
```

**Reusable:** Partially, Salesforce export format specific.

---

## Presentation Decks

### zdeck.py
Zendesk-branded presentation deck builder. Writes both .pptx and .png preview in one pass from the same coordinates.

**Usage pattern:** Every presentation deck has a `_build.py` script alongside it (e.g., `GYG_Hours-Slide_build.py`, `GYG_Forward-Pipeline_build.py`) that imports zdeck and defines content as data structures (BARS, SPLIT, BULLETS, etc.). Running the build script outputs both PowerPoint and PNG preview.

**Import:**
```python
from zdeck import Deck, CORAL, HAIR, INK, LIME_BRIGHT, MID, PAPER, SLATE
```

**Why it exists:** This Mac has no LibreOffice and Keynote isn't installed, so there's no way to convert .pptx to .png for preview. zdeck renders to both python-pptx and HTML (which Chrome screenshots) simultaneously, preventing drift between the two.

**IMPORTANT:** When asked to create or update a presentation deck, always find and update the existing `_build.py` script. Never recreate from scratch with raw python-pptx.

**Reusable:** Yes, highly reusable for any Zendesk-branded deck.

---

## Account Setup

### build_gyg_kickoff.py
Generates GYG kick-off deck (account-specific).

**Usage:**
```bash
python3 build_gyg_kickoff.py
```

**Uses:** zdeck.py

**Reusable:** No, GYG-specific.

---

### build_pbe_kickoff.py
Generates PBE kick-off deck (account-specific).

**Usage:**
```bash
python3 build_pbe_kickoff.py
```

**Uses:** zdeck.py

**Reusable:** No, PBE-specific.

---

## Other Utilities

### transcribe_audio.py
Transcribes audio recordings (m4a, mp3, wav, mp4) using Whisper locally.

**Usage:**
```bash
python3 transcribe_audio.py recording.m4a
python3 transcribe_audio.py recording.m4a --model base  # Faster, less accurate
```

**Default model:** small (cached). Output: timestamped .txt alongside source file.

**Long files:** Run in background (~18 min audio = ~2.5 min processing).

**Reusable:** Yes, any audio file.

**Added:** 17 August 2026, for Expert Access session recordings.

---

### html_to_pdf.sh
Converts HTML to PDF with preserved section links.

**Usage:**
```bash
./html_to_pdf.sh input.html output.pdf
```

**Note:** PDFKit re-save makes links work in Drive, increases file size ~10x.

**Reusable:** Yes, any HTML.

---

### check_pdf_links.swift
Validates PDF internal links.

**Usage:**
```bash
swift check_pdf_links.swift file.pdf
```

**Reusable:** Yes, any PDF.

---

### sweep_completed.py
Moves finished tasks from profiles to COMPLETED.md archive.

**Called by:** process-wip skill, step C2.

**Reusable:** No, Drax-specific.

---

## Configuration Files

### public_holidays.json
NSW public holidays for business day calculations.

**Used by:** email_age.py

**Maintenance:** Add next year's holidays each December.

---

### hours_ledger_config.json
Configuration for hours_ledger.py (accounts, Salesforce projects, calendar rules).

**Maintenance:** Update when accounts are added/removed from portfolio.

---

## Backups

`.bak` files are dated backups of scripts before significant changes. Safe to delete after verifying current version works.

---

## Maintenance

- Scripts are reusable when they solve a general problem (read a file format, fetch from an API)
- Scripts are Drax-specific when they depend on account structures, file paths, or Drax conventions
- Add new scripts here with: purpose, usage, whether reusable, date added if recent
- Archive scripts no longer called by any skill or workflow
