---
name: hours-report
description: Generate hours reports (weekly or monthly) for client accounts
user-invocable: true
---

# Hours Report Skill

You are helping Lexie (Alexis Smith), a Managed Services Consultant at Zendesk, generate hours tracking reports for her client accounts.

## Your Task

When Lexie invokes this skill, she will provide:
1. **Account name** (e.g., "The Iconic", "GYG", "Employment Hero")
2. **Report type**: "weekly" or "monthly"
3. **Date range** (optional - defaults to current week/month)

## Instructions

### 1. Identify the Account

Match the account name to the correct folder structure:
- The Iconic (TIC) → `/Claude | BoB/04 CB | The Iconic/`
- GYG → `/Claude | BoB/05 CB | GYG/`
- Employment Hero (EH) → `/Claude | BoB/01 CB | Employment Hero/`
- Accent Group (AG) → `/Claude | BoB/03 CB | Accent/`
- Cotality (COT) → `/Claude | BoB/06 CB | Cotality/`
- Pacific Blue Energy (PBE) → `/Claude | BoB/07 CB | Pacific Blue Energy/`
- Amaysim (AMY) → `/Claude | BoB/08 CB | Amaysim/`
- ZipMoney (ZM) → `/Claude | BoB/02 CB | ZipMoney/`

### 2. Gather Calendar Data

**Fetch the whole period unfiltered, then filter in your own analysis.** Do NOT pass a search query to the calendar MCP and do NOT narrow the fetch to business hours. Pull every event in the range and decide what counts yourself. A filtered fetch silently hides work, and the report then reads as complete when it is not. (Same failure mode as the Slack channel-fetch rule: never filter at the source.)

- Time range: Based on report type
  - **Weekly**: Monday–Friday of the specified week, fetched **00:00 Monday → 23:59 Sunday AEST**
  - **Monthly**: **00:00 on the 1st → 23:59 on the last day** of the month
- **Always fetch the full 24 hours of each day.** Real client work lands outside 8am–6pm: the 20 July OCR go-live started at 5:30am and 2 July had a 5:30pm config block. Both were missed by an hours-limited read.
- **Run to the end of the period, not to today.** A monthly ledger covers the whole month. If the month is still in progress, cover every day up to and including today and label the report month-to-date with the cut-off date stated. Never let the table stop at the last date a previous run happened to reach.

#### Matching events to the account — name OR project alias

Match on the account name **or any active project alias for that account**. Lexie titles working blocks by the project, not the client, so a name-only match drops real billable work.

> **The alias table lives in `.claude/scripts/hours_ledger_config.json`, not here.** Read it from there. It used to be duplicated in this file, and two copies of a matching table drifting apart is precisely how the 7.75h miss below happened. When a project wraps or a new one starts, edit that JSON file, the same discipline as `client-interests.md`.

> **When two accounts match the same title, the ACTIVE one wins.** Added 17 August 2026. An alias can be generic enough to belong to more than one account: `OCR` is a Zendesk feature, and it is on The Iconic's alias list because July's real blocks are titled `C | OCR Go Live Prod Set Up` with no client name. So `C | COT | OCR design review` matched both, and TIC being listed first won it, billing a handed-over account. `hours_ledger.py` now tries active accounts before inactive ones. **Config order is not precedence.** Apply the same rule by hand here: a title naming a live account belongs to that account, and a handed-over account only claims a title that names nothing live.

> **This was a real bug (found 28 July 2026).** The July TIC ledger came in at 48.5h against Salesforce's 56.25h. Every missing entry was titled by project only, with no client name: `C | OCR PROD Config` (2.0h), `C | OCR Go Live Prod Set Up` (1.25h), `C | OCR Go Live Issue Review & troubleshooting` (2.5h), and three plain-titled `OCR Hypercare WIP` sessions (0.5h each).

**Plain-titled events count too.** An event with no prefix at all (`OCR Hypercare WIP`, `OCR Hypercare - GO LIVE check in`) is still billable when it matches an account name or project alias and is not otherwise excluded. Absence of a `C |` prefix is not absence of client work.

