---
name: weekly-timesheet
description: Generate timesheet CSV from calendar for weekly submission
user-invocable: true
---

# Weekly Timesheet Skill

Generate a timesheet-ready CSV from your Google Calendar for the specified week.

## Your Task

When Lexie invokes this skill, she may provide:
1. **Week ending date** (optional - defaults to current week ending Friday)
2. **Date range override** (optional - e.g., "week of 6-10 July")

## Instructions

### 1. Determine the Week Range

- Default: Current week, **Monday to Friday** (weekends are non-working days and are excluded from the output).
- If user specifies "week ending [date]", calculate the Monday–Friday range for that week.
- The output only shows Mon–Fri columns. Fetch Saturday/Sunday too (below) so any weekend work is visible while checking, but do NOT add weekend columns to the file — if weekend work exists, flag it to Lexie rather than silently dropping it.

### 2. Fetch Calendar Events

Use Google Calendar MCP to get all events for the week range. Fetch the full Sunday 00:00 → Saturday 23:59 AEST span (so weekend work is caught for the flag above), but the file itself only renders Monday–Friday.

**Never filter the fetch.** Do not pass a search query, and do not narrow to business hours. Pull everything in the span and filter in your own analysis. **Fetch all 24 hours of each day:** the 20 July OCR go-live started at 5:30am and 2 July had a 5:30pm block, and an hours-limited read misses both. Early starts and evening work are normal on this calendar, not edge cases.

### 3. Categorise Events

For each calendar event, determine:

**Category based on prefix — THE PREFIX TAKES PRECEDENCE OVER THE ACCOUNT NAME. Check the prefix first:**
- **Admin (2026)**: Events with "A | " prefix (email/Slack updates, project admin, timesheets, Certinia review)
- **Internal Meetings (2026)**: Events with "IM | " or internal Zendesk meetings (standups, team syncs, town halls, AMAs)
- **Training (2026)**: Events with "T | " prefix (Seismic assignments, enablement sessions, office hours)
- **Client - [Account Name] (2026)**: Events with "C | " prefix, OR an account name in the title with NO non-billable prefix
- **Expert Access**: Events with an "EAC | " prefix. Billable client time, its own project, **never folded into a Client row**. See the Expert Access block under the mapping table below

> **Critical:** if an event has a "T |", "A |", "IM |" or "P |" prefix, it belongs to that category **even when a client name is in the title**. Example: `T | TIC OCR` (session with Steven) is **Training**, not a TIC billable client entry. `IM | Accent Account Sync` is Internal, not Accent. Only treat the account name as billable when there is no non-billable prefix in front of it.

> **⚠️ Only those four prefixes, in that exact `X | ` form, beat an account name. A category-sounding word anywhere else in the title does NOT.** `[Internal]`, `[INTERNAL]`, "Internal", "Sync", "Team" and anything in square brackets are just words in a title. They do not make an event non-billable. **Internal Zendesk meetings that name the account ARE billable**, because a sync with the account team (CSM, AE, TAM) about that client is client work, and Lexie did not write that title and does not control it. Examples that DO bill: `[Internal] Bi-weekly Zip AU/NZ Account Team Sync` → **Zip**, `[INTERNAL] The Iconic Account Sync` → **The Iconic**, `GYG | Internal Sync` → **GYG**, `Sof/Lexie - GYG Alignment` → **GYG**. Only Lexie's own `IM |` prefix marks a meeting non-billable, because that is a title she chose. **Organiser is irrelevant** — an account-named meeting counts the same whether Lexie booked it or the CSM did. `EAC |` is a fifth prefix in that same `X | ` form, but it is billable rather than a non-billable category, so it never competes with an account name: it identifies the client from the code after the pipe, exactly as `C |` does.
>
> **This was a real bug (found 10 August 2026).** The 6 August `[Internal] Bi-weekly Zip AU/NZ Account Team Sync` (0.5h) was filed as an Internal Meeting because the bracketed word was read as if it were a prefix, under-billing Zip. This rule already existed, correctly worded, in `.claude/skills/hours-report/skill.md` and was simply missing from this file — so the monthly hours report was right on this case while the timesheet was wrong. **Two skills reading the same calendar must not hold different rules.** When a categorisation rule changes, check both.

