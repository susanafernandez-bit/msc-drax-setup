# Drax catalogue (borrow mode)

If you already have a Claude Code setup and want to take specific pieces rather than the whole thing, this is the list. The `/setup` wizard reads from here when you choose borrow. The file-by-file list of what ships, and what each template becomes on your machine, is the generated [manifest](manifest.md); this page is what each piece does.

Each row says what the piece does and what it needs. "Standalone" means copy it and it works. "Needs" means it pulls in something else.

## Standalone skills

| Skill | What it does |
|---|---|
| meeting-prep | Pre-meeting brief from the account profile, transcripts and a live open-Z2-ticket check, for client meetings and internal ones |
| draft-email | Create an email draft in Gmail (google-gmail server) from a WIP recap or a prompt |
| draft-recommendation | Client-facing recommendation doc from a problem and the account profile |
| hours-check | A pull tool: where does the month land against the account's Assist package cap if I commit to this work |
| menu | Show all available skills and pick one to run |
| drax-health | Self-check for silent failures: MCP auth, the scheduled brief job, Slack token expiry, output freshness, channel registry, profile staleness markers, and the prose-rule wiring across live skills and shipped templates |

## Skills that need a little

| Skill | What it does | Needs |
|---|---|---|
| process-wip | WIP transcript to notes, Slack post, action items, profile update, dashboard markers and Asana card tags | the slack-scanner agent, the post-to-slack script, a Slack webhook configured, Asana (asana_create.py + your Asana config) for the card tags |
| process-internal | Internal meeting transcript to notes and action items. Account-scoped sessions (one account, every decision at home in its profile) save into that account's folder and update its profile; multi-account and personal sessions save to the internal folder | the transcript-scanner agent |
| process-eac | Expert Access session to customer-facing session notes | nothing outside itself, but the engagement folder structure |
| session-recap | Post a customer-facing recap from processed WIP notes | the post-to-slack script, a Slack webhook configured |
| weekly-timesheet | Two-tab timesheet workbook (xlsx) from the calendar for weekly submission, plus the Certinia timecard draft write: preview, approval gate, then Saved-draft cards | the scripts folder (calendar matching); the timecard step needs the Salesforce CLI and the certinia_timecard section of hours_ledger_config.json |
| hours-report | Hours consumption report per account | the scripts folder, hours_ledger_config.json with your accounts |
| scaffold-account | Add a new Assist account: folder tree, starter profile (with a Z2 ticket search keys block to fill in), per-account summary skill, ledger entry, and a printed checklist of the manual edits, including how to look up the account's Zendesk org record and, for a multi-instance account, the per-instance dashboard registry entries | the scripts folder (scaffold_account.py), hours_ledger_config.json |
| harvest | Pull reusable product knowledge out of a source into the z3n knowledge base | the z3n knowledge base folder |

## Skills that bring a lot

| Skill | What it does | Needs |
|---|---|---|
| daily-brief | Morning dashboard: email triage, Slack monitoring, calendar, hours, product radar, staleness flags, task list, portfolio dashboard rebuild | the scripts folder (about 40 scripts), Slack, Google Calendar, google-gmail (email), the product-radar-scanner agent for the radar leg. The automatic 8:45am run needs the scheduled job. This is closer to half the setup than a single skill |
| z3n | Zendesk configuration advice, design assessments and build checks, account-aware when you name an account. Reads the Help Centre (via the z2 MCP), the developer docs, the Zendesk community, practitioner newsletters, your internal Confluence, #ask Slack channels, and its own knowledge base of confirmed limits and tested workarounds | the z2-help-center MCP. #ask channels need the Slack MCP and Confluence needs the Atlassian MCP; both are optional, and it answers with fewer sources rather than failing without them. The knowledge base is deliberately not shared: one starter example ships with the repo, and you build your own from your account work with /harvest |
| check-mail | Triage unread email by priority and flag items needing response | the google-gmail MCP server, authorised |
| account-review | A Zendesk configuration review end to end: the read-only config pull through a one-time OAuth client, the analysis into a register, the customer-facing draft with its gates (the revalidation check re-derives every figure from the pull before the section review; the writing sweep runs before the HTML build), the supporting and reports workbooks, and the delivered PDF with the draft email. Runs when a review is scoped on an account | z3n for product knowledge, an authenticated Salesforce CLI for entitlement checks, the account review script set in the scripts folder (pull, reader, workbook builder and populate, the HTML/PDF builder template), the rulebook and doc template in `Claude \| BoB/` (both shipped as templates: ACCOUNT-REVIEW-METHOD.md.template, materialised by the setup step, and the blank TEMPLATE_Configuration-Review.md), Python with requests, openpyxl and markdown, and instance access through the customer's admin for the OAuth client. The skill's Prerequisites block is the checklist |

