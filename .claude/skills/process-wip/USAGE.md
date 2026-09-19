# How to Use WIP Processing

## Quick Start

After a WIP meeting, just tell me:

```
Process TIC WIP
```

or

```
/process-wip TIC
```

I'll automatically:
1. Find the latest transcript in TIC_Source Notes
2. Generate meeting notes, Slack update, and action items
3. Show you everything for review
4. Save notes and update profile after your approval
5. Display Slack update and action items for you to post manually

## All Client Codes

In the portfolio: `ZM` Zip, `GYG` Guzman Y Gomez, `COT` Cotality, `PBE` Pacific Blue Energy, `AMY` Amaysim.

Out of the portfolio, codes kept so an old transcript still resolves: `TIC` The Iconic, `EH` Employment Hero, `AG` Accent Group.

## Examples

### Most Recent WIP

```
Process TIC WIP
```

### Specific Date

```
Process TIC WIP from July 9
```

or

```
/process-wip TIC 2026-07-09
```

### Natural Language

```
Can you process the WIP meeting for The Iconic?
```

## What Happens

### 1. I Find the Transcript
- Looks in client's Source Notes folder
- Shows you which file I found
- Asks for confirmation

### 2. I Generate Two Outputs

**Meeting Notes** (structured markdown):
- 🤝 Engagement: session sentiment, one or two sentences
- 👥 Attendees
- 📈 Account Outlook: commercial risks
- ⚙️ Active Workstreams: numbered sections with label-led bullets (Approach, Scope, Status, Problem, Decision, Context). No Next bullet on workstreams; Next Steps owns the actions
- 🔜 Emerging Work: identified but not yet active
- ⏱️ Assist Hours: current milestone consumption with as-at date
- ➡️ Next Steps: action items with owners
- 📍 Timeline: dated timeline, naming nobody
- 🔧 Technical Notes: configuration detail and product mechanics (notes file only, never on Slack)

**Slack Update** (posted to #lexie-assistant via the workflow webhook):
- Title line: Client | Meeting Type, Date
- 🤝 Engagement: session sentiment
- 👥 Attendees
- 📈 Account Outlook: commercial risks
- ⚙️ Active Workstreams: numbered sections with labels
- 🔜 Emerging Work
- ⏱️ Assist Hours
- ➡️ Next Steps: owner-first actions
- 📍 Timeline

Action items are **not** a separate output. They live in the Next Steps section of the notes only.

### 3. I Show You Everything

Big review screen with both outputs clearly formatted.

You can:
- **Approve** → I save everything
- **Edit** → Tell me what to change, I regenerate
- **Cancel** → Nothing gets saved

### 4. I Save and Update

**Saves:**
- Meeting notes to Processed Notes folder
- Updates account profile sections 10 & 11
- Updates profile timestamp

**Posts:**
- The Slack update to #lexie-assistant, automatically, via the locked webhook script

## What Gets Updated in Profile

### Section 10: Recent Activity
Adds entry under current week with key points from the WIP

### Section 11: Next Actions & Follow-ups
Adds new action items as unchecked tasks with owners and due dates

### Bottom Timestamp
Updates "Last major profile update" with today's date

## Tips

### Before Running
- Make sure Zoom transcript is saved in correct Source Notes folder
- Transcript should be a `.txt` file
- Filename should start with date: `YYYY-MM-DD_*`

### During Review
- Check attendee names are spelled correctly
- Verify action items have right owners
- Confirm due dates make sense
- Make sure Slack update sounds like you (MSC perspective)

### After Running
1. Create tasks in Asana (in client's WIP section)
2. Check updated profile looks correct

## Cost

Zero additional cost - runs entirely in Claude Code conversation.

No need for separate Claude API key.

## Troubleshooting

**"Can't find transcript"**
- Check it's in the right Source Notes folder
- Make sure it's a `.txt` file
- Try specifying the date: "Process TIC WIP from July 9"

**"Transcript date unclear"**
- Rename file to start with `YYYY-MM-DD_`
- Or I'll use today's date and flag it to you

**Want to reprocess same WIP**
- Just run again with the specific date
- I'll regenerate all outputs

## Next: Asana Integration

Once you set up Asana API access, I'll be able to automatically create the tasks for you instead of displaying them for manual creation.

We'll walk through that setup separately.
