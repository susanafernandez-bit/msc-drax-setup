# TEMPLATE: Customer-Facing Deliverable

**The standard structure for any document Lexie hands to a client that is not a ticket reply or an email: assessments, recommendations, readouts, addenda. Configuration reviews keep their own template (`TEMPLATE_Configuration-Review.md`), which this one is generalised from.**

Copy this into the account's project folder, rename it to the deliverable (`Client | Document Type | Mon YYYY.md` style), and delete every instruction block before use. Instruction blocks are marked `> **HOW TO USE**`.

---

> **HOW TO USE — the standard, and why it exists**
>
> Set 29 October 2026, from the ZM QA scorecard assessment, after the same shape was used unprompted on three documents (two configuration reviews, one QA assessment). Every client-facing document follows this structure and this render path, so no session re-derives the pattern and no client sees a different format from the same consultant.
>
> | Piece | What it is |
> |---|---|
> | Title | `Client | Document Type`, one line |
> | Meta | `Prepared by:` and `Date:` lines, nothing else; the builder turns these into the title page |
> | OVERVIEW | Three subsections: what this document is, how to read it, how the analysis was done |
> | CONTENTS | A single placeholder paragraph; the builder replaces it with a clickable contents list generated from the section headings. Never hand-write it |
> | Body sections | `SECTION N  |  TITLE` headings, numbered from 1, ordered by what matters to that customer |
> | Render | md > html > pdf: copy `.claude/scripts/build_config_review.py` into the project folder, set the account constants at the top, run it with `--pdf` |
>
> **The rules that trip people up:**
>
> - The markdown never carries the contents list, the CSS or any layout. Those live in the builder, and the CSS is never rebuilt per account.
> - Section headings must be `SECTION N  |  TITLE` (double spaces around the pipe) or the builder's contents generation and cross-reference links miss them.
> - The prose rules govern every word: read `.claude/PROSE_RULES.md` before drafting or revising. No em-dashes joining clauses, Australian English, tables for named lists.
> - Every figure carries its date, and anything unverified is written as a question, not as fact.
> - Work in the project folder until the content is finalised. The customer folder is the delivery destination, never a working copy.
> - Never send or share anything until Lexie has reviewed it. The render is cheap; redoing a client's first impression is not.

---

# [CLIENT] | [DOCUMENT TYPE]

Prepared by: [CONSULTANT NAME], Managed Services Consultant, Zendesk Assist

Date: [Month YYYY]

---

## OVERVIEW

### What this [document type] is

[Two to three sentences: what this document covers, what sits alongside it (workbooks, reports), and where the open decisions live.]

### How to read this [document type]

[What each section sets out, and the recurring blocks the document uses (recommendations, to confirm, options). Keep it under five lines.]

### How the analysis was done

- [Source 1, with date]
- [Source 2, with date]
- [How anything unverified is handled: written as a question, not as fact]

---

## CONTENTS

A clickable contents section with links to each section of this [document type] is included in the final document.

---

## SECTION 1  |  [TITLE]

[Body. Lead with the point, tables for the numbers, short prose for why it matters.]

---

## SECTION 2  |  [TITLE]

[Body.]

---

## SECTION N  |  [TITLE]

[Add or drop sections to match the deliverable. A decisions section, each row carrying the decision, the recommendation, the owner and where it lands, suits any document that ends with open questions.]
