---
name: account-review
description: Run a Zendesk configuration review for an Assist Core account, end to end. Pulls the config via OAuth, analyses it into a register, writes the customer-facing draft, and builds the workbook and final PDF. Carries hard pre-flight blocks (hours guardrail, Explore foundation reports) and the OAuth client setup walkthrough.
user-invocable: true
---

# Account Review Skill

You are helping run a Zendesk configuration review for an Assist Core account. The review is a four-phase process: pull the data, analyse it into a register, write the customer-facing draft, review it with the customer, then build the final artefacts.

**This is discovery work, run when an account review is scoped.** No scheduling, nothing in the daily brief, nothing in `DELIVERABLES.md`.

**The method doc is the rulebook: `Claude | BoB/ACCOUNT-REVIEW-METHOD.md`, shipped with the repo.** This skill carries the sequence and the hard blocks. Where a step says "section N", that is a section of the method doc, and its rules are binding for that step. Read the relevant section before executing the step the first time in a session.

## What a review produces

Four artefacts, each with a distinct home. The separation matters (method doc section 1).

| Artefact | Holds | Lives in |
|---|---|---|
| Review register | Everything: findings with IDs and status, verification state, coverage, source faults, dropped findings, method notes, activity and decisions logs | `[CODE]_..._Register.md` in the review's project folder |
| Customer-facing draft | Confirmed observations and recommendations only, restated for the customer | `[CODE]_Configuration-Review_DRAFT.md`, ending as a styled PDF built from HTML |
| Supporting workbook | The lists behind each section's numbers | `[CODE]_Configuration-Review_Workbook.xlsx` |
| Reports workbook | Every report the review cites, one tab per report, plus an Index tab mapping each quoted figure to its tab | `[CODE]_Configuration-Review_Reports.xlsx` |

The register is the single source of truth. The draft carries only what is ready to show. The workbook carries the detail the doc summarises. The reports workbook carries the evidence.

## Usage

- `/account-review [CODE]` (or "run an account review for [account]")
- Resume an in-progress review the same way: the skill detects an existing register and opens with a session brief (see Resume behaviour).

## Folder setup

Review home: `Claude | BoB/[NN] CB | [Client]/CB_[CODE] | Projects/[CODE]_Account Review_[MMYYYY]/`. Create it if this is a new review; leave an existing review's folder untouched.

Example: `Claude | BoB/[NN] CB | [Client]/CB_[CODE] | Projects/[CODE]_Account Review_[MMYYYY]/`.

## Resume behaviour

