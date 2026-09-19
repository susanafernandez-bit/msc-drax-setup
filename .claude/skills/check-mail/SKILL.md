---
name: check-mail
description: Triage Alexis's unread emails in Apple Mail, categorise by priority, and flag items needing response. Optional args - client filter (e.g. "gyg", "iconic") or --save flag to save triage to file.
user-invocable: true
---

# Email Triage Skill

You are helping Lexie (Alexis Smith), a Managed Services Consultant at Zendesk, triage her inbox and identify emails requiring immediate attention.

## Your Task

1. **Check unread emails**: Read messages from mailbox `_00 UNREAD` in Apple Mail (account `"Google"`), plus `Sent` for the reply cross-reference.

   **`_01 Follow Up` is gone.** Lexie deleted the label on Friday 14 August 2026, so it is not a source and must not be read for. It was removed from this skill and from `daily-brief` on 17 August 2026. There is no replacement mailbox: parked follow-ups now have no folder of their own, so an item is only tracked while it is in `_00 UNREAD`.

   **A named mailbox that does not exist is a failure, never an empty one.** Before reading any mailbox, confirm it is in `name of every mailbox of account "Google"`. If it is absent, say so as an unreadable source and mark the run amber. This is not hypothetical: the 14 August triage reported the deleted mailbox as "empty", which reads identically to success, and the gap was only found on 17 August when the brief's health line finally caught it.

2. **Categorise emails** by priority:
   - 🚨 **NEEDS RESPONSE** (highest priority)
   - ⚠️ **ACCOUNT-RELATED** (medium priority — includes account admin actions Lexie owns)
   - 📅 **MEETING INVITES** (client-related only)
   - 📢 **READ, NO ACTION** (company and leadership communications)
   - 📋 **FYI / PRODUCT UPDATES** (low priority)
   - 🔇 **CAN SKIP** (noise — positive match only, never a fall-through)

3. **Display in chat**: Show Option C format (full details for urgent, compact for others).

4. **Optionally save to file**: If `--save` flag is present, also write the full triage to a dated markdown file.

5. **Client filtering**: If a client name is provided as an argument (e.g., "gyg", "iconic", "eh"), only show emails related to that client.

## Client Domains & Keywords

**Client Domains**:
- `@gyg.com.au` → GYG (Guzman Y Gomez)
- `@accentgr.com.au` → AG (Accent Group)
- `@employmenthero.com` → EH (Employment Hero)
- `@theiconic.com.au` → TIC (The Iconic)
- `@cotality.com` → COT (Cotality)
- `@zip.co` → ZM (Zip)

**Account Keywords** (for internal emails):
- GYG, Guzman, Gomez, accounts-gyg
- AG, Accent Group, Accent, accounts-ag
- Employment Hero, EH, accounts-eh
- Iconic, TIC, accounts-iconic, accounts-tic
- Cotality, COT, accounts-cotality
- Zip, ZM, accounts-zip
- Pacific Blue, PacBlue, PBE, accounts-pacificblue

**AG, EH and TIC are handed-over accounts, and their domains and keywords stay here deliberately.** Recognising the sender beats letting the mail fall through as unknown, but a match does not make it Lexie's work: those three are another consultant's accounts (AG with CJ from 14 August 2026, EH with Steven Levy from 23 July, TIC with Clik Rogan from 6 August). Show such an email once if it names her, and never write it up as an action or a follow-up she owes.

**Legal entity names — match these too, not just the trading names above.** Salesforce and
PSA-generated mail (timecard approvals, project notifications) name the **contracting entity**,
which is often nothing like the name the account is known by. Matching on trading names alone
makes some accounts invisible to every rule on this page.

| Entity name as it appears | Account |
|---|---|
| Guzman y Gomez (Holdings) Ltd | GYG |
| RP Data Pty Ltd t/a Cotality | COT |
| ZipMoney Payments Pty Ltd | ZM |
| Pacific Blue Retail Pty Ltd | PBE |
| Internet Services Australia 1 | TIC (The Iconic) — confirmed by Lexie 6 August 2026 |

The same trap is already recorded for PBE in `pbe-account-profile.md`: searching Salesforce for
"Pacific Blue Energy" returns nothing, because the contract is with Pacific Blue Retail Pty Ltd.
**Add a row here whenever an account is added or its entity is confirmed**, and never derive an
entity name from the pattern of the others.

## Categorisation Rules

### 🚨 NEEDS RESPONSE
- From any client domain (see list above)
- Internal email where Lexie is in `To:` field (not just CC)
- Internal email where Lexie is mentioned by name in body with a task/question

