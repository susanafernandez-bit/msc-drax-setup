---
name: setup
description: First-run setup wizard for an adopter. Walks a fresh clone through personalising the files, installing dependencies and helper scripts, and connecting Slack, Google Calendar, gmail (email) and Salesforce. Branches to a borrow mode if an existing Claude setup is detected.
user-invocable: true
---

# Setup Wizard Skill

This is the first-run wizard for an adopter picking up Drax. It wraps `.claude/scripts/personalise.py` and the install/connection steps into one guided flow that runs in the chat, the same way as every other Drax command.

It auto-triggers on a fresh clone via a session-start hook that checks for a missing `CLAUDE.md`. It can also be run manually with `/setup` at any time.

## The two modes

The wizard checks whether the person already has a Claude setup (a `CLAUDE.md` that is not the template, or skills already in `.claude/skills/` that are not Drax's). If they do, it offers a choice:

- **Full setup**: adopt Drax as the whole workspace. This is the path for a fresh clone.
- **Borrow**: copy specific pieces into their existing setup without touching the rest.

## Full setup flow

Run these steps in order. Wait for the adopter to confirm each external step before moving on.

### 1. Collect personal details

Ask for, one at a time or all at once (their preference):
- casual name (replaces the original consultant's name)
- full name (replaces the original consultant's full name)
- Zendesk email
- assistant Slack channel name, without the #
- customer-wip staging channel name, without the #
- Mac username (the name of their home folder)

**Do not display the original consultant's real values.** The confirmation table shows generic labels in the "What gets swapped" column and the adopter's values in the "Yours" column. The script swaps the real values underneath; the wizard just never prints them.

### 2. Run the personalise swap

Confirm the table, then run the script with all values as flags plus `--yes`:

```
python3 .claude/scripts/personalise.py --yes \
  --name "Jane" --full-name "Jane Doe" \
  --email "jane.doe@zendesk.com" \
  --assistant-channel "jane-assistant" \
  --wip-channel "jane-customer-wips" \
  --home "/Users/jsmith"
```

Always pass every flag and `--yes`. Never omit a flag: the script prompts the terminal for any missing value, and the terminal cannot read input from this chat.

Note: `personalise.py` needs a `--home` flag for the home-path swap. If it does not yet accept `--home`, tell the adopter the home path will be handled in the next step and flag this as a build gap to fix.

### 3. Install Python dependencies (automatic, not prompted)

Install `python-pptx` (and any other packages listed in `.claude/scripts/requirements.txt` if one exists). Run the install with the Bash tool. Do not offer a skip: the deck-building and PDF-reading scripts depend on it and will fail with an import error without it.

### 4. Install helper scripts (automatic, not prompted)

Copy the four helper scripts from the repo into `~/.claude/scripts/`:
- `post-to-slack.sh` (Slack posting; without it process-wip and session-recap cannot post)
- `run-daily-brief.sh` (the scheduled-brief launcher; only load-bearing if they pick the scheduled brief later)
- `read_pdf.swift` (PDF text extraction; without it PDF-reading skills fail)
- `set_default_app.swift` (minor helper)

Do not offer a skip. These are four small files with no account or system change. If the adopter refuses, say plainly that Slack posting and PDF reading will not work, and proceed, but the default is they install.

### 5. Copy config templates to real filenames

Copy each `.template` file to its real filename:
- `CLAUDE.md.template` → `CLAUDE.md`
- `Claude | Admin/slack-channels.md.template` → `Claude | Admin/slack-channels.md` (the channel registry; the daily brief and every summary skill read it. One row per monitored channel. `/scaffold-account` prints the row to add for each new account)
- `Claude | Admin/DELIVERABLES.md.template` → `Claude | Admin/DELIVERABLES.md` (the deliverables ledger; the brief raises anything without a date in it. One column per account)
- `Claude | Admin/client-interests.md.template` → `Claude | Admin/client-interests.md` (the product radar's interest map. One row per account)
- `PROSE_RULES.md.template` → `PROSE_RULES.md` (generic rules; keep as-is or tailor)
- `DRAX_CONFIG.md.template` → `DRAX_CONFIG.md` (generic capability index; keep as-is or tailor)
- `.consultant.template` → `.consultant` (fill in your email, Certinia resource name and Salesforce Contact ID)
- `.claude/skills/menu/SKILL.md.template` → `.claude/skills/menu/SKILL.md` (generic menu; the live one is gitignored so your portfolio's skill list stays private)
- `.claude/skills/check-mail/SKILL.md.template` → `.claude/skills/check-mail/SKILL.md` (generic triage rules; fill in your client domains, legal entities and leadership names)
- `.claude/skills/week-pace/SKILL.md.template` → `.claude/skills/week-pace/SKILL.md` (the `/week-pace` slash command: a thin wrapper that fetches the week and runs week_pace.py)
- `.claude/skills/daily-brief/SKILL.md.template` → `.claude/skills/daily-brief/SKILL.md` (generic brief procedure; the live one is gitignored so your portfolio-specific procedure stays private)
- `.claude/skills/daily-brief/BRIEF_TEMPLATE.md.template` → `.claude/skills/daily-brief/BRIEF_TEMPLATE.md` (generic layout; fill in your account codes and profile paths)
- `.claude/skills/process-wip/skill.md.template` → `.claude/skills/process-wip/skill.md` (generic WIP procedure; the live one is gitignored)
- `.claude/skills/process-wip/USAGE.md.template` → `.claude/skills/process-wip/USAGE.md`
- `.claude/skills/process-eac/SKILL.md.template` → `.claude/skills/process-eac/SKILL.md` (generic EAC procedure; the live one is gitignored)
- `.claude/skills/process-internal/skill.md.template` → `.claude/skills/process-internal/skill.md` (generic internal-meeting procedure; the live one is gitignored)
- `.claude/skills/monthly-pack/skill.md.template` → `.claude/skills/monthly-pack/skill.md` (generic monthly-pack procedure; the live one is gitignored. The skill also uses `pack_template.html` and `pack_chart.py`, which ship as-is, and the brand sheet `Claude | Admin/Admin | Templates/playback-brand.css` with its `fonts/`, which ship with the repo)
- `.claude/skills/session-recap/SKILL.md.template` → `.claude/skills/session-recap/SKILL.md` (generic recap procedure; the live one is gitignored)
- `.claude/skills/meeting-prep/skill.md.template` → `.claude/skills/meeting-prep/skill.md` (generic prep procedure; the live one is gitignored)
- `.claude/skills/z3n/skill.md.template` → `.claude/skills/z3n/skill.md` (generic Zendesk consulting procedure; the live one is gitignored so your portfolio and account paths stay private)
- `.claude/skills/z3n/knowledge/guides/admin-centre-deep-links.md.template` → `.claude/skills/z3n/knowledge/guides/admin-centre-deep-links.md` (Admin Centre deep-link URL shapes plus the Z2 agent ticket shape; account-review and draft-recommendation read it. The live one is gitignored so your verification record, with the instances and dates you verified on, stays private. Verify each shape on the account before linking it)
- `.claude/skills/account-review/skill.md.template` → `.claude/skills/account-review/skill.md` (generic account-review procedure; the live one is gitignored)
- `Claude | BoB/ACCOUNT-REVIEW-METHOD.md.template` → `Claude | BoB/ACCOUNT-REVIEW-METHOD.md` (the account-review rulebook; the live one is gitignored so your review provenance stays private)
- `.claude/skills/harvest/skill.md.template` → `.claude/skills/harvest/skill.md` (generic harvest procedure; the live one is gitignored)
- `.claude/skills/hours-report/skill.md.template` → `.claude/skills/hours-report/skill.md` (generic hours-report procedure; the live one is gitignored so your account list stays private)
- `.claude/skills/hours-check/SKILL.md.template` → `.claude/skills/hours-check/SKILL.md` (generic hours-check procedure; the live one is gitignored)
- `.claude/skills/weekly-timesheet/skill.md.template` → `.claude/skills/weekly-timesheet/skill.md` (generic timesheet procedure; the live one is gitignored so your account list stays private)
- `.claude/skills/drax-health/skill.md.template` → `.claude/skills/drax-health/skill.md` (generic health-check procedure; the live one is gitignored)
- `.claude/skills/draft-email/skill.md.template` → `.claude/skills/draft-email/skill.md` (generic email-draft procedure; the live one is gitignored so your client domains stay private)
- `.claude/skills/draft-recommendation/SKILL.md.template` → `.claude/skills/draft-recommendation/SKILL.md` (generic recommendation procedure; the live one is gitignored)
- `.claude/agents/slack-scanner.md.template` → `.claude/agents/slack-scanner.md` (the channel summariser; the daily brief and the per-account summary skills depend on it)
- `.claude/agents/transcript-scanner.md.template` → `.claude/agents/transcript-scanner.md` (the transcript reader; process-wip, process-internal, process-eac and harvest depend on it)
- `.claude/agents/product-radar-scanner.md.template` → `.claude/agents/product-radar-scanner.md` (the product-radar reader; the daily brief's radar step depends on it)
- `hours_ledger_config.template.json` → `hours_ledger_config.json` (the hours ledger's prefix and account config. **Ask whether they already title their calendar blocks with prefixes** like `C |` for client work and `A |` for admin: the shipped set (C, EAC billable; T, A, IM, IP, TR, P non-billable) is the original consultant's convention, assumed by the weekly-timesheet and hours-report skills. If they use different letters, swap them in this config AND in those two skills' prose in the same sitting, so the scripts and the instructions never drift apart. If they have no convention yet, the shipped set works as-is and needs nothing)
- `public_holidays.json.template` → `public_holidays.json` (region holiday list; filled by the next step)
- `dashboard_config.json.template` → `dashboard_config.json` (the portfolio dashboard's account registry; they fill in their own accounts, one entry per account, the placeholder entries show each field. Where an account runs more than one Zendesk instance, the entry also carries an instances list that splits its hours and workstreams per instance, with an instance carrying no active work showing as quiet on Assist; the template's comment field explains the tokens rule)
- `slack-webhook-config.template.json` → `slack-webhook-config.json`
- `settings.template.json` → `settings.local.json`

The portfolio stays empty. Accounts get added later with `/scaffold-account`, which adds the account's `salesforce_account_id` and `profile_path` to `hours_ledger_config.json` as part of scaffolding.

### 6. Working region and holiday list

The brief counts business days per the adopter's working region, and the region is detected once, confirmed once, then never follows travel.

1. Run `python3 .claude/scripts/detect_region.py`. It reads the Mac's timezone and maps it to a region key.
2. Show the adopter what was detected and ask them to confirm or override. The laptop is a guess, not a fact: someone can be based in Brisbane and working Sydney hours. If their timezone is not in the map or their region is not in the list, they pick the nearest and hand-edit the holiday file, and this is flagged as a build gap.
3. Fetch the region's holidays from COMET (Zendesk's internal calendar): `calendar_list_events` on COMET with query "Holiday", in roughly six-month windows to the end of next year. The fetch silently caps at 250 events, which is why it is done in windows.
4. Save the raw results to a file, then run `python3 .claude/scripts/holiday_sync.py --raw <file> --region <key>`.
5. **Spot-check the output against the region's official list before accepting it.** COMET is hand-maintained by named Zendesk people and can lag (its Australian entries were missing most of 2027 as at October 2026). Hand-fill any gaps in `public_holidays.json`; hand edits survive until the next sync.

The travel rule, told to the adopter here: the region never changes when they travel. Days actually taken off are calendar entries, and the brief runs on demand when their workday starts.

### 7. Connections

Guide each, then verify with a check before moving on. The exact commands live on the before-you-start page; read them from there rather than hardcoding.

**6a. The Zendesk MCP gateway (nine servers).** google-calendar, tavily, researcher, z2-help-center, society, zendesk-search-mcp, atlassian (Jira and Confluence), google-drive (reading Google Docs and Sheets in-chat), google-gmail (reading mail and creating drafts, used by the email triage and draft-email). All on the same gateway, added with near-identical commands. Verify each with a lightweight tool call.

**6b. Slack, two parts.**
- *Reading*: add the Slack MCP. Recommend the Personal Access Token route (VPN on, Okta sign-in at the gateway access-tokens page) over the plain MCP route, which disconnects often. Steps on the before-you-start page.
- *Posting*: the skills post via incoming webhooks, not the MCP. The adopter creates one webhook for their assistant channel and one for their customer-wip channel in their Slack workspace, then pastes the two URLs into `slack-webhook-config.json`. Offer to do the paste if they give you the URLs.

**6c. Email (google-gmail).** The email triage and draft-email run through the google-gmail gateway server, not a local mail client. It is added in step 6a; authorise it once in this interactive session via `/mcp` (gateway Google servers need OAuth before first use, and OAuth never runs in a headless session). No Apple Mail connection is needed. Steps on the before-you-start page.

**6d. Salesforce, via the Salesforce CLI.** The hours and utilisation refresh scripts (`refresh_salesforce_hours.py`, `refresh_personal_utilisation.py`) query Salesforce directly through the `sf` CLI, no other repo needed. Install it (`brew install sf`) and authenticate once (`sf org login web --alias prod --instance-url https://zendesk.my.salesforce.com`): a browser window opens for the Okta sign-in, and the session is cached afterwards, so the scripts run headless and only fail if the cached session expires (the fix is the same login command). tam-ops (`~/repos/tam-ops`) is no longer required for anything in this setup; it remains optional only for the ad-hoc Gong call lookups in DRAX_CONFIG capability 14. The Snowflake adoption lookups also run on their own CLI if wanted (`brew install snowflake-cli`, then `snow connection add -n zendesk --account ZENDESK-GLOBAL --user <email> --warehouse PUBLIC_ZENDESK_L --authenticator externalbrowser --client-store-temporary-credential`; first query opens a browser sign-in, cached after that).

### 8. Optional: Asana

If the adopter uses Asana the way Drax expects, walk them through creating `.asana-config.json` with their token and board ID. If not, skip. Either way is fine.

### 9. Optional: scheduled daily brief

Offer the choice:
- **Auto**: install the launchd job (copy the plist template to `~/Library/LaunchAgents/`, `launchctl load`). The brief runs at 8:45am if the laptop is awake then; if asleep, it skips and they run `/daily-brief` manually.
- **Manual**: nothing to install. Run `/daily-brief` whenever they want.

### 10. Close

Summarise what is set up and what was skipped. Tell them: when your first account lands, run `/scaffold-account`.

## Borrow mode flow

If the adopter already has a Claude setup and chose borrow:

1. **List what is available**, grouped, with a one-line description and a "Needs" column for dependencies. Read the list from `docs/catalogue.md` if it exists, otherwise from DRAX_CONFIG.md.

2. **Flag the big ones.** daily-brief is not one skill, it sits on the scripts folder, Slack, Google Calendar and google-gmail (email). Say so when they select it, and offer the choice to proceed or drop it. Standalone skills like meeting-prep drop in with nothing else.

3. **Copy only what they chose** into their existing `.claude/skills/`, `agents/` and `scripts/`. Bring dependencies (e.g. process-wip needs the slack-scanner agent). Do not touch anything already in their setup.

4. **Offer the name swap within just the borrowed files.** If they want it, run `personalise.py` with `--targets` limited to the borrowed files (or do the swap inline if the script does not yet support targeting). Use the same no-original-values display rule.

5. **Flag what they need to point at their own setup**: the Slack posting channel, the `slack-channels.md` file, any MCP a borrowed skill needs. Link to the before-you-start page for each.

6. **If they borrowed daily-brief or anything that counts business days**, run the working-region and holiday step from the full setup flow (detect region, confirm, sync from COMET, spot-check) into their own copy of `public_holidays.json`. The holiday list travels with the scripts, the region does not: it is per person.

## Notes

- The before-you-start page holds every external command once: the `claude mcp add` lines, the Slack token and webhook steps, the google-gmail authorisation note, the Salesforce CLI install, the scheduled-brief plist install. The wizard reads from it; it does not hardcode those steps.
- Never display the original consultant's real name, email, channels or home path in any output. The personalise swap shows generic labels, not the values being replaced.
- The wizard is a one-time flow for full setup. In borrow mode it can run again if they want to borrow more later.