Before anything else, check for an existing register in the review folder. If one exists, the review is in progress: open with a session brief before continuing, covering key findings settled so far, which sections are approved, and exactly where to pick up (the register's Next session plan, which opens with "Resumes here"). No input from the consultant is needed to trigger this. Within a session, unresolved sections are identifiable by `> ⚠️` markers still present in the draft.

## Prerequisites

The trialer's checklist, read before Phase 1. The Dependencies table at the bottom carries the same items as "what degrades without each".

| Prerequisite | Covers | Without it |
|---|---|---|
| Instance access: assume-in, or the customer's named admin | The one-time OAuth client for the pull | The review cannot run at all |
| An authenticated Salesforce CLI (`sf`, your own org login) | Entitlements from Current Products, and the hours basis | Entitlement positions become "confirm with the account team" |
| The repo clone, with the setup run | This skill, the scripts, the templates, the rulebook, and z3n, which the setup step builds from its shipped template | Terminology checks, Help Centre references and deep-link shapes degrade |
| Python 3 with `requests`, `openpyxl`, `markdown` | The pull, workbook and build scripts | Those scripts fail on import |
| The nine Explore foundation reports, run in the customer's instance | The behaviour half of every figure | Hard block (pre-flight) |
| The hours answer, from the account team | The hours guardrail | Hard block (pre-flight) |

Delivery-time only: Google Drive for the customer-folder step, or the share-link path where the tree is not synced. The tam-ops toolkit is not a prerequisite of this skill.

## Phase 1: Pull the data

Nothing in the later phases happens without the pull. Two hard blocks come first.

### Hard block: hours guardrail

Before the pull, ask: **"How many hours remain this month for [account]?"** and block until answered. This is the forecast-before-committing rule: the review's hours are estimated against the 28-hour cap before any work begins, not reported after. If the remaining hours cannot carry the review, stop and say so before anything runs.

### Hard block: Explore foundation reports

Nine exports are required before the review starts, saved into the project folder. Block until all nine are present. Date range: last 3 months from the pull date. Links to the Explore articles are provided by z3n at runtime. If a finding looks off mid-review, run the same report on the other date filter as a cross-check.

Run on both ticket created date and ticket solved date (eight reports):
- Ticket volume by channel
- Tickets solved by group
- SLA achievement and breach by policy
- Satisfaction by channel

Run once (current state, no date filter):
- Unsolved tickets by group and status

### Create the OAuth client

The pull scripts authenticate with a confidential OAuth client, not an API token (API token creation stops 27 October 2026; all tokens stop working 30 April 2027). One client is created per review, in the account's Admin Center, and deleted when the pull is confirmed complete. The `read` scope is read-only across every GET endpoint, so the customer-facing reassurance is: nothing in this path can change their instance.

The setup walkthrough, written so it works both when the consultant has assume-in access (they follow it themselves) and when guiding the customer's named admin:

1. In Admin Center, go to **Apps and integrations > APIs > OAuth clients**.
2. Click **Add OAuth client**. Trap: Admin Center holds two near-identical pages pointing in opposite directions. **Connections > OAuth client** is outbound (its form asks you to type in a third party's Client ID, Client Secret, Authorize URL and Token URL; its button reads "Add client"). **APIs > OAuth clients > Add OAuth client** is inbound, the one needed here: its form starts with Name and Client kind, and Zendesk issues the Identifier and Secret after saving rather than asking for them. The plain test: in the inbound form you never type an ID or a secret, Zendesk hands them to you.
3. Fill in: Name (e.g. `config_review_pull`), **Client kind: Confidential**, Redirect URLs `https://localhost` if the form requires one (this flow never redirects), **Scopes: `read` only** (leaving scopes empty allows all scopes, the opposite of what is wanted).
4. Save. The **Secret** appears on the lower part of the page and is displayed in full exactly once. Copy it in full immediately; afterwards only the first nine characters are ever visible. The **Identifier** (auto-filled from the name) and this Secret are the two values the scripts prompt for.
5. Display trap: the client's status column reads **Inactive** on creation. It flips to Active on first use. Inactive means not-used-yet, not broken, but it reads like a fault mid-setup, so say so before the admin sees it.

### Run the pulls

From the review's project folder in Terminal (scripts prompt for credentials, so they are never run through a tool call). Run order: config, then tickets and events if the review covers ticket flow.

```
python3 <workspace>/.claude/scripts/fetch_zendesk_config.py
python3 <workspace>/.claude/scripts/fetch_zendesk_tickets.py --days 7
python3 <workspace>/.claude/scripts/fetch_zendesk_ticket_events.py --days 7
```

Each script prompts for **OAuth client ID** (the Identifier), **Client secret** (the Secret), then **Subdomain**. Saving to `.env` means the other scripts pick the credentials up without asking; either answer is safe, and the `.env` is deleted with the client at cleanup. Output lands in `zendesk_config_<subdomain>/` and `ticket_data_<subdomain>/` in the run folder.

Expected output, so a clean run is not mistaken for a fault: `note:` lines reporting a fallback response key are the script working as designed; a zero count on a quiet area is a correct answer, not an error; `✗ Token request rejected (400)` means the scope or the client setup, not the network.

Config pull specifics (method doc section 2): request the `usage_30d` sideload (the script does by default) for dormant-active analysis; pull each Help Center brand by its own subdomain, never `--brand-id` (it does not filter articles); skip test sandboxes and brands with no articles.

### Clean up and stand up the register

When the pull is confirmed complete: delete the OAuth client in Admin Center (this kills the Secret, the long-lived credential) and delete `.env`. Remaining analysis runs off the frozen pull on disk.

Then stand up the register from the pattern in method doc section 8, and copy the doc template (`Claude | BoB/TEMPLATE_Configuration-Review.md`) into the project folder, prefixed with the account code.

## Phase 2: Analyse per-area into the register

Work area by area. Read the pull with `zendesk_config_summary.py` (never open the raw JSON files; reading them directly is the single largest cost in a review). Record findings with IDs and status words, grouped per area, into the register. Do not write the customer-facing draft yet.

Rules that bind this phase, all in the method doc: register pattern and controlled vocabulary (section 8), entitlement checking before recommending any feature (section 9), web form and submission path logic (section 10), Intelligent Triage and Copilot gating (section 11), AI agent capabilities (section 12), sources of truth by data type (section 13, including the reports-read-in-the-analysis-pass rule: the config pull proves structure, the dashboard reports prove behaviour, and an area's analysis reads the held reports that touch it in the same pass as the config, before drafting), the verification rules (section 7, including the Needs-instance marking: a finding whose customer-facing wording describes a value the customer sees on a screen is marked "Needs instance" at recording and is not drafted until the screen is seen), and the source faults and traps carried forward from three production reviews (section 14). Read section 14 before the first analysis pass; every trap there was paid for on a live review.

Anything not yet confirmed is recorded as a candidate in the register and flagged in the working draft with the flag format (method doc section 17, set 16 October 2026):

```
> ⚠️ **Flagged: [name] (Section N, register ID)**
> - Why it's flagged: The facts that made it a flag, in Zendesk's own words for what the screen shows, plain statements for the reading.
> - What's needed: [action type]: what would settle it.
```

Four action types, and the type is the opening of the what's-needed bullet: **your call on** (a consultant decision), **explore** (run a report), **instance** (check in Admin Center), **ask customer** (needs a customer answer). The two bullets are the standard shape for every flag regardless of type. Every noun in a flag names something countable or pointable on a screen (tickets, fires, agents, macros); summary nouns standing in place of the thing (traffic, load) are banned. Greppable on `> ⚠️`, so unresolved sections are findable across sessions. Removed before the final build.

Personal-data rule (settled 15 October 2026): agent names and emails may be named where they make an action concrete, they are the customer's employees. End-user and customer personal data is never named. The workbook carries counts only.

## Phase 3: Write the customer-facing draft

**The drafting sequence, settled 16 October 2026 from a production dry-run trial.** After the analysis, write the full draft in one pass: every section, to the final format, with the writing rules applied at generation rather than as a later correction pass. Candidates stay in the register or appear in the draft as flagged items (the flag format above). **Then the revalidation check runs (set 22 October 2026, from Lexie's AMY revisit): every figure and data statement in the draft is re-derived from the frozen pull and the held reports, section by section, via the review's `revalidate.py`, before the section-by-section review begins.** A figure that fails updates the draft and the register in the same pass; a finding that needs a call stays flagged. This is what makes the section review an approval of final numbers: a section approved before its figures are verified can be corrected afterwards, and the approval was then on text that no longer exists. Then open the draft and hand back the flag list in chat: harvested mechanically from the `> ⚠️` markers, never composed from memory, split by who resolves what (your-call and instance flags are resolvable in the review; ask-customer flags are carried). The consultant then triages: work the flags first, or run the section-by-section review linearly from Section 1. The section-by-section review in chat is the approval gate either way.

Carry only confirmed observations across, restated for the customer. Candidates stay in the register or appear explicitly as a To confirm line.

The template structure, observation numbering, terminology, recommendation style, and verification rules are method doc sections 3 to 7. Read sections 4, 6 and 7 before writing the first section of a review; they carry the naming rules, the header rules and the verification rules (only confirmed observations; candidates framed as to-confirm; never present a guess in the same tone as a verified fact; where two sources disagree, keep both and name each; never state possible causes in the draft) that every draft is judged against.

**No raw IDs in the draft (set 16 October 2026, method doc section 4).** Every reference to an object is the object's name first, with the link on the name, following the deep-links knowledge file and linking only a URL shape verified on the account. A deleted object is named by its state, with no link. Ticket references are the ticket number as the link text, pointing at the agent ticket URL. **Asana cards on the customer's Assist board link the same way: the item ID as the link text, pointing at the card's Asana URL, wherever the card is referenced (method doc section 4, set 22 October 2026).** Internal IDs stay in the register.

**Quality gate before section review (hard).** Before any section is shown to the consultant for approval, apply the writing rules as hard constraints (method doc section 17, Writing quality): one idea per statement; no prose restating what a table already shows; length follows the content; Zendesk terminology only, checked against z3n at the point of writing any section that references a product feature; recommendations are positions, not configuration steps. Then run the mechanical guardrails (method doc section 17, set 16 October 2026), each grep on the whole file, including untouched sections: the banned-phrase list, the vague-quantity list, every number traced to the register's figures table, measurement words needing a named source, and parentheticals carrying a claim. If any check fails, the section is not shown. **When a section is reworked at its gate, its Section 21 rows update in the same pass, and a new recommendation gets its row in the same pass (method doc section 6, set 22 October 2026): rows left for later drift as the sections underneath them change.** The Section 21 gate carries one more check: every row is sorted by its Where column and verified against the sections in both directions, every section recommendation has a row and every row matches its section's current wording and disposition (method doc section 6, set 21 October 2026).

Product behaviour and Help Centre references come from z3n at the point of writing: every section that references a product feature or recommendation gets a link to the relevant article in its References block, cited by full URL, never a bare article number. Check the article against the account's entitlements before attaching it (an article describing a feature the customer cannot open is an upsell, not support). Deep links to named objects in the customer's instance follow the z3n knowledge file `knowledge/guides/admin-centre-deep-links.md`: link only a URL shape verified on that instance.

**Both checks re-run before the HTML build (set 22 October 2026): after the section review completes, the revalidation and the mechanical writing sweep run once more across the whole file, because the review itself creates drift (a table rebuilt at the consultant's call, a wording fix, a flag resolved) in sections that were already clean.** The writing sweep is the same greps the quality gate runs per section (method doc section 17: the banned-phrase list, the vague-quantity list, every number traced to the register's figures table, measurement words needing a named source, parentheticals carrying a claim), plus the curated terminology list of terms past reviews got wrong, run whole-file. Nothing builds until both pass. Both run again before the final PDF build if anything changed after that (WIP fold-in, workbook flags): each artefact is built on re-checked numbers.

## Phase 4: Review with the customer

**The WIP fork (set 22 October 2026): a WIP discussion before delivery is an opportunity, not a required stage.** After the checks pass, ask the consultant: is there a WIP before delivery where the draft gets discussed, or does the full pack build now? The Amaysim review delivered with no WIP discussion at all; the PBE review had one the day before delivery. This is a fork, not a hard block like the hours guardrail: missing it costs a rebuilt pack, not a wrong one.

The draft is a discussion document until the customer confirms. The HTML rendering (the review's build script, HTML only) is the standing readable form of the draft for these conversations, built whenever there is a conversation to open (a WIP, a hand-over read) and rebuilt after any change; the workbooks are not built until the conversation finalises the numbers (Final build below). Where a WIP happens, its outcome folds in afterwards: the draft, register and affected workbook tabs update together, then both checks re-run. Update the register and the draft together as things are verified or changed.

**In-instance checklist (before any in-instance session).** Harvest every finding marked "Needs instance" from the register and present them as a specific checklist, so the consultant goes in with a list rather than a general sense of what to check. This exists to reduce repeat visits.

**Customer context as open items.** Findings flagged "ask customer" are carried as open items and resolved in the WIP or a dedicated session. Not a blocker: the review continues.

## Final build

**The build is a pipeline: markdown to HTML to workbook to PDF, in that order, because each artefact feeds the next (method doc section 17, Build order, set 22 October 2026).** The HTML is the standing readable form of the review once the section review is done: it opens the customer conversation, rebuilt after any change. The workbook and reports workbook carry the row-level detail behind what the doc mentions, built once in one pass after the conversation finalises the numbers. The PDF is last, because it needs the workbook Drive links.

1. Run `build_config_review_workbook_template.py` if the blank template does not exist, then `populate_config_review_workbook.py --pull <pull folder> --out <workbook path> --account "<display name>"`. Judgement columns stay blank for the reviewer.
2. Apply the workbook rules (method doc section 1 and section 17, Workbook rules): a tab is created only where row-level data backs a claim in the doc; subsection tabs hold exactly the rows their subsection means; no Status columns on object tabs except the Recommendations tab; a Contents tab generated by the fill script; Notes are sentences a reader can check, never internal fault codes; a tab earns its place only if it carries a list the reader works from.
3. Reports workbook: one tab per report the review cites, cleaned for reading, plus the Index tab mapping each quoted figure to its tab. Known traps: Explore exports percentages in 0 to 1 decimal form, so `clean()` must multiply by 100; and raw Explore column names (e.g. `[Zendesk] Initial Priority`) need renaming before the tab is written.
4. Final document: one `build_review.py` per review, living in the project folder, converting the settled markdown to HTML and running `.claude/scripts/html_to_pdf.sh`. It holds two path variables, `WORKBOOK_URL` and `REPORTS_URL` (Drive links for the customer copies of the workbooks), and writes the HTML and PDF to both the project folder and the customer folder. Work in the project folder until the content is finalised; the customer folder is the delivery destination, not a working copy. Structure, overview, contents section and CSS (including page-break rules) come from the shipped generic builder, `.claude/scripts/build_config_review.py`: copy it into the project folder as `build_review.py`, set the account constants at the top (display name, account code, month, the customer folder once it exists), and never rebuild the CSS. The ToC and Recommendations Summary links are generated at the HTML step from the converter's heading anchors, never hand-written in the markdown.
5. **Delivery destination (ask, then deliver; set 22 October 2026, from the PBE review at Lexie's call): once the checks pass and everything is good, ask the consultant where the customer-facing copies are stored.** The destination is the consultant's own convention, so it is asked, never assumed: a folder outside the review's project folder (the project folder is the working copy; the customer folder is delivery only), named and located however the consultant answers. If the folder does not exist yet, create it on the consultant's own naming. The delivery sequence is convention-free: copy the two workbooks under the consultant's own file-naming pattern; point `build_review.py`'s CUSTOMER_DIR at the real folder; build the PDF (the script writes the HTML and PDF to both locations); pick up the two workbooks' Drive URLs and wire them into `WORKBOOK_URL` and `REPORTS_URL`; rebuild the PDF so the Supporting documents block carries the links. Where the consultant has no convention of their own yet, the recorded examples give them one to adopt or adapt (the first two production reviews used an Asana-card-named requests folder, PBEID-NN (card title), and the file pattern Zendesk | Client | Configuration Review Workbook | Mon YYYY). The URL pickup has two paths: where the customer tree is in the consultant's synced Google Drive, the URLs come from the synced copies themselves; where it is not, the consultant supplies the share links.

## Dependencies

What degrades without each dependency:

| Without | What degrades |
|---|---|
| z3n | Terminology checks, Help Centre references, entitlement checks, deep-link patterns. The review can run, but no section should be written without it |
| An authenticated Salesforce CLI (`sf`) | Entitlement confirmation from Current Products, and the hours basis. Recommendations on gated features become unconfirmed and frame as "confirm with the account team" |
| Instance access (assume-in or the customer's admin) | The pull cannot happen at all: the OAuth client has to be created in the account's Admin Center |
| Python 3 with `requests` | All three pull scripts and the workbook scripts |

## Paths

| Asset | Path |
|---|---|
| Method doc (the rulebook) | `Claude \| BoB/ACCOUNT-REVIEW-METHOD.md`, shipped with the repo (un-ignored as generic, 22 October 2026) |
| Doc template | `Claude \| BoB/TEMPLATE_Configuration-Review.md`, shipped with the repo; the blank workbook xlsx template is regenerated by the tracked builder script |
| Workbook template generator | `.claude/scripts/build_config_review_workbook_template.py` |
| Workbook populate script | `.claude/scripts/populate_config_review_workbook.py` |
| Config pull | `.claude/scripts/fetch_zendesk_config.py` |
| Ticket pull, ticket events pull | `.claude/scripts/fetch_zendesk_tickets.py`, `.claude/scripts/fetch_zendesk_ticket_events.py` |
| Pull reader (use instead of raw JSON) | `.claude/scripts/zendesk_config_summary.py` |
| HTML to PDF | `.claude/scripts/html_to_pdf.sh` |
| Per-review build script | The shipped generic template `.claude/scripts/build_config_review.py` (copy into the project folder as `build_review.py` and set the account constants); the two production reviews (`08 CB | Amaysim`, Sep-Oct 2026, and `07 CB | Pacific Blue Energy`, Oct 2026) are the consultant's own references |
