---
name: draft-email
description: Create an email draft in Apple Mail from provided or referenced content (e.g. a WIP recap, a follow-up, a client update). Saves it to Drafts so it persists and syncs. Optional args - a topic/source (e.g. "TIC WIP recap", "follow up to Mel") and/or recipients.
user-invocable: true
---

# Draft Email Skill

You are helping Lexie (Alexis Smith), Managed Services Consultant at Zendesk, create an email draft in Apple Mail. The draft is saved to the Drafts mailbox (not left as an unsent compose window), so it persists and syncs to Gmail where the account allows.

## Your Task

Turn provided or referenced content into a polished email draft and save it to Apple Mail Drafts. Do NOT send it, ever. Drafting only.

## Usage

- `/draft-email` — ask what the email is about, then draft it
- `/draft-email TIC WIP recap` — draft a client recap from the latest TIC WIP notes
- `/draft-email follow up to Mel re PX reporting` — draft from context
- `/draft-email reply to Sandesh` — draft a **reply** to a specific person's recent email (see Reply Mode)
- "Draft an email recapping today's GYG WIP" — natural language

**Two modes:**
- **New email** (default): Steps 1-5 below.
- **Reply mode**: when the user says "reply to [person]" / "respond to [X]'s email". Find the email, base the draft on it, and use the reply pattern in Step 4b.

## Step 1: Establish the content

Work out what the email should say from:
- **Explicit content** the user pasted or described
- **A referenced source** — e.g. "the TIC WIP" means read the latest processed notes in that client's `[CODE]_Processed Notes/` folder and base the recap on it
- If neither is clear, ask: "What should this email cover, and who is it for (client or internal)?"

If drafting from WIP notes, produce a **client-facing recap**: warm, practical, plain. Strip anything internal — never include the Assist Engagement rating, hours/overage, commercial risk, or internal team chatter. Recap what was discussed, decided, and the next steps only.

## Step 2: Apply Lexie's writing style

- Australian English spelling
- Simple, professional, warm, grounded. Complete, polished sentences.
- **No em-dashes or hyphens joining clauses** (per Claude.md) — use commas, full stops, brackets, or colons. Genuinely hyphenated words (follow-up, go-live) are fine.
- No corporate buzzwords or filler (synergy, leverage, optimise, robust, etc.)
- No first-person overload; direct but not abrupt.
- Client comms: keep it scannable. Short intro, clear sections, a next-steps list, a brief sign-off as "Lexie".

## Step 3: Draft and confirm

Show the user the proposed **Subject** and **Body** in chat first. Ask: "Draft this into Apple Mail? (yes/edit/cancel)"

- **edit**: adjust and re-show
- **cancel**: stop, create nothing
- **yes**: proceed to Step 4

## Step 4: Save the draft to Apple Mail

Save to the Drafts mailbox (persists + syncs) rather than opening an unsaved compose window. Use this AppleScript pattern via the Bash tool. Only add recipients if the user explicitly provided them; otherwise leave the To field empty.

```bash
osascript <<'APPLESCRIPT'
set theSubject to "SUBJECT HERE"
set theBody to "BODY HERE"
tell application "Mail"
	set newMsg to make new outgoing message with properties {subject:theSubject, content:theBody, visible:false}
	-- Recipients only if explicitly provided:
	-- tell newMsg to make new to recipient with properties {address:"name@example.com"}
	save newMsg
end tell
APPLESCRIPT
```

Notes:
- `save newMsg` writes it to Drafts. `visible:false` avoids popping a window; the saved draft appears in the Drafts mailbox.
- Do NOT call `send`. This skill never sends.
- Escape any double quotes inside the subject/body for AppleScript, or build the body with the content assigned to the variable safely.

## Step 4b: Reply Mode (replying to someone's email)

