---
name: process-eac
description: Process an Expert Access (EAC) session recording into customer-facing session notes for the Z2 ticket, then update the engagement profile. No Slack post, no Asana backlog, no summary email.
user-invocable: true
---

# Process EAC Session Skill

You are helping Lexie (Alexis Smith), Managed Services Consultant at Zendesk, process an **Expert Access** session. Built 17 August 2026.

## What this is, and how it differs from `/process-wip`

Same shape, one change. It is `/process-wip` with the Slack post removed (the session notes are the customer deliverable, pasted into the Z2 ticket) and the account profile replaced by the engagement profile.

| | `/process-wip` (Assist Core) | `/process-eac` (Expert Access) |
|---|---|---|
| Output 1 | Meeting notes | Session notes. Same format, one section added |
| Output 2 | Slack update for the accounts team | **None.** The session notes are the customer deliverable |
| Where output 2 goes | Posted by script to `#lexie-assistant` | N/A, output 2 no longer exists |
| Profile updated | Account profile, sections 10 and 11 | Engagement profile, sections 2, 6, 8, 10 and 11 |
| Backlog | Asana Initiatives Board | None. EAC has no backlog |
| Hours | Against the 28-hour cap | Against the engagement's 2 or 2.5 hours. **No cap watch** |

**Never post to Slack from this skill.** Not to a client channel, which does not exist, and not to `#lexie-assistant`. The session notes are the client communication and they go into the Z2 ticket under Lexie's own send.

## Usage

- `/process-eac TNG` — finds the latest source file for that engagement
- `/process-eac TNG 2026-08-26` — specific date
- "Process the TNG discovery session" — natural language

Registered engagements are in `Claude | EAC/eac.md`. Resolve the code from there rather than from a list held here, so a second engagement needs no edit to this file.

## Folder structure

Base path: `Claude | EAC/[NN] EAC | [CLIENT NAME]/`

```
EAC_[CODE] | Meeting Notes/
  EAC_[CODE]_Source Notes/       ← recording or transcript lives here
  EAC_[CODE]_Processed Notes/    ← save the notes here
  EAC_[CODE]_Meeting Prep/       ← meeting-prep output, read for context
EAC_[CODE] | Profile/
  [code]-engagement-profile.md   ← update this file
EAC_[CODE] | Deliverables/       ← readout deck, best practice doc, recording
```

TNG: `01 EAC | TNG DIGITAL/EAC_TNG | Meeting Notes/EAC_TNG_Source Notes/`

## Step 1: Find the source, and transcribe it if it is audio

**EAC sessions produce audio by design**, because a recording of the guidance is a contractual deliverable on the workshop items. So unlike a client WIP, the source is often an `.m4a` or `.mp4` rather than a `.txt`.

1. Look in `EAC_[CODE]_Source Notes/` for the most recent file, or the one matching a stated date.
2. **If it is already a `.txt`**, go to Step 2.
3. **If it is audio or video**, transcribe it locally first:
   ```
   python3 .claude/scripts/transcribe_audio.py "path/to/recording.m4a"
   ```
   This writes a timestamped `.txt` alongside it and runs Whisper on this Mac, so the audio never leaves the machine. Roughly 18 minutes of audio takes about 2.5 minutes, so **run anything long in the background** rather than blocking on it.
4. Confirm with Lexie: "Found [filename]. Process this one?"

**The recording is also a deliverable, not just a source.** Where the catalog item owes the customer a recording, that copy belongs in `EAC_[CODE] | Deliverables/`. Flag it at Step 8 rather than moving files unasked.

## Step 2: Read the transcript, and the prep beside it

This skill uses the `transcript-scanner` agent to read the transcript, so the full transcript stays out of the main context and leaves room for the engagement profile and prep brief.

**Spawn the scanner.** Call the `transcript-scanner` agent with:
- The file path to the transcript (from Step 1, after any audio has been transcribed to text)
- Context type: `client-wip`
- Account code: the EAC code (e.g. TNG)
- Extraction focus: what was covered, what was decided, what happens next, scope requests, action items with owners, and configuration/product mechanics detail for Technical Notes (returned as a Technical detail section)

Wait for its structured output. Check the COVERAGE block. If `Truncated: yes`, say so to Lexie rather than presenting the extraction as complete.

**The grounding rules in Step 3 still govern the output.** The scanner carries the same rules for its extraction, and Step 3 carries them for how you write the notes and the client-facing email. If the scanner smoothed an ambiguity, catch it at Step 4. A smoothed-over ambiguity about what was agreed is the thing that turns into an unpaid follow-up session, so the stakes are higher here than on a WIP.

