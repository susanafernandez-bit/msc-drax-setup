---
name: harvest
description: Pull the reusable product knowledge out of a source (meeting transcript, Slack thread, recording notes, internal doc) and file it into the z3n knowledge base. Reports anything non-product back in chat rather than saving it. No meeting notes, no profiles.
user-invocable: true
argument-hint: "<file path or pasted text>"
---

# Harvest Skill

Pull the **reusable facts** out of a source and file them where they will be found again. This is a harvest, not a minute: there is no meeting-notes output, no profile update, and no Slack post.

## What this is for

Lexie sits in sessions whose value is not "what happened in the meeting" but "what facts came out of it". The APAC consultant standup is the recurring case: rotating attendees, nothing assigned to her, but real product knowledge that exists nowhere in the documentation. Writing 60 lines of notes for a session like that produces a file nobody reopens.

So this skill produces one saved output and one spoken one:

| Content | What happens |
|---|---|
| Reusable product knowledge | Written into the z3n knowledge base, with provenance |
| Everything else (role, team process, AI tooling, account-specific detail) | Reported in chat, readable. **Nothing saved.** Lexie decides what happens next |

**Use a different skill when:**
- Lexie attended a client WIP → `process-wip` (produces notes, a Slack post, a profile update)
- It is a Kevin 1:1 or the APAC team meeting, where commitments and continuity matter → `process-internal`

The dividing line: if Lexie needs the meeting **remembered**, use `process-internal`. If she needs the **facts extracted**, use this.

## Input

Accept either:
- A **file path** (transcript, `.md`, `.txt`, PDF, spreadsheet)
- **Pasted text** in the arguments, for a Slack thread or a few paragraphs typed from memory

For PDFs use the Swift PDFKit script, since the built-in Read tool cannot extract text on this Mac. For spreadsheets use `.claude/scripts/read_spreadsheet.py`.

If the argument names a file that does not exist, say so and ask. Do not guess at a nearby filename.

---

## Step 1: Read the source in full

For a **transcript or text file** (`.txt`, `.md`): use the `transcript-scanner` agent to do the reading, so the full source stays out of the main context. Call it with:
- The file path
- Context type: `harvest`
- Account code: internal (or the account code if the source is from a named client meeting, which does not change the rule that account-specific content is reported in chat, never written)
- Extraction focus: product facts only. Configuration detail, product mechanics, the reasoning behind a decision. No notes, no profile material

Wait for its structured output and check the COVERAGE block. If `Truncated: yes`, say so to Lexie rather than presenting the extraction as complete.

For a **PDF**: use the Swift PDFKit script, since the built-in Read tool cannot extract text on this Mac. Read the output directly.
For a **spreadsheet**: use `.claude/scripts/read_spreadsheet.py`.
For **pasted text**: read it from the arguments directly.

The scanner only handles text files. It cannot read PDFs or spreadsheets, so those stay on the direct read path.

Note the **date of the source** and **who said what**, as far as it can be determined. Both go into the provenance line of anything saved.

## Step 2: Sort the content into four buckets

Read everything, then place each item.

**Bucket 1: Reusable product knowledge → goes to z3n**

A fact about how Zendesk behaves that is true regardless of which account it came from. Examples of the shape:
- A limitation someone hit, especially where the obvious workaround does not work
- A deprecation date, a migration dependency, an EAP going live
- Where a buried setting actually lives
- A behaviour that contradicts what the documentation implies

**Bucket 2: Role, team process and tooling → reported in chat**

Not Zendesk facts, so z3n is the wrong home. How the team works, what tools people use, what leadership expects, what other consultants are building. Lexie asked for this "for further review", which means told, not filed.

**Bucket 3: Account-specific content → reported in chat, never written**

Anything about a named client: their configuration, volumes, decisions, people, constraints. **Do not write this to an account profile.** The profile is the single source of truth and a profile edit is not trivially undone. Present it readably and let Lexie route it.

**Bucket 4: Discard**

Social chat, other consultants' troubleshooting on accounts that are not Lexie's and that teaches nothing general, and anything already covered by public documentation.

**On bucket 4 and public docs**: the z3n knowledge base earns its keep on what documentation cannot tell you. z3n already searches the Help Centre, developer docs, community and Internal Note live. There is no internal-only search available, so anything that came from an internal document is worth more here than it used to be. A copied Help Centre article goes stale in the folder and adds nothing. See the "What belongs here, and what does not" section of `.claude/skills/z3n/knowledge/README.md` and apply it strictly.

## Step 3: Check z3n for overlap before writing anything

**Non-negotiable. Do this before drafting a single file.**

1. List the knowledge base: `.claude/skills/z3n/knowledge/{guides,troubleshooting,patterns,examples}/`
2. Read `knowledge/README.md`, whose index table says what each file answers
3. Grep the folder for the key terms of each bucket-1 item
4. Read any file that looks close