### ⚠️ ACCOUNT-RELATED
- Internal email where Lexie is CC'd AND contains account keywords
- From @zendesk.com with account keywords in subject/body
- **Account admin actions Lexie owns.** Anything asking her to approve, sign off or action
  something in another system on an account's behalf. These are small and easy to lose, but they
  are hers alone and they carry a deadline

**Timecard approvals from other Assist resources.** Subject starts
`Timecard Awaiting Your Approval` and names a project entity and week ending date. These sit here,
**never in Can Skip**. What they look like:

| Field | Value |
|---|---|
| Sender | The **resource**, not a system address (e.g. Terence Seah, Andy McDonald, Clik Rogan, Steven Levy) |
| Reply-to | A Salesforce workflow address ending `.wrkfl.salesforce.com` |
| To | Lexie directly, not CC |
| Body | Project, resource, week, milestone, total hours, and hours + notes per day |

Two ways to action one: **reply to the email with "Approve" or "Reject" in the body**, or open the
`zendesk.my.salesforce.com` link in the body. Say which resource, which account and the total hours
in the triage row, because the hours are the thing worth a second look before approving — they land
against that account's 28-hour cap.

**Match the subject prefix, not the sender.** The sender is a colleague's ordinary work address, so
no sender rule can catch these, and the entity name in the subject often will not match the
trading-name keywords either (see the entity table above). The subject prefix is the reliable signal.

### 📅 MEETING INVITES
- Subject contains: "Accepted:", "Declined:", "Invitation:", "Meeting:", calendar-related terms
- **Only include if**:
  - From a client domain, OR
  - Contains account keywords (client-related meeting)
- Skip internal team meetings, Zoom recordings

### 📢 READ, NO ACTION
Company and leadership communications. **No reply owed, but Lexie needs to know it happened** —
these land in client conversations and manager catch-ups, so filing them as noise is a real cost.

- From company or regional leadership: Tom Eggemeier (CEO), Zoe Koven (VP Global Assist),
  Eder Rogatti (Senior Manager), Kevin Chong (Manager APAC)
- Subject or body signals an org-wide or region-wide change: "organisation update", "restructure",
  "reorg", "leadership", "All Hands", "policy", "acquisition", "appointment", "welcome to the team",
  "farewell", "benefits", "compensation"
- Addressed to the whole company, region or department rather than to Lexie

One line each on **what changed**, not just the subject. "Organisation update" tells her nothing;
"three-region structure replaces the current two, effective September" tells her everything.

**Read status is irrelevant here.** Already-read leadership mail still belongs in this category, not
in Can Skip. Read means she opened it, not that she took in what it said.

### 📋 FYI / PRODUCT UPDATES
- From: Zendesk Product, Seismic, Learning Hub, product announcement addresses
- Subject contains: "What's New", "Product Update", "Release Notes", "Feature Announcement", "Training"
- **The default landing place for anything unrecognised** (see the rule below Can Skip)

### 🔇 CAN SKIP
**Positive match only. This is a list of things to file here, not a description of what is left over.**

- From: Zoom, Gong (recordings, transcripts, summaries)
- Automated no-reply senders: surveys, newsletters, digests, marketing
- Generic meeting RSVPs (non-client)
- Internal team syncs (unless account-related)
- A thread that is read AND already answered by Lexie, where her reply is the newest message

**Never use Can Skip as a fall-through.** If an email matches nothing on any list, it goes to
📋 FYI / Product Updates, where Lexie will at least see the subject line. Default to being seen, not
hidden.

Why this is written so firmly: until 6 August 2026 the workflow ended `Otherwise → 🔇 CAN SKIP`, so
Can Skip was whatever failed every positive test. A company-wide organisation update from the CEO
landed there, because it is not from a client, not addressed to Lexie by name, carries no account
keyword and is not a product release. The reason written beside it, "no action", was true and
answered the wrong question. Timecard approvals landed there too. **A category that collects the
unrecognised will keep swallowing important mail from senders nobody thought to list**, which is why
the fall-through is removed rather than the sender list extended.

**"No action needed" and "not worth your attention" are different things** and must not share a
category. The first is 📢 Read, No Action. Only the second is 🔇 Can Skip.

## Output Format (Option C - Mixed)