Then read two things for context, because an EAC session is one of two or three in a finite engagement and the notes have to sit in that sequence:

- The engagement profile, for what was in scope and what the entitlement was
- The prep brief in `EAC_[CODE]_Meeting Prep/`, if one exists, for what the session set out to do

Extract the session date, the session type (Discovery, Collaborative guidance, Readout) and the client name.

## Step 3: Generate the outputs

**Ground everything in the transcript, and make the thin parts visible.** These rules are lifted from `/process-wip` deliberately, and they matter more here, not less: an EAC engagement is fixed-scope, so a smoothed-over ambiguity about what was agreed is the thing that turns into an unpaid follow-up session.

- **Never guess at a technical detail.** Capture exactly what was said.
- **Do not resolve an ambiguity, surface it.** Raise it at Step 4 instead of picking the likely reading.
- **Mark any inference as `(inferred)`** so Lexie can confirm or correct it.

**How the prose reads is a separate rule set, and it covers the session notes, which are the customer-facing output.** Read `.claude/PROSE_RULES.md` before writing: lead with the subject, state a fact once, no correction notes, no metaphors, no trailing justification. It matters most on the email, since that one leaves Zendesk.

### Output 1: Session notes

The session notes are the single customer-facing deliverable. They go into the Z2 ticket under Lexie's own send, and they replace the summary email that this skill previously produced as a separate output. Written in Lexie's voice throughout: Australian English, warm and plain, complete sentences, no em-dashes or hyphens joining clauses, no buzzwords. No emoji headers, since the notes go into a ticket, not Slack.

The format follows the `/process-wip` meeting notes structure and **all of its streamlining rules**, which are written out in `.claude/skills/process-wip/skill.md` and are not repeated here. Every section earns its lines or it is omitted. Attendees is one bullet per organisation, first names only. Timeline is a dated timeline with no owners. Next Steps carries the action items with owners. Nothing appears in two sections.

**Sections that do not apply to EAC:** omit Engagement (session sentiment is internal), omit Account Outlook (engagement risk is internal), omit Assist Hours (EAC has its own hours tracking via the Scope and Entitlement section below). The notes are customer-facing, so nothing internal appears.

**Active Workstreams is renamed to In This Session** for EAC, because an EAC engagement is fixed-scope, not ongoing workstreams. The topics are what was covered in this specific session. The label set (Approach, Scope, Status, Problem, Decision) applies to each topic. No Next bullet on topics; Next Steps owns the actions (set 15 September 2026, aligned with process-wip).

**A discovery or workshop session may not break into discrete topics.** Where the session is one continuous discussion, In This Session may have a single section or carry a narrative read. The streamlining rule "omit an empty section rather than filling it" applies.

**Technical Notes carry article references as links**, formatted as [article title](URL), so every configuration claim is traceable to a confirmed source. This is a customer-facing section, so the notes are written as guidance the customer can act on, not as internal observations.

**Add one section the client WIP format does not have:**

```markdown
## Scope and Entitlement

On current usage of your EAC entitlement, to date, [X.X] of your [Y.Y] hours have been used. Below is a breakdown for your reference:
- [Session or activity description]: [X.XX hours]
- [Session or activity description]: [X.XX hours]
- [Session or activity description]: [X.XX hours]

Requests outside the catalog item: [anything asked for that this item does not cover, quoted as asked. "None" if none]
```

**That last line is the most important line in the notes.** Scope creep inside a fixed session is the main risk on an EAC engagement, and profile section 5 exists to be measured against. Record the request as asked, note what was said in response, and do not soften it.

### Output 2: (removed 15 September 2026)

The client-facing summary email was removed. The session notes (Output 1) are now the single customer-facing deliverable, written in Lexie's voice for the Z2 ticket. They carry everything the email did and in more detail, so the separate email was redundant.
## Step 4: Display for review

**Lexie has to read this to approve it, so it must be readable.** Present the session notes twice: first as normal prose, headings and bullets (not in a code block, so it wraps in the terminal and she can read it), then again in a code block for copying verbatim into the Z2 ticket. Exact characters matter in the code block, including the article links.

Layout:

---

**Session notes**

[Rendered as markdown. Not in a code block.]

**Session notes for the Z2 ticket** (paste into the post-session macro)

[In a code block, subject line included.]

---

**Questions and inferences**

Two kinds, and do not omit this block:

- **Questions**: anything genuinely unclear, quoted as said, with what is missing
- **Inferences**: everything marked `(inferred)` above, gathered here so it can be scanned rather than hunted

If there are none, write `No open questions, nothing inferred.` A silent version and a clean transcript look identical, which is the whole problem this solves.

**Also raise, separately from the questions, anything that looked like a scope request.** Even where the transcript is clear about it. It needs a decision from Lexie, not a note in a file.

