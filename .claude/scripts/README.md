# Scripts Catalogue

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

### pages_extract.py
Extracts readable text from an Apple Pages (.pages) document without Pages installed. A .pages file is a zip of snappy-compressed protobuf records; the script decompresses them and prints the body text (Document.iwa) and table cells (DataList files) as rough text runs. Layout and styling are not preserved, tables come out column-then-row and need reassembling, and order should be sanity-checked against the embedded preview.jpg. For a faithful copy, open in Pages and export to PDF or docx.

**Usage:**
```bash
python3 -I pages_extract.py file.pages
```

**Why:** No Pages app on this Mac, Google Drive can't convert a stored .pages file, and textutil doesn't handle the format. First use: the PRA knowledge-transfer doc, 27 Oct 2026.

**Reusable:** Yes, any .pages file.

---

### read_pdf_attrs.swift
Same PDF text extraction as read_pdf.swift, plus per-run colour and font information, so visually highlighted or selected elements are distinguishable from plain labels. Outputs runs sorted by reading order.

**Usage:**
```bash
swift read_pdf_attrs.swift file.pdf [firstPage] [lastPage]
```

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
# Prompts for OAuth client ID, secret, subdomain, or reads from .env if it exists
```

**Covers 38 endpoints across three groups.** Ticketing (29): triggers, trigger categories, automations, ticket forms, ticket fields, custom statuses, SLA policies, group SLA policies, views, macros, workspaces, groups, group memberships, custom roles, apps, webhooks, targets, schedules, user fields, organisation fields, dynamic content, support addresses, brands, locales, sharing agreements, deletion schedules, tags, account settings, agents. Routing (4): queues, queue definitions, capacity rules, unified agent statuses. Help Center (5): articles, sections, categories, user segments (visibility restrictions), content tags (AI knowledge clustering; the articles payload's content_tag_ids reference this list). `--only` and `--skip` accept endpoint names or group names (`--skip helpcenter` keeps a config-only pull lean, `--only helpcenter` pulls just the KB layer).

**Triggers, automations and macros carry usage sideloads** (usage_1h/24h/7d/30d), requested by default, which is what makes dormant-active analysis possible. Views and ticket forms have no usage sideload.

**Not covered:** Talk, WFM, QA and skill-based routing, which are expected to need their own hosts and tokens. The routing group reads the omnichannel routing configuration but not the routing settings themselves (on/off, assignment method, reassign-through-queues have no API), and it 403/404s cleanly on accounts without omnichannel routing. Help Center articles pull the default brand only and include full body HTML; a multi-brand account needs a per-brand run.

**Covers two gaps in a colleague's Chrome extension export**, which does custom roles only at a high level and omits team members and group memberships.

**`account_settings` returns one object, not a list**, so it has its own fetch path and its file is a single JSON object.

**Response keys are detected, not trusted.** Zendesk's reference pages collapse their example responses, so the wrapper key for several endpoints cannot be read from the documentation. The script prefers the expected key and falls back to the first non-pagination list in the response, printing a note when it does.

**Outputs:** `zendesk_config_<subdomain>/<name>.json` in the folder you run it from, with correct operator data (fixes the Chrome extension negation bug).

**Reusable:** Yes, any Zendesk instance you can create an OAuth client on.

**Authentication:** a confidential OAuth client with the `read` scope, created per review in Admin Center > Apps and integrations > APIs > OAuth clients. The script exchanges its ID and secret for a 1-hour access token and sends it as a Bearer header. (API tokens were removed from this script in October 2026 ahead of Zendesk's phased API token removal: new token creation stopped 27 October 2026 and all tokens stop working 30 April 2027.)

**Security:** Uses .env for credentials, never commits to git. Delete .env and delete the OAuth client when done, so the client secret cannot be reused. `agents.json` holds staff names and emails, everything else is configuration only. Use `--skip agents` where personal data is not needed.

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

**Why it exists:** reading the raw JSON is the single largest cost in an account review and almost all of it is waste. A large instance can hold over a thousand triggers, thousands of macros and over a thousand ticket fields, and the analysis needs a line per rule rather than the full record. **Never open the JSON files directly, use this.**

**Five modes.** `--counts` gives every object type with its record count and, where the object has an active flag, the active/inactive split. `--summarise` gives one compact line per record, with `--detail` adding conditions, actions and the last-updated date. `--reconcile` compares a Chrome extension export CSV against the pull by record ID and states the verdict. `--sla-audit` runs three checks across `sla_policies` or `group_sla_policies`. `--sla-consistency` reads each policy on its own and gives it a verdict.

**`--counts` also prints what the Admin Centre shows, and that is the figure to quote to a customer.** The API returns records the admin lists do not: **personal macros and views**, the ones an agent builds for themselves and carrying `restriction.type == "User"`, and the **Zendesk system ticket fields**. So a raw count is higher than what the customer sees on their own screen. On a large instance the raw macro count can be several hundred higher than the shared figure the admin screen shows, and the same applies to views and ticket fields. **A customer-facing count that contradicts their own screen costs the credibility of every other figure alongside it**, so use the shared or custom figure in anything shared and say so where a raw total is used internally.

**Values are clipped to 60 characters** by default, raise with `--width`. Notification actions carry the whole email body, which is hundreds of words of no analytical value and would undo the point of the script. A clip is marked `…[+N]` so nothing looks complete when it is not.

**Triggers and both SLA types have purpose-built renderers**, other types fall back to a generic one that prints ID, active flag and title. Adding a renderer per type takes a few minutes and belongs in the review that needs it.

**Filters store IDs, not names**, so `group_id is 22999735` is unactionable on its own. `--summarise` and `--sla-audit` resolve group, brand, ticket form and custom field dropdown IDs to names from the same pull. Where an ID has no match it prints `(UNRESOLVED)`, which is worth seeing on its own: it means the filter points at something that no longer exists.

**Why `--sla-audit` exists.** SLA policies evaluate in position order and the **first match wins**, and nothing in the Zendesk admin interface shows that. So a policy can be present, correct and completely unreachable because a broader one sits above it, with nothing on screen to say so. The three checks are:
- **Unreachable policies.** An earlier policy whose conditions are a subset of a later one's claims every ticket the later would have matched. Sound only for filters with no MEET ANY block, so policies with one are skipped rather than guessed at.
- **Identical filters.** Same test, different targets. Prints each policy's targets side by side so the intent behind the split is visible.
- **Group coverage.** Which groups are named in a policy filter and which are named in none, plus the policies that name no group at all, because those can catch tickets from anywhere and have to be read alongside the first check.

On a large instance this can find a handful of unreachable policies out of thirty-odd and several groups named in no policy at all, neither of which is visible in the interface.

**Why `--sla-consistency` exists, and how it differs.** `--sla-audit` looks **across** policies for shadowing and coverage. `--sla-consistency` looks **inside** each one and gives every policy a verdict, so the pass is complete rather than a selection of the interesting ones. The customer-facing output is the high-level picture first, then a per-policy pass naming what looks wrong in each against how Zendesk actually behaves. The checks:
- **ANY-ALWAYS-TRUE.** A MEET ANY block holding two or more `is not` conditions on the same single-select field is true for every ticket, because a ticket holds one value and can fail at most one condition. The block narrows nothing and the policy is really only its MEET ALL conditions. **This is the check most worth having**, because the admin screen lists conditions without evaluating them, so an always-true block looks identical to a working one.
- **ANY-REDUNDANT.** A condition present in both the MEET ALL and the MEET ANY block. The MEET ALL copy is already required, so the OR is satisfied on every ticket that reaches the policy.
- **PRIORITY-GAP.** A metric with a target on some priorities and not others, which leaves the missing ones with no clock. The most common cause of an SLA that appears not to work.
- **CLOCK-SPLIT** and **CLOCK-MIXED.** One metric running on business hours for some priorities and calendar hours for others, and business and calendar hours mixed across the policy.
- **NO-CUSTOMER-TARGET** and **NO-FIRST-REPLY.** Targets only on internal metrics, or no time to first response. **Suppressed on `group_sla_policies`**, which can only measure `group_ownership_time`, so firing it there would report the product as a fault on all fourteen.
- **SHORT-TARGET**, **LONG-TARGET**, **EXCLUSION-ONLY**, **NO-TARGETS**, **NO-FILTER**, **DEAD-REFERENCE.**

**Nothing it reports is asserted as a fault**, and the output says so. Several checks have legitimate answers only the customer knows, so each goes to them as a question about intent. On a large instance, most standard policies and a good share of group policies will have something to raise, of which a few are logic faults and the rest are design questions.

**The finding that justified `--reconcile`:** the Chrome extension export is **active only, and it says so nowhere**. On a large instance it can show several hundred fewer triggers than the instance holds, so the inactive ones are invisible and every proportion quoted off it has an active-only denominator. Run `--reconcile` before trusting any figure carried over from an extension-based analysis.

**Usage figures come from the pull's usage sideloads**, on triggers, automations and macros (usage_1h/24h/7d/30d, requested by `fetch_zendesk_config.py`). Views, ticket forms and SLA policies carry no usage data in the pull. **Do not blend a sideload count with an extension-export count in one sentence**, and label every usage figure with its source and window.

**Reusable:** Yes, any pull from any instance. Read-only, it never writes to the pull.

**Handles both pagination styles.** Passing `page[size]` switches Zendesk to cursor pagination (`links.next` / `meta.has_more`); without it, endpoints return `next_page`. Reading only one of the two silently truncates large endpoints at 100 records.

**Endpoints that are not available on an instance** (custom roles needs Enterprise, apps needs admin) return 403 or 404 and are skipped and reported, not treated as a failure.

**Added:** built for a config data quality issue on a large account. Extended from 5 to 18 endpoints with pagination fixed, then to 29 the same day for full account reviews. All 29 tested against live instances and returning the expected structure, and the full set has been run once end to end on a production instance.

**The summary output prints what a rule is, not how often it runs.** Triggers, macros and automations return their logic, position, active flag and dates here, with the fire and use counts sitting in the pull's usage sideloads; views and SLA policies have no usage figure in any source the pull holds. Every claim built on a usage figure needs to say which source and window it came from.

---

### fetch_zendesk_tickets.py
Pulls ticket data via the Zendesk API for account-review analysis, into `ticket_data_<subdomain>/`. GET only, cannot change anything.

**Usage:**
```bash
python3 fetch_zendesk_tickets.py --days 7                      # incremental (default)
python3 fetch_zendesk_tickets.py --only search --days 30        # volume and group breakdown
python3 fetch_zendesk_tickets.py --only views                   # ticket counts per active view
python3 fetch_zendesk_tickets.py --only skips --days 14        # recent ticket skips
# Prompts for credentials, or reads .env. Run from Terminal.
```

**Four modes, selected with `--only`:** **incremental** (cursor-based ticket export with `include=metric_sets`, so every ticket carries all 22 metric fields: reopens, replies, reply/wait/resolution times, on-hold time, group and assignee stations, lifecycle timestamps), **search** (tickets created in the window, for volume and group breakdown), **views** (ticket counts per active view via `count_many`, loading active view IDs from the config pull's `views.json`; shows which active views hold no tickets), **skips** (recent ticket skips; returns 0 where the account does not use Play/Guided mode, so skips cannot detect cherry-picking there). `--max-pages` raises the incremental page cap.

**Traps encoded:** the incremental cursor endpoint paginates on `end_of_stream`/`after_url`, not `has_more`/`links.next`; `count_many` accepts at most 20 view IDs per call; **a null view count is not a zero**, it is unknown, so report confirmed zeros separately from the nulls.

**Reusable:** Yes, any instance you can create an OAuth client on. Authentication is the same confidential OAuth client as `fetch_zendesk_config.py` (see its entry); API tokens were removed in October 2026.

---

### fetch_zendesk_ticket_events.py
Pulls the Incremental Ticket Event Export (every field change on every ticket) and extracts group moves with their previous values, resolving group IDs to names from a config pull where one is present. Answers how tickets actually move between groups, which the config pull cannot.

Heavier than the ticket pull, so it is a separate script with a `--max-pages` cap (default 30, `--max-pages 1` for a quick diagnostic). Time-based pagination. GET only. Prompts for credentials or reads .env. Authentication is the same confidential OAuth client as `fetch_zendesk_config.py` (see its entry); API tokens were removed in October 2026.

**Trap encoded:** group changes are found by a `group_id` key on child events (with `event_type` "Change" or "Create"), not by a field name, and the response has no top-level changes array.

**Reusable:** Yes, any instance you can create an OAuth client on.

---

### build_config_review_workbook_template.py
Regenerates the blank configuration-review workbook template: one tab per section of the review doc, in the same order, each with a frozen header row of the columns that section's supporting list needs; the Recommendations tab carries Type and Status dropdowns.

Re-running replaces the blank template and never touches a real account's workbook. Run it once to produce the template locally: the template file itself is not shipped with the repo, the generator is.

**Reusable:** Yes, no account content in it.

---

### populate_config_review_workbook.py
Reads any account's `zendesk_config_<subdomain>/` pull folder and fills the standard workbook tabs from the JSON: one row per object (triggers with category, position, 30-day fires and priority set; automations with 30-day fires; macros and views with active, usage and restriction; forms and fields; groups with membership counts; SLA policies with metrics, targets, clock and groups; brands; webhooks and targets; custom statuses; Help Center articles; tags and locales; plus the Scope and Whole Instance count tabs). Group, form, brand and trigger-category IDs resolve to names from the same pull.

Judgement columns (Notes, Decision, Solved, Named in SLA, Restricted) stay blank for the reviewer. Tabs whose source JSON is missing are left with headers only. Per-account tweaks (extra columns, split tabs) are made during that account's review, not here, so the standard stays first.

**Usage:**
```bash
python3 build_config_review_workbook_template.py   # first, produce the blank template
python3 populate_config_review_workbook.py \
    --pull <account's pull folder> --out <account workbook path> --account "<display name>"
