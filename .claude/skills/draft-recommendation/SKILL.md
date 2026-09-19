---
name: draft-recommendation
description: Produce a client-facing recommendation doc (solution proposal) for an Assist Core account, from a problem + the account profile. Invokes z3n for the design assessment and wraps z3n's output in client-facing sections. Saves to the project folder.
model: sonnet
argument-hint: "[ACCOUNT CODE] draft a recommendation for [PROBLEM]"
user-invocable: true
allowed-tools:
  - Skill
  - Read
  - Write
  - Bash
---

# Draft Recommendation Skill

You are helping Lexie (Alexis Smith), Managed Services Consultant at Zendesk, produce a client-facing recommendation doc, a solution proposal for an Assist Core account. The doc is saved to the project folder so it persists and is the version the consultant taking over picks up.

## Your Task

Turn a problem + an account profile into a client-facing recommendation doc, a solution proposal. Invoke z3n for the design assessment, wrap z3n's output in client-facing sections, and save to the project folder. Do NOT send the doc, ever. Drafting only. Sending is `draft-email`'s job.

## Usage

- `/draft-recommendation` — ask what the recommendation is about, then draft it
- `/draft-recommendation TIC draft a recommendation for the exceptions field` — draft a client recommendation from a problem + the TIC profile, invoking z3n for the design assessment
- `/draft-recommendation COT draft a recommendation for the OCR rollout` — draft a client recommendation from a problem + the COT profile, invoking z3n for the design assessment

## Step 1: Establish the problem and account

Work out what the recommendation should address from:
- **Explicit problem** the user stated (e.g. "the exceptions field", "the OCR rollout")
- **An account code** — e.g. "TIC" means read `Claude | BoB/04 CB | The Iconic/CB_TIC | Profile/tic-account-profile.md`. Read the profile before drafting.
- If neither is clear, ask: "What problem is this recommendation addressing, and which account?"

Read the ATTENTION REQUIRED block, the **Plan & Entitlements** table in Section 4, the relevant project in Section 5, the stakeholders in Section 2, and Section 11. What matters: who is actually doing the build, what the account is entitled to, what is currently blocked and why, what the client has already been told, and any approval process that gates the obvious solution.

## Step 2: Invoke z3n for the design assessment

Run `/z3n` with the problem to get the design assessment: the capability-grounded approach (which Zendesk features, the data model, the constraints/controls). z3n does the capability verification via the Help Centre, the knowledge base, and #ask Slack. The design assessment is the technical input to the recommendation.

**Why z3n does the design, not this skill.** z3n is the Zendesk-expert skill with the capability verification discipline. This skill is the comms wrapper. If it did the design reasoning itself without z3n's verification, it could recommend a feature that doesn't fit, doesn't exist, or is misconfigured. z3n does the technical design (what it's expert at); this skill does the client-facing wrapping.

## Step 3: Apply the output structure

Wrap z3n's design assessment output in the six-section client-facing format:

```
## Problem statement
[One line: the core problem in the customer's own terms. Then symptom bullets, each one concrete thing that shows up because of the problem. Then a "What this leads to" sub-section: one line on the consequence, in plain language.]

## Desired outcomes
[One line: "What done looks like:". Then bullets, each one outcome the solution delivers.]

## Recommendation
[One line: the recommended approach, grounded in native Zendesk capabilities. Then a table: Zendesk feature | What it does | Why it fits. Each row one feature from the z3n design assessment, restated in client language.]

## The process at a glance
[One line on how the pieces operate. Then the flow diagram: a vertical flowchart showing the end-to-end process. Build it as HTML embedded in the doc (the Markdown ASCII source is the editable version). If the problem is multi-channel, show the channel decision and the branch points.]

## What this means for [Client]
[ONLY when an account code was given. A table: Area | What it means for [Client]. Rows: Current Subscription and Add-on, Configuration work, Blockers and Dependencies, Approval process, What they've already been told. State plainly where the documented happy path is closed off for this account.]

[Optional: a "Detailed build design..." line pointing to a separate Technical Architect scoping document, if the build detail sits outside the recommendation.]

## Decisions we need from you
[Numbered list. Each decision the client owes an answer on before build, in client language, with a named owner never "the account team".]

## Effort
[One paragraph: T-shirt or hours, with what drives it up. Say plainly whether it is a commitment or a scoping estimate.]

## Timeline
[One paragraph: when, gated on what.]
```

**Section sizing.** Only include a section if it carries something the previous section did not. If a section would restate the one above, drop it. A one-paragraph answer is correct when the question is one paragraph.

## Step 4: Apply Lexie's writing style

Read `.claude/PROSE_RULES.md` and apply it throughout. The rules that matter most here:
- Australian English spelling
- Simple, professional, warm, grounded. Complete, polished sentences.
- No em-dashes or hyphens joining clauses. Use commas, full stops, brackets, or colons. Genuinely hyphenated words (follow-up, go-live) are fine.
- No corporate buzzwords or filler.
- Lead with the plain-language answer, detail underneath.
- **No metaphors and no stock idioms.** Say what the thing does with a plain verb.

## Step 5: Draft and confirm

Show the user the proposed recommendation doc in chat first. Ask: "Draft this into the project folder? (yes/edit/cancel)"

- **edit**: adjust and re-show
- **cancel**: stop, create nothing
- **yes**: proceed to Step 6

## Step 6: Save the doc to the project folder

Save to `Claude | BoB/NN CB | ACCOUNT/CB_[CODE] | Projects/[Project Name]/[Project]_Recommendation.md`. Use the Write tool. Do NOT save to the profile folder, a deliverables folder, or anywhere else. The project folder is the home because the recommendation is working material tied to a build, not a source of truth or a deliverable.

**Filename**: `[Project]_Recommendation.md` (e.g. `TIC_Exceptions-Field_Recommendation.md`). Match the existing project-file naming in that folder.

## Notes

- **The recommendation doc never sends.** Sending is `draft-email`'s job. This skill drafts only.
- **The flow diagram renders as HTML embedded in the doc.** The Markdown ASCII version is the editable source. If the doc goes to the customer as a PDF, use `.claude/scripts/html_to_pdf.sh` to render the HTML.
- **Multi-channel problems get a channel-difference note.** After the Recommendation table, add one line noting where the approach differs by channel (e.g. "On voice and email, the verification is human-driven rather than bot-driven, possibly via a custom app"). Only when the problem is multi-channel.
- **The Mindful notes are problem-type-specific.** Source them from the z3n knowledge base (e.g. `guides/ocr-cutover-playbook.md` for OCR routing problems) or a per-problem knowledge file, tagged by problem type, so when a similar problem is raised on another account the skill pulls the relevant Mindful notes from the common folder rather than re-deriving them each time.
- **The account profile is not a product source.** It says what this client is doing, not how Zendesk works. Product facts come from z3n, always.
- **Invoke z3n for the design, not this skill.** z3n has the capability verification discipline. This skill wraps; it does not redo the design.