**IMPORTANT - Billable Event Rules** (confirmed 16 July 2026). **The prefix takes precedence over the account name — check the prefix FIRST:**
1. If the event has a **"T |" (Training), "A |" (Admin), "IM |" (Internal Meeting), or "P |" (Personal)** prefix → it is that non-billable category, **even if a client account name is in the title**. Example: `T | TIC OCR` (session with Steven) is **Training, NOT TIC billable**. `IM | Accent Account Sync` is Internal, not AG billable.
2. ✅ Otherwise, if it has a **"C | " prefix OR an "EAC | " prefix OR the account name OR a project alias in the title** (see the alias table above) → **billable** to that client, regardless of who organised it. Client meetings set up by the accounts team (CSM, AE, etc.) carrying the account name ARE billable. No organiser requirement. Events titled by project only, with no client name, still bill to that project's account.
3. ❌ Otherwise exclude: "Travel", lunch/OOO, working-location markers.
4. ❌ **Invited meetings not accepted** — for events with attendees where Lexie is an invitee, exclude unless her `responseStatus` = `accepted` (drop BOTH `declined` AND `needsAction`/no-response). An un-RSVP'd optional session counts as 0. **BUT this applies only to invited events** — Lexie's own self-created blocks (`C |`/`EAC |`/`A |`/`T |`/`IM |`, no attendees, `self:true` organiser) have no RSVP and are real worked time; always keep them.

> Do NOT bill a `T |` or `IM |` event to a client just because it names the client. Prefix always wins.

> **⚠️ When the title matches nothing, check the ATTENDEE DOMAINS before calling it non-billable.** Added 24 August 2026. Every rule above reads the title, and a title Lexie did not write can name no account at all. A meeting full of the customer's own staff is client work whatever it is called. The domains sit per account in `.claude/scripts/hours_ledger_config.json` under `domains`, alongside the alias table, and `hours_ledger.py` applies them at step 7 of `classify`, reported as `kind=domain`.
>
> **This was a real bug (found 24 August 2026 by Lexie, on the week-ending 21 August timesheet).** `Product Roadmap Session | Zendesk` on 19 August ran 90 minutes with six `@zip.co` attendees, organised by Geordie Tait, description opening "Zip.co × Zendesk". No prefix, no account name, so 1.50h of Zip time was filed as an Internal Meeting. Same reasoning as rule 2 above, which already bills account-named meetings set up by the accounts team: **the words in someone else's title are not evidence about what Lexie was doing.**
>
> **The domain check is LAST and can only fill a gap, never overrule.** Non-billable prefix, then title, then domain. A `T |` prefix still beats it, so a training session *about* a customer is still Training. A title naming one account is not overturned by another account's guests being present. **Only add a domain read off a real attendee list**, never one derived from a company name: a wrong domain moves one account's hours onto another, which is worse than missing them. Zendesk's own domain and `resource.calendar.google.com` room bookings are ignored, and a domain matching two accounts is flagged `ambiguous_domain` rather than guessed.

> **`EAC |` is billable time that has no 28-hour cap.** Added 17 August 2026. Expert Access is a separate purchase, so an `EAC | TNG | Discovery session` block is real chargeable client time and belongs in the week's total, and the client is identified exactly as on a `C |` block, from the code or name after the pipe. What it must never do is appear in a cap figure. **Never write an EAC total as a percentage of 28 hours, never add it to an Assist Core account's monthly consumption, and never present it in the consumption chart.** The EAC entitlement is 2 or 2.5 hours for the whole engagement rather than per month, so a monthly percentage cannot express it; that figure is tracked by hand in the engagement profile's hours log. Accounts carrying `"kind": "eac"` in the config are the EAC ones, and `hours_ledger.py read` prints `n/a` in the cap column for them rather than 0%. **Report an EAC engagement in its own line, below the Assist Core table, never inside it.**

**SHARED-ACCOUNT MEETINGS — one block, two accounts.** Some recurring meetings cover two accounts in a single block, so they cannot be billed to one. They live in `split_rules` in `.claude/scripts/hours_ledger_config.json` alongside the alias table, and `hours_ledger.py` applies them **before** the account match. Current rule: the recurring `C | TAM x Assist Sync (ZM & COT)` catch-up with Paul Eccarius splits **50/50 between Cotality and Zip**, set by Lexie on 6 August 2026. Normally 30 minutes (0.25h each); it ran 60 minutes on 6 August (0.5h each).

Two conditions must both hold: the title contains the meeting name **and** it names every account in the split. A single-account title like `Zip TAM x Assist Sync`, which is how April and May were titled and billed, goes wholly to that account.

> **Why the split has to be checked before the account match.** The account loop stops at the first account whose name appears in the title, and the config order decides which that is. `ZM` sits above `COT`, so a `ZM & COT` title billed the whole block to Zip and nothing to Cotality, with no warning raised. A shared block belongs to both accounts by rule, not to whichever is listed first.

