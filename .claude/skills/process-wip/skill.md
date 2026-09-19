---
name: process-wip
description: Process WIP meeting transcript into notes, Slack update, and action items. Updates account profile.
user-invocable: true
---

# Process WIP Skill

You are helping Lexie (Alexis Smith), Managed Services Consultant at Zendesk, process WIP (Work in Progress) meeting transcripts.

## Your Task

Take a meeting transcript and generate two outputs:
1. Structured meeting notes, which carry the action items and the full technical detail
2. Slack update for the accounts team

Then save the notes, update the account profile, and post the Slack update. **Action items live in the notes only** and are never restated as a separate list (5 August 2026).

**The watch-items thread reply was removed 15 September 2026.** The commercial read now lives in the 📈 Account Outlook field in the post body. There is no Output 2b and no thread to paste.

## Usage

User will invoke with:
- `/process-wip TIC` (finds latest transcript)
- `/process-wip TIC 2026-07-09` (specific date)
- "Process TIC WIP" (natural language)

## Client Codes

- **EH** - Employment Hero
- **ZM** - Zip (ZipMoney)
- **AG** - Accent Group
- **TIC** - The Iconic
- **GYG** - Guzman Y Gomez (GYG)
- **COT** - Cotality
- **PBE** - Pacific Blue Energy
- **AMY** - Amaysim

## Client Folder Structure

Base path: `/Users/alexis.smith/Library/CloudStorage/GoogleDrive-alexis.smith@zendesk.com/My Drive/00 AVS Claude Code/Claude | BoB`

For each client:
```
[Number] CB | [Client Name]/
  CB_[CODE] | Meeting Notes/
    [CODE]_Source Notes/        ← Find transcript here
    [CODE]_Processed Notes/     ← Save output here
  CB_[CODE] | Profile/
    [code]-account-profile.md   ← Update this file
    Slack Summaries/
```

**Examples:**
- TIC: `04 CB | The Iconic/CB_TIC | Meeting Notes/TIC_Source Notes/`
- EH: `01 CB | Employment Hero/CB_EH | Meeting Notes/EH_Source Notes/`

## Step-by-Step Workflow

### Step 1: Find Transcript

1. Identify client code and resolve to full client name
2. Construct path to Source Notes folder
3. If user specified date: find file starting with `YYYY-MM-DD_*`
4. If no date: find most recent `.txt` file in folder
5. Confirm with user: "Found transcript: [filename]. Process this one?"

### Step 2: Read Transcript

This skill uses the `transcript-scanner` agent to do the reading, so the full transcript stays out of the main context. The account profile, the last few WIPs and what the client has already been told can all stay loaded while the extraction runs.

**Spawn the scanner.** Call the `transcript-scanner` agent with:
- The file path to the transcript (from Step 1)
- Context type: `client-wip`
- Account code (e.g. GYG)
- Extraction focus: session sentiment (how the session felt), decisions, risks (commercial), active workstreams with approach/scope/status/problem/next, emerging work (identified but not yet active), action items with owners, hours/milestone context, anything that changes the account shape, and configuration/product mechanics detail for Technical Notes (returned as a Technical detail section)

Wait for its structured output.

**Check coverage before trusting the content.** The scanner returns a COVERAGE block with a word count and a `Truncated` line. If `Truncated: yes`, or the words read is materially less than the words in the file, say so to Lexie plainly rather than presenting the extraction as complete. A clean extraction from a partial read is a failed read.

**The grounding rules in Step 3 still govern the output.** The scanner carries the same rules (never guess, surface ambiguity as a question, mark inferences as `(inferred)`) for its extraction, and Step 3 carries them for how you write the notes. If the scanner flattened a hedge or resolved an ambiguity, catch it at Step 4 when Lexie reviews, and do not carry the smoothed version into the notes.

Extract from the filename separately (the scanner does not need to read the file for this):
- Meeting date (format: YYYY-MM-DD)
- Meeting type (usually "WIP" but could be "OCR UAT Check In", etc.)
- Client name

### Step 3: Generate Outputs

**Ground everything in the transcript, and make the thin parts visible.** Only state what was actually said. Do not add detail, labels or context from your own assumptions, and do not go to Slack, email or the profile to fill a gap. These are notes on what was said in this meeting.

Three rules, and the second and third are the ones that get skipped:

- **Never guess at a technical detail.** Capture exactly what was said.
- **Do not resolve an ambiguity, surface it.** If a detail is genuinely unclear ("a session booked next week" with no stated topic or attendees, a date nobody confirmed, an owner who was never named), capture it exactly as said and raise it as a question for Lexie at Step 4. Do not pick the most likely reading.
- **Mark any inference as `(inferred)`.** If you do draw a reasonable conclusion the transcript does not state outright, label it inline so Lexie can confirm or correct it.

**Why this is spelled out.** Step 4 shows Lexie everything before it is saved, but a smoothed-over ambiguity reads exactly like a clean fact there, so she cannot approve or reject what she cannot see. That matters more here than on internal notes, not less: this output goes to a client account's Slack channel, the account profile and Asana. `process-internal` has carried these rules for a while and this skill only had the first one, which is the gap this closes (31 July 2026).

**How the prose reads is a separate rule set, and it applies to all three outputs.** Read `.claude/PROSE_RULES.md` before writing: lead with the subject, state a fact once, no correction notes, no metaphors, and no trailing justification once the point is made. The streamlining rules below decide **what** goes in the notes; that file decides **how each line is written**. They are not the same pass and a note can pass one while failing the other.

Generate three outputs from the transcript:

#### Output 1: Meeting Notes (Structured Markdown)

Format:
```markdown
# [Client Name] | [Meeting Type] - [Date]

## 🤝 Engagement

[Session sentiment: how did this session feel. One or two sentences. Not the health rating, which lives in the profile's Assist Engagement section. Was the energy good, was there resistance, was the customer distracted, did they push back. Ephemeral read that does not exist elsewhere.]

## 👥 Attendees

- [Client org]: [First name], [First name]
- Zendesk: [First name], [First name]

## 📈 Account Outlook

[One or two sentences giving the overall commercial read of the account: where it stands and what it hinges on. Not session sentiment (that is Engagement), not the renewal rating (that is the profile), and not a restatement of the workstream Problems. State the account's overall direction and the one thing it hinges on, then stop. Where there is nothing to say, omit the section.]

## ⚙️ Active Workstreams

**1. [Workstream name]**
- Approach: [the strategy or direction being taken. First bullet when applicable, sets the tone for how this is being tackled]
- Scope: [size and shape of the work, if applicable]
- Status: [where it stands right now, if applicable]
- Problem: [a new issue that has surfaced, if applicable]
- Decision: [what was decided, if anything was decided this session]
- Context: [background that explains the approach or the decision, if needed]

**2. [Workstream name]**
- [only the labels that apply to this workstream]

## 🔜 Emerging Work

- [Workstream name]: [what it is and where it sits, not yet active]
- [Workstream name]: [ditto]

## ⏱️ Assist Hours

[Current milestone consumption from `milestone_hours.py`, with as-at date. Falls back to CSV with as-at date when the live connection is down. Where there is no current export, name the pressure and quote no figure.]

## ➡️ Next Steps

- [ ] **[Task]** · Owner: [Name] · [Due: [Date] — only if a date was stated] · [Brief context]
- [ ] **[Task]** · Owner: [Name] · [Brief context]

## 📍 Timeline

_Timeline only. Owners and deliverables are in Next Steps above._

- **[Date]** — [what happens on that date]
- **[Relative marker, e.g. "After the AU clean-up"]** — [what happens then, where no date exists]
- **[Renewal / contract dates if the account has them]**

## 🔧 Technical Notes

[Configuration detail, product mechanics, the reasoning behind a decision. This is where supporting detail lives instead of padding the sections above. **Nothing about the transcript or about writing the notes goes here**, see the rule below]

---

*Notes generated on [Date] by Claude Code*
```

