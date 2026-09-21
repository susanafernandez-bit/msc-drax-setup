# Drax catalogue (borrow mode)

If you already have a Claude Code setup and want to take specific pieces rather than the whole thing, this is the list. The `/setup` wizard reads from here when you choose borrow.

Each row says what the piece does and what it needs. "Standalone" means copy it and it works. "Needs" means it pulls in something else.

## Standalone skills

| Skill | What it does |
|---|---|
| meeting-prep | Pre-meeting brief from the account profile and transcript |
| draft-email | Create an email draft in Apple Mail from a WIP recap or a prompt |
| draft-recommendation | Client-facing recommendation doc from a problem and the account profile |
| hours-check | A pull tool: where does the month land against the 28h cap if I commit to this work |
| menu | Show all available skills and pick one to run |
| drax-health | Self-check for silent failures: MCP auth, scheduled brief, Slack token, output freshness |

## Skills that need a little

| Skill | What it does | Needs |
|---|---|---|
| process-wip | WIP transcript to notes, Slack post, action items, profile update | the slack-scanner agent, the post-to-slack script, a Slack webhook configured |
| process-internal | Internal meeting transcript to notes and action items | the transcript-scanner agent |
| process-eac | Expert Access session to customer-facing session notes | nothing outside itself, but the engagement folder structure |
| session-recap | Post a customer-facing recap from processed WIP notes | the post-to-slack script, a Slack webhook configured |
| weekly-timesheet | Timesheet CSV from the calendar for weekly submission | the scripts folder (calendar matching) |
| hours-report | Hours consumption report per account | the scripts folder, hours_ledger_config.json with your accounts |
| harvest | Pull reusable product knowledge out of a source into the z3n knowledge base | the z3n knowledge base folder |

## Skills that bring a lot

| Skill | What it does | Needs |
|---|---|---|
| daily-brief | Morning dashboard: email triage, Slack monitoring, calendar, hours, product radar, staleness flags, task list | the scripts folder (about 30 scripts), Slack, Google Calendar, Apple Mail. The automatic 8:45am run needs the scheduled job. This is closer to half the setup than a single skill |
| z3n | Zendesk configuration advice, reads the help centre and developer docs | the z2-help-center MCP, the knowledge base folder (36 files of account-tested product knowledge) |
| check-mail | Triage unread email by priority and flag items needing response | Apple Mail set up with your Zendesk account |

## Per-account skills (build your own)

The `[code]-summary` skills (e.g. `acme-summary`) are per-account Slack summarisers, one per account. They are not in the repo. You create your own with `/scaffold-account` when an account lands, from the `_template-account-summary` template.

## Agents

| Agent | What it does |
|---|---|
| slack-scanner | Reads one Slack channel over a time window and returns a structured summary. Used by process-wip and the summary skills |
| transcript-scanner | Reads a meeting transcript and extracts attendees, decisions, action items. Used by process-internal |

## Scripts

The scripts folder holds the engine: hours calculations, email aging, calendar matching, the brief build and its self-checks, PDF reading, slide building, Salesforce hours refresh, Asana card creation. If you borrow daily-brief or hours-report, you need most of this folder. If you borrow only standalone skills, you don't.

## After you borrow

Pieces you copy will reference the original consultant's name, channels and project path. The wizard offers to swap those for yours within just the borrowed files. You'll also want to point any Slack-posting skill at your own channel, and create a `slack-channels.md` with your own channels if you borrow something that reads it.