> **⚠️ Read the ATTENDEES and the DESCRIPTION, not just the title. A meeting full of the customer's own staff is client work whatever it is called.** Added 24 August 2026. Every rule above this line reads the title, and a title Lexie did not write can name no account at all. **So when a title matches nothing, check the attendee email domains before filing it as an Internal Meeting.** The domains live per account in `.claude/scripts/hours_ledger_config.json` under `domains`, same file as the alias table. `hours_ledger.py` does this at step 7 of `classify`.
>
> **This was a real bug, found by Lexie on this timesheet.** `Product Roadmap Session | Zendesk` on 19 August ran 90 minutes, was organised by Geordie Tait, had six `@zip.co` attendees, and its description opened "Zip.co × Zendesk | Product Roadmap Session". No prefix and no account name, so it was filed as an Internal Meeting and 1.50h of Zip client time went unbilled. It is the same reasoning that already makes `[Internal] Bi-weekly Zip AU/NZ Account Team Sync` billable: **the words in that title are not Lexie's**, so they cannot be the only evidence.
>
> **Order of evidence, and it does not change: non-billable prefix, then title, then attendee domain.** The domain check is last and it can only fill a gap, never overrule. A `T |` or `IM |` prefix still wins, because that prefix is Lexie's own statement about the block, and a training session *about* a customer is not billable *to* them. A title naming one account is not overturned by another account's guests being in the room. **Only add a domain you have read off a real attendee list** — never derive one from a company name, because a wrong domain bills one account's hours to another, which is worse than missing them.

> **⚠️ Plain-titled meetings still count — do NOT drop them.** Many real internal meetings have NO prefix and NO client name in the title: `Consultant Standup`, `Lexie / Kevin: Touch-base`, `APAC Assist Team: AMA with…`, `Lexie / Susana - AI Admin Sync`. The categoriser must NOT silently discard these. **Fallback rule:** any surviving event (passed the exclusion + RSVP checks) that has attendees but matches no prefix and no client keyword is an **Internal Meeting**. Only genuinely uncategorisable events with no attendees fall out — and if that happens, list them to Lexie rather than dropping them silently. (This was a real bug: standups and 1:1s were being dropped, making the timesheet total undercount vs the daily brief.)

**Client Account Mapping — match on the account name OR an active project alias.**

> **⚠️ The names and aliases live in `.claude/scripts/hours_ledger_config.json`, not here. Read them from there every run.** This file used to hold its own copy of the table and it had already drifted: by 10 August 2026 the config carried Cotality's `Valex` / `Sunco` / `Sunshine Conversations` and GYG's `People Systems`, and this file carried none of them. Two copies of a matching table drifting apart is exactly what cost 7.75h on the July TIC ledger. When a project wraps or a new one starts, edit the JSON and nothing else.

> **When two accounts match the same title, the ACTIVE one wins.** Added 17 August 2026. An alias can be generic enough to belong to more than one account: `OCR` is a Zendesk feature, and it is on The Iconic's alias list because July's real blocks are titled `C | OCR Go Live Prod Set Up` with no client name. So `C | COT | OCR design review` matched both, and TIC being listed first won it, billing a handed-over account. `hours_ledger.py` now tries active accounts before inactive ones. **Config order is not precedence.** Apply the same rule by hand here: a title naming a live account belongs to that account, and a handed-over account only claims a title that names nothing live.

Only the **timesheet category labels** belong in this file, since they are the row names in the workbook and do not exist in the config:

