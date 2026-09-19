---
name: hours-check
description: "If I commit to this work, where does the month land against the 28h cap? A pull tool for the moment Lexie is about to agree to a piece of work mid-WIP."
user-invocable: true
---

# Hours Check Skill

A forward-looking what-if: Lexie types what she is about to agree to and gets back whether the month can absorb it. It exists because Kevin's "forecast before committing" expectation applies at the moment a client is waiting, which is why this is a pull skill and not another line in the brief.

The forecast maths lives in `hours_ledger.py forecast`. This skill is a thin caller: fetch the calendar, refresh the store, run the forecast with the extra hours, present one line.

## Your Task

When Lexie invokes this skill, she provides:
1. **Account code** (e.g. `GYG`, `ZM`, `COT`, `PBE`, `AMY`)
2. **Hours she is about to commit** (e.g. `4`)

Parse these from the invocation. The code is the Salesforce/account code, not the full name. If she gives a name, map it: Guzman = GYG, Zip = ZM, Cotality = COT, Pacific Blue = PBE, Amaysim = AMY.

## Instructions

### 1. Reject EAC accounts

If the code is an EAC engagement (check `hours_ledger_config.json` for `"kind": "eac"`), stop. EAC has no monthly 28h cap, so the question does not apply. Say so in one line and name the engagement's own entitlement (2h or 2.5h per engagement, tracked in the engagement profile).

### 2. Fetch the current month's calendar

Via Google Calendar MCP, fetch **the full current calendar month**, 00:00 on the 1st → 23:59 on the last day, AEST, all 24 hours of each day, unfiltered. Same rules as the brief and `hours-report`: never filter at the source, never narrow to business hours. Save the raw output to `/tmp/hours_check_calendar.json`.

The month is the current calendar month (e.g. `2026-09` for September).

### 3. Refresh the store

Run `append` so any new days since the last brief run are captured:
```
python3 .claude/scripts/hours_ledger.py append /tmp/hours_check_calendar.json --month YYYY-MM
```
If it refuses (a guard tripped, e.g. a truncated fetch), **do not force it**. Note the refusal, proceed with the existing store, and flag in the output that the MTD figure is only as fresh as the last successful append. The forecast still runs; the MTD total just may not include today.

### 4. Run the forecast with the extra hours

```
python3 .claude/scripts/hours_ledger.py forecast /tmp/hours_check_calendar.json --month YYYY-MM --code CODE --extra CODE=NH --json
```

Parse the JSON. The `clients` array has one entry with: `mine` (Lexie's time, calendar store, daily-fresh), `others` (other Assist resources, Salesforce CSV, weekly), `base_total` (mine + others), `projected` (without the extra), `projected_extra` (with it), `month_end_colour`, `month_end_colour_extra`, `budget`, `early_guard`, `recon_off`, `known_remaining`, `adhoc_est`, `milestone`, `sf_as_of`, `source`.

### 5. Present the answer

One block, two lines at most. Use the colour emojis from the JSON. Format:

**Normal case:**
```
CODE: {mine}h mine + {others}h others = {base_total}h spent, projected {projected}h at milestone end without the extra.
Adding {Nh}h → {projected_extra}h {month_end_colour_extra}. {verdict}
```

**Verdict** depends on whether the colour changes:
- Same colour or stays 🟢/🟡: "✅ absorbable, no slip."
- Goes to 🔴 (over cap): "🔴 would overcommit — resequence or push to next milestone."
- 🟡 → 🟡 but closer to cap: "✅ absorbable, but the milestone is tight."

If `others` is non-zero, name it so the figure isn't read as all yours: "({others}h of that is other Assist resources, so the package is shared)."

**Early-month guard** (`early_guard: true`): the forecast cannot project yet. Say:
```
CODE: {mine}h mine. Too early to project (≤6 working days elapsed) — the run-rate isn't reliable yet. Adding {Nh}h would put mine at {mine + Nh}h.
```

**Reconciliation off** (`recon_off: true`): append a note: "⚠️ calendar and store disagree on your time — re-append the ledger before quoting this in a client conversation."

**Salesforce freshness** (`sf_as_of` present and more than ~3 days before today): append "others as of {sf_as_of} (last Salesforce refresh) — may not include timecards logged since."

### 6. Keep it to the answer

Do not produce a table, a breakdown, or a restatement of the split. The skill answers one question: can the month absorb this work. The forecast's full breakdown is available via `--json` if Lexie asks, but the default output is the one block above.

## What this does NOT do

- It does not replace the brief's forecast. The brief runs every morning; this runs when Lexie asks.
- It does not account for other resources' time (TA, COE). It is Lexie's time only, same basis as the brief's cap watch.
- It does not invent hours. If the calendar has no future events for the account, `known_remaining` is 0 and the projection is MTD + ad-hoc run-rate only.
