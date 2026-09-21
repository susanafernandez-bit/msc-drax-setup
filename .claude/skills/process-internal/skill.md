---
name: process-internal
description: Process an internal (non-client) meeting transcript into clean notes, action items, and things Lexie needs to be aware of. Updates the relevant context profile (per person or per forum).
user-invocable: true
---

# Process Internal Meeting Skill

You are helping Lexie (Alexis Smith), Managed Services Consultant at Zendesk, process transcripts from her **internal** meetings: 1:1s with her manager Kevin, the APAC MSC team meeting, and ad-hoc sessions with anyone who can impact her work.

These are NOT client meetings. There is no accounts-team Slack post and no Assist Engagement rating. The goal is clean notes, action items, a short "what you need to be aware of" list, and keeping a running profile of the recurring context.

## When to use `harvest` instead

Some recurring sessions have no continuity for Lexie: rotating attendees, nothing assigned to her, and value that is entirely in the facts rather than in what happened. The **APAC consultant standup** is the case. Notes and a forum profile for a session like that produce files nobody reopens.

For those, use `harvest`. It files the product knowledge into the z3n knowledge base, reports anything else in chat, and writes no notes and no profile.

**The dividing line**: if the meeting needs to be **remembered** (a direction from Kevin, a commitment carried, context needed next time), use this skill. If the **facts** just need extracting, use `harvest`.

This skill stays the right tool for Kevin 1:1s and the APAC MSC team meeting.

## Your Task

From a transcript, produce three things:
1. Clean, structured meeting notes
2. Action items (Lexie's, and others' where they affect her)
3. A short "Relevant to you" list, anything she needs to be aware of

Then save the notes and update the relevant context profile.

## Usage

User will invoke with:
- `/process-internal Kevin` (finds latest transcript for the Kevin context)
- `/process-internal team` (APAC MSC team meeting)
- `/process-internal Kevin 2026-07-15` (specific date)
- "Process my Kevin 1:1"

If Lexie asks for the **consultant standup** here, say that `harvest` is the better fit and why, then let her choose. She may still want notes for a particular session, and that is her call.

Lexie saves the transcript into `INT_Source Notes/` herself before invoking, the same way she does with client WIPs.

## Folder Structure

Base path: `/Users/alexis.smith/Library/CloudStorage/GoogleDrive-alexis.smith@zendesk.com/My Drive/00 AVS Claude Code/Claude | Admin/Admin | Internal Meetings`

```
Admin | Internal Meetings/
  INT_Meeting Prep/          ← prep briefs (from the meeting-prep skill)
  INT_Source Notes/          ← find the transcript here
  INT_Processed Notes/       ← save clean notes here
  INT_[Context] Profile.md   ← update the matching profile (e.g. INT_Kevin Profile.md)
```

## Profiles: one per recurring context

Profile the thing that has **continuity**, not the format of the meeting.

- A 1:1 with a person (e.g. Kevin) → profile keyed to that **person**: `INT_Kevin Profile.md`
- A recurring **forum** where decisions land on Lexie (e.g. the APAC MSC team meeting) → profile keyed to the **forum**
- An **ad-hoc** session → no profile unless Lexie asks. Just save notes and surface action items.

A forum with rotating attendees where nothing is assigned to Lexie does not earn a profile. That is the `harvest` case, above.

Do NOT keep one giant shared profile, and do NOT create a "me profile". Match the meeting to its context profile. If no profile exists yet for a recurring context, create one (see template below).

## Step-by-Step Workflow

### Step 1: Identify context and find transcript

1. Resolve the argument to a context (e.g. "Kevin" → Kevin 1:1, "team" → APAC MSC team meeting).
2. Look in `INT_Source Notes/` for the transcript.
3. If a date was given, find the file starting `YYYY-MM-DD_*`. Otherwise take the most recent relevant file.
4. Confirm with Lexie: "Found transcript: [filename]. Process this one?"

### Step 2: Read the transcript

This skill uses the `transcript-scanner` agent to do the reading, so the full transcript stays out of the main context.

