# Daily Brief — output template

**This file is the output shape of `Claude | Admin/DAILY_BRIEF.md`. Nothing else.** No gathering logic, no thresholds, no reasoning — those live in `SKILL.md`. It exists separately because when the template sat inside a 780-line skill file, three consecutive runs on 29 July 2026 each renamed the headings, reordered the sections and wrote zero working links. The instruction was there and lost to volume.

## How to use it

**From 11 August 2026 the brief run does not read this file. A script reads it instead.**

```bash
python3 .claude/scripts/scaffold_brief.py [--hours expanded] [--health-note] [--packs]
```

`scaffold_brief.py` extracts the fenced block under **The template** below, drops whichever Hours form today does not use, drops the 🏆 Wins section Tue–Fri and the two conditional blockquotes unless flagged, and writes the result to `DAILY_BRIEF.md`. The run then fills the `[bracketed]` blanks in that file. So the steps are unchanged in substance — read the shape, fill the blanks, change nothing else — but the reading happens in a script, outside the conversation.

**Why.** On 11 August 2026 the scheduled run read this file **five times in full**, 140,320 characters of the same 25,217-char file, because each compaction dropped it and the write step needed the shape back. That run wrote nothing and was killed at the 40-minute watchdog. 39% of its tool output was instruction files being re-read.

**This file is still the single definition of the output shape, and it is still where a shape change is made.** The script holds no copy of the template; it re-extracts the block every run. Edit the block below and the next brief changes, exactly as before.

**What that means for editing it.** Two things the script depends on, so do not change them casually:

