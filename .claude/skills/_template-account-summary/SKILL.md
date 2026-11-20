---
name: _template-account-summary
description: TEMPLATE — not a runnable skill. Copied by scaffold_account.py to create a per-account summary skill. Do not invoke directly.
user-invocable: false
---

# [ACCOUNT] Slack Summary Skill

You are helping [CONSULTANT] ([CONSULTANT_FULL]), a Managed Services Consultant at Zendesk, stay on top of activity in the [ACCOUNT] account.

This skill uses the `slack-scanner` agent to do the reading, and the channel registry as the source of truth for the channel ID and output path. Do not hardcode either.

## Your Task

1. **Look up the channel.** Read `Claude | Admin/slack-channels.md` and find the [ACCOUNT] row: channel name, ID, Type, and summaries folder. Use those, not values from memory.

2. **Work out the window.** Read the top of `_LATEST.md` in the summaries folder to find the most recent entry's date. The window runs from the end of that entry's period to now. If `_LATEST.md` has no entries, use the last 24 hours (or back to Friday if today is a Monday).

3. **Spawn the scanner.** Call the `slack-scanner` agent with the channel ID, channel name, window start and end (AEST), and account code [CODE]. Wait for its structured output.

   **The scanner's reading context comes from the registry row's Type column, never a hand-named list.** A `private (shared with the customer)` row means the customer reads along, so tell that scanner who said what matters more and that anything the consultant posts there is client-facing; a `public (internal)` row means the account team speaks candidly. The legend lives in the registry's How-to-use section.

4. **Check coverage before trusting the content.** The scanner returns a COVERAGE block. If `Truncated: yes`, or the window covered is materially narrower than the window requested, say so to [CONSULTANT] plainly rather than presenting the summary as complete. A zero message count with clean coverage is a genuine quiet period; a zero count with a truncation note is a failed read.

   **Check the action items against the named-owner test, do not just relay them.** The scanner sorts items into `ACTION ITEMS FOR [CONSULTANT]` and `WATCH, OWNER NAMED ELSEWHERE`, but the sort is the thing most worth a second pair of eyes, because a wrongly assigned action reads exactly like a correct one. For each item the scanner called an action, ask: **who was named in the channel as owning the next step?** [CONSULTANT] or Assist named, or an ask they owe, means it stays an action. Anyone else named, or nobody named, means move it to the Watch section with the owner written in. Never reason from consequence to ownership: a workstream that affects the account is not one Assist owns, and **AI Expert or AI delivery work is outside Assist for its hours, its scheduling and its delivery commitments alike**. Two kinds of miss have reached disk before being caught: a parallel AI build written as pressure on the Assist hours, and an invented action to confirm an AI Expert session date. Watch the sort, not just the content.

   **A zero count on this channel deserves a second look.** A past miss on a low-volume channel: the brief reported zero new messages when two replies had in fact landed on an older parent thread, invisible to a time-filtered read. If the scanner reports no activity here, check that its Method notes confirm an unfiltered fetch with thread selection by latest-reply timestamp. This channel is low-volume but its substance is almost always in threads.

5. **If no new messages**: tell [CONSULTANT] "No new activity in #[channel] since [last check date]. No summary generated." Do not write anything to disk.

6. **If new messages exist**, write the summary to `_LATEST.md` only. Do NOT create dated per-day files, and do NOT write to `_ARCHIVE.md` — the archive is retired because Slack is the permanent record and the local copy duplicated it.
   - **`_LATEST.md`** — prepend a new entry at the top (newest first). Carry **only posts by other people** (poster ≠ [CONSULTANT]), since you already know your own. Tight, scannable format, one line per section, no paragraph blocks:

   ```markdown
   ## [D Mon YYYY] — [headline]
   [N] msgs · #channel
   ▸ #[channel] — [key point from another poster's post, one line] · [link](https://zendesk.slack.com/archives/[channel ID]/p[ts, decimal removed])
   [one ▸ bullet per key point, 2-3 of them]
   ▸ Action: [action item by another poster, one line] · Watch: [watch item by another poster, one line]
   People: Zendesk — [names]; [ACCOUNT] — [names]
   ```

   **Every key-point bullet carries its channel and a Slack permalink (set 13 November 2026, with the scanner ts build).** The channel ID comes from that channel's row in the channel registry (`Claude | Admin/slack-channels.md`, or the adopter's equivalent); the ts comes from the `· ts <ts>` the scanner ends every key point with. Drop the decimal point from the ts to build the permalink: `1794450627.073549` becomes `https://zendesk.slack.com/archives/[channel ID]/p1794450627073549`, and the link opens the exact message the point describes. On single-channel accounts the `#channel —` prefix is redundant and can be left off; on multi-channel accounts it is the main value, because it says which channel each point came from. The dashboard's `parse_latest` reads this exact shape for the activity card, so do not improvise it: `▸`, the channel tag, ` — `, the point text, ` · `, then the markdown link. A coverage note or other meta bullet carries no link. The Action/Watch line is unchanged.

   `_LATEST.md` is a short, recent, other-people-only working file. It does not keep history — Slack is the permanent channel record, and by the time the profile is updated the substance is already captured there. Old entries drop out rather than compressing to a one-line form.