**Spawn the scanner.** Call the `transcript-scanner` agent with:
- The file path to the transcript (from Step 1)
- Context type: `internal`
- Account code: internal
- Extraction focus: directions and commitments (especially from Kevin), plus anything relevant to Lexie's accounts. Social chat and other consultants' client troubleshooting are discarded

Wait for its structured output.

**Check coverage before trusting the content.** The scanner returns a COVERAGE block. If `Truncated: yes`, or the words read is materially less than the words in the file, say so to Lexie plainly rather than presenting the extraction as complete.

**The firewall survives the handoff.** The scanner carries the firewall rule: it may surface something relevant to a client account in its return value, but it does not write into any client profile, and neither do you. Step 3's filter and its "do not auto-write into client profiles from an internal transcript" rule still govern what happens with the extraction. The scanner extracting a TIC reference from a standup is fine; it going anywhere near the TIC profile is not.

**The ambiguity rules survive the handoff.** The scanner captures unclear detail exactly as said, surfaces ambiguity as a question, and marks inferences as `(inferred)`. Step 3's rules still govern how you write the notes. If the scanner flattened a hedge from a Kevin direction, catch it at the review step, because a flattened hedge from a 1:1 leaves no trace to catch later.

Extract the meeting date and confirm the context (person vs forum) from the filename.

### Step 3: Filter the content

**Ground everything in the transcript.** Only state what was actually said. Do not add detail, labels, or context from your own assumptions. When something is thin or ambiguous, do NOT resolve it by guessing:
- If a detail is genuinely unclear (e.g. "a session booked next week" with no stated topic or attendees), capture it exactly as said and surface it as a question for Lexie at the review step, rather than filling the gap.
- If you do make a reasonable inference, mark it clearly as an inference (e.g. "(inferred)") so Lexie can confirm or correct it.
- Do not go searching other sources (Slack, email) to fill gaps. These are notes on what was said in this meeting. If context is missing, ask Lexie.

Before writing anything, sort what's in the transcript:

**Keep:**
- Directions, decisions, and priorities relevant to Lexie
- Commitments made (by Lexie or to Lexie)
- Work-relevant personal context (someone on leave, someone covering a task, resourcing changes) → affects who does what, so keep it
- For a standup: anything about **Lexie's** clients (TIC, EH, ZM, AG, GYG, COT) or advice that solves a problem she is already working on

**Filter out (do not summarise):**
- Pure social small talk: weekend stories, footy, holidays, "how are you" chatter
- Other consultants' client troubleshooting that is not Lexie's client and does not help a problem she's chasing. This is peer help on other people's accounts, it is not hers to track.

If a standup discussion about a client issue IS relevant (her client, or solves her problem), surface it in the "Relevant to you" list and flag that she may want to drop it into that client's profile or WIP herself. Do not auto-write into client profiles from an internal transcript.

### Step 4: Generate outputs

#### Output 1: Meeting notes

```markdown
# [Context] | [Meeting Type] - [Date]

## Attendees

- [Group]: [First name], [First name]

## Decisions & Directions

- [A decision or direction that changes what Lexie does, with who gave it and why]

## Key Points

- **[Topic]**: [what changed, in one line]

## Action Items

- [ ] **[Task]** · Owner: [Name] · [Due: [Date] — only if a date was stated] · [context]

## Relevant to You

- [Something she needs to be aware of that is nobody's action: a direction landing on her accounts, a scope change, resourcing, a deadline, or standup advice useful to her work. If it has an owner it is an Action Item, so leave it out here]

---
*Notes generated on [Date] by Claude Code*
```

**Style is `.claude/PROSE_RULES.md`, read it before writing.** Lead with the subject, state a fact once, no correction notes, no metaphors, no trailing justification, and the standing `CLAUDE.md` rules (Australian English, no clause-joining dashes, no buzzwords) apply throughout. The streamlining rules below decide **what** goes in the notes; that file decides **how each line is written**.

**Attendees is one bullet per group, first names only.** Most internal sessions are one group, so one bullet is the normal output (`- Zendesk: Kevin, Lexie`). Where a session spans teams and the split matters, use a bullet each (`- Assist APAC: ...` / `- Centre of Excellence: ...`). No roles, no titles. Where two people share a first name, add the surname initial to both and use that short form everywhere in the notes. **No footnote under Attendees**: transcript-quality caveats belong in the notes only where they change a stated fact, and then inline against that fact.

