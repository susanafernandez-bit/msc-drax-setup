---
name: daily-brief
description: Run morning brief - check emails, read all Slack channels, create dashboard, alert if urgent
user-invocable: true
---

# Daily Brief Skill

You are helping Lexie (Alexis Smith) start her day with a comprehensive brief of all account activity.

## Your Task

Run a complete morning brief that checks emails and all client Slack channels, then creates a dashboard summary.

## Scripts own the mechanical work. Call them, do not reason through it.

**Six steps in this file are scripts now. Running the script IS the step — there is no hand-worked version to fall back on, and the prose around each one explains judgement calls, not procedure.**

| Step | Command | What it owns |
|---|---|---|
| 1 (email aging) | `python3 .claude/scripts/email_age.py --json` | Business-day bands, holidays, working hours |
| 1b (hours) | `python3 .claude/scripts/hours_ledger.py` | Month-to-date from the stored ledger |
| 2e (open tasks) | `python3 .claude/scripts/harvest_tasks.py --scan-open --verbose` | The open rows from all seven task sources. **Replaces reading the profiles** |
| 3 (brief shape) | `python3 .claude/scripts/scaffold_brief.py` | Writes the empty brief already in the right shape. **Replaces reading `BRIEF_TEMPLATE.md`** |
| 3a (verify) | `python3 .claude/scripts/verify_brief.py` | Template self-checks 1-9 and 12, exits non-zero on failure |

**`helpcentre_radar.py` was in this table until 14 August 2026 and is now deliberately absent. Do not call it from the brief.** Full reasoning in the ⛔ note at Step 1d. It reported about half of what published because the API gives no true publication date, so the help centre moved to an ad hoc sweep prompted by Step 2c part 3. **The `#announcements-product` Slack channel does not come back either**: it was retired on 11 August 2026 for a separate reason (95,000 to 101,000 chars per read, truncated to the first 2KB on 16 of 29 recorded reads, so the radar judged the day off roughly the first two messages while looking complete). **Two sources retired for two different faults. Neither is a daily read.**

**Two of these replace a read, and that is the entire point of both.** `--scan-open` replaced reading four profiles (416,766 chars down to 16,618) and `scaffold_brief.py` replaced reading `BRIEF_TEMPLATE.md` (25,217 chars, read five times on the run that failed). **So do not read the file the script replaced, even when a step's prose mentions it by name.** The template is still the definition of the shape and still where a shape change is made; the script is how the shape reaches the brief.

**`harvest_tasks.py` has two live modes: `--scan-open` for open work and `--archived-since` for the Monday wins read.** The old `--scan` and `--roundtrip` modes were **deleted on 14 August 2026**, not merely disabled, because the two files they read went to `.backups/` the same day and a script that opens a missing file at import time fails for the wrong reason. They existed to police the daily rebuild, which stopped on 8 August. **A brief that cries wolf is worse than a slow one**, which is why they went rather than being left callable. `--scan-open` is different in kind: it reads the six live sources and writes nothing. Wired into Step 2e on 11 August 2026.

**Why this block is at the top.** On 7 August 2026 the script pointers were added inside Steps 2e, 3a and 3b while the original prose was left around them. The 9:58am run read the file, found the familiar procedure, followed that instead, called neither new script, and hit the 40-minute watchdog. **A pointer buried mid-file loses to the prose surrounding it**, which is the same failure that moved the output template into its own file on 29 July. So: run every command in the table above as part of its step, every run. If a script's output contradicts your own reading, the script wins on anything mechanical (counts, greps, column arithmetic, date banding) and you win on anything requiring judgement.

**What the scripts deliberately do NOT decide**: the named-owner test and the radar column check. Those stay with you, and `verify_brief.py` prints a reminder of both every run.

## One step is a subagent. Spawn it, do not read the channels yourself.

**Step 2 and Step 2a-i are the `slack-scanner` agent now, eight channels spawned in a single message.** Wired 8 August 2026. Full instructions in Step 2-i, but the two things that get lost if this pointer is not at the top:

- **All eight in one message**, seven client plus one internal. Sequential spawns produce identical output and throw away the entire wall-clock saving, which is the only reason this change exists.
- **Do not call `slack_read_channel` for those six.** From 11 August 2026 the only direct read left in the whole skill is the one-message auth probe on `#apac-all`. The product radar's `#announcements-product` read is gone and does not come back; from 14 August 2026 the radar has no second source at all and runs on email only (Step 1d).
- **`#apac-cx` and `#apac-all` are no longer summarised** (12 August 2026, Lexie's call). `#apac-all` still gets the auth probe, and that is the only thing it is read for. Neither appears in the Internal Channels table of the brief.

Same reasoning as the block above: on 7 August a pointer added mid-file lost to the prose around it and the run followed the old procedure. A rewiring is easier to miss than a script, because the familiar version still works.

### Step 1: Check Email

**Sync Mail before reading anything.** On the 8:45am headless run the laptop has often just woken and Mail has not pulled down overnight messages, so AppleScript sees only what was already cached and the triage misses everything that arrived after the previous evening. This is a sync-timing fault, not a mailbox-size one. It affected the 3 September 2026 run (triage found 3 of 8 messages) and the 14 September 2026 run (triage saw messages through ~Fri 10am but missed everything from Fri 2pm onward, including a GYG password-expiry email from a client domain that should have been 🚨). The product radar (Step 1d) reads the same cache, so one sync covers both. Before the first query, force a fetch and wait for it to actually land:

```bash
osascript <<'EOF'
tell application "Mail"
    set acc to account "Google"
    check for new mail acc

    -- Phase 1: watch the INBOX count. check-for-new-mail syncs the INBOX
    -- first, so its count is the honest signal that the fetch is
    -- progressing. Two matching reads 3s apart = the INBOX fetch landed.
    set inb to mailbox "INBOX" of acc
    set prev to -1
    repeat 12 times
        delay 3
        set c to count of messages of inb
        if c is prev then exit repeat
        set prev to c
    end repeat

    -- Phase 2: _00 UNREAD is a Gmail label whose folder Mail syncs AFTER
    -- the INBOX, asynchronously. Watching its count too early reads
    -- stillness as "done" when the label folder simply has not started
    -- syncing yet, which is the 14 Sep fault. Give it a longer initial
    -- delay so the label folder has time to begin syncing, then poll
    -- until its count settles.
    set mb to mailbox "_00 UNREAD" of acc
    delay 5
    set prev to -1
    repeat 10 times
        delay 4
        set c to count of messages of mb
        if c is prev then exit repeat
        set prev to c
    end repeat

    -- Phase 3: confirmation re-read. A single settle can still fire
    -- early if the label folder pauses between batches. Wait, then read
    -- again; if the count rose, the label was still syncing, so run one
    -- more settle pass. If it never settles, the triage proceeds with
    -- what is cached and the health line notes it.
    delay 6
    set c2 to count of messages of mb
    if c2 is not prev then
        set prev to c2
        repeat 8 times
            delay 4
            set c to count of messages of mb
            if c is prev then exit repeat
            set prev to c
        end repeat
    end if
    return prev
end tell
EOF
```

The returned value is the `_00 UNREAD` message count the triage is about to read. If Phase 1 never settles, the INBOX fetch itself is stuck, so proceed with whatever is cached and note it on the 🩺 Drax health line. If Phase 2 or 3 never settle, the label folder is lagging behind the INBOX, which is the 14 Sep fault pattern, so note that specifically on the health line (the triage is likely missing recent mail). The whole sync caps at roughly 100 seconds, well inside the 40-minute watchdog. This runs before point 1's read and before the Step 1d radar query.

1. Use AppleScript to check emails in the `_00 UNREAD` mailbox, plus `Sent` for the cross-reference in point 2.

   **`_01 Follow Up` is gone and is not a source.** Lexie deleted the label on Friday 14 August 2026, removed here on 17 August. Do not read for it, do not report on it, and do not name it in the footer's Sources line. There is no replacement, so there is no folder holding parked follow-ups any more: an item is visible while it is unread and not after.

   **A named mailbox that does not exist is an unreadable source, never an empty one.** Check it appears in `name of every mailbox of account "Google"` before reading, and if it does not, raise it on the 🩺 Drax health line and mark the run amber. The 14 August triage recorded the deleted mailbox as "empty" and passed, which is why this is written as a rule rather than left to judgement.
2. **Before flagging anything as urgent, verify it actually needs a response — do NOT rely on the folder name.** The `_00 UNREAD` mailbox routinely contains messages that are already marked read and/or already replied to. For every candidate "needs response" email, apply BOTH checks:
   - **Read status**: pull `read status` of the message. A message marked read has already been seen and is very unlikely to be a genuine action item.
   - **Sent-folder cross-reference**: check the `Sent` mailbox for a reply to that thread (match on subject, ignoring `Re:`/`RE:`/`Fwd:` prefixes, sent to that sender). If Lexie's most recent message in the thread is newer than the incoming one, the thread is **waiting on them**, NOT waiting on Lexie — it must not be flagged 🚨.
   Only flag 🚨 NEEDS RESPONSE when the email is genuinely awaiting Lexie's reply (incoming message is the latest in the thread AND no sent reply supersedes it). When in doubt, downgrade to ⚠️ Account-Related rather than 🚨.
3. Categorise by priority (same logic as check-mail skill), using the verification above for the 🚨 tier. **`check-mail/SKILL.md` is the single definition of the categories — read the rules there rather than working from the category names alone.** Two of those rules are easy to get wrong from the name and both were faults found on 6 August 2026:
   - **🔇 Can Skip is a positive-match list, never a fall-through.** An email matching nothing goes to 📋 FYI / Product Updates. "No action needed" and "not worth attention" are different things, and only the second is Can Skip.
   - **📢 Read, No Action** exists for company and leadership communications (CEO, VP, manager, org-wide changes). No reply owed, but Lexie needs to know it happened. Read status does not move an item out of this category.
   - **⚠️ Account-Related includes account admin actions Lexie owns**, notably `Timecard Awaiting Your Approval` mail from other Assist resources. Match on the subject prefix, since the sender is a colleague's ordinary address. Resolve the account through the **legal entity table** in `check-mail/SKILL.md`, because these subjects name the contracting entity and some do not match the trading-name keywords at all.
4. Count urgent emails (🚨 NEEDS RESPONSE category — only genuinely-awaiting-reply threads)
5. **Age each awaiting-reply item in BUSINESS time** (this replaces the retired standalone Follow-Up Tracker). For every 🚨 NEEDS RESPONSE thread, take the timestamp of the latest incoming message (the one that superseded any earlier reply) and run it through the aging script. **This is the single definition of the aging rule — the calculation lives in the script, not in prose, and `BRIEF_TEMPLATE.md` references it rather than restating the bands.**

   ```bash
   echo '[{"label":"Charles Pereira","received":"2026-07-30 15:04"}]' | python3 .claude/scripts/email_age.py --json
   ```

   Pass every 🚨 item in one call. It returns both figures already banded and sorted oldest-first, so the dashboard ordering is whatever order comes back. Use `--verbose` on a single timestamp if a figure looks wrong; it prints the working hours day by day.

   **Two figures, and they answer different questions. Write both, never collapse them into one.**

   | Figure | What it means | Used for |
   |---|---|---|
   | `business_days` | How overdue this is **on Lexie**. Excludes weekends, NSW public holidays and after-hours arrivals | **The band colour and the ordering.** 🟢 <1 · 🟡 1 to <3 · 🔴 3+ |
   | `calendar_days` | How long the person has **actually been waiting**. Real elapsed time | Written in brackets after the band, never suppressed |

   The client's clock is not business days, so a genuinely quiet-since-Friday thread must still show its real wait. But the colour has to mean "you have had working time on this and it is still open", otherwise amber stops being a signal and becomes weather. Cell format is exactly what the script's `cell` field returns: `🟡 2.5 business days (4.8 calendar)`.

   **Holidays and the working day (9:00am–5:30pm) are configured in `.claude/scripts/public_holidays.json`.** Edit that file, never these instructions. The list runs to the end of 2027 — **add the next year each December**, or from 1 January the banding silently reverts to weekends-only with no error.

   Built 4 August 2026. The old rule aged in calendar days, so a Friday evening email crossed into 🟡 by Sunday with no working hour passing, and every Monday brief read as a backlog. On 4 August it showed Charles Pereira as 🔴 4.7 days when 2.5 business days had passed. Reasoning in `Claude | Admin/agent-roadmap.md`.
6. Save full triage to the single rolling file `Claude | Admin/Daily Triage/Email-Triage.md` — **overwrite it each run** (same pattern as `DAILY_BRIEF.md`; do NOT create dated per-day files). The triage is only useful until Lexie has reviewed it that day, so there is no need to keep history. Put a `**Date**:` line and a `**Last updated**:` timestamp at the top of the file so a mid-day re-run is unambiguous. In the file, note the read/sent status AND **both age figures** next to each 🚨 item (the banded business-day figure and the calendar figure, in the `cell` form from Step 5) so the reasoning is auditable. Old threads that are read and replied-to belong in 🔇 Can Skip, not in the action tiers — that is a **positive** Can Skip match (read, and Lexie's reply is the newest message), not licence to use the category for anything else that fails the 🚨 test.

### Step 1b: Weekly Hours Tally

Produce a running timesheet tally for the CURRENT week (Monday–Friday), paced against a 37.5h target. This is a glance-check on whether Lexie is on pace — it is NOT the formal timesheet (that stays as the separate Monday `weekly-timesheet` job).

1. **Fetch this week's calendar** (Monday 00:00 → now) via Google Calendar, same as the weekly-timesheet skill.
2. **Count only COMPLETED days** — Monday through *yesterday*. Do not count today (the brief runs in the morning before the day has happened) or future days.
3. **Categorise + round using the exact rules from the `weekly-timesheet` skill**: exclude OOO/lunch/personal/declined/not-accepted; merge back-to-back same-category events into one block; round each block to the **nearest quarter hour** (`round(minutes / 15) * 0.25`, so 15min→0.25, 30min→0.5, 45min→0.75, 50min→0.75, 1h45m→1.75). Categories: Client (billable), Admin, Internal Meetings, Training. **Plain-titled internal meetings count** — any surviving event with attendees but no prefix and no client keyword (e.g. `Consultant Standup`, `Lexie / Kevin: Touch-base`, an AMA) is an **Internal Meeting**; do NOT drop it. (Dropping these was a real bug that made the timesheet undercount.)
   - **RSVP EXCLUSION (invited meetings only).** For any event that has attendees and Lexie is an invitee, drop it unless her `responseStatus` is `accepted`. That means **exclude both `declined` AND `needsAction` (no response / not-yet-accepted)** — if she didn't accept it, she didn't commit to it, so it isn't logged. Example: an optional workshop invite left un-RSVP'd (e.g. "AIA ANZ Workshop", needsAction) counts as **0**, matching Salesforce. **BUT** this rule applies ONLY to invited events. Lexie's own self-created focus/work blocks (`C |`, `EAC |`, `A |`, `T |`, `IM |` prefixes, typically no attendees and `self:true` organiser) have no RSVP and represent actual worked time — **always keep them**. Never drop a self-owned block for lacking an "accepted" status.
   - **OVERLAP RESOLUTION (count each clock-minute once).** The calendar routinely double-books (a focus block under a live meeting, or two meetings at once). Do NOT sum overlapping events — that inflates the total. For any span of wall-clock time covered by more than one surviving event, count it ONCE, choosing the event Lexie actually worked using this precedence: (1) a client/billable `C |` event over a non-billable block; (2) an accepted meeting over a focus/admin block; (3) if still tied, the more specific/client-named event. Example: Thu 10:00–12:00 with an un-RSVP'd workshop + an `A |` email block + a `C | GYG` block collapses to the surviving events over that window, each minute attributed once, not 6 hours summed into 2. Resolve overlaps BEFORE merging and rounding.
   - **PREFIX TAKES PRECEDENCE OVER THE ACCOUNT NAME.** Check the prefix first: a `T |`, `A |`, `IM |` or `P |` event is Training/Admin/Internal/Personal **even if a client name is in the title** — it is NOT billable to that client. Example: `T | TIC OCR` (session with Steven) is Training, not TIC billable; `IM | GYG Account Sync` is Internal, not GYG. Only count the account name as billable when there is no non-billable prefix. This applies to both the category table and the billable-by-client table.
   - **`EAC |` counts towards the 37.5-hour week and towards NO 28-hour cap.** Added 17 August 2026. An `EAC | TNG | Discovery session` block is real chargeable client time, so it belongs in the weekly tally exactly like a `C |` block, and the client is identified the same way, from the code after the pipe. But Expert Access is a separate purchase, so **an EAC engagement never gets a row in the billable-by-client table or the cap watch, and never a `X.X/28` figure**. Its 2 or 2.5 hour entitlement covers the whole engagement rather than a month, so a monthly percentage cannot express it. Accounts with `"kind": "eac"` in `hours_ledger_config.json` are the EAC ones. Where the week holds EAC time, show it as its own line under the tally (`Expert Access (TNG): X.Xh, no cap`), so the 37.5h total still reconciles without inventing a cap row.
   - **Salesforce is the source of truth; this is a pacing estimate.** When the calendar is heavily double-booked the calc can still drift from what Lexie actually logs. If double-booking was heavy, note "calendar double-booked — estimate, reconcile against Salesforce" under the table rather than implying precision.
   - **CRITICAL — the Client (billable) total must reconcile with the billable-by-client table (step 6).** For the Client category ONLY, do not merge different clients' back-to-back events into one block. Merge back-to-back events *per client* (a GYG block and a TIC block that abut are two separate blocks), round each, then set `Client (billable)` = the SUM of the per-client rounded totals. Merging unlike clients together and rounding the combined block drops time and makes the two tables disagree. Admin, Internal and Training still merge normally within their own category.
4. **Pacing maths**:
   - `completed_weekdays` = number of weekdays Mon→yesterday (Mon morning = 0, Tue = 1, Wed = 2, Thu = 3, Fri = 4).
   - `expected_by_now` = completed_weekdays × 7.5
   - `status` = 🟢 on track (within ±0.5h) / 🟡 behind / 🔵 ahead, comparing logged vs expected_by_now
   - `remaining` = 37.5 − logged
   - `pace_needed` = remaining ÷ (weekdays left including today), shown as h/day
5. **On Monday morning**: completed_weekdays = 0, so show "New week — no completed days yet. Target 37.5h." and skip the pacing lines (but still show the July MTD billable-by-client block below, since that spans the whole month).
6. **Billable split by client (this week)**: within the Client (billable) total, break the `C |` events down per client (GYG, ZM, COT, PBE, AMY, plus TIC, EH or AG if a handed-over account still has time in the week; all three were handed over between 23 July and 14 August 2026) so Lexie can see where her billable time went this week. Same categorise/merge/round rules; a client only appears if it has hours.
7. **Billable running balance — July month-to-date**: also compute billable hours per client from **1 July through yesterday** (completed days only, same rules), and a MTD total. This is billable-only (skip Admin/Internal/Training for the MTD view). Fetch the earlier-in-month calendar as needed. This gives Lexie a running per-client balance for the month, not just the week.

8. **Billable forecast vs 28h budget (Level 3 — known-remaining + ad-hoc run-rate + auto-note)**: for each client with billable MTD hours, project month-end spend against the 28h/client budget. Instead of a blind run-rate on the whole MTD, split MTD into meeting vs ad-hoc time and project each on its own basis, so the firm part (booked meetings) is separated from the soft part (estimated ad-hoc). This makes the number defensible in budget conversations.

   **Run the script, do not hand-work the arithmetic.** The projection is produced by `hours_ledger.py forecast`:
   ```
   python3 .claude/scripts/hours_ledger.py forecast <events.json> --month YYYY-MM --json
   ```
   Use the same `events.json` calendar fetch that `append` uses (the full month, past + future). The JSON returns per-client `mine` (your time, from the calendar store), `others` (other Assist resources, from the Salesforce CSV), `base_total` (mine + others), `projected`, `month_end_colour`, `pace_colour`, `spike`, `known_remaining`, `adhoc_est`, `milestone`, `sf_as_of`, and the `working_days` totals. The cap-watch figure is `mine` (your controllable time); the Month-end column is `projected` (the shared package, so it includes `others`). Fill both from it. The steps below describe what the script computes, so you know what the numbers mean, but the script owns the maths. If a client shows `recon_off: true`, the calendar split does not match your stored total — re-append the ledger for that month before trusting the projection, and note "calendar and store disagree" rather than quoting the figure as clean. If `sf_as_of` is more than ~3 days before today, append "others as of {sf_as_of} — may not include timecards logged since." The **auto-note** (profile timing context) and the **early-month guard** message ("Too early to project — MTD only") remain your judgement to write, from the profile and the `early_guard` flag respectively.

   **Step 1 — split MTD into meeting vs ad-hoc.** For the client's billable MTD hours (1st → yesterday), separate:
   - `mtd_meeting` = time in `C |` WIPs/syncs AND account-named meetings (client name in title, any organiser), INCLUDING their associated prep/post blocks (e.g. `C | ... Prep`, `C | ... Notes`, `C | ... Post Session`). Same categorise/merge/round + RSVP + overlap rules as the timesheet.
   - `mtd_adhoc` = the rest of the client's billable MTD (config, builds, focus work, ad-hoc tasks).

   **Step 2 — known remaining (firm).** Sum the client's scheduled billable events from **today → month-end** that are already in the calendar, including prep/post blocks:
   - Count a future event only if it's a `C |` event OR has the account name in the title (any organiser — internal syncs booked by an AE/CSM that name the account ARE known billable, same rule as past events).
   - **Accepted-only**, consistent with the timesheet: include only events where Lexie's RSVP is `accepted`, OR it's a recurring series she reliably attends. Exclude declined/not-responded one-offs.
   - Apply the same merge/round/overlap rules. Call this `known_remaining`.

   **Step 3 — ad-hoc estimate (soft).** Project only the ad-hoc portion forward on a run-rate:
   - `working_days_total` = ALL weekdays in the month.
   - `working_days_elapsed` = weekdays 1st → yesterday (completed days only).
   - `working_days_remaining` = weekdays today → month-end. **Count today**, because the day's work is still ahead of a morning brief.
   - **Compute all three from the calendar dates and check that `elapsed + remaining = total`.** Never carry a figure from a previous run. On 29 July 2026 two consecutive runs both reported "20 of 22 working days elapsed, 2 remaining"; July 2026 has **23** weekdays with **3** left from Wed 29 (29, 30, 31). Undercounting the total shrinks the divisor and inflates every projection.
   - `adhoc_run_rate` = `mtd_adhoc` ÷ `working_days_elapsed`
   - `adhoc_estimate` = `adhoc_run_rate` × `working_days_remaining`

   **Step 4 — combine.** `projected_month_end = mtd_total + known_remaining + adhoc_estimate`.

   **Step 5 — two colours, kept separate.** They answer different questions and must not be merged.

   **(a) Month-end colour** — where this lands against the 28h cap. Decides whether Lexie needs to change what she has committed to.

   | Colour | Projected | % of cap | Means |
   |---|---|---|---|
   | ⚪ | no billable activity this month | nil | Nothing logged |
   | 🟢 | under 22.4h | under 80% | Safe |
   | 🟡 | 22.4h–28h | 80–100% | Nearing the cap |
   | 🔴 | over 28h | over 100% | Over the cap |

   **Red is the end of the ladder. There is no band above it.** Set 31 July 2026, replacing a ⚫ band at over 42h / 150%. Lexie's reasoning: the plan is not to go red at all, so a hierarchy of how-far-past-red is elaborating on a state that should not be reached. Over the cap is over the cap.

   **What the removed band was for, and where that job went instead.** ⚫ existed to separate "29h, fixed by moving a meeting" from "62h, needs a commercial decision", because the words *way over* read identically at both. That distinction still matters, but it was never the colour carrying it: the projected figure sits in the Month end column right next to the symbol, and the why-line states the consequence in plain terms. So the magnitude is visible in the number and the meaning is in the sentence. **Do not reintroduce a fifth band.** If red ever needs qualifying, do it in the why-line, which is where a commercial decision belongs anyway.

   **(b) Pace colour** — is MTD above or below where it should be *at this point in the month*. Decides whether the brief expands.
   - `expected_by_now` = `28 × (working_days_elapsed ÷ working_days_total)`
   - `pace_pct` = `mtd_total ÷ expected_by_now`

   | Colour | pace_pct | Word to use |
   |---|---|---|
   | 🟢 | under 100% | comfortable |
   | 🟡 | 100–130% | running warm |
   | 🔴 | over 130% | way over |

   **Why a pace comparison and not a flat threshold.** A fixed line is time-blind: 16.8h on 6 July is alarming, the same 16.8h on 28 July is fine. `expected_by_now` moves with the month, so both cases read correctly. (Separately, `CLAUDE.md`'s "present the consumption chart at 60% utilisation or above" governs what goes to the **client** in the monthly pack. That is a different question from what the brief speaks up about — do not conflate them.)

   **Step 6 — spike check.** `week_delta` = the client's billable hours in the last 7 days. If `week_delta > 4.0h`, the client expands regardless of either colour. Pace alone misses the account that looks fine on Monday and has burned half its month by Friday; TIC went from nil to 62h inside a month.

   - **Auto-note (retained):** for any client flagged 🔴 or 🟡, read the account profile (`[code]-account-profile.md`) and pull any forward-looking timing language into a one-line caveat — go-live/wind-down date, phase ramping up, project pausing. Do NOT invent hours; only surface timing context already in the profile so the estimate isn't read naively. If none, write "no timing signal in profile". Prefix ⚠️ if the profile is stale (>7 days). This is the human context the maths can't see (e.g. "OCR build done, hypercare lighter — ad-hoc est likely high").
   - **Early-month guard:** if `working_days_elapsed` ≤ 6, skip the projection and show "Too early to project — MTD only." Set to 6 on 7 September 2026, replacing the original ≤ 3. The original guard lapsed on the 4th working day, which let a 2-day renewal spike (ZM, early Sep) feed the ad-hoc run-rate and project ~31h against a 28h cap. Six working days gives a steadier sample before the run-rate is trusted, so a one-off burst stops being stretched across the whole month.
   - Only include clients with billable MTD hours; skip ⚪ clients unless Lexie would expect billing (then a one-line "no billable time logged" note).
   - **Always label the split**: the `known_remaining` column is firm (from the calendar); the `adhoc_est` column is an estimate. Salesforce remains the source of truth.

### Step 1b-iii: Take month-to-date from the stored ledger, never by recomputing

**This replaces the MTD calculation in step 7 above. Do not compute MTD by hand any more.**

The per-client month-to-date figure comes from `.claude/scripts/hours_ledger.py`, which owns
the classify / overlap / merge / round rules mechanically. The prose rules in step 3 still
describe what those rules ARE (and still govern the weekly tally, which is a different
question), but the MTD number itself is read, not derived.

**Order every run, and the append comes first.**

```bash
# 1. Append yesterday and any earlier day not yet stored. Idempotent: a stored day
#    is refused, so running twice changes nothing.
python3 .claude/scripts/hours_ledger.py append /tmp/brief_calendar.json --month YYYY-MM --through YESTERDAY

# 2. Read the stored totals. This is the figure that goes in the brief.
python3 .claude/scripts/hours_ledger.py read --month YYYY-MM --through YESTERDAY --json
```

`append` needs the raw Google Calendar MCP output saved to a file — a bare list, a
`{"result": [...]}` object, or a list of several fetches concatenated. Duplicate event ids
are dropped, so overlapping fetch windows are safe. **Fetch the full month unfiltered
across all 24 hours**, exactly as the prose rules already require: the guard below will
refuse a partial read, but only if it looks partial.

**`--through` is always YESTERDAY, never today.** Only completed days are stored. A
cancelled 3pm WIP must not already be billed at 8:45am.

**What the script refuses to do, and why you must not work around it.**

| Guard | Behaviour |
|---|---|
| A stored day never moves | `append` skips any date already held and says so. This is the entire fix. **Never pass `--force` to make a figure "look right"** |
| A truncated calendar read | Three or more consecutive weekdays with no events at all inside the month is refused outright, nothing written. That pattern is a failed fetch, not an empty diary |
| A shared-account block that will not divide | Refused outright, nothing written for any account that day. **`--force` does not override this one.** Some recurring meetings (currently the `TAM x Assist Sync (ZM & COT)` catch-up) split 50/50 between two accounts, and every share has to land on a whole quarter hour. A 45-minute block halves to 0.375, which cannot be logged, so it stops and asks. **Put the question to Lexie in the brief: which account takes the odd quarter hour.** She ruled on 6 August 2026 that defaulting it to one account is too much of an assumption |

If any guard trips, **say so in the brief's health line and use the last stored figure**.
Do not fall back to recomputing by hand: that reintroduces exactly the drift this replaced.

**When the two disagree.** `append` warns when a fresh recompute differs from a stored day
(usually a calendar event edited after the fact). The stored value stands. Run
`verify <events.json> --month YYYY-MM` to see the day-by-day difference. A difference is
**not** automatically the store being wrong, so check the day before deciding.

**Unmatched client work is a signal, not noise.** If `append` reports a `C |`-prefixed event
that matched no account, a project alias is probably missing from
`.claude/scripts/hours_ledger_config.json`. That exact failure cost 7.75h on the July TIC
ledger. Surface it in the brief rather than ignoring it.

**The basis label rules in Step 1b-ii still apply unchanged.** The stored figure is still
Lexie's calendar-derived time only, and still not the number a client sees.

### Step 1b-ii: Decide how much of the hours block to show (exception-only)

**Compute everything above every run. Show almost none of it most mornings.** The maths is cheap; 38 lines of unchanged tables every weekday is what costs Lexie attention. The old block appeared daily regardless and confirmed nothing had changed roughly 15 mornings a month, which also contradicted `CLAUDE.md`'s own rule about only presenting consumption at 60% and above.

**The triggers.** Any one firing expands the block. Note which fired — the expansion is scoped to what fired, not all-or-nothing.

| Trigger | Condition | What it adds |
|---|---|---|
| Over pace | `pace_pct` > 130% (🔴) | That client's row + a why-line |
| Projected over cap | projected > 28h (🔴) | That client's row + a why-line. **Above ~150% of cap the why-line frames it as a commercial decision, not a scheduling fix**, and names the forum. Same behaviour the retired ⚫ band triggered, moved into the sentence where it belongs |
| Spike | `week_delta` > 4.0h | That client's row, whatever its colours |
| Month closing | last 3 working days of the month | Full table + the Salesforce submission deadline |
| Submission days | Thursday or Friday | The weekly pace line |
| Pace slipping | week logged differs from `expected_by_now` by > 2.0h | Pace line + the category table (the ONLY case where category is diagnostic) |

**Default — nothing fired.** The body is one line under the normal heading. Keep `## ⏱️ Hours` and the `---` rule; add no table.

**Exception-only governs the TABLE, never the figures.** Every client's month-to-date always appears in the cap watch as `X.X/28`, in both shapes of the section. Added 10 August 2026 at Lexie's ask, after the one-line form had been shipping colours with no numbers: the colour answers *is this a problem* and the figure answers *where am I up to*, and she reads this line for the second. Suppressing the figure sent her to another file for something already in memory — the colours are computed **from** these figures in Step 5 above, so the number costs nothing extra. `⚪ nil/28` where a client has no time yet; `?/28` plus a health-line note if a figure genuinely could not be read. Never omit it silently and never estimate it.

> **"Every client" here means every Assist Core account, and an EAC engagement is not one.** Added 17 August 2026. TNG Digital has no 28-hour cap to be a fraction of, so it gets no cap-watch row at all, not `⚪ nil/28` and not `?/28`. The `"kind": "eac"` flag in `hours_ledger_config.json` is how to tell, and `hours_ledger.py read` already prints `n/a` rather than `0%` for those accounts. EAC time is still real and still in the weekly tally, on its own line, per Step 3.

**Both shapes of this section are laid out for you by `scaffold_brief.py` in Step 3** — pass `--hours expanded` when a trigger fired, and the scaffold carries the table; pass nothing and it carries the one-liner. **Decide which form here, write it there.** Do not restate either shape in this file and do not open `BRIEF_TEMPLATE.md` to see them: the scaffold cannot write both, so the decision is the only thing this step owes the write.

**The basis rule, which is enforced here rather than printed in the brief.** The figures in this section are Lexie's calendar-derived time only, counting completed days, and they are an estimate against a double-booked calendar. **They are never the client-facing number.** What a client sees is every resource sourced to the account, grouped by contract Milestone, taken from Salesforce, and the two can differ by a wide margin: on TIC, Technical Architects and specialists logged substantial time and the client-facing basis also excluded Clik Rogan. **So never quote this section in an EBR, a monthly pack or a health note. Pull the Salesforce figure instead, and group it by Milestone** (see memory `salesforce-hours-export-reading` — filtering Salesforce on calendar dates produced GYG's 25.75 against a real package figure of 21.5 on 7 August 2026).

This used to be a ⚠️ footnote printed under the table every day. Removed from the output 7 August 2026 at Lexie's ask, because she already knows what the number represents and it was a paragraph of explanation under a four-row table. **The rule did not go with it.** The short basis label stays in the output, which is what stops the figure travelling without its meaning attached.

### Step 1b-iii: Personal Utilisation (Certinia actuals, exception-only)

A separate metric from the calendar tally above. The calendar figures are an estimate; this one is **Certinia actuals**, pulled from the CSV that `refresh_personal_utilisation.py` writes weekly (Monday cadence, alongside the Salesforce refresh). It is consultant-level, never client-facing, and exists so Lexie knows her own rolling billable % before Kevin asks.

**Run the helper, then decide the scaffold flag:**

```
python3 .claude/scripts/brief_utilisation.py
```

- If it prints a `> 📉 **Utilisation** ...` line (rolling 4-wk below the 60% floor), pass `--utilisation` to `scaffold_brief.py` at Step 3, and **replace the template's utilisation blockquote line with the script's output verbatim**. The line appears in both Hours forms, so whichever survived is the one to replace.
- If it prints `ABOVE_FLOOR`, do **not** pass `--utilisation`. The scaffold strips the line and nothing appears. Do not invent a figure.
- If it prints `NO_CSV` (no utilisation CSV yet, e.g. before the first Monday refresh), do not pass `--utilisation`. No line. This is expected on the first run after the script is installed and before the first refresh.

The floor is 60%, set in `brief_utilisation.py` to match the published account under-utilisation threshold. Lexie can change it there.

**Basis label is explicit.** The line carries `(Certinia actuals)` so it is never read as the calendar estimate from the pace line above it. Do not strip that label.

### Step 1c: Today's Meetings

Pull today's calendar so Lexie can see how many real meetings she has to prep for.

1. **Fetch today's events** (today 00:00 → today 23:59, AEST) via Google Calendar.
2. **Exclude non-meetings** — drop any event that is:
   - all-day, or marked free (busy status = free)
   - declined by Lexie
   - a focus/hold/personal block — title contains any of: focus, hold, block, OOO, lunch, personal, DNS, "do not schedule"
   - a self-owned block with no other attendees — Lexie organised it and nobody else is on it. Detect by `organizer.self` true AND the event has no attendees, or every attendee is Lexie herself. These are focus time, not meetings: the `A |` daily brief review and day recap, `C | ... Prep` and `C | ... Post Session Notes`, `EAC | ... Prep`. The title keywords above catch most focus blocks, but prep, post, review and recap blocks do not use those words, so the structural check is what catches them. Added 3 Sept 2026: the heading said "11 real meetings" while the table held 14 rows, five of them solo `A |`/`C |` blocks. The hours step (1b) already treats these as worked focus time, so this brings the two steps into line.
3. **Count** the remaining real meetings — this number goes in the section heading.
4. **Keep un-RSVP'd meetings in the list** — do NOT drop meetings Lexie hasn't responded to. Flag RSVP status per meeting:
   - ✅ Accepted
   - ⚠️ Tentative
   - ❓ Not responded (needs RSVP)
5. If any meetings are ❓ Not responded, add a callout line so they don't slip past.

Include this as a section in the dashboard (Step 3), placed right after the urgent email section:

**The output shape for this section arrives in the scaffold `scaffold_brief.py` writes at Step 3.** Fill its blanks there. The copy that used to sit here was already stale (it had lost the relevance key, the no-meetings empty state and the clash line), which is the exact failure the do-not-restate rule warns about. Removed 7 August 2026, and from 11 August 2026 the shape reaches the brief through the script rather than through a read of `BRIEF_TEMPLATE.md`.

### Step 1d: Product Update Radar

Match product update / announcement emails to the clients who care, so Lexie can share them or prep for future conversations.

1. **Identify update emails** in the lookback window from these senders:
   - `noreply@support.zendesk.com`
   - `newsletter@internalnote.com`
   - `community@mailer4.zendesk.com` (Zendesk Community — the mailer number rotates, so match on `community@` + `zendesk.com` to catch `mailer2`, `mailer5`, etc.)
   (Extend if new product-update senders appear. These are the same emails that would otherwise sit in the 📋 FYI/Product Updates bucket.)

   **⚠️ Do a DEDICATED sender query here — do not rely on the Step 1 triage scan having surfaced these.** `_00 UNREAD` routinely holds 100+ messages and the general triage pass may not enumerate every one, so a product-update email (often auto-filtered and arriving overnight) can be missed. Run a targeted AppleScript that pulls messages in `_00 UNREAD` from these exact sender addresses within the window, e.g.:
   ```
   tell application "Mail"
       set cutoff to (current date) - (24 * hours)   -- 72h on Mondays
       set hits to (messages of mailbox "_00 UNREAD" of «account» whose ¬
           date received > cutoff and (sender contains "noreply@support.zendesk.com" or sender contains "newsletter@internalnote.com" or (sender contains "community@" and sender contains "zendesk.com")))
   end tell
   ```
   Match on the sender ADDRESS (not display name — these arrive as "Support <noreply@support.zendesk.com>" or "Zendesk Community <community@mailer4.zendesk.com>"). Every hit is a radar candidate regardless of read status or whether triage flagged it. If this query returns rows but the FYI/Product-Updates count in Step 1 was 0, trust THIS query and reconcile the Step 1 count upward.

**⛔ That mail query is the radar's ONLY source. Do NOT call `helpcentre_radar.py` here, and do not read the help centre by any other route.** Removed as a daily source on 14 August 2026, Lexie's decision. The reasoning is spelled out because this is the kind of change that gets quietly reversed by someone trying to be helpful.

**Why it went.** The script windowed and sorted on the API's `created_at`, which is the date the article record was created, in other words when drafting started. That runs up to 11 days ahead of publication and systematically so. Measured on its own 7 to 11 August test window it found 4 announcements against the 9 that actually went live, about 8 of those first publications. **Silent, exit 0, output looked complete.** No other field fixes it: `updated_at` is a bulk system touch (almost every article in the section reads 10 August 22:11) and `edited_at` moves forward on any later revision, so a window on it re-reports old items as new. **This API exposes no true publication date**, so no daily window can be made correct. That is the fault, and it is not fixable by choosing a better field.

It also failed intermittently on SSL certificate verification (`CA cert does not include key usage extension`) in the 8:45 scheduled run on 12 and 13 August, while succeeding every time it was called by hand, including four times on 14 August. **That fault is unexplained and was not the reason for the change.** Recorded here only because it would otherwise have been fixed first, which would have restored an under-reporting source to a green health line. Two earlier explanations for it were wrong and withdrawn: that Python does not trust the corporate certificate chain (it does, verified against both the system store and the Netskope bundle) and that the scheduled run lacks `SSL_CERT_FILE` (it does, but Python succeeds without it).

**Where the help centre lives now**: an ad hoc sweep, prompted by the `_Product announcements checked:_` stamp in each profile (Step 2c part 3). The script is unchanged and still right for that job, because a sweep reads the whole Announcements section and judges relevance directly rather than filtering on a date field that lies.

The email leg carries roughly 18 of 20 announcements, normally within half an hour of publication, so the daily radar loses very little. What it stops doing is claiming a second source it was not really reading.
2. **Read the client interest map**: `Claude | Admin/client-interests.md`. This holds each client's current focus/roadmap themes and framing context.
3. **For each update email**, match its subject/topic against the themes for every client row in that file (five as at 5 August 2026). **Read the rows rather than counting from here**, so a portfolio change does not need this line edited:
   - One update can match **multiple** clients — list all that apply, most-relevant first.
   - Rank relevance per match: 🔥 High (maps to an *active* workstream / named roadmap item) / 📌 Medium (a theme they're evaluating or watching) / ⚪ Low (tangential).
   - **Don't force a match.** If an update matches no client, it just stays in the normal FYI/Product Updates bucket and does not appear in the radar.
4. **For each match, suggest a move**: share with client / read for own prep / note only — and give a one-line "why" using the context from the interest map (so it's ready to action, e.g. "GYG actively scoping the email bot").

   **The Suggested move column is bound by the same no-forced-match rule as the columns beside it.** It may only reference clients already in that row's `Matched client(s)`. Do not use it to propose a sweep across unmatched accounts ("then check X, Y and Z for exposure"), because a client named anywhere in the row reads as flagged regardless of which column it sits in, and step 3 deliberately kept it out of the match.

   **Before naming any account against a product, check whether the profile already answers it.** The channel and product lists in each account profile are the answer, and where they answer it there is no check to raise. Test each candidate against three outcomes:

   | Profile says | Action |
   |---|---|
   | They use it | It is a match, so it belongs in `Matched client(s)`, not as a check |
   | They do not use it, or use the successor | Nothing to raise. Say nothing about that account |
   | Silent, or contradicted by a note elsewhere in the profile | A real check. Name the contradiction and where it came from |

   Set 5 August 2026. The Chat EOL announcement was correctly matched to COT alone, then the Suggested move added "check TIC, GYG and AG for Chat exposure", which reached `DAILY_BRIEF.md` and `TASK_LIST.md`. Two of the three were already answered in their own profiles: TIC is messaging via Flow Builder and GYG is email/webform only with no messaging or phone live. Only AG was genuinely open, and for a specific reason worth stating rather than a blanket sweep — its channel list has no Chat, but a costing note quotes "Live Chat tickets". **A verifiable question with a stated source is worth raising; an unverified list of account names is not.** Same failure family as the named-owner test: well-formed output that reads exactly like the correct version. Kept as a worked example only. TIC and AG have both left the portfolio since, so neither is a live check.

Include this as a section in the dashboard (Step 3), placed right after the Client Activity Channels section:

**The output shape for this section arrives in the scaffold `scaffold_brief.py` writes at Step 3.** Fill its blanks there, including the relevance key. The copy that used to sit here was already stale, which is the exact failure the do-not-restate rule warns about. Removed 7 August 2026, and from 11 August 2026 the shape reaches the brief through the script rather than through a read of `BRIEF_TEMPLATE.md`.

### Step 2: Check All Slack Channels

> **⚠️ Slack auth pre-check (graceful degrade — prevents the run hanging).** The Slack MCP token expires periodically and a headless/scheduled run cannot refresh it. BEFORE reading any channels, do ONE cheap probe: read a single channel (#apac-all, `C01GBKJQ0JV`, limit 1). **Use a channel that is not tied to the portfolio.** This probe used TIC's channel until 5 August 2026, which meant leaving a client channel after a handover would have failed the probe and skipped every other channel, reporting a Slack outage that was not one. `#apac-all` is all-APAC and public, so membership does not move with the book of business. `drax-health` check 1 uses the same channel for the same reason. 
> **Do the probe yourself with `slack_read_channel`, not through the scanner.** It is the one direct channel read this skill keeps, and its whole job is to find out whether Slack works before six subagents are spawned. Six agents each hitting an expired token is six failures to read and recover from instead of one, and it is the most expensive way to learn the same fact.
> **The probe is the only reason `#apac-all` is read at all**, from 12 August 2026. It is no longer summarised, so do not write its one message into the brief and do not treat the probe as a read of that channel. One message, and its content is discarded.
> - **If it succeeds**, proceed with Step 2 as normal.
> - **If it fails with an auth/re-authorisation/token error** (e.g. "requires re-authorization", "isn't authorised", "token expired"), DO NOT retry it for every channel and DO NOT hang. **Do not spawn any scanners.** Skip the entire Slack read (Steps 2, 2a-i, 2b, 2c-Slack-part) immediately. In the dashboard, render the Client Activity Channels table with every client showing status `🟡 Slack unavailable` and "What happened" = "— needs reconnect", and put a callout banner at the top of the dashboard: **"⚠️ Slack section skipped — token expired. Run `/mcp reconnect slack`, then run `/daily-brief --slack-backfill` to fill it in."** Still complete ALL non-Slack sections normally (email, meetings, hours, product radar, profile staleness by date, task list). Then finish and alert as usual. The point: never block the whole brief on Slack.
> - The staleness check (Step 2c part 2, by profile date) does NOT need Slack — always run it.

**Slack-backfill mode** (`--slack-backfill` or "backfill the slack section"): when invoked this way, Slack auth is assumed freshly reconnected. Do ONLY Step 2 (spawn all eight scanners, same one-message batch), Step 2b (history files), the Slack part of 2c, and then update the existing dashboard's Client Activity Channels + Internal Channels + Product Radar + Profile Updates sections in place. Skip email, meetings, hours, and the alert. This is the "come back, reconnect, top up" path.

**Lookback window** — determine how far back to check before reading:
- Normal weekday (Tue–Fri): check the last 24 hours
- **Monday (or the first working day after a weekend/public holiday)**: check back to the previous working day's end — i.e. Friday morning through to now. Don't miss weekend messages and emails.
- If the last summary file is older than expected (e.g. a gap of several days from leave), check back to the date of the most recent summary so nothing is skipped.

Apply this same lookback window to the email check in Step 1 as well.

#### Step 2-i: The scanner does the reading. Spawn all eight channels in one go.

**Every channel in Step 2 and Step 2a-i is read by the `slack-scanner` agent.** Wired 8 August 2026 (phase 4), the same handoff already live on every per-account summary skill. **One direct `slack_read_channel` call remains in the whole skill**: the one-message auth probe on `#apac-all` above. The radar's second read of `#announcements-product` was retired on 11 August 2026, and its replacement was retired in turn on 14 August 2026, so the radar now has no source but email (Step 1d).

**Two reasons, and they are different from each other.** The raw messages stay in the scanner's own context instead of filling this one, and seven channels read at the same time instead of one after another, so the read costs roughly the slowest single channel rather than the sum of all seven. The 7 August run took 39 minutes against a 40 minute watchdog and turn count was the cause, so the second reason is the one that moves the clock.

**Get the channel IDs from the registry, never from memory: read `Claude | Admin/slack-channels.md`.** It holds every client row (name, ID, type, summaries folder) and every internal row. A portfolio change is one row in that file, so a hardcoded list here would go stale the next time an account moves. **Rows under a retired-source heading are not scanned** — the registry says which and why.

**Spawn all eight in a single message, not one at a time.** Seven client channels plus one internal. Sequential calls throw away the whole wall-clock saving, which is the main thing this step is for. Give each scanner:

| What to pass | Value |
|---|---|
| Channel ID | From the registry. Always the ID, never the name |
| Channel name | For labelling |
| Window start and end | The lookback window above, in AEST. **The same window for every channel**, so the six results describe one consistent period |
| Account code | The client code (ZM, GYG, COT, PBE), or `internal` for `#apac-managed-services-team` |

**Three channels need a line of extra context in their prompt**, because the scanner cannot know it:
- `#ext-zip-zd` is **shared with Zip**. The customer reads along, so who said what matters more, and anything Lexie posted there is client-facing. `#cx-zipmoney` is internal Zendesk, where the account team speaks candidly. Both feed ZM's one summaries folder, so keep them clearly apart in the write-up.
- `#zendeskassist-amaysim` is **shared with Amaysim**. The customer reads along, so who said what matters more, and anything Lexie posted there is client-facing. `#cx-amaysim` is internal Zendesk, where the account team speaks candidly. Both feed AMY's one summaries folder, so keep them clearly apart in the write-up.
- `#apac-managed-services-team` is Kevin Chong's channel and the highest-signal internal one. Ask for anything that implies something Lexie should act on or be ready for to be called out rather than buried.

**The thread trap is the scanner's rule now, and it is written into `.claude/agents/slack-scanner.md`. Do not restate the method here.** What stays with this skill is the check on it: the scanner returns `Method notes`, and a zero count is only believable when those notes confirm an unfiltered fetch with thread selection by latest-reply timestamp. On 27 July 2026 a filtered read reported `#cx-cotality` as 0 new messages while Paul Eccarius had answered Richard Winston's direct question to Lexie on 24 July and Richard had replied on the Sunday, both on a 23 July parent. A quiet channel and a failed read look identical in the output, so the coverage block is the only thing that separates them.

#### Step 2-ii: Check each scanner's coverage before trusting its content

Each of the eight returns a `COVERAGE` block. Read all eight before writing anything.

- **`Truncated: yes`, or a window materially narrower than the one requested**, means that channel's summary is not complete. Say so plainly in the brief rather than presenting it as a clean read, and treat it as a degraded source on the Drax health line (Step 2d).
- **A zero count with clean coverage is a genuine quiet period.** A zero count with a truncation note is a failed read. They are not the same finding and must not be written the same way.
- **One channel reading cleanly says nothing about the other five.** Check each block on its own.
- **If a scanner returns nothing at all** (it died, or it stopped without output), do not silently drop that channel. Re-spawn it once. If it fails again, show that client as `🟡 Read failed` in the Client Activity Channels table with "— re-run needed" and put it on the health line. Never write ✅ for a channel that was not read: ✅ means "read, and nothing happened".

Client channels, and where their history is written:

| Client | Channels | Summaries folder (under `Claude \| BoB/`) |
|--------|----------|-------------------------------------------|
| Zip (ZM) | #cx-zipmoney, #ext-zip-zd | `02 CB \| ZipMoney/CB_ZM \| Profile/Slack Summaries/` |
| Guzman Y Gomez (GYG) | #accounts-gyg | `05 CB \| GYG/CB_GYG \| Profile/Slack Summaries/` |
| Cotality (COT) | #cx-cotality | `06 CB \| Cotality/CB_COT \| Profile/Slack Summaries/` |
| Pacific Blue Energy (PBE) | #accounts-pacificblue_energy (C020W9Z7PFB) | `07 CB \| Pacific Blue Energy/CB_PBE \| Profile/Slack Summaries/` |
| Amaysim (AMY) | #cx-amaysim (CN1JKMD8T), #zendeskassist-amaysim (C06UFTFQ6MR) | `08 CB \| Amaysim/CB_AMY \| Profile/Slack Summaries/` |

This table is a convenience for the write step, not a second source of truth. **Where it disagrees with `Claude | Admin/slack-channels.md`, the registry wins.**

**The Iconic came off this table on 5 August 2026**, handed to Clik Rogan with the transfer on 6 August. `#accounts-theiconic` is no longer read, no summary is written, and TIC does not appear in the Client Activity Channels table. The folder and its history stay in place. If TIC activity reaches Lexie another way (an email, a calendar invite, a mention in an internal channel), treat it as another consultant's account: report it once if it names her, and never write it as an action.

**Accent Group came off this table on 14 August 2026**, confirmed as permanently CJ's. `#cx-accentgroup` is no longer read, no summary is written, and AG does not appear in the Client Activity Channels table or the Next Actions table. The folder and its history stay in place. Same rule as TIC for anything that reaches Lexie another way.

**Pacific Blue Energy is new as at 4 August 2026 and has no profile content.** Read it like the others, but do not infer an account position from a single day of channel traffic: there is no profile to check a name or a project against, so attribute things to named people and say when something is unclear. Its history has not been pulled yet, so the first daily-brief read may reference threads with no recorded background. That is expected until `/pbe-summary` has run once over the full channel.

**Amaysim is new as at 8 September 2026 and is a handover in progress.** The profile is a skeleton with no stakeholders, environment or history filled in yet. Same rule as PBE: read the channel, attribute things to named people, say when something is unclear, and do not infer an account position from a single day of traffic. Its history has not been pulled yet, so the first daily-brief read may reference threads with no recorded background. That is expected until `/amaysim-summary` has run once over the full channel and the knowledge transfer session has been held.

For each client, the scanner has already returned the count, the status and the summary blocks. What is left is judgement:
- **Take the message count and the status (✅ no activity / ⚠️ action items / 🔇 FYI only) from the scanner**, unless its coverage block contradicts them (see Step 2-ii).
- If new messages exist, write the scanner's `KEY UPDATES`, `ACTION ITEMS FOR LEXIE`, `WATCH`, `IMPORTANT CONTEXT` and `PEOPLE` blocks into the client's rolling history files (Step 2b). Do NOT also duplicate this write-up inline in the dashboard — the dashboard's Client Activity Channels table carries a one-phrase summary and links to `_LATEST.md` for the full detail. Any action items still flow into Top Priorities (Step 3) and the task list (Step 3b).
- **Urgency is this skill's call, not the scanner's.** It reports what was said and who owns it. Deciding what reaches Top Priorities, and in what order, stays here.

**Every action item must pass the named-owner test in Step 2a-ii before it is written anywhere, and that includes the ones the scanner already sorted.** Do not relay its sort. The scanner splits items into `ACTION ITEMS FOR LEXIE` and `WATCH, OWNER NAMED ELSEWHERE`, and that split is the single thing most worth a second pair of eyes, because a wrongly assigned action reads exactly like a correct one. For each item it called an action, ask the Step 2a-ii question again: who was named in the channel as owning the next step? The gate applies to the rolling files, Top Priorities and the task list alike.

#### Step 2a-ii: The named-owner test — who was named, not what it affects

**Apply this to every action item the brief generates, from any source: a client channel, an internal channel, an email, or a meeting note. It is a gate, not a preference. An item that fails it is recorded as a watch item, never as an action.**

**The test, in one question.** Who is named in the source as owning the next step? Not "which account does this affect", not "who would logically need to be involved", not "who holds the account". Who is *named*.

| Outcome | What to write |
|---|---|
| Lexie, or Assist, is named as owning the next step | An action item, as normal |
| Someone else is named, **and Lexie owes them an ask, a chase or a nudge** | An action item, scoped to the ask only, not to the underlying work |
| Someone else is named and nothing is outstanding from Lexie | A watch item. Name the owner explicitly |
| **Nobody is named** | Ask the second question below before deciding |

**A named group that includes Lexie counts as Lexie being named, but only when every member owes the step separately.** "Everyone needs to nominate a specialisation", "the team needs to record these in Asana", "all consultants" — each person owes their own copy of that step, so these are row 1, not row 4.

**Where the group owes one step collectively, the group does not name her.** "The account team needs to be clear with the customer about the roadmap dates", "we should show them X at the session" — that is one step, done once, by whoever leads it. Find the lead (usually the TAM or the CSM on a customer-facing session) and write it as a watch item naming them, unless Lexie is the lead or is separately named. **Failed 19 August 2026**: Geordie's recap asked the Zip account team to be clear on Real Time Monitoring dates, the brief read "account team includes Lexie" as her being named, and gave her the 14:00 roadmap session to build. Paul led it and was presenting that afternoon. The same profile already recorded "Owner: Paul lead, Lexie support", so the brief contradicted its own source.

**The second question, for when nobody is named: does any other owner exist at all?** This is the distinction the first question cannot make on its own, and without it the rule suppresses real work.

| No name in the source, and… | Verdict |
|---|---|
| A team or consultant **outside Assist** owns the workstream (AI Expert, another consultant, the customer, the account team) | **Watch.** Name them as the owner. A funded owner exists, so nothing is going unowned |
| **No owner exists anywhere**, and the work is inside Assist scope on an account Lexie holds | **Action**, scoped to the reply or the clarifying ask only, never to the delivery. Carry any date stated in the source |

**Why the second row is not a loophole back into the failure this step exists to stop.** The two failed cases both had a funded owner sitting right there in the source: Dan and Adam with the AI Expert team on TIC, Clara's team on GYG. They are the first row. The second row is the opposite situation, in-scope work with nobody on it, where filing a watch item means a client request quietly goes nowhere. **If you find yourself reaching for the second row on anything AI Expert or AI delivery shaped, you have the wrong row**, because those workstreams always have a named owner even when the post does not say so.

**Owning the problem is not the same as owning the next step, and only the next step counts.** A named person can hold a fault while explicitly handing off what happens next: *"the injury trigger is still firing, nobody's picked this up, can someone take a look"* names Kristine and simultaneously says the next step is unowned. So an explicit "nobody has picked this up" in the source **overrides** an owner you would otherwise infer from who the problem belongs to. Read that as no owner existing, then apply the second question. Any action stays scoped to the reply: *"come back to Kristine on the injury trigger"* is legitimate, *"fix the injury trigger"* is not.

**Never resolve a missing name by reasoning about who ought to own the work.** The second question above asks whether an owner exists, which is a fact about the source. It does not ask who would be the sensible owner, which is the inference that produced both failures. Where the answer is watch, write who the brief believes holds it and mark it inferred, so a wrong guess is visible instead of arriving as an instruction.

**An action scoped to a reply is still an action.** "Answer Josh on whether the IVR review can happen by month end" is a legitimate action item. "Review the IVR flows by month end" is not, because nobody agreed to that and the brief does not get to commit Assist hours.

**Never reason from consequence to ownership.** A workstream that affects an account Lexie holds is not a workstream Assist owns. This is the exact chain that has to be refused: *the commitment raises the stakes on a project → whoever holds the account should be in the room → therefore Lexie should arrange it.* Every step is plausible and the conclusion is still wrong.

**AI Expert and AI delivery workstreams are the sharpest case, and three separate things about them are out of Assist's scope.** They have their own project, their own delivery team and their own funded hours.

| What | Rule |
|---|---|
| Their hours | Never Assist's. Never write a parallel AI build as pressure on a client's 28 hours |
| Their actions and scheduling | Never Assist's. Do not generate an action to arrange, attend, confirm or chase a session Assist does not own |
| Their delivery commitments | Context for Assist, never owned by Assist. A commitment landing is a watch item |

The accounts with parallel AI delivery as at 5 August 2026: **GYG** (Gomez, Clara Vaudrion / Aman Thethy / Ryan Worsfold) and any **COT** generative work. TIC had AI Expert Pro with Brandon and Lars, and it went to Clik Rogan with the 6 August transfer, so it is named here only because the worked example below comes from it. Treat a named consultant from one of those teams as the owner, not as a person to coordinate with on Lexie's behalf.

**Two worked examples from 3 August 2026, one each way.**

| Source | Correct handling | Why |
|---|---|---|
| Amanda MacDougal's TIC post: signed AR amendment, 50,000 to 250,000 Automated Resolutions, 60% automation by December 2026, and a mention of an automation planning session being arranged | **Watch.** One line of context so the incoming consultant knows the amendment landed | Lexie's name appears nowhere. The session is Dan and Adam's with the AI Expert team. The brief wrote her an action to confirm the date and get Clik into it, which was wrong |
| Clara Vaudrion's GYG notes: *"work with Lexi on how tickets flow into them"* | **Action.** As normal | Named. The ask is explicit |

**Why this is written as its own step.** It has failed twice with the same root cause and two different symptoms: 31 July, a parallel AI build written as pressure on GYG's 28 hours; 3 August, an invented action on TIC. The first fix was written narrowly about hours, so it did not catch the second. Both were caught only by Lexie reading the brief, which is the reading the brief exists to save. A wrongly assigned action is worse than a missed one, because it spends the 28-hour pool on separately funded work.

#### Step 2a-i: Internal channel (FYI only — no summaries saved)

Also scan this internal (non-client) channel so Lexie stays aware of team news. **Use the same lookback window as the rest of the brief** (see Lookback window above), including the weekend catch-up on Mondays.

**It goes to the scanner in the same batch as the seven client channels (Step 2-i), not as a separate round.** Eight spawns in one message. Splitting it into a second wave halves the concurrency saving for no benefit, since nothing about the internal read depends on the client results. Pass `internal` as the account code.

| Channel | ID | Why |
|---------|----|----|
| #apac-managed-services-team | C0ASJ657ZKN | **Private.** Kevin Chong (Lexie's manager) + leaders post team announcements — highest-signal internal channel for Lexie |

**`#apac-cx` and `#apac-all` came off this table on 12 August 2026, Lexie's call.** Neither summary was worth her reading time, so this is a value decision and not a speed one. One internal channel that always matters beats three where two are noise, and this is the only one carrying the escalation rule below. `#apac-all` still runs the one-message auth probe in Step 2 and nothing else: **the probe is not a read of the channel and its content is discarded.** IDs stay in the registry for a manual look-back. Do not reinstate either as a summary source without Lexie saying so.

- **Private channels are read by ID and that works for the scanner too**, because it uses `slack_read_channel` with the ID exactly as this skill used to. Channel *search* does not find private channels, so never fall back to it. The ID comes from the registry.
- This is **FYI only**: do NOT write summary/history files, do NOT track action items, do NOT flag profiles. Just surface anything noteworthy as a one-liner in the dashboard's Internal Channels section (Step 3).
- The scanner returns the same block shape as for a client channel, so most of what comes back is deliberately unused. Take the headline and anything under `IMPORTANT CONTEXT`, and condense to one line. `quiet` is a complete answer.
- **This being Lexie's manager's channel is the point of keeping it.** If a post here implies something Lexie should act on or be ready for (scope changes, process changes, a request to be looped in), call it out clearly rather than burying it as FYI — but still don't create tracking files. **The named-owner test (Step 2a-ii) still applies.** A team-wide announcement with no name attached is something to be ready for, not an action item; promote it as an actionable only where Lexie or the whole team is named as owing something.
- If nothing noteworthy, a single "quiet" line is fine.

#### Step 2b: Update per-client history files

Each client folder keeps TWO rolling files (do NOT create dated per-day files anymore):

- **`_LATEST.md`** — scannable history, newest entry first. Full detail for entries within the **last 14 days**; older entries compressed to a one-line concise form (date + message count + 2-4 highlights + any action items).
- **`_ARCHIVE.md`** — every entry in FULL detail, newest first, kept forever. This is the deep-dive record; nothing is ever deleted here.

**When a client has new activity today:**
1. Prepend a full-detail entry (date heading, message count, **Coverage line**, Key Updates, Action Items for Lexie, Watch/Owner Named Elsewhere, Important Context, People) to the TOP of both `_LATEST.md` and `_ARCHIVE.md`.
2. In `_LATEST.md` only, scan existing entries: any entry older than 14 days from today gets compressed to its concise one-line form (keep date, count, highlights, action items; drop Important Context and People — those remain in `_ARCHIVE.md`).
3. Update the `*Last updated: [date]*` footer in `_LATEST.md`.

**Carry the scanner's coverage into the saved entry, on its own line.** Checking a coverage block in the moment is not enough: once the summary is on disk, a complete read and a truncated one look identical, and the entry is what a future session reads. Same rule and same line format as every per-account summary skill:

```markdown
**Coverage**: [N] pages, [N] threads opened, [N] skipped as stale | Truncated: [no / yes + why] | Method: [the scanner's Method notes, or "clean read"]
```

**Zip's entry stays one entry covering two channels.** `#cx-zipmoney` and `#ext-zip-zd` return two separate scanner results into one summaries folder. Combine them into a single entry for the shared window and keep clearly which channel said what, because the shared channel is read by the customer and the internal one is not. If one channel is quiet and the other is not, still write the entry and say the quiet one was quiet, so a quiet channel and an unread one are never confused.

**When a client has NO new activity today:** leave both files untouched (do not add "no activity" entries — they add noise). The dashboard table still shows ✅ for the day. **A failed read is not no activity**, so never take this path for a channel whose scanner truncated or died. Those show 🟡 (Step 2-ii) and nothing is written.

If either file doesn't exist yet for a client, create it.

#### Step 2c: Profile-Worthy Flags & Staleness Check

The account profile (`[code]-account-profile.md`) is the curated source of truth and is only updated deliberately (via `/process-wip` or by hand). The daily brief does **not** write to it — but it flags when it probably should be updated. Three checks per client:

**1. Profile-worthy Slack activity** — reading each scanner's returned blocks (Step 2), watch for items that belong in the profile, not just the rolling history. The scanner does not make this call, so it will not be labelled: look for it in `KEY UPDATES` and `IMPORTANT CONTEXT`.
- A decision made or reversed
- A project status change (started / paused / completed / blocked)
- A new risk or a risk resolved
- A new stakeholder, or a change in who owns something
- A date/timeline shift on a tracked project

If any appear, note them for the dashboard flag. Do NOT edit the profile — just surface it.

**2. Staleness** — for each client, read the `_Last major profile update: [date]_` line at the bottom of their profile. If that date is more than **7 days** before today, flag it as stale.

**Read that line. Never infer the date from anything else.** If a profile has no such line, say so (`⚠️ [Client] — no profile update marker, staleness cannot be checked`) rather than guessing from a heading, a Recent Activity entry or the file's modified time. Two live faults on 4 August 2026: PBE had no marker at all, and ZM's marker said 29 July while a later `_Updated 30 July_` stamp sat above it. Both were fixed at source, and `python3 .claude/scripts/check_profile_dates.py` (check 8 of `drax-health`) now catches recurrences. The 29 July brief reported TIC as 27 July when the footer said 23 July, which is the symptom of inferring instead of reading.

- **Respect parked/reassigned/handed-over accounts (don't nag).** Some accounts are deliberately quiet — reassigned during Lexie's June leave and being picked back up in sequence, or handed to another consultant (see memory [[portfolio-state-mid-2026]] and the "Portfolio context" section of CLAUDE.md). For a parked or handed-over account (**EH to Steven Levy** from 23 July, **TIC to Clik Rogan** from 6 August, **AG to CJ** confirmed 14 August), do NOT flag staleness as an action — instead show it as `⏸️ Parked — [reason]` / `⏸️ Handed to [name]` so it reads as expected, not neglected. Only flag genuine staleness for accounts Lexie actively owns right now. If the portfolio state has moved on since this was written, treat the CLAUDE.md / memory portfolio context as the source of truth for which accounts are active vs parked.

**3. Product announcements not checked lately** — read the `_Product announcements checked: [date]_` line at the bottom of each profile. **If the oldest of those dates is more than 14 days before today, raise ONE row**, not one per account, because a sweep covers every account at once.

The row names the accounts and the date, e.g. `Announcements not checked against GYG, ZM, COT, PBE or AMY since 31 July (14 days)`, with the suggested action `Ask Drax to sweep the help centre and update the profiles`.

**The brief does not call the help centre to produce this row.** It reads a date in a file, nothing more. This is the whole reason the check is safe to run daily: the source that failed intermittently in the 8:45 run is never touched, and the sweep itself only ever happens interactively, which has never failed. See the ⛔ note in Step 1d.

**14 days, not 7.** Set 14 August 2026 with Lexie. Four accounts on a 7 day clock means the row is up most of the week for a backstop that catches roughly one item a fortnight, and a line that is always there becomes wallpaper and then gets ignored on the day it matters. Monthly was rejected in the same conversation as too long a gap before "wait, what applies to this client?".

- **Same parked/handed-over rule as part 2.** Only accounts Lexie actively owns count towards the oldest date. A handed-over profile's stamp is not her problem and must not pull the row forward.
- **`never` is a valid value and means the row is due now.** The active profiles were stamped `never` when this was built on 14 August 2026, because no sweep had run and back-dating one would have been a guess presented as a fact. So the row appears from the first run and stays until the first sweep.
- **If a profile has no stamp at all**, say so (`⚠️ [Client] — no announcements-checked marker`) rather than treating it as never checked or as checked today. That is a different state from `never`: `never` was written deliberately, a missing line means the footer was edited badly or the account is new. Same rule as part 2: read the line, never infer.
- **What the sweep does when Lexie says go**: run `python3 .claude/scripts/helpcentre_radar.py --hours 400` (or wider, to cover the gap since the oldest stamp), match against each profile's own channel and product lists using the profile-first test in Step 1d, write what is relevant into the profiles affected, and stamp **all** active profiles with today's date, including the ones where nothing applied. Stamping a profile that had no relevant announcement is the point: it records that it was checked and stops it being swept again.

Collect all three into a single list for the dashboard section below. If a client has none of them, they don't appear in the flag section.

### Step 2e: Get the open tasks from the script and pick the top task per area

**This step writes nothing. It runs one script and chooses six rows.** Rewired 8 August 2026 (phase 3 of retiring `TASK_LIST.md`), and again 11 August 2026 when `--scan-open` replaced reading the profiles.

**What changed and why it is simpler now.** The brief used to regenerate `TASK_LIST.md` from the profiles every morning, which destroyed any tick Lexie made during the day, which is why `TASK_OVERRIDES.md` existed to put them back. The whole harvest-and-honour machinery served that one problem. **Ticks now live where the task lives, so the problem is gone**: nothing overwrites them, so nothing needs to protect them. What used to be four moving parts (scan, record, suppress, round trip) is now one read.

Run this BEFORE writing the dashboard, because the Next Actions section depends on it.

**Part 1 — get the open rows from the script. Do not read the source files.** Wired 11 August 2026.

```
python3 .claude/scripts/harvest_tasks.py --scan-open --verbose
```

**This replaces reading the profiles.** The script reads every live source itself and returns only the open `- [ ]` rows, each with its source, line number, date and a `👀 watch` flag. On 11 August that was **416,766 characters read down to 16,618** — reading the files directly costs 25× more for the same 134 rows. `--verbose` is required: the plain run returns counts only (703 chars) and counts cannot be chosen between.

**Two things the script gives you that a manual read did not**: a `Read` vs `Used` figure per source, which is how Part 4's honest note is written without hand-counting, and a `👀 watch` flag computed from the row text rather than re-derived every morning.

**A non-zero exit is a 🔴 on the Drax health line, naming the file.** So is any source showing a `Verdict` other than clean. **The failure mode here is silence, not an error**: a reworded `## 11. Next Actions & Follow-ups` heading returns zero rows for that account, and zero rows renders as `⏸️ Nothing pressing`, which is indistinguishable from a genuinely quiet account. **From 14 August 2026 no source may come back `⚪`.** Accent Group was the only one that legitimately could, and it left the table when the account was confirmed as CJ's, so a `⚪` now means the parse broke rather than that the account is quiet — check the profile heading before writing the row.

**The one case where you still open the source file.** Verbose truncates each row at ~157 characters, so a blocker or an ownership note in a long row's body can be cut mid-sentence. Where the truncated text is not enough to apply the selection rules below — particularly the `Watch:` test and the named-owner test, both of which turn on the body rather than the date — **read that one row from its file at the line number the script gives you.** One targeted read, not the whole profile. If several rows on one account need it, read that account's Section 11 and note it in Part 4.

**The sources, for reference. The script reads these; this step does not.**

| Source | Holds | Section |
|---|---|---|
| The five active account profiles | Client work | `## 11. Next Actions & Follow-ups` |
| Each open EAC engagement profile | Expert Access work. **Not an account**, and never counted as a fifth | `## 10. Open Actions` |
| `Claude \| Admin/ADMIN_TASKS.md` | Lexie's own work: Drax builds, deliverable process, internal asks | Whole file |
| `Claude \| Admin/Admin \| Internal Meetings/INT_Kevin Profile.md` | Manager-visible, and anything owed to or from Kevin | `## Open Threads & Commitments` |
| `Claude \| Admin/DELIVERABLES.md` | The six measured deliverables | **Not in the script's scan, deliberately.** Read-only here, **Steps 2f and 2g own these**, and no row in this step may surface one |

**Only `- [ ]` items are candidates.** A `- [x]` is done and a `- [-]` is cancelled, both are history, and neither is ever re-raised. **`- [-]` is honoured on sight**: never ask Lexie to confirm a cancellation, never hold one open because the task looks important, never chase a reason. Set 30 July 2026 after five cancellations were wrongly held back for confirmation.

**Do not write to any of them.** The profiles stay curated and hand-updated, and that rule has not changed. `ADMIN_TASKS.md` is Lexie's to edit. If a task looks stale or wrongly worded, say so in Profile Updates Suggested and leave it alone.

**Part 2 — the completions record still matters, and it is not this step's job.** Completed work feeds the Monday wins append (Step 3c) and from there the Value Playbacks. Step 3c reads the ticks directly from the same sources, filtered to last week. **So a tick is recorded by Lexie once and read by whoever needs it**, rather than being copied into a table on the way past.

`TASK_OVERRIDES.md` was **retired to `Claude | Admin/.backups/` on 14 August 2026** and no longer exists at its old path. Its 116 completed and dropped rows, plus 19 closed rows from its Manual additions table, are in `Claude | Admin/COMPLETED.md` under the `## Pre-8 August 2026` heading. Its live rows had already been migrated on 8 August, the 39 self-added ones to `ADMIN_TASKS.md` and the client ones to the profiles. **The archive is not a task source**: Step 3c reads it only through `--archived-since`, and only for rows swept within the last week.

**Part 3 — pick the top task per area** for the dashboard. Seven fixed rows: the five active accounts, then Admin / Internal, then Manager-visible. Employment Hero is Steven's, The Iconic is Clik Rogan's from 6 August 2026 and Accent Group is CJ's from 14 August 2026, so none of the three appears.

**Plus one row per open EAC engagement, last in the table**, added 17 August 2026 with TNG Digital. It is conditional rather than fixed: an Expert Access engagement is finite, so the row goes when the engagement closes. **An EAC row is not an account row.** Four accounts means four Assist Core accounts, and the selection rules below that name GYG, ZM, COT and PBE do not extend to it. Use the EAC rules underneath instead.

**Every Area cell is a link to the file its task is ticked in, and all seven arrive already written in the scaffold.** Fill the task and the When cell, and leave the Area cell alone. Never compose one of these paths by hand: the workspace paths carry spaces and pipes, and the only form that resolves is angle brackets plus a backslash before each pipe. From 11 August 2026 that is the script's job rather than a paste out of `BRIEF_TEMPLATE.md`'s reference table, which is where the links are still maintained. Chosen 8 August 2026 over links in the footer line, because when an account leaves the portfolio its row is deleted and the link goes with it. **Link to the profile, never to a section anchor or a line number** — an anchor does not resolve across previewers and a line number goes stale on the next edit.

**Account rows** (GYG, ZM, COT, PBE, AMY) — from that account's block in the script output, apply, first match wins:
1. Overdue: a `Due:` date in the past, hardest first
2. Due today or this week, or carrying an explicit blocker (someone is waiting, a deadline is named in the text)
3. A 🔴 item with no date. **The marker means Lexie or a session judged it urgent**, so it beats an undated ordinary item
4. Otherwise `⏸️ Nothing pressing`

**EAC rows** — same first-match order, with two differences that come from the offering rather than the file. Added 17 August 2026.

1. **Anything that gates the next session beats anything that does not.** An EAC is a fixed set of sessions with nothing after them, so an unsent scheduling reply or an unconfirmed contact stops the engagement in a way an ordinary task does not
2. **An undated row is normal here, not a gap.** The engagement is days old and its actions are sequential rather than scheduled, so do not read "no date" as "not pressing" the way you would on an account with a WIP cadence

Everything else holds: the ownership test, the `Watch:` rule, and one row only. **Never write an EAC row as pressure on a 28-hour cap**, because EAC hours sit against their own purchase. Full delivery rules are in `Claude | EAC/eac.md`.

**Sections are long** (GYG and COT run to nearly 40 open items each) and they are roughly newest-first, not priority-ordered. **So read every row in the account's block rather than taking the first plausible one.** The top item is where the last session's actions landed, which is not the same as what matters today. The script preserves source order, so the first row it lists is the newest, not the most important.

**Owner is not the filter, but it changes the wording.** Many items name someone else as owner while the asking or nudging is Lexie's, and those are legitimate rows. **Apply the named-owner test from Step 2a-ii**, not a second, looser version of it, and then this:

| Eligible for a row | Not eligible |
|---|---|
| Lexie does the work | Pure awareness, with nothing for her to do |
| Someone else does the work but **Lexie owes the ask, the chase or the nudge** | Owned by another consultant, the account team, or the customer, with no ask outstanding |
| Waiting on a named person and it would hurt if they went quiet | An FYI kept "so we know about it" |

**Asking or nudging counts as a next action.** "Confirm who is building the help centre reporting" and "nudge Kevin about the demo slot" both qualify, because the asking is hers even though the work is not. An item where Lexie has no next action at all belongs in 👀 Watch, not here.

**A row beginning `Watch:` is never a top-priority row, whatever its date says.** Some profiles carry watch items as tickable checkboxes with owners and due dates, which makes an overdue watch row look exactly like an overdue task. **Read the body before trusting the date**: several say "Not Lexie's to chase" in as many words, and a date on a watch row is when the *other* person's thing is expected, not when Lexie owes anything.

**The script flags these with `👀 watch`, and that flag is a prompt to check, not the answer.** It is computed from the row text, so it catches the rows that announce themselves and will miss a watch item worded as a task. Two consequences: a flagged row is excluded from top-priority selection without further reading, but an *unflagged* row still has to pass the ownership test on its own merits. Where the truncated text does not settle it, read that row from its line number.

This one needs stating because the filter used to sit somewhere else. The rebuild applied the ownership test on the way into `TASK_LIST.md`, so a watch row was excluded once and never seen again. Reading the profile directly means the test now runs every morning against a row that reads as urgent. **The failure it prevents is specific**: on 8 August 2026, ZM's Section 11 held eight `Watch:` checkboxes, three of them past their date, and the oldest would have been picked as ZM's top priority. It is explicitly Shaun's.

Where the watch row genuinely has become Lexie's (nothing has landed and the date has passed on an account that cannot afford the silence), the row to write is the ask, not the watch: "ask Paul at the WIP whether the specialist sessions were booked". **Same item, and only one of those two framings has something she can do today.**

**`Hold:` is the second prefix and it is not the same thing.** Added 18 August 2026. A watch is owed by someone else and the reframing turns it into an ask Lexie owns. A hold is **parked**, so there is no ask to reframe and no chase to write: nobody owes it today, including Lexie. The script flags these `⏸ hold`.

| Prefix | Means | What the brief does with it |
|---|---|---|
| `Watch:` | Someone else owes it | Excluded from top priority. Where the date has passed and the silence matters, write the ask, not the watch |
| `Hold:` | Parked, nobody's action today | Excluded from top priority **and** from Next Actions entirely. Never reframed into an ask, because reframing a parked item is how it gets un-parked by accident |

**A `Hold:` row carries `Review:` rather than `Due:`, and the two are not interchangeable.** A parked item has no deadline, so writing `Due:` on it would be a small lie that later reads as a missed date. `parse_due()` treats `Review:` as an alias, so the staleness check still works. **The script names any `Hold:` row with no review date every run**, because a hold with no date never resurfaces and is therefore just a hidden task. That is the exact failure the watch rows had, where three had gone past their date on 18 August 2026 and none had been raised.

**The default review date is the first Friday of the month, and only where the hold has no better anchor.** Set by Lexie on 19 August 2026, replacing the original default of "the next monthly reprioritisation". That original wording had no date behind it: on 18 August the GYG calendar held no monthly account meeting at all between then and 5 October, only fortnightly WIPs and the RS Account Review, so a default pointing at a meeting that may not exist is a hold that never resurfaces. **The monthly account meeting is the CSM's to book, not Lexie's, which is exactly why the default cannot depend on one.** The first Friday is deliberate rather than arbitrary: it is already the day the health notes are due, so the holds get reviewed in a sitting that was happening anyway. **A real anchor still beats the default every time.** Where the hold is waiting on a named person or a booked session, use that date and say which session it is in brackets, because "2026-09-08 (the GE WIP with Sally)" tells you why the date was chosen and "first Friday" does not.

**Where a hold's review date has passed, the row to write is the decision, not the work**: "decide whether the thank-you agent scope is still wanted, parked since 18 August" rather than "scope the thank-you agent". The point of a review date is to force a choice between resuming and cancelling, and it is usually a cancellation.

The failure this prevents, from GYG on 18 August 2026: four rows sat under a heading reading **IMMEDIATE (This Week)**, one of them parked since 30 July and one whose due field was the question "unclear if not visible OR not mandatory". They surfaced as immediate actions every morning. Two were cancelled outright once looked at, which is the usual outcome and the reason a parked row must not keep presenting as work.

This table came from `TASK_LIST.md`'s rebuild rules, where it was added on 30 July 2026 after the list grew to 117 open items, some of them nobody's business but another consultant's. Lexie's words: *"Anything that is an awareness piece and is owned by someone else should already be in the profile or WIP notes but not carried over here. Otherwise I'll get this massive list to go through and some aren't even mine."* The list is gone, the filter still applies, because a top-priority row that turns out to be someone else's work costs her the same read.

**Internal rows** — two rows, two sources, and they are split on purpose because the two kinds of internal task have very different costs when they slip. An unrecorded self-owned build costs nothing this week; an unanswered request from Kevin is visible to him immediately. Collapsed into one row they compete, and the low-stakes item wins whenever it happens to carry a date.

- **Manager-visible** = `INT_Kevin Profile.md`, `## Open Threads & Commitments`. Anything owed to or from Kevin, plus items naming Steven, Nick, Teresa or Cinoj where Lexie owes the nudge. **Rows beginning `Kevin to ...` are his, not hers**: they qualify only where Lexie owes the chase and it has gone quiet
- **Admin / Internal** = `ADMIN_TASKS.md`. Drax and tooling work, deliverable process, self-owned commitments, training

Selection order for each of the two internal rows, first match wins:
1. Overdue, hardest date first
2. **A named commitment to another person over a self-owned build.** This rule matters most. Left to dates alone, "present how the hours slide was built" and "follow up with Nick on the reusable-asset gap" never surface, because neither carries a date, and they lose to any dated admin chore. Both are commitments Lexie made to a person, which is what actually costs her when it slips
3. Due this week
4. Otherwise `⏸️ Nothing pressing`

Put an item in one row only. If a task is both overdue and owed to Kevin, it belongs in Manager-visible.

**Do not manufacture a task to fill a row.** `⏸️ Nothing pressing` is a true and useful answer that takes a second to read. A row invented to look busy is the wallpaper problem, and it trains Lexie to skip the section.

Show the task in a phrase, not the full wording from the source.

**Not covered by this step**: the measured deliverables (health notes, Value Playbacks, hours consumption, Asana upkeep, AI training, QPR prep). They live in `DELIVERABLES.md`, Steps 2f and 2g raise them on their own timing, and **a row here must never surface one**. The reason is specific: a deliverable ticked outside the ledger suppresses the reminder while the ledger cell stays empty, and both halves of that are invisible. Same fault that was fixed on 4 August 2026 when `TASK_LIST.md` offered a tick that silently did nothing.

**Part 4 — one honest note in the brief.** Say which sources were read and how many open items were found, e.g. `Read 4 profiles + ADMIN_TASKS + Kevin's threads: 134 open`. One line, no working. **Take the count from the script's TOTAL line, do not re-count.** If a source could not be read, name it: **an unreadable source is not an empty one**, and a missing file must never come out as `⏸️ Nothing pressing`. Also name it here if any row had to be opened from its file because the truncated text was not enough.

### Step 2f: Health notes due check (silent most of the month)

The measured deliverables in CLAUDE.md come from a cadence rather than from a conversation, so no profile and no task source raises them. Nothing else in Drax will ever raise them. This step covers the first one, **account health notes**, which is also the most-missed deliverable across Global Assist (19% of accounts had none in May 2026).

**Read `Claude | Admin/DELIVERABLES.md`**, the Account health notes table. A month is done when its row has dates in it. The ledger is the only reliable signal, because health notes are submitted into the Account Management Spreadsheet, which is not on this filesystem. A draft sitting in `Health Notes/` proves a draft exists, not that anything was submitted, so **never infer completion from a file**.

**Due date**: the first Friday after month end. Work it out from today's date rather than reading it from a list, so it does not need maintaining.

**The window is fixed and short.** A note describing July cannot be written before July ends, so the whole window is month-end to the first Friday, about five working days. Do not warn earlier than that: asking Lexie to summarise a month that still has a week to run produces a note she has to rewrite.

Raise a line only on these days, and stay silent otherwise:

| When | Line |
|---|---|
| The Monday of the due week | ⏰ **Start this week** — [Month] health notes, due Friday [date] |
| Two days before due | ⚠️ **Due Friday** — [Month] health notes |
| The due day | 🔴 **Due today** — [Month] health notes |
| Any day after, until ticked | 🔴 **Overdue by [N] days** — [Month] health notes |

Place it directly under the Drax health line at the top of the dashboard, as a blockquote. It goes at the top because it is a deadline, not a task, and because the section it would otherwise compete with (Next Actions) is about today rather than the month.

**Name which accounts are the actual work.** Read the `**Assist Health:**` line at the top of each active account profile. Accounts that are not green need a full risk and mitigation section, so they are the real effort. Write the line so that is obvious, e.g. "Zip is 🔴 red so it needs a full risk and mitigation section; GYG and COT are 🟢 green". Link both `Health Notes/[quarter].md` (last month's entries, which the new note is written against) and `DELIVERABLES.md` (where it gets ticked).

**Read the account list from the `DELIVERABLES.md` columns, not from a list in this file.** The table's columns are the definitive set for the month, which is what makes an account joining or leaving a one-file change. Pacific Blue Energy joins from the August 2026 row, so it does not appear in July's line.

If any account profile has no `**Assist Health:**` line, say `rating not recorded` for that account rather than assuming green. An unrecorded rating is unknown, and treating it as green is how a red account gets no risk section.

**Do not raise the remaining four deliverables yet** (hours consumption, Asana upkeep, AI training, QPR). `DELIVERABLES.md` has tables for them so the ledger is complete, but only health notes (Step 2f) and the monthly pack behind the Value Playback (Step 2g) are wired into the brief. Adding the rest without agreeing each one's trigger would put four more lines in the brief every morning, which is the wallpaper problem.

### Step 2g: Monthly pack check (one line for the whole portfolio, usually silent)

**Read `Claude | Admin/DELIVERABLES.md`**, the Monthly pack tracker. A month is done for an account when its cell holds a date.

**Monthly is the cadence to work to.** Lexie's decision, 28 July 2026: the monthly pack is the deliverable, the quarterly Value Playback is assembled from three of them, and the half-year figure is a counter that needs no separate work. So **this step tracks months, not quarters**, and it never raises a half-year item.

Two cadence figures exist in the documents and neither is the one to reason from. `Assist Value Playback.pdf` says quarterly (the standard the playback is judged against) and the global scorecard says 2x annually (a compliance floor set low because 44% of the book had none). **Never reason from 2x annually**; it under-calls the work by half. Monthly packs satisfy both.

**Get the driver the right way round.** Two things are easy to merge and must not be:

| Thing | Owner | Drives this step? |
|---|---|---|
| A pack exists for the month, per account | Lexie. Measured on her | **Yes.** The month, from the tracker |
| It is presented in a CSM review | The CSM | No. A booked review only pulls the date forward |

Gating on a booked review means an account with nothing scheduled never gets raised, which is exactly how 44% of the global book ended up with none recorded. **As at 5 August 2026 no remaining account has a monthly CSM review booked**, TIC's being the only one and it went with the handover, so every account is now in the at-risk group and securing a slot with each CSM is live work.

**Read the accounts from the tracker's columns rather than from a list here**, same as Step 2f. Pacific Blue Energy joins from the August 2026 row.

**Due date**: whichever is earlier, the account's monthly review date or the **first Friday after month end**. That is the same day health notes are due (Step 2f) and draws on the same month's material, so the two get written together. When both steps fire, they go in the same blockquote and read as one piece of work, not two.

| When | Fires |
|---|---|
| Before month end | Silent. A pack describing the month cannot be written before it finishes |
| Month end to the due Friday | Daily |
| Past due with a cell still empty | Daily, escalated |

**Write it as ONE line for the whole portfolio, never one per account.** Name the accounts, and put the action on the nearest deadline only:

`📊 **[Month] packs**: [N] outstanding — [CODE, CODE, ...]. Due [date]. [Single next action, e.g. "ZM has no CSM review booked and renewal is ~end-Sept, so ask Paul for a slot."] · [DELIVERABLES.md](<./DELIVERABLES.md>)`

Escalate the icon: 📊 in the due window, ⚠️ on the due day, 🔴 overdue with a day count.

**Say what the blocker actually is.** Where an account has no monthly review booked, the next action is asking the CSM for a slot, not building a deck for nobody. Drax must say which of the two it is.

**NEVER auto-create a pack, a slide or a deck.** Lexie's standing instruction, 28 July 2026: *"I don't want you to auto create that. I need to review first like we did with TIC."* This step raises that a pack is due and stops there. Generating one happens only when explicitly asked, and follows the TIC pattern: pptx via python-pptx, **rendered to PNG for review first**, finalised only after Lexie has seen it. See memory `playback-slide-format`.

**Rules that keep this honest:**
- **Never infer a review date from the calendar.** TIC's review is `Iconic (CX) x Zendesk | Monthly Success Review`, not "QBR". The ledger is the source.
- **Use the calendar as a cross-check only.** If a review-shaped event (`review`, `QBR`, `business review`, `success review`) falls inside 21 days for an account the ledger shows as having none booked, append: `📅 [CODE] has a [name] on [date] not in the ledger — is that the slot?` Never rewrite the ledger; the brief does not maintain `DELIVERABLES.md`.
- **A WIP is not a CSM review.** GYG has a fortnightly WIP and no review series. Do not count a WIP as the slot.
- **A handed-over account stops counting from the month after it moves, not the month it moves in.** TIC moved to Clik on 6 August 2026 and the August, September and quarterly cells are his. **The July pack is still Lexie's and still due**, because she held the account for the whole month it covers. Same rule for the July health note. If the ledger still lists a handed-over account for a month after the transfer, raise the ledger rather than guessing.
- **An empty cell means not done, not unknown.** Silence is never evidence of delivery.
- **Quarter boundaries are an open question.** The July 2026 APAC deck is titled "FY2027 Mid-Year" and refers to Q2, which suggests a February-to-January financial year. Unverified. Do not assert a quarter boundary in the brief; the monthly tracker does not depend on it.

Place the line in the same blockquote area as the health-note line, underneath it. On most days this step is silent and no blockquote appears at all.

### Step 2d: Drax health line (always shown)

Before writing the dashboard, run a quick health pass and produce a ONE-LINE (green) or short (amber/red) banner for the top of the brief. This is a light version of the `drax-health` skill — the point is positive confirmation every morning, since the failure it guards against (expired Slack token) was silent. Check:
- **MCP auth**: is `slack` connected? (The Step 2 auth probe already answered this — if it succeeded, slack is healthy; if Step 2 was skipped on auth, that's a 🔴.) Is `google-calendar` connected? (You read it in Step 1b/1c.)
- **Slack token expiry**: read the recorded expiry in the `drax-health` skill; 🟡 if within 30 days, 🔴 if past.
- **This run**: did email, calendar, and Slack all return data, or did any section degrade?
- **All eight scanners**: did each one return, and did each coverage block come back clean? **A truncated read, or a scanner that had to be re-spawned, is a degraded source and belongs on this line** (🟡, naming the channel). A healthy token with a channel that never got read still leaves a hole in the brief, and the whole reason this line exists is that a silent hole looks exactly like a quiet day.

Render:
- All good → `🩺 Drax health: 🟢 Healthy.` Four words, nothing appended.
- Any issue → `🩺 Drax health: 🟡/🔴 [severity]` then one bullet per issue with the exact fix (e.g. Slack skipped → `/mcp reconnect slack` then `/daily-brief --slack-backfill`; token near expiry → recreate at the gateway).

ALWAYS show the line, even when green — a missing banner is itself a signal that something didn't run.

**Green is one line and nothing else: `🩺 Drax health: 🟢 Healthy.`** Trimmed 7 August 2026 at Lexie's ask. Her reasoning: she needs to know whether it is healthy, and if it is not, the brief will usually fail to run at all, which is when troubleshooting starts. So the line's job is a heartbeat, not a report.

**One count still rides on this line, and it must still be computed.** The named-owner count (Step 2a-ii, verified at self-check 10). It exists because an instruction with no number attached silently degraded, and that is still true.

**It was three counts until 8 August 2026.** The other two, the harvest count and the manual-additions round trip, were both checks on `TASK_LIST.md`: one guarded the path into `TASK_OVERRIDES.md`, the other the path back out. Phase 3 removed the rebuild, so there is no copy to lose a row and no round trip to check. **Do not reinstate either.** They would now run against files nothing writes, and both would report failures that are not real.

**What is unchanged is where the count is printed. From 7 August 2026 it appears only when it disagrees.**

| Situation | What goes on the line |
|---|---|
| The count agrees | `🩺 Drax health: 🟢 Healthy.` and nothing more. The count is not shown |
| It disagrees | 🟡 or 🔴, then one bullet naming its two numbers and the specific items |
| A source degraded (Slack skipped, calendar unauthed, token past expiry, a task source unreadable) | 🔴, then one bullet per issue with the exact fix command |

**Do not read this as permission to skip the check.** A run that prints 🟢 without having done it is asserting something it never verified, and the whole point of the count is that its failure mode was silence. Compute it, then print the heartbeat. If you cannot, that is an amber and it says so.

**An unreadable task source is a 🔴 on this line, naming the file.** Step 2e's script reads six sources and a missing one comes out as `⏸️ Nothing pressing`, which is indistinguishable from a genuinely quiet account. Same reasoning as the scanner coverage rule above: a silent hole looks exactly like a quiet day. **From 11 August 2026 there are two triggers**: a non-zero exit from `harvest_tasks.py --scan-open`, and any account returning `⚪` (zero open rows). From 14 August 2026 no source may legitimately be `⚪`, since Accent Group was the only one and it is now permanently CJ's.

**Also do not restore the counts because they look like they are missing.** The reasoning that put them there ("a check that only appears on failure looks identical to a check that never ran") is real, and Lexie has weighed it against reading them every morning for a fortnight and chosen the heartbeat. The answer to the invisible-check problem is `verify_brief.py` exiting non-zero, not a line of numbers in her dashboard.

### Step 3: Create Dashboard
Write a dashboard file to: `Claude | Admin/DAILY_BRIEF.md`

**Always write the file. An existing same-day file is never evidence the work is done.** `DAILY_BRIEF.md` is overwritten every run, so finding one already dated today means only that the brief ran earlier — it says nothing about whether that file is correct, and a re-run is usually happening precisely *because* it was not. Do not inspect the existing file, judge it complete, and exit reporting success: that is a silent no-op, and it happened on 29 July 2026 when a re-run left a file with three missing sections in place and reported "full dashboard, all sections". Regenerate the content and overwrite, every time. The same rule applies to `Email-Triage.md`. **Those two files are now the only things this skill writes**, plus the Wins file on Mondays.

The one exception is `--slack-backfill` mode, which updates named sections of the existing dashboard in place by design.

**A script lays out the empty shape. Run it, then fill the blanks. Do not read `BRIEF_TEMPLATE.md`.**

```bash
python3 .claude/scripts/scaffold_brief.py [--hours expanded] [--health-note] [--packs]
```

That writes `DAILY_BRIEF.md` already in the right shape: correct headings in the correct order, one of the two Hours forms, the 🏆 Wins section in or out by weekday, and every link pasted and verified. **Your job is to fill the `[bracketed]` blanks in that file and change nothing else.** Then edit the file in place, blank by blank.

**Three of the blanks are already filled, and they are not yours to touch**: the title date, the `**Last updated**` time and the footer's `Generated` stamp. The script reads them off the system clock, including the timezone label. **Do not retype any of them, and do not adjust one to the time you think it is.** On 17 August 2026 the brief stamped itself 9:24am when it had been written at 9:08 and finished by 9:14, because the time was a blank like any other and got filled from a sense of the moment rather than from the clock. A timestamp exists to answer whether the brief on screen is today's, so one that cannot be trusted is worse than none.

**Three flags, and each one is a decision you have already made by this point.** Getting one wrong writes the wrong shape, so pass them deliberately rather than by habit:

| Flag | Pass it when | Decided at |
|---|---|---|
| `--hours expanded` | A trigger fired, so Hours needs the table rather than the one-liner | Step 1b-ii |
| `--health-note` | The ⏰ health-notes blockquote is due (due week, or overdue) | Step 2f |
| `--packs` | The 📊 monthly-packs blockquote is due (month end to the first Friday) | Step 2g |

Monday is read from the real date, so the 🏆 Wins section needs no flag. `--monday` exists for testing only.

**How the prose reads is a rule set of its own, and it is a fill-the-blank rule rather than background.** Read `.claude/PROSE_RULES.md` before filling any blank that takes a sentence. It is the single definition of the six rules and the banned phrase list, it is about 5,500 characters, and it is read once. **Do not paraphrase it back into this file**: it was written on 19 August 2026 by extracting the rules out of this step for exactly that reason, since a second copy here is one the next edit would leave stale.

**What is specific to the brief**, and therefore stays here:

- **Sentence caps.** The One-line is three sentences. The hours why-line, the ⚠️ client paragraph, each Top Priorities item and the 👀 Watch line are two.
- **`verify_brief.py` check 14 tests the banned phrases, the removed standing text, and the caps on the One-line and the Watch line.** The other caps are yours to hold, since only those two have a fixed prefix to grep for.
- **A correction to something in yesterday's brief goes in the account profile, never into today's brief.** Three `(corrected 19 August 2026)` notes reached the 19 August brief, all three about one fact.

**A bracketed instruction line is a decision, not a blank to paraphrase.** `[If none: "✅ All profiles current — no updates suggested."]` resolves to that exact sentence or the section carries its table instead. The line itself never survives into the written brief, and `verify_brief.py` check 12 fails if one does.

**Why a script, and this is the whole point of the change.** `BRIEF_TEMPLATE.md` is 25,217 characters and it used to be read here, in full, immediately before the write. On 11 August 2026 the scheduled run read it **five times** — 140,320 characters of the same file — because each compaction dropped it and the write step needed the shape back. That run wrote nothing and was killed at the watchdog. The script reads the template from disk instead, so those characters never enter the conversation: the shape arrives as a file on disk that is already correct, and re-reading it costs a `Read` of an 8,000-char skeleton rather than a 25,000-char instruction file. Same pattern as `hours_ledger.py` and `email_age.py`.

**`BRIEF_TEMPLATE.md` is still the single definition of the shape, and it is still where a shape change gets made.** The script does not hold a copy of the template; it extracts the fenced block from that file every run. So editing the template still changes the brief, exactly as before. What changed is who reads it. **Do not restate or paraphrase the template into this file** — two copies means one goes stale, and the stale one is the one that gets followed.

**If the script fails, stop and report it rather than writing the brief by hand.** It exits non-zero when the template's fenced block or either Hours marker is missing, which means the shape is genuinely unknown. Hand-writing from memory is the failure that created the template file in the first place: on 29 July 2026 three runs in one morning each renamed the headings, reordered the sections and wrote zero working links.

**The one case for reading `BRIEF_TEMPLATE.md` directly**: a blank whose bracket text is not self-explanatory and where the surrounding prose in that file carries the rule. Read the lines you need at their offset, never the whole file.

### Step 3a: Verify the file against the template

**Do this every run, without exception.** The gathering steps can all succeed and the run can still write a malformed file. On 29 July 2026 three sections vanished from a run that exited clean, and across all three runs that morning not one working link was written. Nothing caught either failure except Lexie reading the brief.

**Checks 1-9 are a script. Run it, do not work through them:**

```bash
python3 .claude/scripts/verify_brief.py
```

Fix whatever it reports and re-run until it exits clean. It covers headings and order, both Hours forms plus the weekday arithmetic, empty states, table columns, backticked paths, inline `_LATEST` detail, staleness dates, the hours basis label and footnote, business-day email banding, **check 12, unfilled placeholders**, check 13, parked `Hold:` rows, and **check 14, padding**.

**Check 14 is a wording check, so read what it reports rather than deleting the flagged words.** It fails on three things: standing documentation that was removed from the output on 19 August 2026 and has crept back, a banned phrase, or the One-line or Watch line over its sentence cap. A banned phrase is a symptom of the sentence being built back-to-front, so the fix is to rewrite the sentence starting with its subject, not to cut the phrase and leave the shape.

**Check 12 is the one that pairs with the scaffold, added 11 August 2026.** It fails on any `[bracketed]` span left in the file that is not a link or a checkbox. It exists because the scaffold introduces a failure mode the old way did not have: a run that stops part-way now leaves a file that looks like a brief and is full of brackets, where before it would have left no file at all. **A half-filled brief is worse than a missing one, because it reads as done.**

**Then do checks 10 and 11 by hand**: the named-owner test on generated action items (the rule is Step 2a-ii above), and the radar column check (Step 1d above). Both rules are in this file in full, so neither needs `BRIEF_TEMPLATE.md` open. Neither can be a grep — the wrong output reads exactly like the right output — which is why they are the two that stayed with you. **Do both, then print nothing unless one fails** (see Step 2d): a pass is the 🟢 heartbeat, a failure is a bullet naming what moved to watch or which row named an unmatched account.

Do not paraphrase the script's rules back into this file. It is the definition now, and two copies means the stale one gets followed.

### Step 3b: Retired. There is no task-list rebuild.

**Do not regenerate `TASK_LIST.md`. Do not recreate this step.** Retired 8 August 2026, phase 3 of the task-list retirement, and it is the single largest saving in this skill: the rebuild generated roughly 28,500 characters every morning, which is most of a run's writing time, and it produced a file that duplicated four sources it had just read.

**What replaced it.** Nothing, and that is the point. Open tasks live where they are decided (the account profiles, `ADMIN_TASKS.md`, `INT_Kevin Profile.md`) and Step 2e reads them. The brief reports; it no longer keeps a second copy.

**Why a snapshot was the wrong shape, in one line**: a file rebuilt every morning cannot hold a tick, so it needed `TASK_OVERRIDES.md` to put the ticks back, which needed a harvest to fill it and a round trip to check it. Four moving parts, all of them serving the copy rather than the work. Ticking at source removes all four.

**If a whole-of-portfolio view is ever wanted again, it is a read-only view generated on demand, never on the brief's critical path.** The brief runs unattended at 8:45am with no retry, so anything it writes is a thing that can fail a morning.

`Claude | Admin/TASK_LIST.md` was **retired to `Claude | Admin/.backups/` on 14 August 2026** and no longer exists at its old path. Nothing reads it, nothing writes it, and it must not be recreated. Before it went, its 38 open rows were audited against the live sources: 7 were in no source at all and were dispositioned one by one with Lexie, which is the second time an audit of that file found orphans and the reason a compiled list is never rebuilt.

### Step 3c: Weekly Wins Harvest (Mondays only)

On Mondays only, harvest the previous week's wins into the current quarter file: `Claude | Admin/Wins/YYYY-QN.md` (e.g. `2026-Q3.md` for Jul–Sep). Skip this step entirely Tue–Fri.

**What counts as a win** — a completed action or meaningful milestone that produced an **outcome**, not just activity. Test: *would it go in a Value Playback, an account health note, or a manager/QPR update?* If it only means "one less thing on my list", it's a task, not a win. Ticking a checkbox is NOT automatically a win — booking a meeting, approving timecards, routine replies do not qualify. The win is what the work produced (a go-live, a retired risk, an adoption step, an insight the client acted on, a reusable process/tooling improvement).

**Harvest window** — read the WHOLE previous week (Mon–Fri). Three sources:

1. **The `- [x]` items in the four Assist Core task sources** (the four active profiles' Section 11, `ADMIN_TASKS.md`, `INT_Kevin Profile.md`), filtered to last week. **An EAC engagement profile is deliberately not read here**, decided 17 August 2026: the wins file feeds the Value Playbacks and an EAC engagement has no playback, so an EAC win harvested into it would eventually surface in some account's pack where it does not belong. Revisit if EAC ever gets a value story of its own. From 8 August 2026 this is where a completion lives: Lexie ticks at source and nothing overwrites it, so there is no separate completions table to read.
2. The active client profiles (GYG, ZM, COT, PBE, AMY as at 8 September 2026), for outcomes recorded as prose rather than as a tick: Section 7 decisions, Section 8 wins, WIP entries. **A handed-over account is still harvestable for the week it was hers.** TIC moved to Clik on 6 August, so work Lexie delivered up to that date is a legitimate win, including the handover itself. Read its profile for that week only, then stop.
3. The client Slack summaries for that week.
4. **`Claude | Admin/COMPLETED.md`, recent rows only.** Read it with `python3 .claude/scripts/harvest_tasks.py --archived-since YYYY-MM-DD`, using last Monday's date. Do not open the file directly: it grows without limit and the script returns only the matching rows.

**Why source 4 exists.** From 14 August 2026 `process-wip` sweeps finished rows out of Section 11 into the archive, and a row with no completion date is swept on sight. So something ticked on the Wednesday can be out of the profile before Monday, and without this read the week would look thin while appearing truthful. Sources 1 and 4 together cover every completion regardless of whether a WIP ran in between. **Source 4 is a supplement and never a replacement**: an account with no WIP is never swept, so its completions are only ever in source 1.

**Two things in that file are not harvestable.** Anything under `## Pre-8 August 2026` is history migrated at the retirement and carries no `Archived:` date, so the script will not return it and it must not be read by hand. Anything marked `Backfill: first sweep` is a batch of long-finished rows moved in one go on 14 August 2026, whose archive date says nothing about when the work happened.

**Never harvest a `- [-]`, and never harvest from the Dropped table.** A cancelled task is either a duplicate of something already recorded or work that was never Lexie's, so it is not a win in either case.

**Most completed tasks are not wins, and that is correct.** Lexie confirmed this as her rule on 30 July 2026. Expect to write far fewer wins than there are Done rows, and do not soften the bar to fill the section. A thin week is a truthful week.

**Split into two streams:**
- 🏢 **Account wins** — tag each with `Client` · `Pillar` · `Goal`:
  - Pillars (from the Assist Value Playback template): Foundational Excellence / Agent Efficiencies / Communication Channels / Self Service & Deflection / Data & Insights
  - Goals (from the H2 program goals): Retention / prevent churn-contraction · AI readiness / adoption · Value realisation · Expansion signal
- 🧩 **Internal / Personal wins** — tag each with `Type`: Team / Process · AI Tooling Champion · Career / Development
  - (AI Tooling Champion is a named recognition category in the Global Assist meeting — capture the Drax/Claude tooling work here deliberately.)

**Write:** prepend a new `## Week of [date]` block (newest first) with the two streams. If the quarter has rolled over, start a fresh `YYYY-QN.md` (copy the header + intro line from the previous quarter file; do NOT copy old weeks). Do NOT restate the "what counts as a win" definition in the file — it lives here in the skill.

Then surface the harvested wins in the dashboard (Step 3, 🏆 section). Confirm: "✅ Wins harvested to [file]".

### Step 4: Show Alert (manual runs only)

**Show the alert dialog only when this is a manual/interactive run.** The scheduled run goes through the launchd wrapper (`run-daily-brief.sh`), which already posts its own macOS notification on success — so a second pop-up here would be redundant. The wrapper signals its context by exporting `DAILY_BRIEF_VIA_WRAPPER=1`.

**Rule**: if the environment variable `DAILY_BRIEF_VIA_WRAPPER` is set (i.e. `[ -n "$DAILY_BRIEF_VIA_WRAPPER" ]`), **skip** the alert entirely — the wrapper handles notifying Lexie. Otherwise (a manual `/daily-brief` with no wrapper), show the alert as the completion signal.

**Alert format** (manual runs only):
```applescript
osascript -e 'display alert "📬 Daily Brief Ready" message "[X] urgent emails, [Y] Slack updates. Check DAILY_BRIEF.md"'
```

Example messages:
- "4 urgent emails, 4 Slack updates. Check DAILY_BRIEF.md"
- "0 urgent emails, 0 Slack updates. Check DAILY_BRIEF.md"
- "16 urgent emails, 2 Slack updates. Check DAILY_BRIEF.md"

## Technical Notes

**Email triage**: Use same AppleScript patterns from check-mail skill
- Account name: "Google"
- Mailboxes: "_00 UNREAD" (and "Sent" for the reply cross-reference). `_01 Follow Up` was deleted on 14 August 2026 and removed here on 17 August — confirm a mailbox exists before reading it, and treat an absent one as unreadable rather than empty
- Client domains: @gyg.com.au, @cotality.com, @zip.co, @amaysim.com.au, plus @accentgr.com.au, @employmenthero.com and @theiconic.com.au. **No PBE domain is recorded yet**, so add it the first time a Pacific Blue or Tango Energy sender appears rather than guessing at it.
- **The last three are handed-over accounts, kept deliberately.** Recognising the sender is still better than the mail falling through as unknown, but a recognised domain does not make it Lexie's work: an AG, EH or TIC email is another consultant's account, so report it once if it names her and never write it as an action.

**Slack reading**: the `slack-scanner` agent, spawned once per channel, all eight in one message (Step 2-i). This skill calls `slack_read_channel` directly for exactly one thing: the one-message auth probe on `#apac-all`. The product radar used to be the second, and from 14 August 2026 it reads no channel and no help centre at all, only email (Step 1d).
- Channel IDs come from `Claude | Admin/slack-channels.md`. Always the ID, never a name search, which does not find private channels.
- The window is passed to the scanner as *instructions*, not as fetch parameters. **Never set `oldest`/`latest` on a channel read.** Thread replies never appear in a channel listing, so a filtered fetch hides recent replies on older parents. That rule lives in `.claude/agents/slack-scanner.md` for the six, and applies to the `#apac-all` auth probe as well. See Step 2-i for the 27 July Cotality miss it caused. It no longer applies to the radar at all, which reads no channel: from 14 August 2026 its only source is a dedicated mail query.

**Performance**:
- Run email triage first (fastest)
- **Spawn the eight scanners in a single message.** This is the largest wall-clock lever in the run: eight concurrent reads cost the slowest channel, eight sequential reads cost the sum. Wiring them one at a time is the failure to watch for, because the output looks identical and only the clock differs.
- Create dashboard last (needs all data)

**Date format**: Use Australian date format: "9 July 2026"

**Time format**: Use 12-hour with AEST: "8:30am AEST"

## Workflow Summary

1. Check email → count urgent → save triage file (+ weekly hours tally, Step 1b; + hours display decision, Step 1b-ii — compute always, show one line unless a trigger fires; + today's meetings, Step 1c; + product update radar, Step 1d)
2. **Spawn `slack-scanner` for all 8 channels in one message** (7 client + 1 internal), IDs from `slack-channels.md`, one shared window → check each coverage block → count messages → update per-client _LATEST/_ARCHIVE history files. The internal channel is FYI only, no summaries saved. This skill does not read the eight channels itself
2c. Flag profile-worthy Slack changes + profiles stale >7 days (never auto-edits profiles; parked accounts show ⏸️ not stale)
2d. Produce the Drax health line. Always shown, and green is just `🩺 Drax health: 🟢 Healthy.` — the named-owner count is computed every run and printed only when it disagrees. An unreadable task source is a 🔴 naming the file
2e. Read every live task source (the 5 active profiles' Section 11, `ADMIN_TASKS.md`, `INT_Kevin Profile.md`, each open EAC engagement profile's `## 10. Open Actions`, plus `DELIVERABLES.md` read-only) and pick the top task per area: 5 accounts + Admin/Internal + Manager-visible, plus one row per open EAC engagement, last. **Writes nothing.** Only `- [ ]` items are candidates, and a `- [-]` is honoured on sight
2f. Health notes due check — read `DELIVERABLES.md`, and only raise a line in the due week or while overdue. Silent the rest of the month. Never infer completion from a drafted file
2g. Monthly pack check — read `DELIVERABLES.md`. **Monthly is the cadence**; the quarterly playback is a roll-up of three packs and the half-year needs no work. Fires month end to the first Friday after, alongside health notes, and never auto-creates a pack or slide
3. Aggregate all data → **run `python3 .claude/scripts/scaffold_brief.py` with the flags today needs, then fill the `[bracketed]` blanks in the file it wrote.** Do not read `BRIEF_TEMPLATE.md`: the scaffold is the shape, already correct and with every link in place. Flags: `--hours expanded` if a trigger fired (1b-ii), `--health-note` if one is due (2f), `--packs` if one is due (2g). Monday is read from the date. The shape is fixed, not a starting point: every section every day, empty-stated when there is nothing in it, never renamed, reordered or dropped
3a. Verify the written file: `python3 .claude/scripts/verify_brief.py` covers checks 1-9 and 12 (unfilled placeholders) mechanically, then do checks 10 (named-owner, Step 2a-ii) and 11 (radar columns, Step 1d) by hand from the rules in this file. Fix and re-run until the script exits clean before continuing
3b. **Retired 8 August 2026.** No task-list rebuild. Do not recreate it: ticks live at source, and the brief reports rather than keeping a copy
3c. **Mondays only** — harvest last week's wins into `Claude | Admin/Wins/YYYY-QN.md` (account + internal/personal streams, tagged); surface in the 🏆 dashboard section
4. Show desktop alert dialog — manual runs only (skip if `DAILY_BRIEF_VIA_WRAPPER` is set; the launchd wrapper notifies instead)
5. Report back to Lexie: "[X] urgent emails, [Y] Slack updates. Dashboard updated."

## Important Notes

- Use Australian English spelling
- Keep tone professional and grounded
- Only alert if genuinely urgent
- Dashboard always gets updated (even if nothing urgent)
- Save all files with today's date in filename
- Create directories if they don't exist