Ask: **"Approve these outputs? (yes/edit/cancel)"**

- **edit**: ask what to change, regenerate that part, show again
- **cancel**: stop, save nothing
- **yes**: go to Step 5. **Resolve the questions first**, because an unresolved question written into a profile becomes a fact nobody flagged

## Step 5: Save the session notes

1. Filename: `YYYY-MM-DD_[CODE]_[Session-Type]_Notes.md` (e.g. `2026-08-26_TNG_Discovery_Notes.md`)
2. Save into `EAC_[CODE] | Meeting Notes/EAC_[CODE]_Processed Notes/`
3. Confirm: "✅ Session notes saved: [filename]"

The `_Notes` suffix matches the client-side convention, so a prep brief and a processed note stay distinguishable when either is opened from a search result.

## Step 6: Update the engagement profile

**File**: `EAC_[CODE] | Profile/[code]-engagement-profile.md`

Five places, and the hours log is the one that gets forgotten.

**A. `_Last updated:` line at the top.** Replace with the new date and what changed, e.g. `_Last updated: 26 August 2026, after the discovery session_`.

**B. Section 2, the hours log.** Add a row per block of time this session consumed:

```markdown
| [date] | [what it was] | Session / Prep / Write-up | [hours] | [Yes / No] |
```

The last column is whether it draws down the customer's entitlement, and **it is a judgement, not a calculation**. Customer-facing session time and instance time are Yes. Lexie's own write-up is No. Off-instance research is genuinely unresolved and is recorded as an open question in the TNG profile, so **ask rather than deciding it**. Then restate the running total in the section text: used, and remaining.

**C. Section 6, the deliverable checklist.** Tick what this session actually delivered. Do not tick something that is drafted but not sent.

**D. Section 8, risks and watch items.** Add anything the session surfaced: a prerequisite that has not landed, a contact who did not attend, a scope request that will come back.

**E. Section 10, open actions.** Add each action item:

```markdown
- [ ] [Task] · Owner: [Name] · [Due: date, only if one was stated]
```

**This section is read by a machine.** `harvest_tasks.py` reads it as a task source for the daily brief, so an action written here reaches Lexie's Next Actions table the next morning. Which also means the reverse: a finished action needs ticking, or it will keep appearing.

**F. Section 11, session notes.** One line, newest first, with the date and what the session covered. Link the processed notes.

**No Section 10 sweep, and no `sweep_completed.py`.** That script reads Assist Core sources. An EAC engagement is finite and its whole action list disappears at close, so ticked rows simply stay until then.

## Step 7: There is no Step 7

`/process-wip` posts to Slack here. This skill does not. The client communication is the session notes at Step 4, which Lexie pastes into the Z2 ticket under her own send.

## Step 8: Display manual steps

List what is left for Lexie to do by hand, because none of it can be done from here:

1. **Paste the session notes into the Z2 ticket** using the Expert Access post-session macro, then send it.
2. **Set the ticket's next state.** The macro sequence is scheduling, then post-session, then close, then set **Outcome of Request**. `Not delivered` is a legitimate outcome, so do not assume the close.
3. **File any deliverable** into `EAC_[CODE] | Deliverables/`, including the recording where the item owes one.
4. **Log the calendar time** if a block was not already sitting there. Prefix `EAC | [CODE]`, so it reaches the ledger and the 37.5-hour week.
5. **Where the engagement is now complete**: it comes out of the wiring rather than being archived. The engagement entry in `.consultant`'s `eac_engagements`, the account entry in `hours_ledger_config.json`, and the EAC row in the daily brief's Next Actions table all come out, and the register in `eac.md` records it as closed. Raise this as a prompt, do not do it unasked.

## Important notes

- **Never post to Slack.** No channel exists and the session notes are the client communication.
- **Never send the email.** It is a paste block for Lexie to send from the ticket.
- **Never write an EAC figure as pressure on a 28-hour cap.** EAC hours sit against their own purchase. See `Claude | EAC/eac.md`.
- **No Asana card, no health note, no monthly pack, no Value Playback.** None of those deliverables apply to this offering.
- **An EAC engagement is not an account** and must never be counted as one, including in the portfolio count.
- Australian English, no clause-joining dashes, flat lists and tables.

## Related

- `Claude | EAC/eac.md` — the delivery rules and the engagement register. Read it before advising on an EAC
- `.claude/skills/process-wip/skill.md` — the notes format and the streamlining rules this skill reuses
- `.claude/skills/meeting-prep/skill.md` — Step 2b is the EAC prep path
- `.claude/scripts/transcribe_audio.py` — local transcription for the recording