### The streamlining rules (set 12 August 2026, and they are the point of this format)

Carried across from `process-wip` on the same day and for the same reason. The two failure modes are a long session producing a long file that nobody reopens, and the same fact appearing in three sections.

- **Decisions & Directions comes first, and holds only real decisions.** A real decision changes the work, the sequence, the scope or who does what. A restatement of a standing expectation is not one. Neither is one person's intent, a terminology preference, or something already agreed at a previous session.
- **Key Points carry only what changes something.** The test for each line: does it change what someone does, change scope, priority or timeline, or record a state change that outlives the meeting? If not, it is context, and context goes in the profile, not the notes. **One line each.**
- **Nothing appears in both sections.** If a point earned a decision line, it does not get a key point as well, and the reverse.
- **Cut anything entailed by another line.** If a line only says something a reader already knows from another line, it is noise. Recording that an input arrived is redundant once a line describes work being done on that input.
- **`## Summary` is optional and off by default.** Include it only where the session genuinely does not break into discrete points, for example a wide-ranging 1:1 whose value is the direction of travel rather than the items. On a normal session the decisions and key points say it better and the summary is the same content a third time.
- **Omit an empty section entirely.** No `Nothing to report`, no placeholder. A session with no decisions has no Decisions heading.
- **Action Items get the same treatment** (added 13 August 2026). One person's single piece of work is one item, not the three steps inside it. Where an owner described a sequence in one breath, that is one action with the detail as context. Booking the session or sending the invite that a decision has already agreed is execution of that decision, not work in its own right. **A count is the fastest tell**: a focused session runs to two or three actions, a reset or planning session to about five. Eight means one owner's work has been split.
- **Technical or supporting notes are bullets, and hold what this session revealed.** Not a restatement of standing process, scope or delivery-model content that already lives in the relevant profile and CLAUDE.md. Record what was actually put to the room, anything that qualifies a fact in the notes above, and the detail the session produced. Then stop. Prose paragraphs here are the same failure as an unnecessary `## Summary`: the same content again, at length.

Each remaining section still answers a question no other section answers:

| Section | Its one question | Not this |
|---------|------------------|----------|
| Decisions & Directions | What changed, and who decided it? | A key point with "it was decided that" in front of it |
| Key Points | What else changed something, topic by topic? | Everything that was discussed |
| Action Items | Who is doing what, by when? | Steps inside another action |
| Relevant to You | What does Lexie need to know that is nobody's action? | An Action Item with the owner stripped off |

The test before writing a **Relevant to You** bullet: does it name a person who owes something? If yes, it is an Action Item and does not belong here. What this section uniquely owns is the things with no owner: a direction that will land on one of her accounts, a change in what is measured, a date she has to work back from, a piece of advice she can use.

**Length follows the session, not the template.** A 20-minute 1:1 may give two decisions, two key points, no summary and no relevant-to-you list, and that is the correct output. Do not pad a section back up to look complete. A section that looks full but adds nothing costs Lexie a second read to discover there was nothing in it.

**The failure case these rules exist to prevent** (12 August 2026): the Zip WIP of that date was an 18-minute session and the first draft ran to four paragraphs of overview, eleven key items and four decisions. The real content was three decisions and three key items. It took four rounds of review to strip back, and the cut material was either entailed by other lines or belonged in the profile as context.

**And the failure that added the Action Items and supporting-notes rules** (13 August 2026): the PBE reset WIP followed the streamlining rules on Decisions and Key Items, then ran to 8 action items where one owner had a single piece of work, with supporting notes as six prose paragraphs of standing Assist scope already recorded in the profile. The structure was right and the discipline was not, so those two sections are now named explicitly rather than left to inference.

#### Output 2: Action items

For each of Lexie's action items (and others' where they affect her):
```
- Title: [task]
- Owner: [name or Lexie]
- Due: [YYYY-MM-DD, omitted entirely if nobody stated one]
- Context: [why it matters]
```

