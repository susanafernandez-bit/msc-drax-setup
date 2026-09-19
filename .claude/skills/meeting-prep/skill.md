# Meeting Prep Skill

Prepare for upcoming meetings by pulling recent context from Slack, emails, and calendar.

## Your Task

When the user says "prep me for [meeting]" or "prepare for my [time] meeting", provide a comprehensive brief.

### Step 1: Identify the Meeting

Look up the meeting in today's calendar based on:
- Time mentioned (e.g., "2pm", "next meeting")
- Meeting name/topic
- Attendee name

**Then decide which offering it belongs to, before gathering anything.** Three kinds, with different sources and different save locations:

| Kind | Tell | Go to |
|------|------|-------|
| Assist Core client | An account named in `Claude \| BoB/` | Step 2, then the BoB save path |
| **Expert Access (EAC)** | Calendar prefix `EAC \| [CODE]`, or a client registered in `Claude \| EAC/eac.md` | **Step 2b**, then the EAC save path |
| Internal | Anything else | Step 2, then the Admin save path |

Getting this wrong is not a filing error. An EAC prep built from the Assist Core sources comes back nearly empty, because there is no Slack channel and no WIP history to read, and an empty prep reads as "nothing happening" rather than "wrong shelf".

### Step 2: Gather Context

For each attendee and topic:

1. **Check Slack activity** (last 7 days):
   - Search for messages from attendees
   - Search for topic/account keywords in relevant channels
   - Pull recent discussions or decisions

2. **Check email** (last 7 days):
   - Recent emails from attendees
   - Email threads about the topic

3. **Previous meeting notes** (if available):
   - Look for related calendar events from past weeks
   - Pull any notes or action items

### Step 2a: Read the account profile (Assist Core client)

**Added 16 September 2026.** Session activity alone is not enough for the "What's changed" section. A live item that did not come up in the last WIP still belongs in the prep, and the only way to catch it is to read the profile.

1. Read the account profile at `Claude | BoB/[NN] CB | [Client]/CB_[CODE] | Profile/[code]-account-profile.md`. The ATTENTION REQUIRED block and the "Current Projects & Status" section carry the live items.
2. Read the most recent processed notes for this account (the last WIP, plus any other session, e.g. a QA review, since that WIP). These are the sessions the "What's changed" section reports on.
3. Cross-check: list live profile items that were **not** raised in those recent sessions. These get folded into the prep separately, because they are the things Lexie would otherwise walk into the room without. A missed Flow Builder date correction, an undiscussed named objective, or a broken Zendesk commitment the customer might raise are all in this category.

The lesson this step exists for: a prep built only from session activity reported "nothing new" on OAuth, the deadline the customer still believes, and Contact Center readiness, when all three were live in the profile and none had come up in the last two sessions. The profile sweep is what stops that.

### Step 2b: Gather Context — Expert Access (EAC)

**Added 17 August 2026.** An EAC engagement has no Slack channel, no WIP history and usually no email thread beyond the original request, so Step 2's three sources return almost nothing. These are the sources that do exist. Read them in this order and stop when the prep is answerable: the engagement profile alone often is.

| Source | Path | What it gives |
|--------|------|---------------|
| Engagement profile | `Claude \| EAC/[NN] EAC \| [CLIENT]/EAC_[CODE] \| Profile/[code]-engagement-profile.md` | The whole engagement in one file. **Read this first, always.** Sections 3 (what they asked for), 5 (scope boundary), 9 (session agenda) and 10 (open actions) are the prep |
| The ticket | The `.pdf` filed alongside the profile | Their request in their own words, plus the catalog fields. Remember PDFs need the Swift PDFKit script, not `Read` |
| Delivery rules | `Claude \| EAC/eac.md` | How the session is meant to run, what is excluded, the macro sequence |
| Previous session notes | `EAC_[CODE] \| Meeting Notes/EAC_[CODE]_Processed Notes/` | Only on a second or later session. Empty before the first, which is normal |
| **TAM technical strategy / account plan** | Filed in `EAC_[CODE] \| Profile/` if it has been obtained | **The best single source on an EAC when it exists**, and it usually has to be asked for. See below |
| **Transcript of the meeting where that plan was presented** | `EAC_[CODE] \| Meeting Notes/EAC_[CODE]_Source Notes/` | Read it **with** the plan, not instead of it. The plan is the position, the transcript is the evidence, and where the plan contradicts itself the transcript settles it. It is also where the customer's own words for the problem live |
| Product position | `/z3n` | Where the agenda turns on a product detail nobody has verified yet |

