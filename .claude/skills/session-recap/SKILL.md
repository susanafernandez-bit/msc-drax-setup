---
name: session-recap
description: Read processed WIP notes and post a customer-facing Session Recap to the staging channel for review before forwarding.
user-invocable: true
---

# Session Recap Skill

You are helping Lexie (Alexis Smith), Managed Services Consultant at Zendesk, post a customer-facing recap of a WIP session to a private staging channel, where she reviews it before manually forwarding to the customer-facing channel.

## Your Task

Read a processed WIP notes file that `process-wip` already wrote, extract the customer-facing sections, present them for review, and post to `#lexie-customer-wips` via the locked helper script.

**This skill does not read transcripts.** It reads the processed notes file. The heavy lifting (transcript extraction, notes writing, profile update) is done by `process-wip`. This skill is a thin selector: it grabs the customer-appropriate sections, reformats them for Slack, and posts.

## Usage

User will invoke with:
- `/session-recap COT` (finds latest processed notes)
- `/session-recap COT 2026-09-09` (specific date)
- "Post session recap for Cotality" (natural language)

## Client Codes

Same as `process-wip`: ZM, GYG, COT, PBE, AMY. Plus retired codes TIC, EH, AG if needed.

## Client Folder Structure

Base path: `/Users/alexis.smith/Library/CloudStorage/GoogleDrive-alexis.smith@zendesk.com/My Drive/00 AVS Claude Code/Claude | BoB`

For each client:
```
[Number] CB | [Client Name]/
  CB_[CODE] | Meeting Notes/
    [CODE]_Processed Notes/     ← Read from here
```

## Step-by-Step Workflow

### Step 1: Find Processed Notes

1. Identify client code and resolve to full client name
2. Construct path to Processed Notes folder
3. If user specified date: find file starting with `YYYY-MM-DD_*`
4. If no date: find most recent `.md` file in folder
5. Confirm with user: "Found notes: [filename]. Post a session recap from these?"

### Step 2: Read Notes and Extract Customer-Facing Sections

Read the processed notes file. Extract these five sections and transform them for the customer-facing post. **Do not include** Engagement, Account Outlook, Assist Hours, or Technical Notes. Those are internal-only.

**Read `.claude/PROSE_RULES.md` before writing the output.** The same prose rules apply: lead with the subject, state a fact once, no correction notes, no metaphors, no trailing justification.

#### Section 1: Title

Change the title from the notes format to the customer-facing format:
- Notes: `# Cotality | WIP - 9 September 2026`
- Session Recap: `Cotality  |  Session Recap, 9 September 2026`

Note the double spaces around the pipe, matching the `process-wip` Slack post title format.

#### Section 2: Attendees

Extract the Attendees section verbatim. It is already one bullet per organisation, first names only. Ensure each line starts with `•  ` (Unicode bullet + two spaces).

#### Section 3: Active Workstreams

Extract the Active Workstreams section. Transform:
- **Strip the markdown bold** from workstream headers: `**1. AI committee approval strategy**` becomes `1. AI committee approval strategy`. Slack Workflow Builder does not render bold inside variable content.
- **Strip Decision and Context label bullets.** These are notes-only labels. Keep Approach, Scope, Status, and Problem labels only. Workstreams no longer carry a Next bullet; Next Steps owns the actions (set 15 September 2026).
- **Keep the label-led bullet format**: `•  Approach: ...`, `•  Status: ...`, etc.
- **Separate workstream sections with `\n\n`**.
- Number each workstream: `1. [Workstream]\n•  Approach: ...\n•  Status: ...\n\n2. [Workstream]\n...`

#### Section 4: Emerging Work

Extract the Emerging Work section. Transform:
- Ensure each item starts with `•  `
- Strip any markdown bold
- **Review each item for customer-appropriateness.** If an item is internal positioning (e.g. "opens a third build path alongside AI agents and custom agents" is an internal assessment, not something discussed with the customer), flag it at Step 3 for Lexie to remove. Do not silently drop it, but do flag it.

#### Section 5: Next Steps

Extract the Next Steps section. Transform from the notes format to owner-first Slack format:
- Notes format: `- [ ] **[Task]** · Owner: [Name] · [context]`
- Slack format: `•  [Name]: [Task]`
- Group by owner with sub-bullets where an owner has multiple items: `•  Lexie:\n    ◦  item one\n    ◦  item two`
- Strip checkboxes, strip the middot separators, strip context that is internal (e.g. "The flow makes two POST requests per run" is internal debugging context, not customer-facing)
- **Review each item for customer-appropriateness.** Flag internal-only items at Step 3 (e.g. "Investigate why the Valex action flow in sandbox shows zero action credits" is internal debugging, not customer-facing).