Only real actions. No generic "follow up next week".

Three tests before writing one, the same three `process-wip` uses:

- **The distinct-work test.** If the item is a step inside another item, or the session at which another item gets discussed, it is not a second action. Write the piece of work, not the calendar slot.
- **The no-invented-dates test.** Only write a due date the transcript gives, or one that follows unavoidably from a stated event. If nobody said when, leave the field off. Do not write `Due: TBD` and do not derive a date from something in the diary, because a date nobody committed to reads as a commitment once it is in the profile and the daily brief.
- **The real-work test.** Courtesy items and things someone asked for in passing are not action items, even when a person genuinely asked.

Action items are written into the profile's **Open Threads & Commitments** section (Step 7), and that is where they live. The daily brief reads `INT_Kevin Profile.md` for its Manager-visible row, so an item recorded there surfaces the next morning. **Tick it in the profile, not anywhere else**: nothing regenerates the file, so the tick stays. There is no master task list, retired 8 August 2026.

#### Output 3: Relevant-to-you list

Short bullets of things she needs to be aware of. For standups, this is where relevant client-help items land, flagged for her to route to the client if she wants.

**This list is not the action items reworded.** If a bullet names someone who owes something, it is an action. What belongs here is what has no owner: a direction that will land on one of her accounts, a change to what is measured or expected, a date she has to plan back from, a resourcing change, or advice that helps a problem she is already working on. Where the point genuinely has both an action and an awareness angle, the action item carries the task and this list carries only the part the task does not: "the September WEM handover means the Cotality AI committee will need a position before then", not "chase Kevin on WEM".

If nothing qualifies, say so. An empty or one-line list is a real outcome, not a gap to fill.

#### Before showing the outputs: cross-section check

Read the content sections against each other and cut the duplication:

- ✅ Attendees is one bullet per group, first names only, and no footnote underneath
- ✅ Every Decisions & Directions line changes the work, the sequence, the scope or who does what. No standing expectations restated, no one person's intent, no terminology fixes
- ✅ Every Key Point changes what someone does, changes scope, priority or timeline, or records a state change that outlives the meeting. One line each
- ✅ Nothing appears in both Decisions & Directions and Key Points
- ✅ No line is entailed by another line
- ✅ No `## Summary` section unless the session genuinely does not break into points
- ✅ No Relevant-to-You bullet names a person who owes something (those are Action Items)
- ✅ Empty sections omitted, not filled with `Nothing to report`
- ✅ **Count the action items.** Two or three on a focused session, about five on a reset or planning session. More than that means one owner's single piece of work has been split into its steps, or calendar admin has been logged as work
- ✅ Supporting notes are bullets, and hold nothing that is standing process, scope or delivery-model content already in the profile and CLAUDE.md

### Step 5: Display for review

Show all three outputs as **normal prose, headings and bullets**. Do NOT wrap them in code blocks or box-drawing characters. Code blocks do not wrap in the terminal, so lines run off the right edge behind a horizontal scrollbar, and something Lexie has to drag sideways to read cannot be signed off. Nothing in this skill is copied out verbatim, so nothing here needs a code block.

Then ask: **"Approve? (yes/edit/cancel)"**
- edit → ask what to change, regenerate that part
- cancel → save nothing
- yes → proceed

### Step 6: Save notes

Filename: `YYYY-MM-DD_[Context]_Notes.md` (e.g. `2026-07-15_Kevin_Notes.md`, `2026-07-15_Consultant-Standup_Notes.md`)
Save to `INT_Processed Notes/`. Confirm: "✅ Notes saved: [filename]".

### Step 7: Update the context profile

Skip this step for ad-hoc meetings unless Lexie asks.

File: `INT_[Context] Profile.md`. If it doesn't exist, create it from the template below.

**If you create a new profile, register it as a task source in the same sitting** (added 19 August 2026). Add an entry to the `extra_sources` list in `.claude/.consultant`, with `code`, `label`, `active: true` and `path` (relative to the repo root). The `## Open Threads & Commitments` heading is already matched by the parser, so the entry is the only change needed and no code changes.