**The single highest-value source is not a file: it is the customer's TA or account team, and asking them is free.** On TNG, the TA answered the current state of their routing, the real scope of the request and what was gating their activation date within minutes, and he was the person who had advised the customer to raise the EAC. That is faster than an instance review, better than inference, and **it costs the customer nothing from their entitlement**, where instance time costs them directly. So where the prep has a gap that matters, the prompt is to tell Lexie who to ask rather than to fill it with an inference. Flag it in the "Open questions" section with the name if the profile records one.

**If no TAM technical strategy or account plan is filed, say so in the prep as an action, not a gap.** On TNG that document answered the current state, the business drivers, the stakeholder map, which two people held admin access, and where the engagement sat on the customer's own roadmap, and none of the EAC intake surfaced it. So a prep for a first EAC session where no such file exists should carry one line: ask the CSM or TAM whether an account plan or technical strategy exists. Where one **is** filed, prefer it over inference for current state, and mark its date, because its instance figures age quickly and quoting a stale count to a customer is worse than not having it. **Ask for the transcript of the meeting where it was presented as well, and read both.** On TNG the deck said a feature was enabled on one slide and disabled on two others, and the transcript settled it in one sentence. It also named three of the five people on the EAC ticket, which no slide could, and it carried requests the customer raised months earlier that are still open, which are the likeliest scope creep in the session.

**Three things an EAC prep must carry that a client WIP prep does not:**

1. **Time remaining against the entitlement, stated as a figure.** Read the hours log in profile section 2. The whole engagement is 2 or 2.5 hours, so "1.5 of 2.5 hours left" changes what can be attempted in the session. Never estimate it: if the log is incomplete, say so.
2. **What is out of scope, from profile section 5.** Scope creep inside a fixed session is the main risk on an EAC, and the prep is where Lexie sees the line before she is asked to cross it in the moment.
3. **Whether going into the customer's instance is planned, and that it costs them.** Instance time draws down the entitlement whenever it happens, and the customer has to be told the trade at the time. If the agenda implies instance work, the prep says so and suggests the words.

**Do not gather these for an EAC:** Slack (there is no channel), the Asana backlog (there is none), the account health rating, hours-against-28 (there is no cap), or a Value Playback position. None of those exist for this offering, and writing "none found" for each of them makes the prep look like a failed run.

### Step 3: Create Meeting Brief

**Formatting rules for every brief, client and internal (added 16 September 2026):**

- **Bold the lead phrase of each bullet**, then put the detail as a sub-bullet underneath. This is a deliberately approved exception to the general no-nested-bullets rule in `CLAUDE.md` (Preferences for AI assistance), named here so it does not get re-derived as a fault. The exception exists because a prep is scanned mid-meeting, not read, and a bold lead with indented detail is faster to parse than a flat paragraph.
- Example:
  - **QA scorecard mockup demoed 15 Sep**
    - Test run with a critical error came back at 52%