**Every share must land on a whole quarter hour.** 30 minutes gives 0.25 each, 60 minutes gives 0.5 each. **A block that will not divide is REFUSED, not resolved**: a 45-minute block rounds to 0.75h and halves to 0.375, which cannot be logged, so `append` writes nothing for any account that day and asks Lexie which account takes the odd quarter. `--force` does not override this, unlike the other guards, because it protects a figure that would be invented rather than one already stored. Her instruction on 6 August 2026 was to flag it rather than default it.

**A split block is never merged with an abutting block** for either account, because the combined span would round as one and there would be nothing clean left to halve. The ledger row explains itself in its activity text (`split with ZM, 50% of 1.00h`), so no cross-referencing is needed to read it. **Post-session work is not part of the split**: Lexie titles those blocks per account already (`C | COT Post TAM Session Notes`), so they bill straight to one client.

**OVERLAP RESOLUTION — count each clock-minute once (do this BEFORE rounding).** The calendar routinely double-books (a `C |` focus block under a live meeting, or two client events at once). Do NOT sum overlapping events — that over-bills the client. For any wall-clock span covered by more than one *surviving* billable event, count it ONCE, precedence: (1) a client `C |` event over a non-billable block; (2) an accepted meeting over a focus/admin block; (3) the more specific/client-named event. Since this report is the actual figure billed against the client's 28h budget, getting the overlap right matters more here than in the daily-brief estimate.

### 3. Categorize Hours

For each calendar entry:

**First, check if billable (prefix first):**
- ❌ Not billable if it has a "T |", "A |", "IM |", or "P |" prefix — categorise as Training / Admin / Internal / Personal even if a client name is in the title.
- ✅ Billable only if NO non-billable prefix AND ("C | " prefix OR "EAC | " prefix OR account name in title). Organiser is irrelevant. An `EAC | ` block is billable but capless: report it on its own line, never inside the 28-hour table.

**Then categorize billable entries:**
- **Config**: Configuration work, project admin, testing, preparation, focus time (with "C | " prefix)
- **Sync**: Client meetings, check-ins, syncs, handovers (with "C | " prefix or account name)

### 4. Generate Report

#### For Weekly Reports:
Create a client-facing report with:
- Executive summary (hours this week, month-to-date, budget status)
- Activities summary (config vs sync breakdown)
- Detailed activity log (table format)
- Project status update
- Budget status explanation (if over budget)
- Notes section

Save to: `/Claude | BoB/[Account Folder]/CB_[Code] | Hours Reports/Weekly Reports/Week-[YYYY-MM-DD]_[Code]-Hours-Report.md`

Format filename with week-ending date (e.g., `Week-2026-07-11_TIC-Hours-Report.md`)

#### For Monthly Reports: use the script, do not write the ledger by hand

**From 3 August 2026 the monthly ledger is generated, not authored.** `.claude/scripts/hours_ledger.py`
owns the arithmetic and stores one entry per completed day per account, so a closed day
returns the same figure every time it is asked. Writing one by hand reintroduces the drift
that made five runs over the same closed July disagree by 8.25h.

```bash
python3 .claude/scripts/hours_ledger.py append <events.json> --month YYYY-MM --code TIC
python3 .claude/scripts/hours_ledger.py render --month YYYY-MM --code TIC
```

**The markdown ledger is output, not source.** `render` rewrites it from the store, so a
hand-edit to the file is lost on the next render and never changes the figure. To correct
something, correct the store.

**A "do not book" notice in a title is not an absence.** `C | ZM WIP Prep (Do Not Book)`
is client work with a note to colleagues attached. Any billable prefix (`C |` or `EAC |`)
overrides the notice, the same way the prefix overrides the account name. Unprefixed, a protective block still
excludes. The keyword lists are split in the config to keep the two apart:
`exclude_keywords` is absence only (leave, lunch, OOO), `booking_notices` is the
overridable set.

> **This was a real bug (found 3 August 2026, the day the ledger was built).** The 29 July
> ZM prep block was thrown out as if it were a lunch marker, costing 0.5h. Worse than the
> half hour: the reconciliation then explained the gap as "worked but never calendared",
> a confident and wrong finding about Lexie's calendar habits, when the cause was the
> classifier. **A reconciliation can be internally consistent and still wrong.** When a
> difference appears, check the classifier's own `dropped` list for that day before
> concluding anything about the calendar or the timesheet.

**The Salesforce reconciliation is the exception, and it is a judgement.** It is the one part
of the ledger not derived from the calendar, so it is kept in the store under
`"reconciliation"` and re-emitted on every render. Reconcile per the rule at the bottom of
this file, then write the finding there.