| Account (from config) | Timesheet category label |
|-----------------------|--------------------------|
| TIC | Client - The Iconic (2026) |
| GYG | Client - GYG (2026) |
| COT | Client - Cotality (2026) |
| ZM | Client - Zip (2026) |
| AG | Client - Accent Group (2026) |
| EH | Client - Employment Hero (2026) |
| PBE | Pacific Blue Retail Pty Ltd - Assist Core - Jul 2026 |
| AMY | `Amaysim Mobile Pty Ltd - Assist Core - Sep 2025` |
| TNG (EAC) | `TNG Digital Sdn Bhd - Premier Plus (Expert Access) - Feb 2026` |

`active: false` in the config (currently AG and EH) means out of portfolio, so no row unless the week genuinely has hours on it.

> **Expert Access (`EAC |`) time goes in the timesheet, and it does NOT go in a Client row.** Added 17 August 2026. Expert Access is a separate purchase with its own Salesforce project, so `EAC | TNG | Discovery session` is real chargeable time that belongs in the 37.5-hour week, but adding it to `Client - ...` would book it against that customer's Assist Core project and inflate the figure the 28-hour cap is read from. Accounts carrying `"kind": "eac"` in the config are the EAC ones.
>
> **TNG's project is `TNG Digital Sdn Bhd - Premier Plus (Expert Access) - Feb 2026`**, read off the timesheet project picker on 17 August 2026. Every EAC project is linked to every Assist consultant, so it is selectable without anyone being added to it. **The date in the name is the term start, not the engagement date**, so an August 2026 engagement books to a February 2026 project. TNGD also has `TNG Digital Sdn Bhd - AI Expert Lite - Jan 2026 Y1` in the picker, which is a **separate AI Expert engagement and not Lexie's** — do not book EAC time to it.
>
> **For any future engagement the project name still has to be read from Salesforce, never derived.** PBE is the precedent: the obvious `Client - Pacific Blue Energy (2026)` was wrong on both the entity name and the date. TNG follows a different pattern again (legal entity, then tier and offering in brackets, then term start), so two engagements is not enough to generalise from. Until a new engagement's name is read: **put its hours in the timesheet as their own labelled block, list the blocks and the total, and ask which PSA project they book to.** Do not fold them into a Client row and do not silently drop them.

> **PBE's PSA Project name uses the legal entity and the term start date.** Confirmed by Lexie on 4 August 2026: **`Pacific Blue Retail Pty Ltd - Assist Core - Jul 2026`**. The `Jul 2026` is **when the Assist project started, not the month being submitted**, so it stays the same for the whole 12-month term and August time goes against `Jul 2026` like everything else. It only changes at the next renewal, around July 2027. The customer's **legal entity is "Pacific Blue Retail Pty Ltd"**, not "Pacific Blue Energy", so a Salesforce search on the trading name may return nothing. My earlier guess of `Client - Pacific Blue Energy (2026)` was wrong on both the name and the date.

> **⚠️ Project-only titles are client work — do NOT drop them.** Lexie titles working blocks by the project, not the client. `C | OCR PROD Config`, `C | OCR Go Live Prod Set Up` and a plain `OCR Hypercare WIP` are all The Iconic, with no client name anywhere in the title. Matching on client name alone loses them. **This was a real bug (found 28 July 2026):** it under-counted July TIC by 7.75h against Salesforce. Keep the alias column current as projects start and finish.

**Shared-account meetings — one event, two client categories.** A few recurring meetings cover more than one account in a single block, so they cannot be mapped to one category. Treat these as a **split event** and put them through Step C below instead of assigning them to a single row. The machine-readable version is `split_rules` in `.claude/scripts/hours_ledger_config.json`; keep the two consistent.