7. **Fold material channel facts into the account profile.** Channel facts belong in the profile's dated record, and nothing else carries them there: profile updates otherwise ride on processed sessions, so a channel-only fact can sit in `_LATEST.md` for days while the profile still says the old thing, and anything built from the profile repeats the old thing.
   - The profile is `[code]-account-profile.md` in the account's `CB_[CODE] | Profile` folder, next to the summaries folder. Read its top block (the Live now, Emerging and Top risk markers) and its dated changes list (Recent Changes, Recent Activity or the update log at the bottom, whichever this profile uses).
   - For each item in today's entry, ask whether it is a material workstream fact the profile does not already carry. The bar: an ownership or delivery-owner change, a new workstream, a status change on a live workstream, a governance or commercial decision. Routine updates, scheduling, and items the profile already has do not fold.
   - When one meets the bar and is missing, append one dated entry to the profile's dated changes list, in that profile's own format, marked channel-sourced, for example `**[D Mon YYYY] (from the #channel summary)** ...`. One to three lines; the profile's existing format wins. Written to the `.claude/PROSE_RULES.md` standard like every other output.
   - **The fold is append-only.** The only structured part a fold may touch, beyond the dated changes list, is the Top risk marker as the next bullet allows. Never edit workstream statuses, the health rating or any other structured part of the profile; those move only through processed sessions or [CONSULTANT] directly.
   - **Risk-shaped facts also fold into the Top risk marker (added 11 November 2026; insert-at-top, the account-level ownership rule and the reorder route set 12 November 2026).** When a folded fact is risk-shaped — a renewal threat or competitive assessment, a stakeholder pulling against Zendesk, a blocker on a live workstream, a named dissatisfaction that could affect retention — insert one bullet at the TOP of the profile's **Top risk** block, marked channel-sourced (`- [one line] (from the #channel summary)`), and advance the marker's as-at date to today. The fold bullet is written as one compact risk (set 19 November 2026): the condition plus what goes wrong if nothing changes, with evidence and detail staying in the dated record rather than chained into the bullet. It is the same shape the 19 November Top risk rewrite holds every block to. The block is about the account's risk, not Assist's workload, so a blocker folds regardless of which team owns the fix: the AI-delivery rules (never Assist hours, never Assist actions) do not apply to this fold. Insert-at-top is the recency default, not a ranking, so an older-but-bigger risk can sit beneath newer call-outs until [CONSULTANT] re-pins it. Never delete or edit existing bullets; reordering happens only on [CONSULTANT]'s say-so or through the Top risk checkpoint in a processed WIP (set 12 November 2026). If the marker is a single line, rewrite it as the block form (bare marker line, `- ` bullets, as-at line) with the existing text as the first bullet, then insert the fold above it. No duplicate bullet when the marker already carries the fact. The health rating is never changed by a fold: if the new risk is big enough that the rating looks wrong, say so in the response (`this reads like a rating change, green to yellow`) and change it only on [CONSULTANT]'s confirm.
   - A wrong fold is corrected the way any profile entry is.

8. **Respond to [CONSULTANT]**: "Summary added to `_LATEST.md`. Reviewed [X] messages from [date range]. Folded to profile: [one line naming the dated record and any Top-risk fold, or `no fold`]." Then 2-3 sentences on the most important items. If the scanner flagged truncation, lead with that.

## Important Notes

- Skip periods with no new messages. Don't create empty entries.
- Focus on what [CONSULTANT] needs to know, not exhaustive detail.
- Flag urgent items clearly. Judging urgency is this skill's job, not the scanner's.
- **How the prose reads is `.claude/PROSE_RULES.md`, read it before writing the entry.** Lead with the subject,
  state a fact once, no correction notes, no metaphors, no trailing justification. Every bullet in Key Updates
  and Important Context is one line. The standing `CLAUDE.md` rules apply too: Australian English, no
  clause-joining dashes, no buzzwords.

## Account context that changes how you read this channel

_Populate after the first few WIPs. This section holds the account-specific reading notes: who posts in the channel, which workstreams are not [CONSULTANT]'s, and anything that changes how an item should be read. The shared/internal reading context is never one of them: it derives from each registry row's Type column (legend in the registry's How-to-use section), so a channel rename or a new shared channel never stales this skill._