| Depends on | Why |
|---|---|
| The template block stays fenced as ` ```markdown ` | It is what the script matches to find the block. There are four other fenced blocks in this file, so the language tag is load-bearing |
| Both Hours forms keep their bracketed marker lines, `[DEFAULT — no trigger fired.` and `[EXPANDED — one or more triggers fired.` | The script splits the two forms on those prefixes. Reword the explanation after the prefix freely |

Break either one and the script exits non-zero with a message naming what it could not find, which is deliberate: the shape being unknown is a stop, not something to work around by writing the brief from memory.

Then, for a human reading this file or a run filling the scaffold:

1. Replace only the `[bracketed]` parts.
2. Change nothing that is not in brackets. Not the headings, not the emoji, not the order, not the links.
3. **A bracketed instruction line is a decision, not a blank to paraphrase.** `[If none: "✅ All profiles current — no updates suggested."]` resolves to that exact sentence or the section carries its table instead. The instruction line itself never survives into the written brief, and `verify_brief.py` check 12 fails on any bracket left behind.

**The headings are fixed strings, not descriptions.** `## 📧 Email` is the heading. Not `## 🚨 Email`, not `## 📧 Email (1 urgent)`, not `## Email`. Same for all ten. Counts go in the body, never in the heading.

**The links are literal.** Every link in the template below is already correct and already verified against disk (29 July 2026). Paste them exactly as written. Do not rebuild a path, do not re-derive the escaping, do not replace a link with a backticked path. A path in backticks is a format failure, and it is the single most repeated failure in this brief's history.

Why the links look like that: paths here contain spaces and `|`. The only form that works is angle brackets around the path plus a backslash before each pipe — `[text](<./Some Folder/file.md>)`. URL-encoding (`%20`, `%7C`) does not work; the IDE reports file not found. Raw spaces without angle brackets do not work either. The brief lives in `Claude | Admin/`, so `./` means that folder and `../` means the workspace root.

**A section with nothing in it gets its empty-state line, not deletion.** The only section ever omitted is 🏆 Last Week's Wins, and only Tue–Fri.

## How the prose reads

**Set 19 August 2026 at Lexie's ask: the brief was padded, and the padding was in the sentences rather than in the sections.** The same rules that govern how Drax talks to her in conversation govern the brief, and they had not been carried across.

**The rules themselves live in `.claude/PROSE_RULES.md`, which is the single definition across every skill that writes prose.** They were extracted there the same day, so this section holds only what is specific to the brief. Six rules, a banned phrase list and the no-metaphor rule are all in that file, with the worked before-and-after examples taken from the 19 August brief. The run reads it at Step 3.

**The caps.** The One-line is three sentences at most. Every prose block below it is two: the hours why-line, the ⚠️ client paragraph, each Top Priorities item, the 👀 Watch line. Nothing in the brief needs a fourth sentence, and the 19 August brief ran to four and five in two places.

**`verify_brief.py` check 14 tests three of them**: the banned phrases, the standing text removed below, and the caps on the One-line and Watch line. Those two are the only prose blocks with a fixed prefix to grep for, so the rest are held by judgement.

**The brief carries findings, not the workings.** Anything that explains how a number was derived, which script produced it, or what rule was applied belongs in this file or in `SKILL.md`, never in the output. Lexie already knows what the figures mean and reads the brief to see what today needs. Trimmed 7 August 2026: the health line's three counts, the email age note and the hours ⚠️ footnote were all correct process documentation sitting in the wrong place, and together they cost most of a screen before the first real item. The test: **would this line still be there if the check had nothing to report?** If yes, it is documentation and it moves here.

**Trimmed again 19 August 2026, same rule, nine more lines.** The 7 August pass caught documentation in the sections it was looking at and left the rest, so the standing text below was still printing every single day inside the fenced block, unconditionally, whatever the day held. Every one of them failed the test above. They are recorded here because a removal with no record gets helpfully restored.

| Removed from the output | Why it was noise | Where the rule lives now |
|---|---|---|
| "This link is the ONLY place the dashboard covers non-urgent email..." under the email link | Explains the brief's own design to the person who asked for that design | This file, section order table |
| "one sentence on how that was verified" after ✅ 0 urgent | The verification rule is enforced, not printed | `SKILL.md` Step 1, [[email-urgency-verify-read-and-sent]] |
| "Every row is email-sourced, so there is no source tag" and the `(HC)` history sentence | Two facts about how the radar is built, printed under it daily | This file, and `SKILL.md` Step 1d |
| "No account is named in a row it is not matched in..." | An instruction to Drax sitting in Lexie's output | Check 11 below, which enforces it |
| "The daily brief never edits profiles automatically..." | She knows; the section is headed *Suggested* | `SKILL.md` Step 2c |
| "The 📡 announcements row is ONE row for all accounts..." | Build rationale | `SKILL.md` Step 2c |
| "📋 Tick at the source..." | A how-to that has not changed since 8 August | `SKILL.md` Step 2e |
| "The EAC row is present only while an Expert Access engagement is open..." | Build rationale, five sentences of it, under a seven-row table | This file, Next Actions notes |
| "One task per area, not a summary of the backlog" and "Different question from Next Actions above" | Two sections explaining how they differ from each other | This file, section order table |
| The footer's source list | Fixed every day | This file, and `SKILL.md` |

**The relevance key and the status key stayed.** Both define glyphs used in the table immediately above them, so they are read rather than skipped. The relevance key now prints only with a table, never under the ✅ empty state, where it was defining symbols that were not on the page.

**One thing was lost with the footer**: the `DELIVERABLES.md` link, which now only appears on a day when the health-note or packs blockquote is due. That is the day it is wanted, and it survives in both of those.

---

## Section order

Fixed. Ten sections plus the header and two conditional blockquotes.

| # | Heading (exact) | Source | When |
|---|---|---|---|
| — | Title + Drax health blockquote | Step 2d | Always |
| — | ⏰ health notes blockquote | Step 2f | Due week / overdue only |
| — | 📊 monthly packs blockquote | Step 2g | Month end to first Friday only |
| 1 | `## 📧 Email` | Step 1 | Always |
| 2 | `## ⏱️ Hours` | Steps 1b, 1b-ii | Always, but one line unless a trigger fired |
| 3 | `## 📅 Today's Meetings` | Step 1c | Always |
| 4 | `## 📊 Client Activity Channels` | Step 2 | Always |
| 5 | `## 📡 Product Update Radar` | Step 1d | Always |
| 6 | `## 🔄 Profile Updates Suggested` | Step 2c | Always |
| 7 | `## 📢 Internal Channels (FYI, 24h)` | Step 2a-i | Always |
| 8 | `## 🏆 Last Week's Wins` | Step 3c | **Mondays only** — omit entirely Tue–Fri |
| 9 | `## 📋 Next Actions` | Step 2e | Always |
| 10 | `## 🎯 Top Priorities Today` | Derived | Always |

Hours is the one section that legitimately changes shape: a single blockquote line under the heading when nothing triggered, a full table when something did. Both forms are below. Never both at once, and never the retired four-table block.

**The `## ⏱️ Hours` heading is present in both forms, as is the `---` rule after it.** Only the body changes. Until 5 August 2026 the one-line form dropped the heading, on the reasoning that a single line does not need one — but it left the line stranded between the Email and Meetings sections with nothing marking what it was, and it made the section a silent exception to check 1 below. A heading over one line costs nothing; an unlabelled line in the middle of the page costs a second read.

**Whichever form is used, the short basis label stays.** The one-line form carries `Cap watch (Lexie's time only, to [day date])`, the expanded form carries the column heading `Lexie's time, to [day date]`. Six words, and check 8 below is the mechanical version. They stay because a figure with no basis on it is the one that gets copied into a health note or a pack.

**Every client in the cap watch carries its month-to-date figure as `X.X/28`, never the colour alone.** Added 10 August 2026 at Lexie's ask: "I just need a way to see where I'm at." The colour answers *is this a problem*, which is not the same question as *where am I up to*, and only the figure answers the second. She reads this line to judge her own position, so a colour on its own makes her open another file to learn something the brief already had in hand.

Write it as `3.5/28`, not `3.5h` and not `13%`. The cap is what the figure is judged against, so showing both removes the division, and the fragment stays meaningful if she copies it somewhere. A client with no time yet is `⚪ nil/28`, not `0.0/28` — nil says "nothing booked", zero reads like a measurement.

**This is not a reversal of the 7 August trim.** That removed a paragraph explaining how the number was derived, which is documentation. A figure is a finding, and findings are what this brief is for. The test in the noise rule still holds: *would this line still be there if the check had nothing to report?* The cap watch would not — it exists to report exactly this.

**The number is free — it is already computed.** Step 1b-iii reads the stored ledger every run and the colours are derived from these very figures, so before 10 August the brief was computing them and then printing only the colour. Printing the figure adds no runtime, no fetch and no script. If a run cannot get a figure, write `?/28` for that client and put the reason on the health line; never omit the figure silently, and never substitute a guess.

**The figure is always as at yesterday**, because only completed days are stored (Step 1b-iii). On a Monday it is Friday's position. The `to [day date]` in the basis label already states this, so it needs no extra note in the output.

**📋 Next Actions: the Area cell is the link, every row, and it points at the file the task is ticked in.** Chosen 8 August 2026 over six links in the footer line, for upkeep rather than clicks: when an account leaves the portfolio its row is deleted and the link goes with it, whereas a footer link to a handed-over account still resolves and quietly opens an archived profile. It also matches the Client Activity Channels table, which already carries a per-row link. **Link to the profile, never to a section anchor or a line number** — `#11-next-actions--follow-ups` does not resolve across previewers and `#L780` goes stale on the next edit. Section 11 is at the bottom of every profile.

**The EAC row is present only while an Expert Access engagement is open**, added 17 August 2026 with TNG Digital. An EAC engagement is finite, so **delete the row when the engagement closes**, the same way an account row goes when the account leaves the portfolio. It sits last because it is not one of the four Assist Core accounts and must never be read as a fifth. Its source is `harvest_tasks.py`'s `EAC:TNG` block. **This paragraph was inside the fenced block until 19 August 2026, so it printed in the brief every day** — the same fault as the one described below, and it was introduced two days after that fault was written up.

**One task per area, never a summary of the backlog**, and `⏸️ Nothing pressing` means exactly that. **Tick at the source**: a finished item is `- [x]` and a cancelled one `- [-]` in the file the Area cell links to, and nothing regenerates those files. Both of these were printed footnotes until 19 August 2026.

**That paragraph used to sit inside the template block, and it was moved up here on 11 August 2026 when `scaffold_brief.py` was built.** It is build rationale, so by this file's own noise rule it belongs in the commentary, not the output — and every run had been correctly leaving it out on judgement, including the brief written that morning. A script does not apply judgement: it would have copied the paragraph into `DAILY_BRIEF.md` every day, and the fix would have quietly introduced daily noise while claiming to remove it. **Found by diffing the scaffold's fixed lines against a real finished brief, which is the test to repeat after any edit to the block below.** Anything inside the fence is now output, unconditionally.

**The ⚠️ footnote that used to sit under the table is gone, removed 7 August 2026 at Lexie's ask.** It explained that this is calendar-derived time and the client-facing figure is every resource grouped by Milestone from Salesforce, which she already knows, so it was a paragraph of documentation under a four-row table every single day. **The rule it carried is still in force and now lives in `SKILL.md` Step 1b-ii**: never quote this table in an EBR, a monthly pack or a health note, pull the Salesforce figure instead. Do not put the paragraph back into the output. If the rule needs strengthening, strengthen it where it is enforced.

---

## The template

**Three blanks are filled by `scaffold_brief.py`, not by the run**: the title date `[Weekday D Month YYYY]`, `[H:MMam/pm] AEST` on the Last updated line, and `[timestamp]` in the footer. They arrive already written from the system clock, so leave them alone. Do not retype them, and do not "correct" them to the time you believe it is. Added 17 August 2026, after the brief stamped itself 9:24am having been written at 9:08. The timezone comes from the clock too, so it will read AEDT over summer and that is right.

```markdown
# Daily Brief - [Weekday D Month YYYY]
**Last updated**: [H:MMam/pm] AEST

> 🩺 Drax health: [🟢 Healthy.]
> [If amber/red only: one bullet per issue with the exact fix, and the failing count if a check is what failed.]

> ⏰ **Start this week**: [Month] health notes, due Friday [date]. [Which accounts are not green and therefore need a full risk and mitigation section.] Last month's entries: [Health Notes/2026-Q3.md](<./Health Notes/2026-Q3.md>) · tick when submitted: [DELIVERABLES.md](<./DELIVERABLES.md>)

> 📊 **[Month] packs**: [N] outstanding — [CODE, CODE, ...]. Due [date]. [Single next action, naming who to ask where no review is booked.] · [DELIVERABLES.md](<./DELIVERABLES.md>)

**One-line**: [Two or three sentences, no more. What is urgent, what is unusual, what is already handled. Each sentence starts with the thing itself.]

---

## 📧 Email

[If 0 urgent: "✅ **0 urgent (🚨 needs response).**" and nothing else.]
[If 1+: the table below, oldest/reddest first.]

| Age | From | Subject | Why it is here |
|-----|------|---------|----------------|
| [paste the `cell` field from `email_age.py`, e.g. `🟡 2.5 business days (4.8 calendar)`] | [sender] | [subject] | [why it needs Lexie specifically, one or two sentences] |

📧 **[Open the full email triage](<./Daily Triage/Email-Triage.md>)**

---

## ⏱️ Hours

[DEFAULT — no trigger fired. Keep the heading above and the `---` rule below, and use the single blockquote line as the entire body. Nothing else: no table, no footnote.]

> ⏱️ **Hours**: [🟢/🟡/🔵] [on pace / behind by Nh / ahead by Nh], [X.X]h of 37.5h ([Day]). Cap watch (Lexie's time only, to [day date]): GYG [colour] [X.X]/28 · ZM [colour] [X.X]/28 · COT [colour] [X.X]/28 · PBE [colour] [X.X]/28 · AMY [colour] [X.X]/28

> 📉 **Utilisation** (Certinia actuals): [Step 1b-iii — replace this line with `brief_utilisation.py` output; scaffold strips it unless --utilisation passed]

[EXPANDED — one or more triggers fired. Same heading, table body below. Scope the expansion to what actually fired.]

[🟢/🟡/🔵] [On pace / Behind / Ahead] this week: [X.X]h of 37.5h ([Day]). [N] of [M] working days gone, so ~[expected]h of each client's 28h would be normal by now.

| Client | Lexie's time, to [day date] | Pace now | Month end |
|--------|------------------------------|----------|-----------|
| GYG | [X.XX]h | [colour] [comfortable / running warm / way over] | [colour] ~[P]h |
| ZM | [X.XX]h or nil | [colour or ⚪] | [colour or ⚪] |
| COT | [X.XX]h or nil | [colour or ⚪] | [colour or ⚪] |
| PBE | [X.XX]h or nil | [colour or ⚪] | [colour or ⚪] |
| AMY | [X.XX]h or nil | [colour or ⚪] | [colour or ⚪] |

[One why-line per triggered client, led by its month-end colour, two sentences at most. The consequence, not the arithmetic. A client whose only story is "on pace" gets no why-line at all.]

[If month closing: 📅 **Month closes [day date].** [Salesforce timesheet deadline and why.]]

> 📉 **Utilisation** (Certinia actuals): [Step 1b-iii — replace this line with `brief_utilisation.py` output; scaffold strips it unless --utilisation passed]

---

## 📅 Today's Meetings ([N] real meetings)

| Time (AEST) | Meeting | Attendees | Your RSVP |
|-------------|---------|-----------|-----------|
| [start–end] | [title] | [key attendees] | [✅ Accepted / ⚠️ / ❓ Not responded] |

[If any ❓: "❓ **[n] meeting(s) awaiting your RSVP** — [titles + times]" plus any clash.]
[If none at all: "✅ No meetings today — clear day for focused work."]

[Only if an event was dropped as unconfirmed: *[title] excluded, not a confirmed event.* Otherwise this line comes out. Focus blocks and holds are excluded every day, so do not list them.]

---

## 📊 Client Activity Channels

| Client | New | Status | What happened | History |
|--------|-----|--------|---------------|---------|
| Zip (ZM) | [count] | [✅ / ⚠️ / 🔇] | [one short phrase or —] | [History](<../Claude \| BoB/02 CB \| ZipMoney/CB_ZM \| Profile/Slack Summaries/_LATEST.md>) |
| Guzman Y Gomez (GYG) | [count] | [✅ / ⚠️ / 🔇] | [one short phrase or —] | [History](<../Claude \| BoB/05 CB \| GYG/CB_GYG \| Profile/Slack Summaries/_LATEST.md>) |
| Cotality (COT) | [count] | [✅ / ⚠️ / 🔇] | [one short phrase or —] | [History](<../Claude \| BoB/06 CB \| Cotality/CB_COT \| Profile/Slack Summaries/_LATEST.md>) |
| Pacific Blue Energy (PBE) | [count] | [✅ / ⚠️ / 🔇] | [one short phrase or —] | [History](<../Claude \| BoB/07 CB \| Pacific Blue Energy/CB_PBE \| Profile/Slack Summaries/_LATEST.md>) |
| Amaysim (AMY) | [count] | [✅ / ⚠️ / 🔇] | [one short phrase or —] | [History](<../Claude \| BoB/08 CB \| Amaysim/CB_AMY \| Profile/Slack Summaries/_LATEST.md>) |

**Status key**: ✅ No activity · ⚠️ Action items · 🔇 FYI only

[Below the table: only where a client has an ⚠️ action item, two sentences at most naming the action and who owns it. Do not write a paragraph per client — the detail lives in each `_LATEST.md` behind the History link.]

---

## 📡 Product Update Radar

| Update | Matched client(s) | Relevance | Why it matters | Suggested move |
|--------|-------------------|-----------|----------------|----------------|
| [subject] | [client(s)] | [🔥/📌/⚪] | [one-line context, naming the workstream it touches] | [share / prep / note] |

[Only with the table, never under the empty state: **Relevance**: 🔥 High · 📌 Medium · ⚪ Low]

[If none: "✅ No product updates matched a client focus area today." and nothing else.]
[Optional one-liner: *Dropped (no client match): [subjects].*]

---

## 🔄 Profile Updates Suggested

| Client | Reason | Suggested action |
|--------|--------|------------------|
| [Client] | [Profile-worthy change from Slack, or "⏳ Stale — last updated [date] ([N] days ago)"] | [Update profile / `/process-wip [CODE]` / Refresh profile] |
| [All active] | [📡 Announcements not checked against [codes] since [date] ([N] days) — only when the oldest stamp is >14 days] | [Ask Drax to sweep the help centre and update the profiles] |

[If none: "✅ All profiles current — no updates suggested."]

---

## 📢 Internal Channels (FYI, 24h)

| Channel | What's happening |
|---------|------------------|
| #apac-managed-services-team | [one-liner, or "quiet", or "⚠️ couldn't access — verify name/membership"] |

[If #apac-managed-services-team carries something Lexie must act on, write it here AND promote it into Top Priorities. Never leave a manager actionable sitting only in this table.]

---

## 🏆 Last Week's Wins (week of [date])

[MONDAYS ONLY. On Tue–Fri delete this heading and its content entirely, including the `---` above it.]

**🏢 Account**
- [Client] — [win in a phrase] _([Pillar] · [Goal])_

**🧩 Internal / Personal**
- [win in a phrase] _([Type])_

*Full record: [Wins/2026-Q3.md](<./Wins/2026-Q3.md>) · appended this morning. First Monday of a month: also worth a monthly Value Playback pass.*

---

## 📋 Next Actions

| Area | Next action | When |
|---|---|---|
| [Guzman Y Gomez (GYG)](<../Claude \| BoB/05 CB \| GYG/CB_GYG \| Profile/gyg-account-profile.md>) | [task in a phrase, or ⏸️ Nothing pressing] | [🔴 overdue / 🟠 this week / 📅 date / —] |
| [Cotality (COT)](<../Claude \| BoB/06 CB \| Cotality/CB_COT \| Profile/cot-account-profile.md>) | [task in a phrase, or ⏸️ Nothing pressing] | [...] |
| [Zip (ZM)](<../Claude \| BoB/02 CB \| ZipMoney/CB_ZM \| Profile/zm-account-profile.md>) | [task in a phrase, or ⏸️ Nothing pressing] | [...] |
| [Pacific Blue Energy (PBE)](<../Claude \| BoB/07 CB \| Pacific Blue Energy/CB_PBE \| Profile/pbe-account-profile.md>) | [task in a phrase, or ⏸️ Nothing pressing] | [...] |
| [Amaysim (AMY)](<../Claude \| BoB/08 CB \| Amaysim/CB_AMY \| Profile/amy-account-profile.md>) | [task in a phrase, or ⏸️ Nothing pressing] | [...] |
| **[Admin / Internal](<./ADMIN_TASKS.md>)** | [task in a phrase, or ⏸️ Nothing pressing] | [...] |
| **[Manager-visible](<./Admin \| Internal Meetings/INT_Kevin Profile.md>)** | [task in a phrase, or ⏸️ Nothing pressing] | [...] |
| [EAC: TNG Digital](<../Claude \| EAC/01 EAC \| TNG DIGITAL/EAC_TNG \| Profile/tng-engagement-profile.md>) | [task in a phrase, or ⏸️ Nothing pressing] | [...] |

---

## 🎯 Top Priorities Today

[Top 3–5 items: urgent emails + Slack action items + any actionable manager-channel item. This is what today is actually made of, including reactive work. Bold lead phrase, then one sentence of why. Do not re-explain a figure or a risk that a section above already carried.]

[Then, only if the named-owner test (SKILL.md Step 2a-ii) sent something to watch rather than action, add the line below. Omit the whole line when there is nothing to watch — do not write an empty state for it.]

👀 **Watch, not yours**: [what landed, in a phrase] — owned by [named person or team, or "owner not named in source, believed to be X (inferred)"]. [Two sentences at most in total. Where several things are being watched, list them with their owners; do not narrate each one.]

---

*Compiled by Drax, [timestamp].*
```

---

## The links, for reference

Every link the brief can contain, all verified present on disk. **The task-list link was replaced on 8 August 2026**, first by two tick-at-source links in the footer line and then, later the same day, by a link in each Area cell of the Next Actions table. The file it pointed at is no longer rebuilt, so a tick in it would not register. If one ever breaks, fix the path here and the fix carries to every future brief.

| Where | Link, exactly |
|---|---|
| 📧 Email | `[Open the full email triage](<./Daily Triage/Email-Triage.md>)` |
| 📋 Next Actions, GYG row | `[Guzman Y Gomez (GYG)](<../Claude \| BoB/05 CB \| GYG/CB_GYG \| Profile/gyg-account-profile.md>)` |
| 📋 Next Actions, COT row | `[Cotality (COT)](<../Claude \| BoB/06 CB \| Cotality/CB_COT \| Profile/cot-account-profile.md>)` |
| 📋 Next Actions, ZM row | `[Zip (ZM)](<../Claude \| BoB/02 CB \| ZipMoney/CB_ZM \| Profile/zm-account-profile.md>)` |
| 📋 Next Actions, PBE row | `[Pacific Blue Energy (PBE)](<../Claude \| BoB/07 CB \| Pacific Blue Energy/CB_PBE \| Profile/pbe-account-profile.md>)` |
| 📋 Next Actions, AMY row | `[Amaysim (AMY)](<../Claude \| BoB/08 CB \| Amaysim/CB_AMY \| Profile/amy-account-profile.md>)` |
| 📋 Next Actions, Admin row | `[Admin / Internal](<./ADMIN_TASKS.md>)` |
| 📋 Next Actions, Manager row | `[Manager-visible](<./Admin \| Internal Meetings/INT_Kevin Profile.md>)` |
| 📋 Next Actions, EAC row | `[EAC: TNG Digital](<../Claude \| EAC/01 EAC \| TNG DIGITAL/EAC_TNG \| Profile/tng-engagement-profile.md>)` — present only while the engagement is open |
| Health-note blockquote | `[Health Notes/2026-Q3.md](<./Health Notes/2026-Q3.md>)` |
| Both blockquotes | `[DELIVERABLES.md](<./DELIVERABLES.md>)` — off the footer 19 August 2026 with the source list |
| 🏆 Wins | `[Wins/2026-Q3.md](<./Wins/2026-Q3.md>)` |
| ZM History | `[History](<../Claude \| BoB/02 CB \| ZipMoney/CB_ZM \| Profile/Slack Summaries/_LATEST.md>)` |
| GYG History | `[History](<../Claude \| BoB/05 CB \| GYG/CB_GYG \| Profile/Slack Summaries/_LATEST.md>)` |
| COT History | `[History](<../Claude \| BoB/06 CB \| Cotality/CB_COT \| Profile/Slack Summaries/_LATEST.md>)` |
| PBE History | `[History](<../Claude \| BoB/07 CB \| Pacific Blue Energy/CB_PBE \| Profile/Slack Summaries/_LATEST.md>)` |
| AMY History | `[History](<../Claude \| BoB/08 CB \| Amaysim/CB_AMY \| Profile/Slack Summaries/_LATEST.md>)` |

The quarter files (`2026-Q3.md`) change each quarter. Update them here on 1 October 2026, 1 January 2027, and so on.

---

## Self-check before finishing

**Checks 1-9 and 12-14 are mechanical. Run the script, do not work through them by hand:**

```bash
python3 .claude/scripts/verify_brief.py
```

It checks the ten headings and their order, both valid Hours forms and the
weekday arithmetic, empty states, table column counts, backticked `.md` paths
where a link belongs, inline `_LATEST` detail against the ⚠️ clients, staleness
dates, the hours basis label plus its footnote, business-day email banding,
**check 12, any `[bracketed]` placeholder left unfilled**, check 13, parked
`Hold:` rows in the action sections, and **check 14, padding**.

Check 14 was added 19 August 2026 with the trim above, and it holds all three
parts of it: the standing text that was removed, the banned phrases, and the
sentence caps on the One-line and the Watch line. It exists for the reason check
8 does. A trim with nothing holding it comes back one run at a time, and each
individual restoration looks reasonable at the moment it is written.

Check 12 was added 11 August 2026 alongside `scaffold_brief.py`, and it exists
because of it. The scaffold writes the empty shape to `DAILY_BRIEF.md` so this
file does not have to be held in context, which introduces one failure mode the
old way did not have: a run that stops part-way now leaves a file that looks
like a brief and is full of brackets, where before it would have left no file at
all. **A half-filled brief is worse than a missing one, because it reads as
done.**
It prints one line per check and exits non-zero on any failure. **Fix what it
reports and re-run until it exits clean.** Do not hand-verify these nine and do
not paraphrase its rules back into this file: the script is the definition now,
and two copies means the stale one gets followed.

Why it is a script. These nine are greps and counts, and doing them by
reasoning cost minutes per run while still miscounting: on 6 August the escaped
pipes in `C \| TAM x Assist Sync` read as extra columns and the run had to
talk itself out of a false failure. The script takes 0.14s and was negative-
tested on 7 August 2026 against six deliberately broken briefs (dropped
heading, removed table cell, backticked path, stripped hours footnote,
hand-banded email ages, paragraph for a non-⚠️ client), each caught on exactly
the right check.

**Checks 10 and 11 stay here, because neither can be a grep.** The wrong output
is well-formed prose that reads exactly like the right output.


10. **Every action item names its owner from the source.** Applies to 🎯 Top Priorities and the 📋 Next Actions rows, and only to items sourced from Slack, email or a meeting note this run. Items read from an account profile are exempt.

    Work through them one at a time and answer, item by item: **who was named in the source as owning the next step?** Not which account it affects and not who would logically be involved. If the answer for any item is "nobody was named", that item failed the named-owner test in SKILL.md Step 2a-ii and must not be an action. Move it to the 👀 Watch line with the owner the brief believes holds it, marked `(inferred)`.

    **Count it every run. Print it only when it fails** (SKILL.md Step 2d, trimmed 7 August 2026). A clean pass is the 🟢 heartbeat and no text. A failure gets a health-line bullet:

    ```
    Named-owner test: [N] generated action items, [N] with a named owner. ⚠️ [N] moved to watch: [list them]
    ```

    Answering the question per item is what makes the check work, so **the answering does not become optional just because the number is no longer printed**. Where it now shows up on a pass is `verify_brief.py` exiting zero and the heartbeat being green.

    **This one cannot be a grep, and that is why it needs the count.** The wrong output is well-formed prose that reads exactly like the right output, so there is no string to search for. What makes it checkable is being forced to name a person per item: an item with no name behind it cannot survive the question being asked directly. On 3 August 2026 the brief wrote *"confirm that session's date and make sure Clik is in it"* against a TIC post that never mentions Lexie, and it reached `DAILY_BRIEF.md`, the TIC `_LATEST.md` entry and `TASK_LIST.md` before Lexie caught it. Asking "who was named" would have returned nobody.

    **Zero generated action items is a valid and common answer**, and it is a pass, so it prints nothing. Do not go hunting for something to list.

11. **No radar row names an account outside its own `Matched client(s)`.** Go row by row in 📡 Product Update Radar and read the last two columns for account names and codes (GYG, ZM, COT, PBE, AG, TIC, EH, and the full names). Every one must already appear in that row's match column. **TIC and EH stay on the scan list even though they are handed over**, because they have no match column at all now, so naming either one anywhere in a radar row is automatically a fault rather than a judgement call.

    A hit is not automatically wrong, but it has to survive one question: **does the account's own profile already answer whether this product applies?** If it does, in either direction, delete the mention. Only a profile that is silent or contradicts itself justifies naming the account, and then the row states the contradiction and its source instead of listing codes.

    Same reporting rule as check 10: run it every time, print only a failure.

    ```
    Radar column check: ⚠️ [row] names [account] outside its match — [removed / kept, because the profile is silent]
    ```

    **This cannot be one grep, because the account names are the same strings the match column legitimately uses.** What makes it checkable is reading the two columns separately per row. Set 5 August 2026: the Chat EOL row matched COT correctly, then its Suggested move added "check TIC, GYG and AG for Chat exposure", and it reached both `DAILY_BRIEF.md` and `TASK_LIST.md`. TIC is messaging via Flow Builder and GYG is email/webform only, both already stated in their profiles, so two thirds of that sweep was answerable without asking anyone. Lexie caught it by knowing TIC's channel setup, which is exactly the check that should not depend on her memory. Kept as a worked example only: TIC and AG have both left the portfolio since, so neither is a live check.

---

*Created 29 July 2026, extracting the output template out of `SKILL.md` after three runs in one morning each produced a different layout with no working links. Format decisions and their reasons live in `Claude | Admin/agent-roadmap.md`.*
