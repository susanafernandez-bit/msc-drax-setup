# Drax

An executive-assistant setup for a Zendesk Assist Managed Services Consultant, built on Claude Code. It runs a morning brief across email, Slack and calendar, processes WIP and meeting transcripts into notes and account profiles, tracks hours against each account's Assist package cap, builds meeting preps, runs Zendesk configuration reviews end to end, and advises on Zendesk configuration.

This is not a product. It is one consultant's working setup, shared so other MSCs on the Assist team can adopt it, borrow from it, or adapt it to their own book.

---

## Two ways to pick it up

**Full setup** — you want the whole thing. Install Claude Code first if you don't already have it (see [docs/before-you-start.md](docs/before-you-start.md), section 1). Then clone this repo, open it in Claude Code, and the setup wizard triggers on its own. It walks you through personalising the files, installing the helper scripts and Python dependencies, and connecting Slack, Google Calendar, gmail (email) and Salesforce. See the before-you-start page for the steps the wizard reads from.

**Borrow** — you already have a Claude Code setup and want specific pieces. Run `/setup` and choose borrow. It shows you what is here and copies only what you pick, without touching the rest. See [docs/catalogue.md](docs/catalogue.md) for the list. The full file list of what ships is the generated [docs/manifest.md](docs/manifest.md).

## What is in it

| Area | What |
|------|------|
| `.claude/skills/` | The skills that do the work: daily-brief, process-wip, process-eac, process-internal, process-discovery (onsite and discovery sessions into a project discovery record), session-recap, meeting-prep, harvest, hours-check, hours-report, weekly-timesheet, monthly-pack (the monthly Value Playback unit for one account, rendered from the brand sheet in `Claude | Admin/Admin | Templates/`), draft-email, draft-recommendation, drax-health, menu, z3n, check-mail, scaffold-account (add an account when one lands), account-review (a Zendesk configuration review end to end, which borrows z3n for product knowledge and needs your authenticated Salesforce CLI for entitlement checks), plus the adoption skills setup and personalise |
| `.claude/agents/` | Subagents: slack-scanner, transcript-scanner, product-radar-scanner |
| `.claude/scripts/` | The engine: hours, email aging, calendar matching, brief build and self-check, PDF reading, slide building, Salesforce hours refresh, Asana, the portfolio dashboard, the Certinia timecard draft write, and the configuration account review set |
| `.claude/DRAX_CONFIG.md` | The capability index. Read it to know what exists |
| `Claude \| Admin/` | The three registries the skills read, shipped as templates: the Slack channel registry, the deliverables ledger, the client interest map |
| `CLAUDE.md` | The working instructions (yours, once you fill in the template) |

## What is not in it (yours to fill in)

- Your account portfolio. Add each account with `/scaffold-account` when it lands. Where a client runs more than one Zendesk instance, that account's dashboard registry entry also carries an instances list, which splits its hours and workstreams per instance on the portfolio dashboard (the dashboard config template's comment explains the tokens rule).
- Your Slack channels, webhooks, MCP auth, gmail authorisation, Salesforce (the Salesforce CLI). The wizard and the before-you-start page cover these.
- Your own working rules and background in `CLAUDE.md` (from `CLAUDE.md.template`).

## First steps

1. Read [docs/before-you-start.md](docs/before-you-start.md).
2. Clone the repo and open it in Claude Code.
3. Let the `/setup` wizard run, or run `/setup` yourself.
4. When your first account lands, run `/scaffold-account`.

## A note on the original consultant's details

The shared files contain the original consultant's name, email and project path. This is deliberate: the `/personalise` step swaps them for yours on your machine. Your own live files are never touched by someone else running personalise, and yours never get committed if you keep the gitignore intact. See [docs/before-you-start.md](docs/before-you-start.md) for how personalise works.