| Meeting | Split between | Rule |
|---------|---------------|------|
| `C \| TAM x Assist Sync (ZM & COT)` | Client - Zip (2026) and Client - Cotality (2026) | **50/50**, set 6 August 2026 by Lexie. Recurring Paul Eccarius catch-up, organised by Lexie, covering both accounts in one block. Normally 30 minutes, so 0.25 each. Stretched to 60 minutes on 6 August because there was more to cover, so 0.5 each |

> **⚠️ The title must name BOTH accounts before you split it.** Two conditions, both required: the title contains the meeting name AND it names every account being split between. This is not pedantry, it protects the history. The same meeting was titled per account earlier in the year (`Zip TAM x Assist Sync` in April and May, `AG TAM x Assist Sync` on Accent in May), those hours are approved in Salesforce against one account, and matching on the meeting name alone would retroactively move half of them to the wrong account. A single-account title bills wholly to that account. Lexie organises the series, so the title is the control.

> **Why a fixed 50/50 rather than weighting by how long each account actually got.** The 6 August session ran roughly 27 minutes on Cotality and 16 on Zip, so a true weighting would have been about 60/40. Over a recurring series that evens out, and weighting each session means going back to the transcript to find the handover point every time. The fixed ratio is defensible to both accounts and reproducible without the transcript.

> **Post-session work is NOT part of the split.** Lexie already titles the follow-up blocks per account, so they bill straight to one client and need no rule. On 6 August: `C | COT Post TAM Session Notes` (0.5h, all Cotality) and `C | ZM Update COE on new format of data extract` (0.5h, all Zip). Only the shared meeting block itself gets divided.