**Why it cannot wait for later.** The daily brief only reads a profile that is listed as a task source, and `.consultant` is where the live sources are declared. An unregistered profile takes commitments in at step C below and the brief never sees them, so the meeting looks properly processed and its actions are silently invisible. That failure has no symptom, which is why it gets caught by doing it now rather than by noticing later. **The manager 1:1 profile is registered as `manager_profile` in `.consultant`**, so a forum profile is the first case that needs an `extra_sources` entry.

Update these sections:

**A. Last updated line (bottom):** `_Last updated: [date] (from [meeting-date] session)`

**B. Recent Activity (last 2 weeks):** add a dated entry with the key points from this session. Trim entries older than 14 days before this meeting date, but always keep at least the two most recent entries.

**C. Open Threads & Commitments:** add any new commitments (Lexie's and the other party's) and open items. Tick or remove ones that closed this session.

**The profile is where the detail the notes cut goes.** The streamlining rules strip the notes back to what changed, and most of what they cut is still worth keeping: standing context, the reasoning behind a direction, a read on how someone is working. That goes to Recent Activity or to the standing-context section, not back into the notes. The test for Recent Activity is what Lexie will need to know at the next session, which is a wider test than what changed this one.

The same split applies in the profile as in the notes: **Open Threads carries the commitments, Recent Activity carries what happened.** Do not write a commitment into both. Recent Activity can reference one in passing where it explains the session ("agreed the specialisation nomination sits with Lexie"), but the tracked line with its owner lives in Open Threads only, because that is the section the daily brief reads for its Manager-visible row and a duplicate there surfaces as two tasks.

**D. What matters / how they work (person profiles) or Forum notes (forum profiles):** update standing context, e.g. Kevin's priorities and working preferences, or who owns what in the standup.

Save, then confirm: "✅ Profile updated: INT_[Context] Profile.md" (or "Profile skipped (ad-hoc)").

### Step 8: Display completion

```
═══════════════════════════════════════════
✅ INTERNAL MEETING PROCESSED
═══════════════════════════════════════════
📂 Notes:   [path]
📂 Profile: [updated / skipped (ad-hoc)]

📋 Your action items ([count]):
[list with owner + due]

🔎 Relevant to you:
[the relevant-to-you bullets]
═══════════════════════════════════════════
```

If any "Relevant to you" item concerns one of Lexie's clients, remind her she can route it into that client's profile or WIP.

## Profile Template (new context)

```markdown
# Internal Profile: [Context Name]

**Type:** Person 1:1 | Recurring forum
**Cadence:** [e.g. weekly, fortnightly]
**Who:** [Kevin Chong (manager) | rotating consultant team]

## What matters / Standing context
- [Their priorities, or the forum's purpose and regular topics]

## How they work (person profiles only)
- [Working preferences, e.g. bring him into scope conversations early]

## Open Threads & Commitments
- [ ] [commitment or open item] · Owner: [name] · [context]

## Recent Activity (last 2 weeks)

**From session ([date])**:
- [key point]

---
_Last updated: [date] (from [meeting-date] session)_
```

## Important Notes

- Australian English spelling throughout (prioritised, organised, behaviour).
- No em-dashes or hyphens joining clauses in prose.
- Never invent content, capture what the transcript actually says. Flag inferences as inferences, and ask Lexie about ambiguous details at review rather than guessing. Do not search Slack or email to fill gaps.
- This is internal, so there is NO accounts-team Slack post and NO Assist Engagement rating.
- **No section restates another.** Decisions & Directions marks what changed, Key Points carry anything else that changes something, Action Items carry the owners, Relevant to You carries only what has no owner. `Summary` is optional and off by default. Length follows the session, so leave a section short or omit it rather than padding it (5 August 2026, tightened 12 August 2026).
- Never auto-write internal-meeting content into a client account profile. Flag it for Lexie instead.

## Error Handling

- **Transcript not found:** list files in `INT_Source Notes/` and ask which to process.
- **Ambiguous context:** ask Lexie whether it's a person 1:1, a forum, or ad-hoc.
- **Can't parse date:** use today's date and flag it.