> **Trap in the Salesforce export, found 3 August 2026.** `Start Date` is the **Sunday** of
> the week, so `Monday Hours` is start date **+ 1**, not + 0. Mapping Monday to the start date
> shifts every figure one day and manufactures differences on days that actually agree. The
> first reconcile pass showed all four accounts failing on many days; with the offset fixed,
> three differed on a single day each and one matched exactly.

Everything below describes what the generated ledger contains, kept for reference:

Create an internal ledger with:
- Monthly summary (total config, sync, over budget)
- Detailed transaction log (bank statement style with every entry)
- Running balance column
- Budget milestone markers
- Notes section

Save to: `/Claude | BoB/[Account Folder]/CB_[Code] | Hours Reports/Monthly Ledgers/[YYYY-MM]-[Code]-Hours-Ledger.md`

Format filename with month (e.g., `2026-07-TIC-Hours-Ledger.md`)

### 5. Report Back

After generating the report, tell Lexie:
- Report type and period covered
- Filename and location
- Key highlights:
  - Total hours
  - Budget status
  - Any budget concerns

## Important Notes

- Use Australian English spelling
- Keep tone professional and grounded (no buzzwords)
- For weekly reports: client-friendly language
- For monthly reports: detailed audit trail
- **Always exclude non-billable prefixes**: "T" (Training), "A" (Admin), "IM" (Internal Meeting), "Travel"
- **Internal Zendesk meetings that name the account ARE billable.** A sync with the account team (CSM, AE, TAM) about this client is billable work on this client, even when the title says "Internal" or "[INTERNAL]", because Lexie did not write that title and does not control it. Examples that DO bill: `GYG | Internal Sync`, `Sof/Lexie - GYG Alignment`, `[INTERNAL] The Iconic Account Sync`. Only Lexie's own `IM |` prefix marks a meeting non-billable, because that is a title she chose.
- Exclude enablement or training sessions with another Zendesk consultant, which carry Lexie's own `T |` prefix (e.g. `T | TIC OCR With Steven`). Covered by the prefix rule already, listed here because it used to be written as a blanket "exclude Steven Levy sessions", which wrongly caught billable account-team meetings too.
- **Organiser is irrelevant.** Count the event on prefix and account name alone. It does not matter who booked it, and an account-named meeting Lexie booked herself counts the same as one the CSM booked. (This line previously required a specific organiser, which contradicted rules 1 and 2 above and dropped account-named events Lexie had created.)
- Mark budget milestones clearly (when 28-hour budget is reached)
- Include calendar entry descriptions in the Notes column
- **Round to the nearest quarter-hour**, using the merged-block method in `weekly-timesheet`: merge back-to-back same-category events into one block, then `round(minutes / 15) * 0.25`. Merge per client, never across clients. Changed from half-hour increments on 24 July 2026 so this report and the timesheet always reconcile. Never round these two differently: the client sees this number.
- **Bill the block as scheduled. Do not shave time off a meeting because it "opened early by design".** The July ledger logged the 20 July go-live at 3.0h instead of the calendared 3h15m on the reasoning that the room was opened 15 minutes early. Those 15 minutes were worked. If Lexie was in the block, it counts. Only reduce a block when she says she was not there for part of it.
- **Reconcile against Salesforce before treating a ledger as final.** Salesforce is the source of truth for what has been billed, but it only knows what was submitted, so the two can differ in both directions. Compare day by day, Lexie's entries only (Salesforce totals include TA and other resources), and report each difference with its cause rather than adopting one number silently. A ledger figure that is higher than Salesforce usually means time not yet submitted or logged to the wrong project; lower usually means the calendar read missed something.

## Output Format

**Weekly Report Structure:**
```markdown
# [Account Name] - Weekly Hours Report
**Week Ending**: [Date]
**Reporting Period**: [Start] to [End]
**Monthly Budget**: 28 hours

## Executive Summary
[Brief stats]

## This Week's Activities
[Config and Sync breakdown]

## Detailed Activity Log
[Table with daily entries]

## Project Status
[Current phase, milestones, next steps]

## Budget Status
[Explanation if over budget]

## Notes
[Additional context]
```

**Monthly Ledger Structure:**
```markdown
# [Code] Hours Ledger: [Month Year]

## Monthly Summary
[Stats table]

## Detailed Transaction Log
[Bank statement style table with every entry]

## Notes
[Context and exclusions]
```

## Example Usage

User: "Generate weekly hours report for TIC"
→ Generates Week-2026-07-11_TIC-Hours-Report.md for current week

User: "Generate monthly ledger for Employment Hero for July"
→ Generates 2026-07-EH-Hours-Ledger.md

User: "Generate weekly report for GYG week ending 5 July"
→ Generates Week-2026-07-05_GYG-Hours-Report.md for week of 1-5 July