**Exclusions (don't count):**
- Lunch breaks (🍱 emoji or "Pls Don't Book Here")
- Out of office blocks
- Personal time ("P | " prefix or "Kid Time")
- **Invited meetings you didn't accept** — for any event with attendees where you're an invitee, exclude it unless your `responseStatus` is `accepted`. That means drop both `declined` AND `needsAction` (no response). An un-RSVP'd optional workshop counts as 0. **BUT this applies only to invited events** — your own self-created focus/work blocks (`C |`, `EAC |`, `A |`, `T |`, `IM |` prefixes, no attendees, `self:true` organiser) have no RSVP and are real worked time; always keep them.
- **`tentative` ("maybe") is an exclusion, including on Lexie's own events.** Any event where her `responseStatus` is `tentative` is excluded. This needs saying separately because the rule above only covers events she was *invited* to, and an organiser is normally kept automatically — so a "maybe" on a meeting she booked herself slips through both checks. Lexie books meetings for other people to attend. Set 10 August 2026: the 6 August `C | The Iconic x Zendesk WIPs` was organised by her, marked `tentative`, and she was not in it (it existed so Clik could meet them), so it counts as 0. **A `tentative` event with a `C |` prefix and attendees is the signature of this case** — she set it up and did not attend. Flag it when reporting back rather than excluding it silently, in case she did attend.
- Working location markers (event_type: "workingLocation")

### 4. Calculate Hours

**Step 0 — resolve overlaps FIRST (count each clock-minute once).** The calendar routinely double-books (a focus block under a live meeting, or two meetings at once). Do NOT sum overlapping events — that inflates the total. For any span of wall-clock time covered by more than one *surviving* event (after exclusions above), count it ONCE, choosing the event actually worked by this precedence: (1) a client/billable `C |` event over a non-billable block; (2) an accepted meeting over a focus/admin block; (3) if still tied, the more specific/client-named event. Only then proceed to Step A. Example: Thu 10:00–12:00 with an un-RSVP'd workshop + an `A |` email block + a `C | GYG` block → the workshop is already excluded (not accepted), and the remaining overlap is attributed minute-by-minute, not summed to 4h.

**Step A — group into blocks before rounding.** Events that are back-to-back (no gap, or only a lunch/OOO exclusion between them) AND belong to the **same category** are merged into one continuous block; sum their actual durations. Standalone events are their own block. Do this so a continuous run of work isn't inflated by rounding each piece up separately.

**Step B — round each block to the NEAREST QUARTER HOUR (0.25h).** This matches how Lexie logs time: 15min = 0.25, 30min = 0.5, 45min = 0.75, 60min = 1.0, and odd durations snap to the nearest quarter (1h25m → 1.5, 1h45m → 1.75). Formula: `round(minutes / 15) * 0.25`.

Rounding bands for reference:
| Actual duration | Timesheet hours |
|-----------------|-----------------|
| 1–7 min | 0.0 (drops out) |
| 8–22 min | 0.25 |
| 23–37 min | 0.5 |
| 38–52 min | 0.75 |
| 53–67 min | 1.0 |
| 68–82 min | 1.25 |
| 83–97 min | 1.5 |
| (continue: nearest quarter-hour) | … |

**Step C — split shared-account events across their two categories, after rounding.** For any event flagged as a split (see the shared-account table above), round the block once in Step B, then halve the rounded figure and post 50% to each client category on the same day. **Never merge a split event into a block with anything else in Step A**, even if it is back to back with other work for one of the two accounts: it has to stay standalone so the halving is clean.

- **Every share must land on a whole quarter hour**, because 0.25 is the smallest figure that can be logged. 30 minutes → 0.25 each. 60 minutes → 0.5 each. Both are clean.
- **🚨 If the block will not divide evenly, STOP and ask Lexie.** Do not pick a side and do not invent a tie-break. A 45-minute block rounds to 0.75h and halves to 0.375, which is not loggable; a 15-minute block cannot divide at all. Set by Lexie on 6 August 2026: defaulting the odd quarter to one account is too much of an assumption, and her stated preference is to be flagged. `hours_ledger.py` enforces this by refusing the whole day rather than storing a guess, and `--force` does not override it.
- Worked example, 6 August 2026: the block was a booked `10:00 to 11:00`, so 1.0h → **0.5 Cotality and 0.5 Zip**. (The conversation itself ran 10:18 to 11:01, but the calendar is what gets billed, not the transcript.)
- In the **Detailed** tab the event appears **once**, with `Client` reading `Cotality + Zip`, the full block duration on the line, and the split named in the description (`TAM x Assist Sync (ZM & COT) - split 50/50 with Zip`). Do not create two lines, or the day total stops reconciling and the timeline reads as double-booked.
- In the **Summary** tab **both client rows carry their half**. This is where the split actually lives, since the Summary is what gets submitted. Each detail cell names the meeting with `(split 50/50)` after it.

Then:
- Assign to the correct day column (MON, TUE, WED, THU, FRI)
- Accumulate by category

**Worked example:** a 50min admin block → 0.75h (not 1.0). A 1h45m client block → 1.75h (not 2.0). Two events of *different* categories back-to-back are NOT merged — each rounds on its own.

**The merged-block total is the source of truth for BOTH tabs.** The Summary tab uses these merged-block, per-day, per-category totals. The Detailed tab (below) lists each individual calendar entry with its own actual duration, but its per-day **Day total** is set to the Summary's merged-block day total — NOT the sum of the individual rounded lines. This is deliberate: rounding each line on its own shaves a continuous run (e.g. a 1h15m entry rounds down to 1.0 and loses 15 min), so the merged-block total is the accurate one. On a heavy day the hand-summed Detailed lines can therefore differ from the Day total by ~0.5h — that gap is the preserved rounding, and it means the two tabs always reconcile to the same weekly total.

### 5. Generate CSV Output

Produce a **two-tab `.xlsx` workbook** (not a CSV). Use Python + `openpyxl`. The reference implementation is `build_timesheet.py` in this skill's folder — pass it the categorised, overlap-resolved data and it writes both tabs with the correct layout, styling, and reconciliation. Read that script and reuse it; only hand-build if it's missing.

**Tab 1 — "Summary"** (Mon–Fri only, no weekend columns):

- Header row: `Project/Assignment`, then an interleaved day/detail pair per day (`MON DD/MM`, `MON DD/MM — Detail`, `TUE DD/MM`, `TUE DD/MM — Detail`, … `FRI DD/MM — Detail`), then `SUM` as the final column.
- Hours cells are 2 decimal places (e.g. 2.00, 7.50).
- **Each day's hours column sits immediately left of that day's detail column**, so a day can be copied out as one adjacent pair. This is deliberate (changed 31 July 2026 at Lexie's request) — do NOT revert to grouping all day columns together with the details after SUM.
- Each detail cell lists the entry descriptions (calendar titles, non-billable prefix stripped, `" |"` tidied to `" -"`) that make up that category's hours for that day, one per line. Empty cell if that category had no time that day.
- Rows: always include Admin (2026), Internal Meetings (2026), Training (2026); include a client row (`Client - [Name] (2026)`) only if it has hours. Then a blank row, then `DAILY TOTALS` (numeric only — detail cells left empty).
- Row SUM = sum of that row's day hours. DAILY TOTALS = column sums.

**Tab 2 — "Detailed"** (the calendar backup — keep exactly as prior weeks):

- Per weekday, in order: a bold day header (`Monday DD/MM`), a column header row (`Time`, `Duration (h)`, `Code`, `Client`, `Description`), then one row per resolved calendar entry (overlaps already resolved into a clean sequential timeline), then a `Day total:` row.
- `Code` = the prefix letter (A / IM / T / C). `Client` = the client name for `C` rows, `-` otherwise. `Description` = cleaned title.
- **Day total = the Summary tab's merged-block day total** (see the rounding note above), NOT the sum of the individual line durations. This is what makes the two tabs reconcile.
- At the bottom: a `WEEKLY SUMMARY BY CATEGORY` block (`Category` / `Hours` rows + `TOTAL`).

**Important:**
- 2 decimal places on all Summary hours (7.00 not 7).
- Date format in headers: `DD/MM` (e.g. `MON 20/07`).
- If any weekend work was found in the fetch, do NOT add columns for it — flag it to Lexie in the report-back instead.

### 6. Save the File

Save to: `/Users/alexis.smith/Library/CloudStorage/GoogleDrive-alexis.smith@zendesk.com/My Drive/00 AVS Claude Code/Claude | Admin/AVS | Timesheet Entries/Timesheet_[StartDate]-[EndDate].xlsx`

Format filename: `Timesheet_DDMmmYYYY-DDMmmYYYY.xlsx` (e.g. `Timesheet_19Jul2026-25Jul2026.xlsx`). Use the Monday and the Saturday of the week for the date span in the filename (matching prior files), even though only Mon–Fri render inside.

Write **only the `.xlsx`** — do not also emit a CSV.

### 7. Report Back

Tell Lexie:
- Week range covered
- Filename and location
- Total hours for the week
- Breakdown by category (top 3)
- Any anomalies (e.g. over 40 hours, missing client work, or any weekend work found that was left out of the Mon–Fri grid)
- **Any shared-account block that would not divide evenly** (see Step C). Name the meeting, the date, the block total, and ask which account takes the odd quarter hour. Do not decide it and do not submit until she has.

## Important Notes

- Use Australian English spelling
- Round per the merged-block rules above (nearest quarter-hour: `round(minutes / 15) * 0.25`)
- Output is Monday–Friday (weekends excluded from the file)
- Two-tab `.xlsx`, not CSV
- Exclude all non-work events (lunch, personal, declined)
- Always show 2 decimal places (7.00 not 7)
- Only count events you attended or organised

## Example Usage

User: "/weekly-timesheet"
→ Generates Timesheet_DDMmmYYYY-DDMmmYYYY.xlsx for the current week (Mon–Fri content)

User: "/weekly-timesheet week ending 25 July"
→ Generates Timesheet_20Jul2026-25Jul2026.xlsx