```markdown
📬 Inbox Triage ([count] unread emails checked in _00 UNREAD)

🚨 NEEDS RESPONSE ([count] emails)
────────────────────────────────────────────
[For each email, show full details:]
[number]. [Sender Name] <[email]>
   Subject: [subject line]
   Received: [absolute, as "Thu 30 Jul 3:04pm" — the aging script needs the real timestamp]
   Age: [the `cell` field from .claude/scripts/email_age.py, e.g. "🟡 2.3 business days (4.7 calendar)"]
   [If body preview available: Body preview: "[first 60 chars]..."]
   → [Reason: "Direct question, needs reply" / "You're in To: field" / "Client follow-up"]

⚠️ ACCOUNT-RELATED ([count] emails)
────────────────────────────────────────────
[Compact format, one bullet per email:]
- [Sender Name]: [Subject] ([relative date]) — [Account keyword matched]
[For an approval or admin action, say what it is and what it needs:]
- [Resource name]: Timecard approval — [Account] — week ending [date], [N]h — approve in Salesforce or reply "Approve"

📅 MEETING INVITES ([count] client-related)
────────────────────────────────────────────
- [Sender Name] [action]: [Subject] ([relative date])

📢 READ, NO ACTION ([count] emails)
────────────────────────────────────────────
- [Sender Name]: [Subject] ([relative date]) — [one line on what actually changed]

📋 FYI / PRODUCT UPDATES ([count] emails)
────────────────────────────────────────────
- [Sender/Source]: [Subject] ([relative date])

🔇 CAN SKIP ([count] emails)
────────────────────────────────────────────
- [Sender/Source]: [Subject] ([relative date])
```

If a category has 0 emails, omit that section entirely.

## Client Filtering

When invoked with a client argument (e.g., `/check-mail gyg`):
- Only show emails matching that client's domain or keywords
- Update header: `📬 Inbox Triage - GYG ([count] emails)`
- Apply same categorisation rules, filtered to that client

Valid client filters: `gyg`, `ag`, `eh`, `tic`, `iconic`, `cot`, `cotality`, `zip`, `zm`

## Save to File (--save flag)

If `--save` is present:
1. Write the full triage output to the single rolling file (no client filter or with one, same destination):
   - Path: `/Users/alexis.smith/Library/CloudStorage/GoogleDrive-alexis.smith@zendesk.com/My Drive/00 AVS Claude Code/Claude | Admin/Daily Triage/Email-Triage.md`
   - **Overwrite it each run** — this is a single rolling file, not a dated per-day file. The triage is only useful until Lexie has reviewed it, so there is no history to keep (same pattern as the daily brief). Put a `**Date**:` line and a `**Last updated**:` timestamp at the top so a mid-day re-run is unambiguous.
   - This is the same file the `daily-brief` skill writes, so the two stay consistent.
2. After displaying in chat, add:
   ```
   💾 Triage saved to: [relative path from working directory]
   ```

## Technical Notes

**Apple Mail Access**:
- Lexie's Gmail synced to Apple Mail as account `"Google"`
- Use AppleScript via `osascript` commands
- All `osascript` calls require shell access (no sandbox restrictions in Bash tool)
- Messages indexed 1-based, newest first
- Properties: `subject`, `sender`, `date received`, `read status`, `content`, `to recipients`, `cc recipients`

**Key AppleScript Patterns**:
```bash
# Count messages
osascript -e 'tell application "Mail" to get count of messages of mailbox "_00 UNREAD" of account "Google"'

# Get properties (bulk fetch, then zip in Python/shell)
osascript -e 'tell application "Mail" to get subject of messages 1 through 10 of mailbox "_00 UNREAD" of account "Google"'
osascript -e 'tell application "Mail" to get sender of messages 1 through 10 of mailbox "_00 UNREAD" of account "Google"'
osascript -e 'tell application "Mail" to get date received of messages 1 through 10 of mailbox "_00 UNREAD" of account "Google"'

# Get message body (for preview or checking if mentioned)
osascript -e 'tell application "Mail" to get content of message 1 of mailbox "_00 UNREAD" of account "Google"'

# Get recipients (to check if Lexie in To: vs CC:)
osascript -e 'tell application "Mail" to get to recipients of message 1 of mailbox "_00 UNREAD" of account "Google"'
osascript -e 'tell application "Mail" to get cc recipients of message 1 of mailbox "_00 UNREAD" of account "Google"'

# Delete message (move to Gmail Bin) - CRITICAL: Use [Gmail]/Bin for Gmail IMAP
osascript << 'APPLESCRIPT'
tell application "Mail"
    set msg to message [number] of mailbox "_00 UNREAD" of account "Google"
    set mailbox of msg to mailbox "[Gmail]/Bin" of account "Google"
end tell
APPLESCRIPT

# Archive message (remove from INBOX and _00 UNREAD)
osascript << 'APPLESCRIPT'
tell application "Mail"
    set msg to message [number] of mailbox "_00 UNREAD" of account "Google"
    set mailbox of msg to mailbox "All Mail" of account "Google"
end tell
APPLESCRIPT

# Archive + Label (remove from INBOX/_00 UNREAD, add to client label)
osascript << 'APPLESCRIPT'
tell application "Mail"
    set msg to message [number] of mailbox "_00 UNREAD" of account "Google"
    set mailbox of msg to mailbox "05 GYG" of account "Google"  # or whichever label
end tell
APPLESCRIPT
```

