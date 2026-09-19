---
name: menu
description: Show all available skills and let user choose which one to run
user-invocable: true
---

# Menu Skill

Display all available skills in a clean, numbered menu for easy selection.

## Your Task

Show the user this simple menu:

```
📋 Your Available Skills:

Daily & Monitoring:
1. daily-brief - Complete morning brief (emails + all Slack)
2. drax-health - Self-check for silent failures (MCP auth, scheduled jobs, output freshness)
3. check-mail - Email triage only

Meeting & Session Processing:
4. meeting-prep - Prep brief for an upcoming meeting (Slack, email, calendar)
5. process-wip - Turn a WIP transcript into notes, Slack update, profile updates
6. session-recap - Post a customer-facing Session Recap from processed WIP notes to staging channel
7. process-internal - Process internal meeting transcript into notes and action items
8. process-eac - Process Expert Access session into customer-facing notes for the Z2 ticket

Timekeeping:
9. weekly-timesheet - Generate timesheet CSV from calendar for weekly submission
10. hours-report - Generate hours reports (weekly or monthly) for client accounts
10b. hours-check - "If I commit to this work, where does the month land?" A pull tool for the moment you're about to agree to a piece of work mid-WIP

Knowledge & Consulting:
11. z3n - Zendesk consultant assistant (config advice, best practice, research)
12. harvest - Pull product knowledge out of a transcript or thread into z3n (no notes)

Communication:
13. draft-email - Draft an email in Apple Mail (e.g. client recap from a WIP)
13b. draft-recommendation - Draft a client-facing recommendation doc (solution proposal) from a problem + account profile, invoking z3n for the design assessment

Client Summaries:
14. gyg-summary - GYG Slack summary
15. zip-summary - Zip Slack summary
16. cotality-summary - Cotality Slack summary
17. pbe-summary - Pacific Blue Energy Slack summary
18. amaysim-summary - Amaysim Slack summary

_(Not a skill, so not numbered: live plan, entitlement, adoption and Gong call lookups run on request from `~/repos/tam-ops`. Ask for them in plain English, e.g. "what products is Zip paying for" — see capability 14 in DRAX_CONFIG.md.)_

_(eh-summary, tic-summary and ag-summary are retired — EH handed to Steven Levy 23 July 2026, TIC to Clik Rogan 6 August 2026, AG confirmed as CJ's 14 August 2026; run any of them by name only if ever needed.)_

Which would you like to run? (Enter number or name)
```

Then wait for the user's response. Do not run any skill yourself - just show the menu.

## Important Notes

- Keep it simple and scannable
- One line per skill
- No extra formatting or details
- Just show the list and ask which one to run