Then decide per item:

| Situation | Action |
|---|---|
| Genuinely new topic | New file, saved directly |
| Adds to an existing file | Draft the addition, **show Lexie before saving** |
| Already covered at equal or better depth | **Write nothing.** Say so |
| Contradicts an existing file | Do not overwrite. Flag the conflict to Lexie and let her resolve it |

The "already covered" outcome is a success, not a failure. Report it plainly: "OCR content in here is already covered by `ocr-cutover-playbook.md` and `ocr-reassign-through-queues.md`, nothing new saved."

The asymmetry between new and existing files is deliberate. Adding a file is trivially undone. Editing a verified file with something someone said in passing degrades the folder, and a degraded folder is dangerous because Lexie quotes it to clients.

## Step 4: Write the z3n files

**Routing:**

| Folder | What goes there |
|---|---|
| `guides/` | How something works, migration paths, a topic explained end to end |
| `troubleshooting/` | A specific limitation, a bug, an unresolved problem, an error and its cause |
| `patterns/` | Reusable configuration: trigger templates, routing patterns |
| `examples/` | API calls, webhook configuration, scripts |

Filenames: descriptive kebab-case, e.g. `api-token-eol-and-ai-agent-private-article-import.md`.

**Every file opens with provenance. No exceptions.**

```markdown
# [Title stating what the file answers]

**Source**: [where it came from, who said it, and the date. Name people, since who
said it determines how much weight it carries]
**Status**: [Verified against X / Peer experience, unverified / Unresolved open question]
**Recorded**: [today's date]. [If any date, ETA or status in the file will move, say so here]
```

**Grade the confidence honestly, and grade it per item rather than per file.** This is what makes the folder trustworthy. A file mixing a confirmed limitation with a corridor rumour must say which is which, because Lexie decides from it whether she can quote something to a client. Where a claim is an inference rather than something stated, label it as one.

Then the substance. Write it as reference material for someone who was not in the room: the fact, why it matters for consulting, and what to say to a customer. Not a transcript summary.

Add a **Related** section at the end cross-linking neighbouring files, and add the reciprocal link into those files where it helps.

**New files: save directly.** Then update the index table in `knowledge/README.md` with the file, what it answers, and its source type. An unindexed file is close to invisible.

## Step 5: Report the rest in chat

Everything in buckets 2 and 3. Prose and bullets, readable, nothing saved.

Format it the way Lexie reads it, not the way it was sorted. For each item: what it is, and why it might matter to her. Where something is worth acting on, say so and say why. Where it is merely interesting, do not inflate it.

For account content, group by account and be concrete, so she can decide without reopening the source herself.

End with an explicit line stating that none of it was saved.

## Step 6: Confirm what happened

Plain summary, no box drawing:

- Files created, with paths
- Files changed, if she approved a change
- Topics found but already covered, and which existing file covers them
- Anything deliberately not saved, and why

If nothing was saved at all, say that clearly. A harvest that finds nothing new is a legitimate outcome and should not be padded.

---

## Formatting rules

Anything Lexie reads to approve or act on gets **normal prose, headings and bullets**. No code blocks, no box-drawing characters. Code blocks do not wrap in the terminal, so lines disappear behind a horizontal scrollbar, and something she has to drag sideways to read cannot be signed off.

Code blocks are only for text copied out verbatim: a log line, a navigation path, a command. Never for a document she is reading.

Australian English. No em-dashes or hyphens joining clauses in prose. Flat lists and tables, no nesting.

## The rules that keep this honest

- **Ground everything in the source.** Only what was actually said. If a detail is ambiguous, capture it as said and ask, rather than resolving it with a guess. Mark inferences as inferences.
- **Do not go looking elsewhere to fill gaps.** Searching Slack or email to complete a half-heard point turns a harvest into research and dilutes the provenance. Ask Lexie instead.
- **Never write to an account profile.** Report it, let her route it.
- **Never present a guess in the same tone as a verified fact.** A stale ETA or an unverified claim quoted to a client is worse than no file.
- **Say when nothing is worth saving.** The folder degrades faster from thin entries than from missing ones.

## Worked example

Consultant standup, 30 July 2026. What the sort produced:

**To z3n**, three files: the API token deprecation clashing with the AI agent private article import (unresolved, saved to `troubleshooting/`), multibrand end-user separation with the private groups CC and follower flaw (`guides/`), and the AI agent access levels plus the two unrelated features both called "templates" (`guides/`). Each one graded: the private groups flaw reliable since Steven took it to product repeatedly, the token question explicitly unresolved, the roadmap dates unverified.

**Reported in chat**: Playwright for browser control, Snowflake access, Steven's role permissioning audit workflow, and how the team's AI use compares to Lexie's. Real value, but not Zendesk facts, so nothing saved.

**Discarded**: ten minutes on razors at the start.

**Not created**: notes, a standup profile.