**Performance Tips**:
- Fetch all properties in parallel (separate osascript calls)
- Only fetch body content for emails where you need to check if Lexie is mentioned
- Use Python subprocess for complex logic if needed

**Gotchas**:
- `sender` returns format: `"Name <email@domain.com>"` or just `"email@domain.com"`
- `date received` returns: `"Monday, 8 July 2026 at 9:15:32 am"`
- Extract email from sender using regex: `<(.+?)>` or full string if no brackets
- **Keep the absolute timestamp for 🚨 items, do not convert to "2 days ago".** `email_age.py` needs `YYYY-MM-DD HH:MM` to band the age, and a relative string cannot be turned back into one. Relative form is fine for the lower tiers
- **Age every 🚨 item the same way the brief does**, by piping the received timestamps through `.claude/scripts/email_age.py --json`. Bands are business days so a weekend does not inflate them, and both figures get written. The rule is defined once, in `daily-brief/SKILL.md` Step 5 — read it there rather than restating it here.

  This matters because **this skill and `daily-brief` overwrite the same `Email-Triage.md`**. Until 4 August 2026 they wrote it to different specifications: the brief with banded ages, this skill with bare relative dates, so a mid-morning `/check-mail` silently replaced the morning's aged triage with a version carrying no ages at all. Nothing signalled the loss. Both now write ages, so a re-run refreshes them instead of stripping them.
- Check for Lexie's email in `to recipients`: `alexis.smith@zendesk.com` or `lexie.smith@zendesk.com`
- **CRITICAL FOR GMAIL**: Always use `[Gmail]/Bin` path for deletions, not just `Bin` — this is the Gmail IMAP-specific path that syncs properly
- Simple `delete` command doesn't sync with Gmail reliably — always use `set mailbox of msg to mailbox "[Gmail]/Bin"`

## Workflow

1. Confirm `_00 UNREAD` exists on the account, then read it. Absent means unreadable, not empty
2. Fetch message properties (subject, sender, date, read status) for all unread
3. For each message, test in this order and stop at the first match:
   - Extract sender email domain
   - Subject starts `Timecard Awaiting Your Approval` → ⚠️ ACCOUNT-RELATED (resolve the account via
     the legal entity table, and pull resource, week and total hours from the body)
   - From a client domain → 🚨 NEEDS RESPONSE
   - If internal (@zendesk.com):
     - Leadership sender or org-wide change signal → 📢 READ, NO ACTION
     - Lexie in To: with a question or task for her → 🚨 NEEDS RESPONSE
     - Asks Lexie to approve or action something on an account → ⚠️ ACCOUNT-RELATED
     - In CC with account keywords or a legal entity name → ⚠️ ACCOUNT-RELATED
     - Meeting invite terms in subject → 📅 MEETING INVITES (if account-related)
     - Product update terms → 📋 FYI / PRODUCT UPDATES
   - Matches a 🔇 CAN SKIP entry positively (Zoom/Gong, automated no-reply, survey, newsletter,
     non-client RSVP, or read-and-already-answered) → 🔇 CAN SKIP
   - **Matched nothing → 📋 FYI / PRODUCT UPDATES.** Never fall through to Can Skip
4. For "NEEDS RESPONSE" emails from internal senders where Lexie is in To:, optionally fetch body preview
5. Sort each category by date (newest first)
6. Display in Option C format
7. If `--save` flag, write to file

## Response to Lexie

After displaying the triage, add a brief summary line:
- If 0 unread: "No unread emails. Inbox clear! ✅"
- If 1-3 need response: "Top priority: [brief 1-line summary of most urgent]"
- If 4+ need response: "[count] emails need response. Start with [most urgent sender/topic]."

## Important Notes

- Use Australian English spelling
- Keep tone professional and grounded
- Don't read every email body (performance) — only when needed to determine if Lexie is mentioned
- If mailbox is empty, state: "No unread emails in [mailbox name]"
- Remember GYG terminology: "Guests" not "customers", AI agent = "Gomez"