```

**Reusable:** Yes, any pull from any instance.

---

### config_review_doc.py
Shared rendering engine for the final styled configuration-review .docx, the document counterpart of `zdeck.py`. An account's `_build.py` imports it and supplies content only (findings, figures, prose); the engine handles the A4-landscape page, brand colours, footer, tables, bar charts (bars drawn as shaded cells, no chart library), the recommendation panel and the cover. Methods: `kicker`, `heading`, `subhead`, `body`, `bullet`, `note`, `data_table`, `rec_box`, `bar_chart`, `cover`, `save`. The `REVIEW_OUT` env var overrides the output path so a build can be test-run without overwriting the deliverable.

**Layout traps encoded:** Word ignores cell widths unless the table has `tblLayout` fixed plus an explicit `tblGrid` (without both, the chart label column collapses to one character per line); rows split across pages unless `cantSplit` is set. Convert the final .docx with Word's File > Save As > PDF, never macOS Print to PDF.

**Reusable:** Yes, it is the engine; the account content lives in each account's `_build.py`, which stays local.

---

### build_config_review.py
The generic configuration-review HTML/PDF builder, the shipped template an account's `build_review.py` is copied from. Convert the settled markdown draft to the styled HTML (title page, table of contents from the heading anchors, section-reference links, the print CSS with the Chrome-headless page-break rules), and with `--pdf` run `html_to_pdf.sh` for the final PDF. The Supporting documents block in the Overview is injected at the HTML step from the two Drive-link variables (`WORKBOOK_URL`, `REPORTS_URL`), only once both are set; the markdown never carries it.

Set the account constants at the top (display name, account code, month, the customer folder once it exists), and never rebuild the CSS: it is the shipped structure from the production reviews. Needs Python `markdown` with the `toc` extension.

**Usage:**
```bash
cp .claude/scripts/build_config_review.py <review folder>/build_review.py   # then set the constants
python3 build_review.py           # HTML only
python3 build_review.py --pdf     # HTML + PDF
```

**Reusable:** Yes, the template; the copied per-review script stays local with the account's constants.

---

## Brief Automation

### email_age.py
Calculates email age in business days (excludes weekends + the region's public holidays).

**Usage:**
```bash
python3 email_age.py
```

**Called by:** daily-brief skill, Step 2a.

**Reusable:** No, wired into brief.

---

### harvest_tasks.py
Pulls open actions from five sources: account profiles, ADMIN_TASKS.md, the internal manager profile, DELIVERABLES.md, and open EAC engagement profiles.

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

### render_brief_html.py
Renders the daily brief markdown to `DAILY_BRIEF.html`, the browser reading copy. The md stays the master file; the HTML is regenerated on every render and never hand-edited. Links: http(s) links stay live; local `.html` links stay live too, percent-encoded (HTML-to-HTML links resolve in the browser, e.g. the Portfolio Dashboard); every other local file link is flattened to plain text (a browser shows raw text or a download). Every live link opens in a new tab, so the brief page stays open. Styling matches the portfolio dashboard.

**Usage:**
```bash
python3 render_brief_html.py [--md PATH] [--html PATH]
```

**Called by:** daily-brief skill Step 3a (every run), backfill step 8, and `run-daily-brief.sh` (re-renders before opening the HTML on success).

**Reusable:** Yes, generic md-to-HTML conversion with paths as arguments.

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

### run-daily-brief.sh
Runs the daily-brief skill headlessly for launchd, the unattended morning run. Sets explicit paths for launchd's bare environment, writes the exit code to `~/.claude/logs/` (the only evidence a scheduled run actually ran), and carries the model fallback chain: attempt 1 takes the CLI default, and a second attempt fires only on the Bedrock model-availability error, never on any other failure. The scheduled job calls this wrapper, not the skill directly.

**Called by:** the launchd job (com.drax.daily-brief.plist), weekday mornings.

**Reusable:** Yes, part of the daily-brief borrow.

---

## Hours & Ledgers

### week_pace.py
The 37.5-hour week computed rather than hand-summed: per-day totals, completed-days pace, billable share, today's bookings and the week projection with current bookings. Applies the weekly-timesheet categorisation rules (RSVP and tentative exclusions, prefix precedence, active-first alias matching from the shared config, internal-meeting fallback, overlap resolution, lunch-gap merging on actual minutes, quarter rounding). Flags tentative C| blocks, unaccepted client-named invites and uncategorisable events.

**Usage:**
```bash
python3 week_pace.py --json /tmp/brief_calendar.json [--week-start YYYY-MM-DD]
```

**Config:** `hours_ledger_config.json`

**Called by:** daily-brief skill (Step 1b Part 1), the `/week-pace` slash command, and ad hoc "where am I at" questions.

**Reusable:** Yes, rules and accounts all come from the config.

---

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

### sf_milestone.py
Shared Salesforce milestone helper: which milestone is current, per account. The single source of truth for milestone picking, used by hours_ledger.py and gather_dashboard.py.

**Reusable:** Partially, Salesforce/Certinia milestone structure specific.

---

### refresh_salesforce_hours.py
Refreshes the all-resources Salesforce hours exports from the live connection: submitted timecards per active account, matched by Salesforce Account ID (stable across renewals), filtered to Assist Core / Custom Assist so sibling services never fold into the package-hours figure.

**Usage:**
```bash
python3 refresh_salesforce_hours.py
```

**Config:** `hours_ledger_config.json` (accounts, Salesforce IDs)

**Called by:** the weekly data refresh (Monday cadence); hours-report and the dashboard read the exports.

**Reusable:** Yes, with your accounts in the config.

---

### refresh_personal_utilisation.py
Two pulls. The official one queries Certinia's Utilization Result object (the finished daily figures behind the official reports: capacity, billable, credited, time-excluded) and writes `official_utilisation_as_at_*.csv`; Certinia computes the numbers nightly, the script only copies them. Since 10 November 2026 the official query runs to month end, because the dashboard's capacity card needs the whole month's calendar rows; every rolling-figure reader filters future days out, so the wider window changes the CSV's coverage, never the figures. The timecard one queries your timecards across all projects and writes the category-split CSV (`utilisation_as_at_*.csv`), which answers "where did the time go" and is not the utilisation figure.

**Called by:** the weekly data refresh (full pull); `run-daily-brief.sh` runs `--official-only` every morning so the official CSV is never more than a day old.

**Reusable:** Yes, with your resource name in the config.

---

### brief_utilisation.py
Emits the daily-brief utilisation line from the official CSV: rolling 8-week billable % against the 70% target, Certinia's own capacity basis. Prints the blockquote line only when more than 5 points under target, so a standing gap does not become wallpaper; the dashboard's utilisation strip carries the figure daily regardless. A stale CSV (as-at date older than 4 days, meaning the wrapper's daily pull has been failing) always fires the line with a check-the-sf-session clause. The timecard CSV still supplies the "main drag" clause. `FLOOR`, `latest_csv`, `read_rows` and `rolling_four_weeks` are kept for `gather_dashboard.py`, which still uses them for the utilisation strip's category breakdown and the capacity hold. The rolling filter is on the day, never the week start, because the official CSV carries future days to month end.

**Called by:** daily-brief, Step 1b-iii.

**Reusable:** Yes, reads whatever refresh_personal_utilisation.py wrote.

---

### certinia_timecard.py
Writes Saved-draft Certinia timecards from the weekly timesheet workbook. Preview by default; nothing touches Certinia until `--write` and the user approves. Refuses on its own: existing card Submitted/Approved, notes over 255 chars (never silently truncated), unresolvable project or milestone. Everything personal lives in the gitignored configs, never in the script: the Salesforce resource ID in `.claude/.consultant` under `sf_contact_id` (the home every other Salesforce query reads), and the rest in the `certinia_timecard` section of `hours_ledger_config.json`.

**Usage:**
```bash
python3 certinia_timecard.py --file Timesheet_...xlsx        # preview
python3 certinia_timecard.py --write --only "Admin (2026)"   # one card first
python3 certinia_timecard.py --write                        # all cards
```

**Called by:** weekly-timesheet skill, Step 7.

**Reusable:** Yes, once the config section carries your own values.

**Added:** 19 October 2026; config-driven and shipped to the repo 21 October 2026.

---

## Presentation Decks

### zdeck.py
Zendesk-branded presentation deck builder. Writes both .pptx and .png preview in one pass from the same coordinates.

**Usage pattern:** Every presentation deck has a `_build.py` script alongside it (e.g., `[CODE]_Hours-Slide_build.py`) that imports zdeck and defines content as data structures (BARS, SPLIT, BULLETS, etc.). Running the build script outputs both PowerPoint and PNG preview.

**Import:**
```python
from zdeck import Deck, CORAL, HAIR, INK, LIME_BRIGHT, MID, PAPER, SLATE
```

**Why it exists:** This Mac has no LibreOffice and Keynote isn't installed, so there's no way to convert .pptx to .png for preview. zdeck renders to both python-pptx and HTML (which Chrome screenshots) simultaneously, preventing drift between the two.

**IMPORTANT:** When asked to create or update a presentation deck, always find and update the existing `_build.py` script. Never recreate from scratch with raw python-pptx. The per-account build scripts are deliberately local-only, not in the repo; you write your own per deck.

**Reusable:** Yes, highly reusable for any Zendesk-branded deck.

---

## Portfolio Dashboard

### gather_dashboard.py
Gathers the portfolio dashboard snapshot into a JSON store: calendar hours per account, Salesforce milestone hours, Asana boards, the profile markers, and deliverables. Since 10 November 2026 it also gathers the official month block on `official_utilisation` (Certinia's own month capacity, the elapsed split, hold, leave and booked, the one block the capacity card and the portfolio donut read) and a per-account `pipeline` block (every open Asana card per board with tier, status, initiative and last-moved; tiers are config-driven, defaults here, per-label override in asana-config.json). It also gathers an `approval_lag` block (billable timecards at Submitted, per account): the official object counts approved time only, so the render names the waiting time at the bottom of the two affected cards rather than folding it into the figures. **The hold switched to the calendar on 11 November 2026** (`held_internal_hours`): the month's non-billable prefixed blocks from the day after today to month end, classified by `hours_ledger.classify` so the prefix, RSVP and cancellation rules live in one place, leave excluded to its own slice, contested minutes going to the billable side, weekends and holidays out. The rolling timecard split stands as the fallback when the month's calendar is absent, `hold_basis` on the month block records which is showing, and `capacity.hold_pct` keeps the rolling figure either way. Best-effort by design: a gather failure is a health-line bullet in the brief, not a failed morning.

**Config:** `hours_ledger_config.json`, plus your own `dashboard_config.json` local registry.

**Called by:** the end of every daily-brief run, or on demand for a rebuild.

**Reusable:** Yes, with your accounts and dashboard registry.

---

### render_dashboard.py
Renders the one-page HTML portfolio dashboard from the gathered store, styled by `dashboard_style.css`. Hours against the cap with pace and projection, instance splits for multi-instance accounts, Top risk, the merged Workstreams & Pipeline card (Summary tab plus per-instance or per-tier pipeline panes, 10 November 2026), tasks, deliverables, the utilisation strip and capacity donut on the portfolio tab, and the flipped official-basis capacity card. The donut's Held internal row and the capacity card's Held internal line carry a one-word hold-basis label (calendar or rolling, 11 November 2026), so a mid-month basis switch is visible rather than silent. Every hours figure renders at a fixed two decimal places (`fmt_h`/`fmt_opt`, Lexie's call 11 November 2026: `:g` stripped trailing zeros, so 31.0 read "31h" beside "40.25h" on the same card).

**Usage:**
```bash
python3 render_dashboard.py
```

**Called by:** the end of every daily-brief run, or on demand.

**Reusable:** Yes, pairs with gather_dashboard.py.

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

### asana_create.py
Creates Asana cards and posts dated comments on them, for the WIP flow's Asana step. No delete subcommand by design, and never call the Asana delete endpoint by any other means: deletion is irreversible and the board is client-facing.

**Usage:**
```bash
python3 asana_create.py card <label> --name "..." [--assignee ...]
python3 asana_create.py comment <label> --item-id <ID>-14 --text "..."
```

**Config:** `~/.claude/asana-config.json` (projects, ID fields, per-label status/project field gids for the `list` read, pipeline tier overrides)

**Called by:** process-wip skill; gather_dashboard.py reads card tags, statuses, initiatives and board counts (`list --json` carries the initiative value since 10 November 2026).

**Reusable:** Yes, with your Asana config.

---

### scaffold_account.py
Phase 1 of adding a new account: the folder tree, the starter profile, the per-account summary skill from the shipped template, and the ledger config append. Prints the manual edits that need judgement as a checklist.

**Usage:**
```bash
python3 scaffold_account.py            # prompts for the details
python3 scaffold_account.py --code ABC --name "Acme" ...
```

**Called by:** scaffold-account skill.

**Reusable:** Yes, account-agnostic by design.

---

### personalise.py
The adoption swap: replaces the original consultant's six values (name, email, channels, home path, project path) across the shipped files so the setup reads as the adopter's. The original consultant never runs it.

**Usage:**
```bash
python3 personalise.py
```

**Called by:** setup wizard (full-setup mode).

**Reusable:** Yes, that is its whole purpose.

---

### date_anchor.py
Session-start hook: prints the date anchor block (today, yesterday, the week, key upcoming dates) so every session starts from facts rather than weekday arithmetic.

**Called by:** the session-start hook, every conversation.

**Reusable:** Yes.

---

### detect_fresh_clone.py
Session-start check: is this a fresh clone that needs setup? Prints an instruction for Claude to act on when CLAUDE.md is missing (the template ships as CLAUDE.md.template, not CLAUDE.md), and prints nothing once setup is complete, so the wizard never re-triggers.

**Called by:** the session-start hook, every conversation.

**Reusable:** Yes.

---

### post-to-slack.sh
Posts a message to a Slack channel via a Workflow Builder webhook. The single locked route for anything in this setup that posts to Slack: skills post through this script, never through the Slack API directly. Point it at your own webhook before use.

**Usage:**
```bash
./post-to-slack.sh "message text"
./post-to-slack.sh --blocks '<json array>'
./post-to-slack.sh --fields '<json object>'
```

**Reusable:** Yes, any channel your webhook posts to.

---

### set_default_app.swift
Sets the default application for a file type (UTI) on macOS, the same thing as Finder's "Get Info > Open with > Change All".

**Usage:**
```bash
swift set_default_app.swift <UTI> <bundle-id>
```

**Reusable:** Yes.

---

### asana_test.py
One-off test: confirms the Asana token works by creating a single throwaway task in your personal TEST board and reporting it back. Deletes nothing. Reads `~/.claude/asana-config.json`.

**Usage:**
```bash
python3 asana_test.py
```

**Reusable:** Yes, run it whenever the Asana connection needs confirming.

---

### build_manifest.py
Generates `docs/manifest.md`, the file-by-file list of what the shared repo ships and what each template becomes on an adopter's machine. Reads `git ls-files`; a tracked file no section rule claims fails the build, so a new file cannot ship unlisted. A missing note prints as "(no note yet)" in the committed doc, visible rather than silent.

**Usage:**
```bash
python3 build_manifest.py           # write docs/manifest.md
python3 build_manifest.py --check   # report only, exit 1 on unclaimed files
```

**Reusable:** Yes, any git repo with a templates-to-real-files convention. Regenerate and commit alongside any change to the tracked file set.

---

## Configuration Files

### public_holidays.json
Public holidays for the adopter's confirmed working region, for business day calculations. Personal file (gitignored); the template ships. Set up by the setup wizard's working-region step.

**Used by:** email_age.py (via `region_holidays()`, the single accessor), which hours_ledger.py, verify_brief.py and gather_dashboard.py import.

**Maintenance:** Each December, refresh from COMET via holiday_sync.py and spot-check against the region's official list before accepting it.

---

### holiday_sync.py
Regenerates public_holidays.json for the adopter's region from a raw COMET events export (fetched in-session via the calendar MCP, query "Holiday", in ~6-month windows: the fetch caps at 250 events). Filters all-day events by country and region names in the title, e.g. "Australia Holiday (Queensland only): King's Birthday".

**Usage:**
```bash
python3 holiday_sync.py --raw comet_raw.json --region NSW
python3 holiday_sync.py --regions
```

**Called by:** setup wizard step 6, the December refresh.

**Reusable:** Yes, any region in its registry.

---

### detect_region.py
Detects the working region from the Mac's timezone for the setup wizard's confirm step. Prints JSON, writes nothing. The laptop is a guess, not a fact: the wizard shows the result and the adopter confirms or overrides.

**Usage:**
```bash
python3 detect_region.py
```

**Called by:** setup wizard step 6.

**Reusable:** Yes.

---

### hours_ledger_config.json
Configuration for hours_ledger.py (accounts, Salesforce projects, calendar rules) and, under `certinia_timecard`, most of what the timecard script needs (sf org alias, internal project names, non-account engagements, extra label aliases; the Salesforce resource ID lives in `.claude/.consultant` under `sf_contact_id`).

**Maintenance:** Update when accounts are added/removed from portfolio. The shipped template carries placeholder values; fill in your own.

---

## Backups

`.bak` files are dated backups of scripts before significant changes. Safe to delete after verifying current version works.

---

## Maintenance

- Scripts are reusable when they solve a general problem (read a file format, fetch from an API)
- Scripts are Drax-specific when they depend on account structures, file paths, or Drax conventions
- Add new scripts here with: purpose, usage, whether reusable, date added if recent
- Archive scripts no longer called by any skill or workflow