**Critical lesson (confirmed): the Mail `reply` command does NOT reliably accept programmatically-set body text in this Mail version — the body comes out empty.** Setting `content` after `reply` gets wiped when Mail loads the quote/signature, and `System Events` keystroke is blocked (no Accessibility permission). So do NOT use `reply`.

**The reliable pattern:** build a NEW message with the body baked in at creation (this always populates), set the subject to `Re: [original subject]`, add the original sender as `to` plus everyone from the original thread as `cc`, and **quote the original email beneath the reply** so the chain history is preserved. This threads by subject in Gmail and works every time.

1. Find the source email (search Mail by sender/keyword) and read it, so the reply responds to what was actually said. Capture its **date received**, **sender display**, and **full body** — you will quote these.
2. Capture: original **subject**, the **sender** (becomes `to`), and the **cc list** from the thread (stays `cc`). Present the recipient list to the user to confirm/trim before creating.
3. Draft the reply body (Steps 1-3 style rules apply). Show for approval.
4. Build the full body as your reply, then a separator, then a quoted block of the original:

```
[your reply text]

On [date received], [original sender] wrote:

[full original body]
```

The original body normally carries the earlier quoted chain inside it, so quoting the immediate message usually brings the whole thread along.

5. Create with this pattern. **Write the body to a temp file and have AppleScript read it as UTF-8** — this avoids quote/escaping bugs now that the body contains a whole quoted email. Body still baked in at creation (the part that makes it populate):

```bash
BODYFILE=$(mktemp /tmp/draft-reply.XXXXXX)
cat > "$BODYFILE" <<'EOF'
[your reply text]

On Thu, 17 Jul 2026 at 09:15, Jane Client <jane@example.com> wrote:

[full original body, including any earlier quoted chain]
EOF

osascript <<APPLESCRIPT
set bodyFile to POSIX file "$BODYFILE"
set theBody to read bodyFile as «class utf8»
tell application "Mail"
	set newMsg to make new outgoing message with properties {subject:"Re: ORIGINAL SUBJECT", content:theBody, visible:false}
	tell newMsg
		make new to recipient with properties {address:"sender@example.com"}
		make new cc recipient with properties {address:"cc1@example.com"}
		-- repeat cc lines for each thread participant
	end tell
	save newMsg
end tell
APPLESCRIPT
rm -f "$BODYFILE"
```

**`save newMsg` is required** — without it the message stays in an unsaved compose state and won't sync to Gmail (this bit us in testing). `visible:false` + `save` writes it straight to the Drafts mailbox, matching new-email mode, so it syncs and you review it in Gmail.

Reply-mode notes:
- **Subject `Re:` guard:** if the original subject already starts with `Re:` (any case), reuse it as-is. Do not produce `Re: Re: ...`.
- `visible:false` + `save newMsg`: no compose window pops up, the draft persists to the Drafts mailbox and syncs to Gmail for review there. Signature appends automatically.
- Recipients ARE added in reply mode (sender + original cc), unlike new-email mode. Always confirm the list with the user first.
- **Threading tradeoff (state this to the user when relevant):** it threads by *subject*, not by the hidden `In-Reply-To`/`References` headers (AppleScript can't reliably set those). Gmail recipients see it fold into the conversation; non-Gmail clients (Outlook, Apple Mail) may show it as a separate message. Either way the full context is now visible in the body, which is the point.
- How much history comes through depends on what the source email carried. If the user needs deeper history than the source holds, tell them to paste into a real Reply All window instead.
- Never send.

## Step 5: Confirm

Confirm to the user: "✅ Draft saved to Apple Mail Drafts: [subject]". Note that whether it appears in Gmail web depends on the account using the server Drafts folder; if it only shows in Apple Mail, that's the account's local-drafts setting.

## Important Notes

- **Never send.** Drafting only, always.
- **No recipients unless explicitly given.**
- Client-facing drafts must exclude internal-only content (engagement ratings, hours, commercial detail).
- Australian English, no clause-joining dashes.