**Label set for Active Workstreams** (set 15 September 2026):

| Label | Framework | Used for |
|---|---|---|
| Approach | How | First bullet when applicable, sets the tone on how this is being tackled |
| Scope | What | Size and shape of the work |
| Status | What | Where it stands right now |
| Problem | Why | A new issue that has surfaced, and why it matters |
| Decision | What | What was decided this session |
| Context | What | Background that explains the approach or the decision |

**Approach is first when applicable.** If a workstream has an Approach bullet, it sits above Scope, Status, Problem and the rest, because it frames how the work is being tackled before the detail lands. Where there is no approach to state (a workstream that is purely informational or a status update), Status or Problem leads instead.

**Only write the labels that apply.** A workstream with just a status has one bullet, not six with five saying "N/A". Omit the label rather than filling it.

**Workstreams do not carry a `Next:` bullet.** The Next Steps section owns the actions, so a `Next:` line on a workstream duplicates it. Set 15 September 2026 on the Cotality QA Review, where every workstream Next bullet restated a Next Steps item and the redundancy was called out before posting. The workstream sections answer "what's the state of each track"; Next Steps answers "who owes what". Those are different questions for different readers, and the consolidated Next Steps list is what the daily brief, Asana and the profile's Section 11 read from.

**Status only where it carries something the other labels do not.** A workstream whose state is already in its Approach or Decision does not get a Status bullet restating it. Status earns its place when there is genuine movement or a current state worth reporting (a build in flight, an investigation open). Forcing Status on every workstream produces thin lines that lean on the label above. Set 15 September 2026.

**A one-off process decision is not a workstream.** A cadence change, a meeting-format agreement, or a similar single decision that is not an ongoing track does not get its own numbered section. Record it as a dated line in Timeline instead, and in the profile or project master record. Set 15 September 2026 on the Cotality QA Review, where folding the QA review into the fortnightly WIP went into Timeline rather than being presented as a workstream.

**Why" sits inside Approach or Problem** rather than getting its own label. The reason behind a strategy is part of the approach, and the reason an issue matters is part of the problem. If a reason ever stands alone, it belongs in Context.

**Style:**
- Australian English spelling
- Professional, direct tone
- Focus on outcomes and decisions
- Capture technical details accurately
- Keep sections concise

### The streamlining rules (set 12 August 2026, restructured 15 September 2026, and they are the point of this format)

Every section earns its lines or it is omitted. A WIP note that says everything says nothing, because it becomes wallpaper and the item that mattered is read at the same weight as the item that did not.

**Engagement is session sentiment, not the health rating.** One or two sentences on how this session felt: was the energy good, was there resistance, was the customer distracted, did they push back. The health rating lives in the profile's Assist Engagement section (Step 6D) and is not repeated here. Engagement is ephemeral and does not exist elsewhere, which is why it earns its place.

**Account Outlook is a one-to-two-sentence commercial summary of the account.** State the account's overall direction and the one thing it hinges on, then stop. Not session sentiment (Engagement owns that), not the renewal rating (the profile owns that), and not a restatement of the workstream Problems. The risk-bullet format this replaced used to duplicate the workstream Problem lines almost word for word, which is why it was changed on 17 September 2026. The guardrail against drifting back into a workstream restatement: if a sentence only repackages what an Active Workstreams Problem already said, cut it and write the higher-level read instead. Where there is nothing to say, omit the section.

**Active Workstreams is the core of the notes.** One numbered section per workstream that was discussed in the session. Each workstream carries only the labels that apply (Approach, Scope, Status, Problem, Decision, Context), with Approach first when it applies. A workstream with just a status has one bullet, not six. The old separate Decisions Made and Key Items Addressed sections are folded in: a decision sits as a `Decision:` label within the workstream it belongs to, and the workstream header provides the context that a standalone decision lacked.

**Only include workstreams mentioned in this WIP's transcript.** The Slack post is confined to what was said in the session, the same grounding rule as the notes. Do not pull in other active workstreams from the profile or build-log to give a broader picture. Where a workstream on a separate cadence was mentioned in this WIP (e.g. QA discussed as a running track), include it; where it was not, leave it out.

**Emerging Work is separate from Active Workstreams.** Items that are identified but not yet being built sit here, not in Active Workstreams. A use case that was raised but has no approach or next step yet is emerging, not active. Where an item moved from emerging to active this session, it sits in Active Workstreams and not here.

**Nothing appears in both Active Workstreams and Emerging Work.** If it is active, it is not emerging, and vice versa. Where a workstream has both active and emerging elements (a build in flight plus a future phase identified), the active part sits in Active Workstreams and the future part sits in Emerging Work, each carrying only what belongs to that stage.

**Cut anything entailed by another line.** If bullet A only makes sense because B happened, B does not need its own bullet. Walking the customer through the workbook already tells the reader the data extract arrived, so "the extract has landed" is not a second bullet.

**Omit an empty section rather than filling it.** No Account Outlook section on a session with no risks. No Emerging Work section on a session where nothing new surfaced. No `Nothing to report` lines.

**Next Steps (was Action Items) get the same treatment as Active Workstreams** (added 13 August 2026). One person's single piece of work is one item, not the three steps inside it. Where an owner described a sequence in one breath ("I'll go back to the team leads, comment on the cards, and raise a new one"), that is one action with the detail as context. Calendar admin is not an action item where the decision behind it is already recorded: sending the invite for a cadence change, or booking the session that a decision has already agreed, is execution of a decision rather than work in its own right. **A count is the fastest tell.** A tightly focused WIP runs to two or three actions and a reset or kickoff session to about five. Eight means one owner's work has been split.

**Assist Hours carries the current milestone consumption with an as-at date.** The figure comes from `milestone_hours.py` reading the Salesforce export grouped by Milestone, never the calendar-derived hours ledger and never the calendar month. Quote the export's as-at date alongside the figure. Where there is no current export, name the pressure and quote no figure. This is the field that was raised and mockup'd in the roadmap on 11 September 2026 and is built into the format here.

**Technical Notes are bullets, and they hold what this session revealed.** Not a restatement of standing Assist scope, the out-of-scope list, the delivery model or the resource types, all of which already live in the account profile and CLAUDE.md and do not need re-recording every time they are presented to someone. Record what was actually put to this customer, anything that qualifies or caveats a fact in the notes above, and the configuration or product detail the session produced. Then stop. Prose paragraphs here are the same failure as a narrative summary: the same content a second time, at length. **Technical Notes appear in the meeting notes file only, never on the Slack post.**

**The failure this replaces**: the ZM WIP of 12 August 2026, an 18-minute session, first drafted as four paragraphs of narrative summary plus 11 key items plus 4 decisions, where the real content was 3 decisions and 3 key items. It took four rounds of review to strip back.

**And the failure the two rules above replace**: the PBE reset WIP of 13 August 2026, drafted with the streamlining rules followed on the content but with 8 action items where one owner had a single piece of work, and Technical Notes as six prose paragraphs, most of it standing Assist scope already in the profile. The structure was right and the discipline was not, which is why the rules now name Next Steps and Technical Notes explicitly rather than leaving them to inference.