## Per-account skills (build your own)

The `[code]-summary` skills (e.g. `acme-summary`) are per-account Slack summarisers, one per account. They are not in the repo. You create your own with `/scaffold-account` when an account lands, from the `_template-account-summary` template.

## Adoption skills

`setup` and `personalise` are part of the pickup flow rather than pieces you borrow. `/setup` is the wizard itself, full or borrow mode, and it reads this catalogue. `/personalise` swaps the original consultant's name, email and channels for yours. They ship with the repo and you get them by definition when you pick anything up, which is why they are not in the tables above.

## Agents

| Agent | What it does |
|---|---|
| slack-scanner | Reads one Slack channel over a time window and returns a structured summary. Used by process-wip and the summary skills |
| transcript-scanner | Reads a meeting transcript and extracts attendees, decisions, action items. Used by process-internal |
| product-radar-scanner | Reads the product announcement channels and returns structured updates for the client interest map. Used by the daily brief's radar leg |

## Scripts

The scripts folder holds the engine: hours calculations (including the weekly 37.5h pace and projection tally, `week_pace.py`, runnable through the `/week-pace` slash command and wired into the daily brief's hours step), email aging, calendar matching, the brief build and its self-checks, PDF reading, slide building, Salesforce hours refresh (all-resources hours per account, plus your own utilisation, both querying through the Salesforce CLI), the Certinia timecard draft write from the weekly workbook, Asana card creation, account scaffolding and the adoption personalise swap, and the configuration account review set: a Zendesk config and ticket pull (OAuth client, created in the customer's Admin Center; API tokens stop working 30 April 2027), a compact config summariser with SLA logic audits, a workbook template builder with its populate script, the generic HTML and PDF review-document builder (`build_config_review.py`, the per-review template), the HTML to PDF pipeline script, and the email-to-PDF link-preservation helper. The account-review skill (`.claude/skills/account-review/skill.md.template`, materialised by the setup step) drives the set end to end, with the rulebook in `Claude | BoB/` (also a template, `ACCOUNT-REVIEW-METHOD.md.template`) and the blank doc template (`TEMPLATE_Configuration-Review.md`) shipping alongside it. The account review set works standalone of the rest of the folder. If you borrow daily-brief, the dashboard or hours-report, you need most of this folder. If you borrow only standalone skills, you don't.

## The portfolio dashboard

`gather_dashboard.py` + `render_dashboard.py` + `dashboard_style.css` build a one-page HTML view of the whole book: hours against the cap with pace and projection, Top risk, workstreams, tasks, ARR and Assist term off Salesforce, deliverables, and your own capacity for the week. Needs: the scripts folder, the Salesforce CLI with your account IDs in hours_ledger_config.json, account profiles carrying the seven dashboard markers (process-wip keeps them fresh), Asana for the card links, and your own `dashboard_config.json` registry, which the setup step materialises from its template: fill in your accounts, one entry per account, with the placeholder entries showing each field. Where an account runs more than one Zendesk instance, its entry also carries an instances list that splits that account's hours and workstreams per instance, with an instance carrying no active work showing as quiet on Assist; the template's comment explains the tokens rule.

## After you borrow

Pieces you copy will reference the original consultant's name, channels and project path. The wizard offers to swap those for yours within just the borrowed files. You'll also want to point any Slack-posting skill at your own channel, and materialise the registry templates if you borrow something that reads them: `Claude | Admin/slack-channels.md.template` (the channel registry, read by the daily brief and the summary skills), `DELIVERABLES.md.template` (the deliverables ledger, read by the brief) and `client-interests.md.template` (the radar's interest map). Each becomes the real file with your own rows filled in.