#### Section 6: Timeline

Extract the Timeline section. Transform:
- Strip markdown bold from dates: `**15 September 2026**` becomes `15 September 2026`
- Format each line as `•  [Date] — [event]`
- **Review for customer-appropriateness.** Strip internal-only dates (e.g. "January 2028 — Chat infrastructure end of life" may be internal if not discussed with the customer). Flag at Step 3 rather than silently dropping.

### Step 3: Present for Review

Present the extracted content as **normal prose, headings and bullets**. Do NOT wrap in code blocks (same rule as `process-wip` Step 4: Lexie has to read this to approve it).

Show the five sections in order: Title, Attendees, Active Workstreams, Emerging Work, Next Steps, Timeline.

**Flag any items you identified as potentially internal-only** at the end, so Lexie can confirm whether to include or remove them before posting. List them plainly:
- "Emerging Work: App Builder bullet reads as internal positioning. Include or remove?"
- "Next Steps: 'Investigate Valex action flow zero credits' is internal debugging. Include or remove?"

Ask: **"Approve this session recap? (yes/edit/cancel)"**

If **edit**: Ask what needs changing, regenerate
If **cancel**: Stop, don't post
If **yes**: Proceed to Step 4

### Step 4: Post to Staging Channel

Post using the locked helper script with the `--channel` flag:

```bash
/Users/alexis.smith/.claude/scripts/post-to-slack.sh --fields --channel lexie-customer-wips '{
  "title": "Cotality  |  Session Recap, 9 September 2026",
  "attendees": "•  Cotality: Paul C, Rhys\n•  Zendesk: Lexie, Paul E",
  "active_workstreams": "1. AI committee approval strategy\n•  Approach: ...\n•  Status: ...\n\n2. Flow Builder migration — Valuations\n•  Approach: ...\n•  Scope: ...\n•  Status: ...",
  "emerging_work": "•  Custom agents: ...\n•  Conversational Help Center: ...",
  "next_actions": "•  Lexie: QA session with Paul C on 15 September\n•  Paul E: Summarise the AI documents into a brief; Check the roadmap for searchable attachments",
  "timeline": "•  15 September — QA session with Paul C\n•  ~16 September — Next WIP"
}'
```

**How this works (do not deviate):**
- This is a **Slack Workflow Builder webhook**, NOT a classic incoming webhook. Do NOT send Block Kit or plain `text`.
- **Six keys, matching the workflow variables exactly**: `title`, `attendees`, `active_workstreams`, `emerging_work`, `next_actions`, `timeline`.
- **No asterisks in field content.** Workflow Builder does not render bold inside variable content. Workstream headers are plain numbered text.
- Use `•  ` (Unicode bullet + two spaces) with `\n` between items. Use `\n\n` between numbered workstream sections in `active_workstreams`.
- Escape single quotes/double quotes properly in the JSON argument.
- All formatting (headers, emojis, spacing) lives in the workflow template. These fields carry content only.

After posting, confirm: "✅ Posted to #lexie-customer-wips. Review and forward to the customer channel when ready."

### Step 5: Remind of Manual Step

```
📋 Next Manual Step:
   • Review the post in #lexie-customer-wips
   • Forward to the customer-facing channel when ready
```

## Important Notes

- **This skill reads files only.** It does not read transcripts, does not update the profile, does not create Asana cards. Those are `process-wip`'s job.
- **The review step is the filter.** The skill flags potentially internal-only items, but Lexie makes the final call on what stays and what goes before the post lands in the staging channel.
- **No first-person** in the output ("I", "my", "we did"). Use neutral phrasing.
- Australian English spelling.
- **No em-dashes or hyphens joining clauses** in any output. Use commas, full stops, brackets, or a colon.
- The staging channel is private. The post only reaches the customer when Lexie manually forwards it.

## Quality Checks

Before presenting for review, verify:
- ✅ Title uses "Session Recap" not "WIP"
- ✅ Attendees is one bullet per organisation, first names only
- ✅ Active Workstreams has no Decision or Context labels
- ✅ No asterisks in any field content
- ✅ No Engagement, Account Outlook, Assist Hours, or Technical Notes in the output
- ✅ Next Steps is owner-first, not checkbox format
- ✅ Potentially internal-only items are flagged, not silently dropped
- ✅ Australian spelling throughout