- **List attendees with RSVP status** pulled from the calendar event (accepted / not RSVP'd / optional). Flag anyone not RSVP'd, because their absence changes the agenda.
- Keep it scannable. A prep is looked at during a meeting, not read beforehand. If a section can be cut, cut it.

**Assist Core client brief format** (use this for any named account in `Claude | BoB/`):

```markdown
## [CODE] WIP — [Start time] AEST today ([duration])

### Attendees

- [Name] (role) — [RSVP status]
- [Name] (role) — [RSVP status]

### What's changed since last [WIP/session]

- **[Bold lead]**
  - [Detail as sub-bullet]
  - [Detail as sub-bullet]

### Agenda

- **[Bold lead]**
  - [Detail as sub-bullet]

### Close with [TAM name] (internal)

- **[Item]**

### Watch

- **[Bold lead]**
  - [Detail as sub-bullet]

### Hold in reserve (likely too noisy for [duration])

- **[Item]**
```

**What each section is built from:**

- **Attendees**: from the calendar event, with `responseStatus` mapped to accepted / not RSVP'd / optional. Note who is optional and who has not RSVP'd, and what the agenda becomes if a key attendee (e.g. the customer's admin) is absent.
- **What's changed since last [WIP]**: session activity since the last meeting of this type. Read the most recent processed notes for the account (Step 2a). Report what was decided, demoed, or opened. Then fold in the live profile items the recent sessions did **not** raise (the Step 2a cross-check), so nothing live walks into the room unannounced.
- **Agenda**: what Lexie needs to cover, ordered by priority. Each item is a bold lead with the detail underneath. This is where the profile-sweep items land if they are WIP-relevant.
- **Close with [TAM] (internal)**: open items owed by the Zendesk TAM that Lexie should close in the room but not necessarily in front of the customer. Omit if there are none.
- **Watch**: things to be careful about in the room. Sensitive framings (a non-disruptive mandate, a declined project, a date that must not be quoted), colleague-sensitive topics, and customer-side risks that could surface. Be aware, do not lead with.
- **Hold in reserve**: live but lower-priority items that would overload a short meeting. Carried so Lexie can raise them if time allows. Omit if empty.

**EAC brief format** (use this instead of the format above when Step 1 resolved to Expert Access):

```markdown
# EAC Prep: [Client] | [Session name]
**Time**: [Start - End] AEST ([their local time and city])
**With**: [Attendees]
**Zoom**: [Link if available]

---

## Where this engagement is up to

[Two or three lines: the catalog item, which session this is, and what has happened so far. From profile sections 1 and 11.]

**Entitlement**: [X.X of Y.Y hours used, Z.Z remaining]. [Say plainly if the hours log is incomplete.]

## What they asked for

[From profile section 3, in their terms. Flag any mismatch between the request and the catalog item that was sold, because it changes how the session runs.]

## Agenda for this session

[From profile section 9. Note whether it has been sent to the customer.]

## Out of scope, if it comes up

[From profile section 5. The specific things this item does not cover, in the words Lexie would use to say so.]

## Instance access

[Whether instance work is planned, that it draws down their hours, and the sentence to use when asking. Omit only if no instance work is possible in this session.]

## Open questions to resolve

[From profile section 10, plus anything the ticket left unclear.]

---

*Generated at [time] AEST*
```

**Why this format is different rather than the standard one with empty sections.** An EAC engagement is fixed-scope and finite, so the questions worth answering before a session are what is left, what was bought, and where the line is. The standard format's Slack and email sections would be empty every time, and a prep full of empty headings trains you to skim it.

### Step 4: Save and Display

**Every filename ends in `_Prep`** (set 5 August 2026). The folder name is not enough: opened from a search result, a recent-files list or a Drive notification, a prep brief and a processed WIP note are indistinguishable, and the two say very different things about whether a meeting has happened yet. This mirrors the `_Notes` suffix `process-wip` already uses, so the pair reads as a pair. The nine files that predate this rule were renamed on the same date.

**Save location depends on whether the meeting is client-specific:**

- **Client-specific meeting** (a named client account is the subject — TIC/The Iconic, GYG, AG/Accent, EH/Employment Hero, COT/Cotality, ZM/Zip, PBE/Pacific Blue Energy, AMY/Amaysim): save into that client's folder at
  `Claude | BoB/[NN] CB | [Client]/CB_[CODE] | Meeting Notes/[CODE]_Meeting Prep/YYYY-MM-DD_[Meeting-Name]_Prep.md`
  Create the `[CODE]_Meeting Prep` subfolder if it doesn't exist (match the `[CODE]_` prefix of sibling folders like `[CODE]_Processed Notes`).
  - TIC → `04 CB | The Iconic/CB_TIC | Meeting Notes/TIC_Meeting Prep/`
  - EH → `01 CB | Employment Hero/CB_EH | Meeting Notes/EH_Meeting Prep/`
  - ZM → `02 CB | ZipMoney/CB_ZM | Meeting Notes/ZM_Meeting Prep/`
  - AG → `03 CB | Accent/CB_AG | Meeting Notes/AG_Meeting Prep/`
  - GYG → `05 CB | GYG/CB_GYG | Meeting Notes/GYG_Meeting Prep/`
  - COT → `06 CB | Cotality/CB_COT | Meeting Notes/COT_Meeting Prep/`
  - PBE → `07 CB | Pacific Blue Energy/CB_PBE | Meeting Notes/PBE_Meeting Prep/`
  - AMY → `08 CB | Amaysim/CB_AMY | Meeting Notes/AMY_Meeting Prep/`

  **TIC, EH and AG are out of the portfolio, and their paths stay here on purpose** so an ad-hoc prep still files correctly (EH with Steven Levy from 23 July 2026, TIC with Clik Rogan from 6 August, AG with CJ confirmed 14 August). Their profiles are frozen, so prep for one of those is a read of history rather than a current account position. Do not prep one unasked off a calendar invite: those meetings run in someone else's account, and Lexie attending is not the same as Lexie owning it.

- **Expert Access (EAC) session** (a client in `Claude | EAC/eac.md`, or a calendar block prefixed `EAC |`): save into that engagement's folder at
  `Claude | EAC/[NN] EAC | [CLIENT NAME]/EAC_[CODE] | Meeting Notes/EAC_[CODE]_Meeting Prep/YYYY-MM-DD_[Meeting-Name]_Prep.md`
  - TNG → `01 EAC | TNG DIGITAL/EAC_TNG | Meeting Notes/EAC_TNG_Meeting Prep/`

  The inner folders carry an `EAC_[CODE]_` prefix where BoB carries `[CODE]_`, which is the only difference in the pattern, so derive the path rather than hard-coding a second client here when one is added. **An EAC engagement is not an account**, so do not add it to the client list above and do not let it appear anywhere an account count is read from.

  **Use the EAC brief format** below rather than the standard one, and gather from Step 2b.

- **Internal or non-client meeting** (1:1 with Kevin or anyone who can impact Lexie, team sync, enablement, etc.): save to `Claude | Admin/Admin | Internal Meetings/INT_Meeting Prep/YYYY-MM-DD_[Meeting-Name]_Prep.md`
  Internal meetings follow the same three-part structure as client accounts, using the `INT_` prefix:
  - `INT_Meeting Prep/` — prep briefs (this skill's output)
  - `INT_Processed Notes/` — cleaned-up notes after the meeting
  - `INT_Source Notes/` — raw notes and recordings

- Display summary to user
- Provide file path for reference

## Technical Notes

**Calendar lookup**: Use `mcp__google-calendar__calendar_list_events` with time range for today

**Slack search**: Use `mcp__slack__slack_search_public_and_private` with:
- Attendee names: `from:@attendee-name after:YYYY-MM-DD`
- Topic keywords: `keyword after:YYYY-MM-DD in:#channel`

**Email check**: Use AppleScript to search recent emails from attendee addresses

**Time handling**: Convert user's time reference to full datetime for calendar lookup

## Examples

User: "prep me for my 2pm"
→ Look up 2pm meeting in calendar
→ Identify it's "The Iconic | OCR UAT Check In"
→ Search Slack for messages from Kathleen, Liam, Kristine in last 7 days
→ Search Slack for "TIC" or "Iconic" or "OCR" keywords
→ Check emails from @theiconic.com.au addresses
→ Create brief with context

User: "prep me for the TNG discovery session"
→ Resolve the offering first: TNG is in `Claude | EAC/eac.md`, so this is Expert Access, not an account
→ Read `EAC_TNG | Profile/tng-engagement-profile.md` (sections 3, 5, 9, 10 and the section 2 hours log)
→ Read ticket #15121152 from the PDF beside it, using the Swift PDFKit script
→ Do NOT search Slack: there is no channel, and TNG has no client Slack presence
→ Build the EAC brief format, with hours remaining and the scope line stated
→ Save to `EAC_TNG | Meeting Notes/EAC_TNG_Meeting Prep/YYYY-MM-DD_Discovery-Session_Prep.md`

User: "prepare for my meeting with Kevin"
→ Look up today's calendar for Kevin Chong
→ Find 4pm meeting
→ Pull recent context
→ Create brief