**Attendees is one bullet per organisation, first names only, no roles or titles.** Same format as the Slack `attendees` field, so there is one shape to maintain rather than two. Where two people in the same meeting share a first name, disambiguate with the surname initial (`Paul C`, `Paul E`) and use that same short form everywhere in the notes. Set 5 August 2026: the Cotality WIP had Paul Churchill on the customer side and Paul Eccarius on the Zendesk side, and plain "Paul" on both lines was unreadable.

**No footnote under Attendees.** Session length, room-label conflation and transcript quality are not attendee information. Leave them out entirely.

**And they do not move to Technical Notes instead** (set 21 August 2026, on Lexie's instruction: "that note is not needed in the technical notes coz its more about the transcript reading and notes writing than anything to do with the discussion. Make sure this is not reflected in this section moving forward"). **Technical Notes is about the discussion, not about the recording of it.** Nothing about caption channels, speaker labels, who a duplicated audio track belongs to, gaps in the transcript or how the notes were assembled belongs in that section or anywhere else in the notes.

**Where transcript uncertainty genuinely changes a fact, the fact itself carries it inline** and is marked `(inferred)` per the Step 3 rules, or it is raised as a question at Step 4 and resolved before saving. It never becomes its own note about the transcript.

**Timeline is a dated timeline, not a second task list** (set 5 August 2026). Every line starts with a date, or with a relative marker where the transcript gives no date ("after the AU clean-up", "on Flax's return"). Include the next WIP, any scheduled sessions or events, and the account's contract or renewal dates where they are known.

**Anything with an owner belongs in Next Steps and must not be repeated here.** The old wording ("what happens next / upcoming milestones / next meeting date") produced a section that was Next Steps rewritten without the owners: on the ZM WIP of 5 August 2026, five of seven bullets were duplicates. The test before writing a line: does it name a person? If yes, it is an action, so leave it out. The only thing this section uniquely owns is the calendar, and the renewal dates in particular are usually the most useful line in it.

**Do not pad Timeline to fill the template.** On a tightly focused WIP there may be only two dates worth carrying, and two lines is then the correct output. Short and non-redundant beats complete-looking. Same reasoning, same date.

#### Output 2: Slack Update (For Accounts Team)

The Slack update is posted via a Workflow Builder webhook using `--fields` mode (see Step 7). Generate the update as **content only** for these fields — all formatting (emoji, dividers, bold headers, spacing) lives in the workflow template, so do NOT add markup here.

**Nine fields, and that is the whole post** (restructured 15 September 2026, replacing the five-field shape set 21 August):

- **title**: `[Client Name]  |  [Meeting Type], [Date]`
- **engagement**: session sentiment, one or two sentences. Renders under the 🤝 Engagement header
- **attendees**: one bullet per organisation, first names only, no roles: `•  [Org]: name, name\n•  Zendesk: name`. Where two attendees share a first name, add the surname initial to both (`Paul C`, `Paul E`)
- **account_outlook**: one or two sentences giving the overall commercial read of the account. Renders under the 📈 Account Outlook header
- **active_workstreams**: numbered workstream sections with label-led bullets. Renders under the ⚙️ Active Workstreams header. Replaces the old `key_items` field
- **emerging_work**: bullets, one per emerging item. Renders under the 🔜 Emerging Work header
- **assist_hours**: current milestone consumption with as-at date. Renders under the ⏱️ Assist Hours header
- **next_actions**: owner-grouped actions. Renders under the ➡️ Next Steps header
- **timeline**: dated timeline, no people. Renders under the 📍 Timeline header

**⚠️ Template dependency.** The Workflow Builder template in Slack must be updated to render these nine fields. The old template rendered five fields (`title`, `health`, `attendees`, `key_items`, `next_actions`) plus a static `Watch items in the thread 🧵` line. That line is removed. Until the template is updated, the post will not render correctly. This is a manual step in Slack, not something this skill can do.

**⚠️ `health`, `key_items`, `focus`, `overview` and `watch_items` no longer exist. Do not write them and do not send them.** `health` became `engagement` (sentiment, not rating). `key_items` became `active_workstreams` (numbered, label-led). `focus`, `overview` and `watch_items` were removed on 21 August 2026. The watch-items thread reply (old Output 2b) was removed 15 September 2026, and its content moved into `account_outlook`.

**Why this is flagged rather than just deleted from the list.** The old field shape survived in this file for six days after the template changed in August, so a WIP processed in between was drafted to a layout Slack could no longer render. Anything reading like the old post (a `health` rating line, a flat `key_items` bullet, a watch-items thread) is the stale shape reasserting itself.

**engagement field — session sentiment:**
One or two sentences on how this session felt: was the energy good, was there resistance, was the customer distracted, did they push back. **This is not the health rating.** The rating (🟢/🟡/🔴) lives in the profile's Assist Engagement section (Step 6D) and is not repeated here. The engagement field is the ephemeral read that does not exist elsewhere.

Example value: `Strong session. Rhys and Paul C aligned on the migration approach and the AI committee strategy. Rhys pushing hard on the deadline move.`

**Judge it on the session, not on the account.** A warm meeting does not mean a green account, and a tense meeting does not mean a red one. The rating is structural (scope, hours, sponsor engagement, delivery risks) and sits in the profile. The sentiment field is about what happened in the room today.

**This is a judgement call — always show the proposed sentiment to Lexie at the approval step (Step 4) and let her adjust before posting.**

**account_outlook field — the overall commercial read:**
One or two sentences giving the overall commercial read of the account: where it stands and what it hinges on. Not session sentiment (Engagement owns that), not the renewal rating (the profile owns that), and not a restatement of the workstream Problems. The guardrail against drifting into a workstream restatement: if a sentence only repackages what an Active Workstreams Problem already said, cut it and write the higher-level read instead. Where there is nothing to say, send an empty string and the template will omit the section.

**This replaced the risk-bullet format on 17 September 2026.** The risk bullets used to duplicate the workstream Problem lines almost word for word. The commercial read still lives in the post body, not in a thread (the watch-items thread was removed 15 September 2026). There is no Output 2b and no thread to paste.

**Nothing in the Slack post throws a colleague under the bus** (set 5 August 2026, and this one is absolute). The account channel has the TAM, the CSM, the AE and often managers in it. A line that is factually correct can still land as Lexie publicly correcting a colleague. Write the state, not the person: `The Flow Builder deadline is still unconfirmed and needs pinning down` carries the same warning with nobody named. Never quote a colleague's words back at them, never count their errors, and never write "in front of the customer" or "was told". The candid version goes in the profile only (Step 6D).

**active_workstreams field — the ⚙️ Active Workstreams header:**
Numbered workstream sections, each carrying the labels that apply (Approach, Scope, Status, Problem). Approach first when applicable. Same label set and same rules as the meeting notes, but shorter: the notes carry Decision and Context labels too, the Slack post does not. Workstreams do not carry a Next bullet (Next Steps owns the actions, set 15 September 2026). The full detail lives in the meeting notes; the Slack post carries enough that a reader coming cold understands the state of each track.

**Format:** `1. [Workstream]\n•  Approach: [one to two sentences]\n•  Status: [one sentence]` — sections separated by `\n\n`. **Slack Workflow Builder does not render bold inside variable content**, so workstream headers are plain numbered text in the Slack field. The notes file uses markdown bold (`**1. [Workstream]**`) since it renders in a markdown viewer. Capitalise the first letter after each label colon (see PROSE_RULES, the colon rule). 3-5 workstreams, fewer is normal.

**Only include workstreams mentioned in this WIP's transcript.** The Slack post is confined to what was said in the session, the same grounding rule as the notes. Do not pull in other active workstreams from the profile or build-log to give the accounts team a broader picture: a workstream that did not come from this session's transcript is invented content, and it reads as verified to anyone reading the post.

**The workstream name is a deliberate exception to the PROSE_RULES "do not label an item before naming it" rule**, and the exception is named in `.claude/PROSE_RULES.md` so it does not get re-derived as a fault. The name carries information the sentence needs a moment to surface: which track this is. It is not padding in front of a subject.

The streamlining rules still apply: only what changes the work or the account, nothing entailed by another line, and no line repeating what `engagement` already said.

**emerging_work field:**
Bullets, one per emerging item: `•  [Workstream name]: [what it is and where it sits, not yet active]`. Same content as the notes' Emerging Work section, minus any items that are internal-only (see the customer-facing split in the design notes). Where there is nothing emerging, send an empty string.

**assist_hours field:**
Current milestone consumption from `milestone_hours.py`, with as-at date. Falls back to CSV with as-at date when the live connection is down. Where there is no current export, name the pressure and quote no figure.

**Where the hours figure comes from, and it is not the obvious place** (added 19 August 2026). **Any hours number that reaches the Slack post comes from the account's Salesforce export grouped by Milestone.** Never the calendar-derived hours ledger, and never the calendar month.

**Both easy answers are wrong, and they compound.** On GYG on 19 August 2026 the ledger read **13.25h** and a calendar-August view read the same, while the actual milestone stood at **21.50h of 28h**. Two independent errors: Month 21 opened on **2 August** rather than the 1st, so a calendar view starts in the wrong place, and **8.00h of the milestone was a Configuration Specialist's work that the calendar never saw**, because the ledger is built from Lexie's own diary. A WIP processed that morning would have posted a confident capacity line that was 37% light, on an account where the accounts team is already discussing a paid uplift.

**Quote the export's as-at date alongside the figure.** An export is a snapshot and the most recent week is usually missing from it, which is the week that decides whether the month is tight. A figure without its date reads as current no matter how old it is.

**Where there is no current export, name the pressure and quote no figure.** "Five instances are drawing on one 28-hour pool and the month is tight" is honest and useful. A number taken from the ledger because it was the one to hand is worse than saying nothing, because it reads as verified.

**next_actions field — the ➡️ Next Steps header:**
Owner-first actions, one line each: `•  Owner: what they will do`. Group by owner with sub-bullets where an owner has multiple items (`•  Lexie:\n    ◦  item one\n    ◦  item two`). Combine owners working the same item rather than splitting into two near-identical bullets.

**This is not the notes' Timeline section.** The Slack field is owner-first actions; the notes' Timeline is a dated timeline naming nobody. Writing either one into the other's place is wrong in both directions.

**timeline field — the 📍 Timeline header:**
Dated timeline, no people. Same content as the notes' Timeline section: every line starts with a date or relative marker, and anything with an owner belongs in `next_actions` instead. Include the next WIP, scheduled sessions, and the account's contract or renewal dates where known. Do not pad: two lines is correct on a tightly focused WIP.

**Style Guidelines:**
- Write from MSC (Managed Services Consultant) perspective
- Professional but direct, grounded, practical — no fluff
- **No first-person** ("I", "my", "we did") — use neutral phrasing (e.g. "now being picked back up", not "I'm picking it back up")
- Focus on outcomes and actions, not meeting mechanics
- No vague statements like "making progress" or "we discussed"
- Australian English spelling
- 3-5 Active Workstreams sections max. Each carries only the labels that apply, with Approach first. The full detail lives in the meeting notes; a workstream that grows past four bullets on the Slack post is burying the items that do need reading.
- Next Steps: one line each, grouped by owner. Combine owners where they are working the same item.
- No `health`, `key_items`, `focus`, `overview`, `watch_items` fields. All have been removed from the template.

**What to include:**
- What was decided or discovered
- What action was taken or will be taken
- Who owns it

**What to exclude:**
- Meeting mechanics ("we discussed...")
- Vague progress statements
- Already-completed items unless context for what's next
- Internal team chatter

#### Output 3: Action Items (Next Steps section)

Action items live in **one place only, the Next Steps section of the meeting notes**. There is no separate action-items output and no restated list at the approval step (set 5 August 2026, see Step 4).

**What qualifies as an action item.** All four must be true:
- It is a discrete piece of work that has not been done yet
- It has a named owner, or a clearly implied one from the conversation
- It relates to Zendesk configuration, troubleshooting, delivery or consulting work on this account
- It came out of this meeting, not a standing habit

**The three tests to apply before writing one, all set 5 August 2026 on the Cotality WIP:**

- **The distinct-work test.** If the item is a step *inside* another item, or the planning meeting *for* another item, it is not a second action. Write the piece of work, not the calendar slot in which it gets discussed. The failure: "Recreate the Valuations AU flows in the sandbox" (Lexie) and "Set the game plan and structure for the sandbox rebuild" (Lexie and Paul, at their existing catch-up) were logged as two items, and the second is how the first gets started.
- **The no-invented-dates test.** Only write a due date the transcript actually gives, or one that follows unavoidably from a stated event ("before the 25 August webinar"). If nobody said when, leave the field off entirely. Do **not** write `Due: TBD` and do **not** derive a date from a meeting in the diary. A date nobody committed to reads as a commitment once it is in the profile and the daily brief.
- **The account-work test.** It has to be work on the account. Courtesy items, admin between Zendesk people, and things someone asked for in passing are not action items, even when a person genuinely asked. The failure: "Send Rhys a link to the Showcase recording" was logged from Rhys asking "someone please send me a link", which is not Assist delivery work and does not belong in the notes at all.

**Don't include:**
- Generic "follow up next week" items
- Already completed tasks
- Discussion points without clear actions
- Anything failing one of the three tests above

Format each one in the notes as:

```
- [ ] **[Task]** · Owner: [Name] · [Due: [Date] — only if a date was stated] · [Brief context]
```

### Step 4: Display for Review

**The one rule that matters here: Lexie has to read this to approve it, so it must be readable.**

Present all three outputs as **normal prose, headings and bullets**. Do NOT wrap them in code blocks or box-drawing characters. Code blocks do not wrap in the terminal, so every line runs off the right edge behind a horizontal scrollbar, and something Lexie has to drag sideways to read cannot be signed off.

**Never show the nine webhook field names** (`title`, `engagement`, `attendees`, `account_outlook`, `active_workstreams`, `emerging_work`, `assist_hours`, `next_actions`, `timeline`). Those exist only because the Slack Workflow Builder webhook needs them as JSON keys in Step 7. They are internal plumbing. Show the Slack update the way it will **read when posted**, with real headings, not the payload structure. Showing the field names with their values in code blocks is the specific failure mode to avoid: it happened on the Cotality WIP of 29 July 2026 and was unreadable.

Layout:

---

**Meeting notes**

[The notes rendered as markdown: heading, then sections with bullets. Not in a code block.]

**Slack update**

[How the post will read once the workflow template renders it. Use the section names Lexie will see, in this order: the title line, **Engagement**, **Attendees**, **Account Outlook**, **Active Workstreams**, **Emerging Work**, **Assist Hours**, **Next Steps**, **Timeline**. Not the JSON keys.]

**Do not restate the action items here.** They are already in the Next Steps section of the meeting notes directly above, and repeating them makes Lexie read the same list twice to approve it once. The restated list existed to seed Asana cards; that job now sits with the Asana work, which has to decide for itself which items are real tasks worth logging. Removed 5 August 2026.

---

**Questions and inferences**

List anything Step 3 could not resolve from the transcript, before asking for approval. Two kinds:

- **Questions**: a detail that was genuinely unclear, quoted as said, with what is missing. "Sally mentioned 'the session next week' at 14:02, no topic or attendees stated. Which session?"
- **Inferences**: anything marked `(inferred)` in the outputs above, listed here so it is easy to scan rather than hunt for.
- **Diversions**, added 19 August 2026 with the Step 6C ownership gate: any action item that will NOT become a checkbox in Section 11, named, with where it is going instead. "Sofie to book the onsite reset → `Waiting on: Sofie` on the onsite prep task, not a row of its own." "The September WEM handover → dated Watch bullet in Assist Engagement."

**Why diversions belong here.** The gate runs at Step 6C, after this approval, so without this line an item leaves Section 11 without Lexie ever seeing the decision. Section 11 is a curated section and the rule from 8 August 2026 is that nothing moves out of one without her present. If nothing was diverted, say so rather than staying silent, because a silent version and a session where everything was Lexie's own work look identical.

If there are none, say `No open questions, nothing inferred, nothing diverted.` **Do not omit this block**, because a silent version and a genuinely clean transcript look identical, and that is the whole problem it exists to solve.

Ask: **"Approve these outputs? (yes/edit/cancel)"**

If **edit**: Ask what needs to be changed, regenerate that section
If **cancel**: Stop, don't save anything
If **yes**: Proceed to Step 5. **Resolve the questions first** if any were raised, since an unresolved question saved into a client profile becomes a fact nobody flagged

### Step 5: Save Meeting Notes

1. Generate filename: `YYYY-MM-DD_[CODE]_WIP_Notes.md`
2. Construct full path to Processed Notes folder
3. Save meeting notes to that path
4. Confirm: "✅ Meeting notes saved: [filename]"

### Step 6: Update Account Profile

**File to update**: `[Client folder]/CB_[CODE] | Profile/[code]-account-profile.md`

**Updates to make:**

#### A. Update Last Modified Timestamp (Bottom of file)

Find: `_Last major profile update: [old date]`

Replace with: `_Last major profile update: [new date] (WIP [meeting-date])`

Keep previous as: `_Previous update: [old date]`

**This line is read by a machine, so it is not decoration.** The daily brief's Step 2c decides whether the account is flagged stale by reading this one line, so a hand-written `_Updated [date]_` note added above it without moving this date makes the brief report the account staler than it is. ZM read a day stale for five days that way, found 4 August 2026. **Whenever a stamp is added to the footer, this line moves too.** `python3 .claude/scripts/check_profile_dates.py` verifies it across all seven profiles and is check 8 of `drax-health`.

#### B. Add to Section 10: Recent Activity

Find: `## 10. Recent Activity (Last 2 Weeks)`

Extract week from meeting date (e.g., "Week of 9 July 2026")

Create entry:
```markdown

**From WIP ([meeting-date])**:
- [Key point]
- [Another key point]
- [Link to the processed notes]
```

(Source these from the notes' **Active Workstreams and Emerging Work**. Not from the Slack post: `engagement` is two sentences of sentiment and `active_workstreams` is the trimmed version, so neither carries enough to build profile bullets from. The notes are the fuller record and they are the right source.)

**The profile is where the detail the notes cut goes** (set 12 August 2026). The notes are deliberately streamlined, so Recent Activity is not just a copy of them: it can run longer, and it is the right home for the reasoning behind a decision, the customer's own words, and context that explains why a piece of work costs what it does. The test is different in each place. The notes answer "what happened and what changes", the profile answers "what will I need to know about this in a fortnight". Anything cut from the notes for length rather than for irrelevance belongs here.

**Where to insert:**
- If matching week heading exists: Add under that heading
- If no matching week: Create new week heading and add entry
- Always add before next week heading or next section

**Then trim (keep the section true to its "Last 2 Weeks" title):**
- After adding the new entry, remove any week-heading blocks whose date is **older than 14 days** before the meeting date. Delete the whole block (heading + its bullets/sub-entries).
- **Never trim the two most recent week blocks**, even in a quiet fortnight — always keep at least the latest two so the section is never empty.
- This trims Recent Activity only. Section 11 (Next Actions) is NOT date-trimmed: open actions stay until ticked. Finished rows are swept out by step C2 below, which replaced the old "can be pruned once they're a couple of weeks old" guidance on 14 August 2026.
- The full history is preserved in the client's Slack Summaries `_ARCHIVE.md`, so trimming here loses nothing.

#### C. Add to Section 11: Next Actions & Follow-ups

Find: `## 11. Next Actions & Follow-ups`

**First decide whether each item belongs in Section 11 at all** (the ownership half of the Section 11 restructure, added 19 August 2026). **The test is whether Lexie could tick it herself.** If she could not, it is not a checkbox, and it goes to one of two other places:

- **Someone else's work** stays in Section 11 as a `Watch:` row carrying a date. It does **not** become a `Waiting on:` line and it does **not** leave the section.
- **Pure awareness**, meaning nothing is owed by anyone and no work of Lexie's is attached, is not a checkbox at all. It goes under `**Parked and low priority**:` as a plain bullet, or as a dated Watch bullet in the `## Assist Engagement` section (step D below).

**⚠️ The first of those two bullets reverses the design of 8 August 2026, on Lexie's call of 19 August.** The old rule sent every non-Lexie item out of Section 11 into a `Waiting on:` line. It was written up in `agent-roadmap.md` and it was not implemented. **The reason it was reversed is that a `Waiting on:` line carries no date, so it never ages and nothing ever raises it.** That is precisely how four GYG rows sat under a heading reading `IMMEDIATE (This Week)` from 30 July to 18 August without being noticed. A `Watch:` row with a date is read by `harvest_tasks.py`, ages like any other row, and gets reframed into an ask Lexie owns. Do not reinstate the old rule from the roadmap file.

**Why this rule exists.** Measured on 8 August 2026, **24 of 97 open rows named someone other than Lexie**, so they were checkboxes with no way to close: they cannot be ticked, they never age out, and they make the section longer without making it more useful. Every one of them was recording something real, which is why they go somewhere rather than being dropped.

For each item that survives the test, add one of three forms:

```markdown
- [ ] **[Task title]** · Due: [YYYY-MM-DD] · Owner: Lexie · Status: Not started
- [ ] **Watch: [what someone else owes]** · Due: [YYYY-MM-DD] · Owner: [their name] · Status: [what they said, and when]
- [ ] **Hold: [parked task]** · Review: [YYYY-MM-DD] · Owner: [Name] · Status: On hold [date], because [reason]
```

**Which of the three, decided by one question: whose action is it today?**

| Form | Use it when | What the brief does with it |
|---|---|---|
| Plain row | Lexie's to do | Competes for a top-priority slot, sorted on `Due:` |
| `Watch:` | Someone else owes it | Reframed into an ask Lexie owns, and chased |
| `Hold:` | Parked, nobody's action today | Excluded from Next Actions and from top priority entirely |

**Getting `Watch:` and `Hold:` the wrong way round is the common mistake and it fails in both directions.** A parked row marked `Watch:` gets chased and so un-parked by accident. Someone else's row marked `Hold:` stops being chased at all. Full definitions in `daily-brief/SKILL.md`, which is where the brief reads them from.

**Dates must be ISO, `2026-08-14`.** "14 August 2026", "before end August" and "when Bron returns" are all invisible to `parse_due()`, so the row never ages and never gets raised. Eight rows were found in that state on 19 August 2026.

**A `Hold:` row must carry a `Review:` date, and the brief names any hold that lacks one every run.** A hold with no date is a hidden task, not a parked one. Anchor it to something real (a booked WIP, the playback, the person being waited on) and put that reason in brackets, because `2026-09-08 (the GE WIP with Sally)` explains itself and a bare date does not. **Where there is no real anchor the default is the first Friday of the month**, which is when the health note is due anyway. Use `Review:` rather than `Due:` on a parked row: they are read by the same parser, but a parked item has no deadline, so `Due:` there reads later as a missed date.

**`Owner:` on a plain row is always Lexie, and that is the point rather than a redundancy** (Lexie's call, 19 August 2026). A visible `Owner: Lexie` makes the ownership test self-enforcing: another name on a row with no `Watch:` prefix is the signal that the row failed the test.

**Where the row goes depends on the shape the profile is already in. Check before inserting.**

**Group by source, never by time.** A heading naming where the item came from, `**From the WIP (12 August)**:`, stays true forever. A time heading, `IMMEDIATE (This Week)` or `SHORT-TERM (Next 2 Weeks)`, becomes false the moment nothing gets done, and then presents parked work as urgent every morning. Urgency is carried by `Due:`, which the brief sorts on, so the heading does not need to carry it. Two headings that are not source-based still earn their place: `**Parked and low priority**:` and `**Account admin**:`.

So: **insert a new row under the source block for this WIP**, creating that block at the top of the section if this is the first item from it. Newest source block first.

**Never create a time-based heading, and never create a status or initiative grouping.** The original design called for status headings above initiative groups with Ad hoc last; that shape was **not built and is not what to write** (Lexie's call, 19 August 2026, taken because initiative names were to be realigned to the Asana board later and the board's state is unknown). Source blocks are the live shape on all four accounts.

**Correcting two lines that were true when written and are not now**: GYG was restructured on 19 August 2026, which is where the merged `Parked and low priority` heading came from, and it replaced `SHORT-TERM (Next 2 Weeks)`, `ON HOLD` and `FYI / watch`. Zip, Cotality and PacBlue have had the row-level pass (prefixes, review dates, ISO dates) but not a heading merge, because none of them carried a time-based heading in the first place, verified by grep on 19 August. So there is no old-shape branch left to match: write source blocks everywhere.

(Use middot `·` as the separator, not hyphens.)

#### C2. Sweep the finished rows out of Section 11

**Do this after step C, in the same sitting, and never on a schedule.** Section 11 is a curated section and moving a line deletes it from one, so this runs with Lexie present and she sees the list before anything is written. That is her rule from 8 August 2026.

Run the dry run first, always:

```
python3 .claude/scripts/sweep_completed.py --source [CODE]
```

It lists every `- [x]` and `- [-]` row it would move, with the completion date it read. **Two rules decide what moves, both Lexie's from 14 August 2026**: a dated row moves once its completion date is more than 14 days old, and an undated row moves on sight. The second rule exists because 31 of 80 finished rows carried no completion date when this was built, so a date-only rule would have left a residue that never cleared.

Show her the count and any ⚠️ lines, then apply on her yes:

```
python3 .claude/scripts/sweep_completed.py --source [CODE] --apply
```

It backs the profile up to `Claude | Admin/.backups/` before it writes, appends each row to `Claude | Admin/COMPLETED.md` under the current month with `Source:` and `Archived:` fields, and cuts it from the profile.

**What the ⚠️ lines mean, and why they are not fixed automatically.** The script carries indented continuation lines with their row, so a `Waiting on:` line written underneath a task goes with it. It deliberately does **not** touch a flush-left line following a row, because on these profiles the next line is as likely to be the following group's lead-in as a continuation, and swallowing a group heading would be silent damage. So it flags the row and leaves the line. Read it and move it by hand if it belonged to the task.

**Never sweep a measured deliverable.** The script flags any row that reads like a health note, playback, monthly pack, hours report or AI training. A measured deliverable is only ever ticked in `DELIVERABLES.md`, so a checkbox for one in a profile is already a fault, and sweeping it hides the fault instead of fixing it. Raise it with Lexie rather than moving it.

**What this does to the Monday wins harvest: nothing, by design.** Step 3c of the daily brief reads the profiles for last week's ticks *and* the archive for rows swept in the last week, so a completion swept on the Thursday is still found on the Monday. Rows tagged `Backfill: first sweep` are excluded, because their archive date records when a long-finished backlog was moved rather than when the work happened.

#### D. Record the Assist Engagement rating (this WIP)

The profile holds the **candid, full version** of the account read. Slack gets the trimmed, commercially actionable version; the profile gets everything, including the material deliberately kept out of the channel (see the exclusion list in Output 2b).

Look for an `## Assist Engagement` section near the top of the profile (below the ATTENTION block). If it doesn't exist yet, create it. Prepend a dated entry, newest first:

```markdown
## Assist Engagement

**[meeting-date]** — 🟢/🟡/🔴 · [unchanged since [date] / up from 🟡 / down from 🟢]
[One or two sentences, no more: why this colour. Nothing else.]

**Watch**
- [watch-item] · [date or milestone, if there is one] · [named owner, if there is one]
- [watch-item] · [date] · [owner]

**Internal friction**, awareness only: [customer-side tension that is theirs to resolve. Note explicitly that it stays out of the account channel, and when it would become Lexie's to raise.]

**Relationship**: [how the sponsor decides, standing under any reporting change, availability, anything shared in confidence.]
```

**Why watch-items are bulleted and the other lines are not.** Watch-items are a list of separate things, so they read as one. Internal friction and Relationship are each a single connected argument, and breaking them into fragments loses the reasoning that makes them worth keeping. Do not bullet those two.

**The rating line is capped at two sentences.** If the reasoning runs longer, the excess belongs in a watch bullet or in the meeting notes. The trend marker (`unchanged since [date]`, `up from 🟡`) goes on the rating line itself, not in the prose: it is the one thing a reader scans for, and the no-signal rule matters most where it is visible. Drop the marker on a first entry.

**Watch bullets carry a date and an owner where one exists**, separated by middots. This is what makes the monthly health note draftable: the standard requires a named owner and rejects "the account team", so capturing the name at WIP time saves reconstructing it a fortnight later. Write each bullet so it could become a risk line without rewriting. Where there genuinely is no owner or no date, leave it off rather than writing "TBC" — and if a watch-item has no owner at all, that absence is itself worth a sentence somewhere.

Icon only on the rating line, no word after it. Drop Internal friction or Relationship entirely if there is nothing in it for this WIP rather than writing "none".

Keep the most recent 4-6 entries in full; older ones can compress to a single dated line (date + icon only). This gives an at-a-glance trend of whether the account is strengthening or softening toward renewal.

**This section is not a health note and must not become one.** It answers a different question (would this customer renew the Assist package, judged per WIP) from the monthly health note (how is the account doing, submitted to the Account Management Spreadsheet). They can legitimately disagree: an account can be green on health while consuming 200% of its package. Do not import the Summary / Risks / Actions structure here, and do not duplicate the profile's own risks section or its next-actions list — two copies of the same risk drift apart, which is the failure that split the rating from the watch-items in the first place. The relationship runs one way: this section **feeds** the health note draft. Keep the icon vocabulary here and the plain GREEN/YELLOW/RED in the health note, so each destination gets the format it needs.

**Save the updated profile**, then confirm: "✅ Account profile updated: [filename]"

#### E. Refresh the client interest map (keeps the daily-brief radar accurate)

The daily brief's Product Update Radar matches product announcements against `Claude | Admin/client-interests.md`. That file must stay in sync with the profile, or the radar starts matching stale themes.

After saving the profile, check whether this WIP changed the client's focus areas or roadmap:
- A project started, paused, completed, or was dropped
- A shift in priority or channel direction (e.g. moved from email bot → voice)
- A new theme/technology now in play, or one no longer relevant

If so, open `Claude | Admin/client-interests.md`, find this client's row, and update its **Themes/keywords** and **Why it matters** columns to match the profile. Only touch this client's row. If nothing material changed, leave the file untouched.

Confirm one of: "✅ Interest map updated: [CODE]" or "Interest map unchanged (no roadmap shift this WIP)".

#### F. Update the project master record, where the session touched a tracked project

**Check `CB_[CODE] | Projects/` before finishing.** Where a subfolder holds a project master record, that file is the source of truth for that project, not the profile. If this WIP moved the project, it gets updated in the same pass as the notes and the profile, never later.

To find the master record: `grep -r "DRAX_PROJECT_MASTER_RECORD" "Claude | BoB/[NN CB | CLIENT]/CB_[CODE] | Projects/" 2>/dev/null`. The marker is an HTML comment line near the top of the file: `<!-- DRAX_PROJECT_MASTER_RECORD -->`. If grep returns nothing, no project is tracked for this account.

What goes where, and it matters because two copies of the same fact drift apart:

| Content | Home |
|---|---|
| Build status, agreed design, configuration values, open items, decisions | The project master record |
| Account state, and a link to the master record | The profile |
| What was said in the session | The meeting notes |

So the profile says "design settled 27 August, record in `X_Master.md`" and never restates the design itself. If you find yourself copying a routing table, a field mapping or a config value into the profile, it belongs in the master record instead.

Update these sections of the master record from this session:
- **Activity Log** — a dated entry, newest first, linking back to this WIP's processed notes
- **Open Items** — move anything the session answered into the closed table with the date and the source. Leave it in place, do not delete it
- **Decisions Log** — anything settled, with who decided and when
- **Agreed Design** and **Build Status** — where the session changed either

Then check the profile does not now restate what the master record holds, and trim it to a pointer if it does. **Removing content from the profile needs Lexie present**, so show the lines and ask before cutting.

Confirm one of: "✅ Project record updated: [filename]" or "No tracked project touched this WIP".

### Step 7: Post to Slack

Post the Slack update using the locked helper script (it only ever sends to #lexie-assistant) in **`--fields` mode**:
```bash
/Users/alexis.smith/.claude/scripts/post-to-slack.sh --fields '{
  "title": "...",
  "engagement": "...",
  "attendees": "•  ...\n•  Zendesk: Lexie",
  "account_outlook": "One or two sentences giving the overall commercial read of the account, what it hinges on.",
  "active_workstreams": "1. [Workstream]\n•  Approach: ...\n•  Status: ...\n\n2. [Workstream]\n•  Status: ...",
  "emerging_work": "•  [Workstream]: ...\n•  [Workstream]: ...",
  "assist_hours": "18.25h of 28h (65%) in Month 11 as at 8 September, per the Salesforce export. ...",
  "next_actions": "•  Lexie:\n    ◦  ...\n•  Paul E:\n    ◦  ...\n    ◦  ...",
  "timeline": "•  15 September — QA session\n•  ~16 September — Next WIP"
}'
```

**How this works (do not deviate):**
- This is a **Slack Workflow Builder webhook**, NOT a classic incoming webhook. It maps the JSON keys to named variables defined on the workflow trigger. Do NOT send Block Kit / `--blocks` (the workflow fails with "problem with how the workflow is set up") and do NOT send plain `text` for WIP updates.
- **Nine keys, and they MUST match the workflow variables exactly**: `title`, `engagement`, `attendees`, `account_outlook`, `active_workstreams`, `emerging_work`, `assist_hours`, `next_actions`, `timeline`. The template must be updated in Slack to declare these variables before this will render.
- **Do not send `health`, `key_items`, `focus`, `overview` or `watch_items`.** `health` became `engagement`, `key_items` became `active_workstreams`, and the other three were removed. Treat any of the old five appearing in a payload as the stale shape leaking back.
- **All formatting lives in the workflow template** — the 🤝 Engagement, 👥 Attendees, 📈 Account Outlook, ⚙️ Active Workstreams, 🔜 Emerging Work, ⏱️ Assist Hours, ➡️ Next Steps and 📍 Timeline headers, the calendar icon on the title, dividers, bold labels, spacing. This script sends **content only**. Do NOT add `*bold*`, dividers, or section-marker emoji into the field values. (The workstream names and label prefixes in `active_workstreams` ARE content — include them.)
- Use `•  ` (Unicode bullet + two spaces) with `\n` between items in `account_outlook`, `emerging_work`, `next_actions` and `timeline`. Use `\n\n` between numbered workstream sections in `active_workstreams`.
- Escape single quotes/double quotes properly in the JSON argument.

After posting, confirm: "✅ Posted to #lexie-assistant"

**There is no thread reply.** The watch-items thread (old Output 2b) was removed 15 September 2026. The commercial read lives in `account_outlook` in the post body. Do not present a thread for pasting.

### Step 8: Create Asana Cards

**Only run this step where the account is mapped in `~/.claude/asana-config.json` under `projects`.** Currently wired: COT (label `COT`), ZM (`ZM`), PBE (`PBE`) and the five GYG instance boards (labels `GYG-GE`, `GYG-RS`, `GYG-PX`, `GYG-Payroll`, `GYG-PS`). For GYG, pick the label from which instance the WIP covers, since GYG WIPs are per instance. Where the account is not mapped (currently AMY), skip this step entirely and leave the manual Asana pointer in Step 9.

**Guardrail: never delete an Asana card.** The script has no delete command. Do not call the Asana DELETE endpoint by any means (inline Python, curl, or otherwise) without Lexie's explicit permission. Deletion is irreversible in Asana and the board is client-facing. If a card was created in error, leave it and tell Lexie.

**Read the board first.** Run:
```
python3 .claude/scripts/asana_create.py list <CODE>
```
This prints every card on the board with its item ID (e.g. COTID-14), GID and name. The item ID is the stable cross-system reference. Do not match on card name alone, because a renamed card silently stops matching.

**Filter to Zendesk work only.** From the action items in the notes, the only candidates for Asana are hands-on Zendesk work: configuration, research, build and testing. Comms and admin (send an email, send or accept an invite, follow-ups, scheduling, timecard approvals) never become cards or comments. They stay in the notes.

**A card is an initiative, not a task.** The unit is the initiative, not the row. Classify each eligible item:

| Item shape | Asana action |
|---|---|
| A new initiative, nothing on the board matches it by meaning | Create a new card. Name it at initiative level (e.g. "QA Scorecard Translation"), not in the task wording |
| Work within an existing initiative | Add a comment to that card, referencing it by item ID. The comment text is the action item with its owner and date |
| Just the next step of work the card already describes | Skip. The card already covers it, and a comment adds noise |

**Show Lexie the plan before creating anything.** Present a table:

```
Proposed Asana actions for <CODE>:

  1. [NEW CARD]  "QA Scorecard Translation"  (would get next COTID)
  2. [COMMENT]   COTID-14  "COT Flowbuilder Answers Migration"  ← "Build the Valuations parity skeletons · Lexie · due 26 Sep"
  3. [SKIP]      "Confirm the next QA session with Paul C"  (next step of COTID-15 QA implementation, card already covers it)

Approve, edit, or skip? 
```

**Do not create anything until Lexie approves.** Writing to a board unprompted is the failure mode this step exists to avoid. If she edits the list, follow her version.

**Execute on approval.** For each new card:
```
python3 .claude/scripts/asana_create.py create <CODE> --name "Initiative name" --notes "One-line context if useful"
```
The script auto-assigns the next item ID and sets Status to New Request. For each comment:
```
python3 .claude/scripts/asana_create.py comment <CODE> --item-id COTID-14 --text "DD MMM YYYY | WIP Entry: Action item text · Owner · Due date"
```

**Comment format (set 18 September 2026).** Every comment from this step is prefixed with `DD MMM YYYY | WIP Entry: ` (e.g. `18 Sep 2026 | WIP Entry: ...`). The script posts `--text` verbatim with no prefix, so the prefix is included in the text passed, not built into the script. Where the entry has more than one distinct point, write it as a bulleted list under the prefix header, one point per line, using `•  ` (Unicode bullet + two spaces) with `\n` between items. A single-point entry stays as one line. Example of a multi-point comment:
```
python3 .claude/scripts/asana_create.py comment <CODE> --item-id GYGID-19 --text "18 Sep 2026 | WIP Entry:\n•  Implement auto-assign-to-person and Workday-first trigger priority · Lexie\n•  Assignment mapping: Workday to Jaz, iChris to Paul, Tanda to Lucy, integration to Thomas\n•  Open test: ticket naming both Workday and Tanda to confirm the second trigger does not fire"
```

**Report what landed.** After executing, list each card created (item ID, name, URL) and each comment added (item ID, card name). If nothing was eligible or Lexie skipped the step, say so in one line.

### Step 9: Display Manual Steps

Show:
```
═══════════════════════════════════════════════════════════
✅ WIP PROCESSING COMPLETE
═══════════════════════════════════════════════════════════

📂 Files Updated:
   • Meeting notes: [path/to/notes.md]
   • Profile: [path/to/profile.md]
   • Interest map: [updated / unchanged this WIP]

✅ Posted to: #lexie-assistant

📋 Next Manual Steps:

   • Asana: [show "cards created: [count], comments added: [count]" where Step 8 ran,
     or the manual pointer below where the account is not yet mapped]
     [unmapped fallback: [count] action items are in the notes; create cards manually]

═══════════════════════════════════════════════════════════
```

**Do not list the action items again here.** Where Step 8 ran, the Asana line reports what was created and commented. Where the account is not mapped, it gives the count and the manual pointer. Restating the action items a third time (notes, Step 8 plan, manual steps) was the problem (5 August 2026).

## Important Notes

- **Always use Australian English spelling** (prioritised, organised, behaviour, etc.)
- **Never guess at technical details** - capture exactly what was said in the transcript. See the three grounding rules at the top of Step 3: do not guess, surface an ambiguity as a question rather than resolving it, and mark any inference `(inferred)`. The Step 4 questions block is where both reach Lexie
- **Date formats**: Use "9 July 2026" format in prose, YYYY-MM-DD in filenames and structured data
- **If transcript quality is poor** (incomplete, garbled): Flag this to user before generating
- **If unsure about client code**: Ask user to confirm before proceeding
- **Always create backup**: If updating existing files, note what changed

## Error Handling

**Transcript not found:**
- List available transcripts in Source Notes folder
- Ask user which one to process

**Profile file not found:**
- Alert user that profile doesn't exist
- Ask if they want to create it (should be unusual - all 6 clients have profiles)

**Can't parse meeting date:**
- Use today's date
- Flag to user: "Note: Using today's date, couldn't parse from filename"

## Quality Checks

Before showing outputs for approval, verify:
- ✅ Attendees is one bullet per organisation, first names only, surname initial where a first name is shared, and no footnote underneath
- ✅ Engagement is session sentiment, not the health rating. One or two sentences on how the session felt
- ✅ Account Outlook is one or two sentences on the overall commercial read, not a restatement of workstream Problems. Omitted where there is nothing to say
- ✅ Active Workstreams has one numbered section per workstream discussed in this WIP. Each carries only the labels that apply, with Approach first when it applies
- ✅ **No workstream carries a `Next:` bullet.** Next Steps owns the actions; a Next bullet on a workstream duplicates it (set 15 September 2026)
- ✅ **Status is written only where it carries something the other labels do not**, not forced on every workstream (set 15 September 2026)
- ✅ **A one-off process decision (cadence change, meeting-format agreement) is not presented as a workstream.** It goes in Timeline (set 15 September 2026)
- ✅ Emerging Work is separate from Active Workstreams. Items identified but not yet being built sit here, not in Active Workstreams
- ✅ Nothing appears in both Active Workstreams and Emerging Work
- ✅ No line is entailed by another line
- ✅ Empty sections omitted, not filled with `Nothing to report`
- ✅ Client name spelled correctly throughout
- ✅ No placeholder text like "[TODO]" or "[Fill this in]"
- ✅ Every action item in Next Steps has an owner, is distinct work rather than a step inside another item, and is account work rather than a courtesy
- ✅ **Count the Next Steps items.** Two or three on a focused WIP, about five on a reset or kickoff. More than that means one owner's single piece of work has been split into its steps, or calendar admin has been logged as work
- ✅ Technical Notes are bullets, appear in the meeting notes file only (never on the Slack post), and hold nothing that is standing Assist scope or delivery-model content already in the profile and CLAUDE.md
- ✅ No action item carries a date the transcript did not give. No `Due: TBD`
- ✅ The action items appear once only, in the notes. Not restated at the approval step or in the manual steps
- ✅ Nothing in the Slack post names a colleague's error, quotes them back, or reads as a public correction
- ✅ Slack update is 200-400 words, **as an upper guide, not a target to fill**. A shorter post that repeats nothing beats a padded one that hits the count (5 August 2026)
- ✅ **Nine fields sent, no more**: `title`, `engagement`, `attendees`, `account_outlook`, `active_workstreams`, `emerging_work`, `assist_hours`, `next_actions`, `timeline`. No `health`, no `key_items`, no `focus`, no `overview`, no `watch_items`
- ✅ **Active Workstreams sections only cover workstreams mentioned in this WIP's transcript**, not pulled from the profile or build-log to give a broader account picture
- ✅ No fact appears in both `engagement` and the Active Workstreams sections
- ✅ **The Slack Next Steps field and the Timeline field are not confused.** Next Steps is owner-first actions; Timeline is a dated timeline naming nobody
- ✅ **PROSE_RULES: Banned phrases absent** from all outputs. No "the thing that", "worth noting", "the reason is that", "corrected...", "worth flagging", "bear in mind"
- ✅ **PROSE_RULES: No metaphors or extended comparisons.** Naming an equivalent in a clause is fine ("that's a macro"); building a picture is not
- ✅ **PROSE_RULES: Colon rule met** — first letter after the colon capitalised in label lines and Next Steps owner lines
- ✅ **Slack Active Workstreams: one to two sentences per label bullet**, enough to follow the state of the track. Not a one-line outcome, not a full paragraph
- ✅ **No asterisks in Slack field content.** Workflow Builder does not render bold inside variable content, so `*text*` and `**text**` both show literally. Workstream headers are plain numbered text. Bold is only used in the markdown notes file
- ✅ **Slack sentence caps met**: `engagement` one or two sentences, `assist_hours` one or two sentences with as-at date
- ✅ **Assist Hours figure comes from the Salesforce export grouped by Milestone**, never the calendar ledger. As-at date quoted. Where no export, pressure named and no figure quoted
- ✅ Australian spelling throughout
- ✅ Dates in correct format

## Example Invocations

```
User: "Process TIC WIP"
You: [Find latest TIC transcript, process it]

User: "/process-wip TIC"
You: [Find latest TIC transcript, process it]

User: "Process The Iconic WIP from July 9"
You: [Find TIC transcript from 2026-07-09, process it]

User: "/process-wip AG 2026-07-08"
You: [Find Accent Group transcript from that date, process it]
```

## Cost

This runs entirely in Claude Code conversation - no additional API costs.
