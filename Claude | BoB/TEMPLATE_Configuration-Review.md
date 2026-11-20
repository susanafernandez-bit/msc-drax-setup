# TEMPLATE: Customer-Facing Configuration Review

**Copy this to `CB_[CODE] | Projects/[Project Name]/[CODE]_Configuration-Review_DRAFT.md` and delete every instruction block before use.**

Instruction blocks are marked `> **HOW TO USE**`. Nothing in them belongs in a real document.

---

> **HOW TO USE — what this document is**
>
> This is the customer-facing deliverable for an account review. It carries the confirmed observations and recommendations, written for the customer, not the internal register.
>
> | Content | Home |
> |---|---|
> | Observations, verification state, coverage, source analysis, dropped observations | The review register (`[CODE]_..._Register.md`) |
> | Customer-facing observations and recommendations, high-level | This document |
> | Account state, and a pointer to the register | The account profile |
> | What was said in a session | The meeting notes |
>
> The register holds everything including unverified candidates. This document carries only what is ready to show. Do not copy the register's working tables straight through: restate for the customer, cut the internal vocabulary (candidate, dropped, source fault), and keep it high-level.
>
> **Structure.** Section 1 (Scope) and Section 2 (Whole Instance) are fixed. The area sections between Section 2 and the Recommendations Summary are placeholders for every config object type the API export can hold. They are ordered access and security first, then routing and business rules, then agent surfaces, then channels and apps, then hygiene. Keep the sections the review covered, drop the ones it did not, and reorder by what matters to that customer. Not every review pulls ticket data, so the Ticket Flow section is optional.
>
> **Tone.** Plain language, no jargon, no em-dashes joining clauses. Lead each section with a one-line observation in bold. Tables for the numbers, short prose for why it matters and what to do. Recommendations give the observation, the impact, and the action, not just the action.
>
> **Verification.** Only confirmed observations go in this document. If an observation is still a candidate in the register, it stays out until verified, or it is framed explicitly as "to confirm with [customer]".

---

# [CLIENT] CONFIGURATION REVIEW - DRAFT

**Status:** Draft, [D Month YYYY]
**Reporting window:** [ticket data window, or "Configuration as at [date]" if no ticket data]

---

## SECTION 1  |  SCOPE

Configuration pulled through the Zendesk API on [date], read-only. [Optional: Ticket data pulled for a [N]-day window the same day.]

| Object type | Count | Object type | Count |
|---|---|---|---|
| [Type] | [n] | [Type] | [n] |
| [Type] | [n] | [Type] | [n] |

*[Footnote on shared vs personal counts if macros/views are quoted.]*

---

## SECTION 2  |  WHOLE INSTANCE

**Observation: [One-line headline about the active/inactive balance and dormant-active load.]**

| Object type | Total | Active | Inactive | % Inactive |
|---|---|---|---|---|
| [Type] | [n] | [n] | [n] | [%] |
| [Type] | [n] | [n] | [n] | [%] |
| **Total** | **[n]** | **[n]** | **[n]** | **[%]** |

*Configuration read [date]. [Footnote on shared vs personal figures.]*

[Optional: dormant-active table if usage sideloads are available]

| Object type | Active | Dormant-active (0 activity in 30 days) | % of active |
|---|---|---|---|
| [Type] | [n] | [n] | [%] |

*Usage counts from the Zendesk API 30-day sideload, read [date].*

**Why this matters?**

[Two to three sentences on troubleshooting speed, maintenance, handover risk. Keep it plain.]

**Recommendation**

[High-level action. Deactivate rather than delete where intent needs to stay visible.]

---

> **HOW TO USE — the area sections**
>
> Every section below is a placeholder for one config object type the API export can hold, ordered access and security first, then routing and business rules, then agent surfaces, then channels, apps and help centre, then hygiene. Keep the sections the review covered, in the order that matters to this customer. Drop sections for areas not covered. Each area section follows the same shape:
> - A bold one-line observation
> - A table of the numbers
> - "Why this matters?" (short prose, only if it adds something the observation did not)
> - A recommendation table with columns: Observation / Impact / Recommendation
> - A footnote pointing to the register for full detail
>
> **Numbering.** When a section has more than one observation, number them with the section number and a decimal (7.1, 7.2, 7.3) so they are easy to reference from the Recommendations Summary and the register. A single-observation section does not need a number.
>
> **Recommendations.** Keep them tight: the action and the why, nothing that restates the observation. Where a recommendation draws on a Zendesk Help Centre article, add it as a `*Reference:*` footnote with the article link, so the customer can follow up.
>
> If a section has only one observation, skip the recommendation table and use prose under **Recommendation**.

---

## SECTION 3  |  ACCOUNT SETTINGS

**Observation: [One-line headline on instance-wide settings and feature toggles.]**

*Source: `account_settings.json`*

| Setting | Value | Notes |
|---|---|---|
| [Setting] | [value] | [note] |

**Why this matters?**

[Plain explanation of what an instance-wide toggle costs or protects. Includes security-relevant settings like authentication requirements.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

*Full setting detail sits in the review register.*

---

## SECTION 4  |  ROLES AND AGENTS

**Observation: [One-line headline on role design and agent count, statuses, and permission spread.]**

*Sources: `custom_roles.json`, `agents.json`*

| Metric | Value |
|---|---|
| Custom roles | [n] |
| Active agents | [n] |
| Suspended / inactive agents | [n] |

[Short prose on how roles are structured and whether permission levels are tight or loose.]

**Why this matters?**

[Plain explanation of over-broad permissions, stale agent seats, and handover risk.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

*Full role and agent detail sits in the review register.*

---

## SECTION 5  |  GROUPS AND GROUP MEMBERSHIPS

**Observation: [One-line headline on group count, structure, and what the flow data shows.]**

*Sources: `groups.json`, `group_memberships.json`*

[Short prose on how the groups are structured and how membership is distributed.]

| Metric | Value |
|---|---|
| Groups | [n] |
| Group memberships | [n] |
| [Group stations / handoff count / etc.] | [value] |

**Why this matters?**

[Plain explanation of what the group structure costs this customer. Includes agents in no group, or groups with no members.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

*Full group list and membership detail sits in the review register.*

---

## SECTION 6  |  SLA POLICIES AND SCHEDULES

**Observation: [One-line headline on coverage and consistency.]**

*Sources: `sla_policies.json`, `group_sla_policies.json`, `schedules.json`*

| SLA observation | Detail |
|---|---|
| [Observation] | [Detail] |

[Optional: achieved-times table if ticket metrics are available]

| Metric | Median | Average | Max |
|---|---|---|---|
| [Metric] | [n] | [n] | [n] |

**Why this matters?**

[Plain explanation. Tie to first-match-wins, predictability, uncovered priorities, and schedule coverage gaps.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

*Full per-policy and schedule detail sits in the review register.*

---

## SECTION 7  |  TRIGGERS

**Observation: [One-line headline on dormant-active triggers.]**

*Sources: `triggers.json`, `trigger_categories.json`*

| Object type | Total | Active | Inactive | % Inactive |
|---|---|---|---|---|
| Triggers | [n] | [n] | [n] | [%] |

[Short prose on what the dormant triggers are and whether any active ones duplicate or conflict.]

**Recommendation**

[Action on dormant-active triggers. Deactivate in batches after confirming no active routing or SLA references.]

*Full per-trigger detail sits in the review register.*

---

## SECTION 8  |  AUTOMATIONS

**Observation: [One-line headline on dormant-active automations.]**

*Sources: `automations.json`*

| Object type | Total | Active | Inactive | % Inactive |
|---|---|---|---|---|
| Automations | [n] | [n] | [n] | [%] |

[Short prose on what the dormant automations are and whether any active ones duplicate or conflict.]

**Recommendation**

[Action on dormant-active automations. Deactivate in batches after confirming no active routing or SLA references.]

*Full per-automation detail sits in the review register.*

---

## SECTION 9  |  WEBHOOKS AND TARGETS

**Observation: [One-line headline on outbound integrations, legacy targets, and unreferenced endpoints.]**

*Sources: `webhooks.json`, `targets.json`*

| Object type | Total | Referenced by active rules | Unreferenced |
|---|---|---|---|
| Webhooks | [n] | [n] | [n] |
| Targets (legacy) | [n] | [n] | [n] |

**Why this matters?**

[Plain explanation. Targets are the older mechanism before webhooks; leftover unreferenced endpoints are a maintenance and security surface.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

*Full endpoint detail sits in the review register.*

---

## SECTION 10  |  VIEWS AND MACROS

**Observation: [One-line headline on inactive surfaces.]**

*Sources: `views.json`, `macros.json`*

| Object type | Total | Inactive / dormant | % |
|---|---|---|---|
| Views | [n] | [n] | [%] |
| Macros | [n] | [n] | [%] |

*[Footnote on shared vs personal figures.]*

[Short prose on what the inactive objects are.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

---

## SECTION 11  |  FORMS AND FIELDS

**Observation: [One-line headline on form design and field hygiene.]**

*Sources: `ticket_forms.json`, `ticket_fields.json`, `organization_fields.json`, `user_fields.json`*

| Object type | Total | Inactive / dormant | % |
|---|---|---|---|
| Ticket forms | [n] | [n] | [%] |
| Ticket fields | [n] | [n] | [%] |
| Organization fields | [n] | [n] | [%] |
| User fields | [n] | [n] | [%] |

[Short prose on what the inactive objects are, e.g. test forms, copies, divested-business forms, and whether required fields are consistent across forms.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

*Full form and field detail sits in the review register.*

---

## SECTION 12  |  WORKSPACES

**Observation: [One-line headline on workspace count and what agents see.]**

*Source: `workspaces.json`*

| Metric | Value |
|---|---|
| Workspaces | [n] |

[Short prose on how workspaces are structured and whether they match the group and form design.]

**Why this matters?**

[Plain explanation of agent experience and context-switching cost.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

---

## SECTION 13  |  CUSTOM STATUSES

**Observation: [One-line headline on custom ticket statuses in use.]**

*Source: `custom_statuses.json`*

| Metric | Value |
|---|---|
| Custom statuses | [n] |

[Short prose on which statuses are active and whether they are referenced consistently in workflows.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

---

## SECTION 14  |  APPS

**Observation: [One-line headline on installed apps, ownership, and stale installs.]**

*Source: `apps.json`*

| Metric | Value |
|---|---|
| Installed apps | [n] |

[Short prose on what is installed, what is built by Zendesk vs third-party, and whether any are disabled or unused.]

**Why this matters?**

[Plain explanation of maintenance, security review, and scope limits on Assist installs.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

---

## SECTION 15  |  HELP CENTER

**Observation: [One-line headline on article volume, structure, and coverage.]**

*Sources: `articles.json`, `categories.json`, `sections.json`*

| Metric | Value |
|---|---|
| Articles | [n] |
| Categories | [n] |
| Sections | [n] |

[Short prose on how the help centre is structured across brands, whether content is current, and whether any brands have content parked or marked for migration.]

**Why this matters?**

[Plain explanation of self-service coverage, stale content, and the link between help centre health and deflection.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

*Full article and section detail sits in the review register.*

---

## SECTION 16  |  BRANDS AND SUPPORT ADDRESSES

**Observation: [One-line headline on brand structure and inbound channels.]**

*Sources: `brands.json`, `support_addresses.json`*

| Metric | Value |
|---|---|
| Brands | [n] |
| Support addresses | [n] |

[Short prose on multi-brand setup and whether addresses map cleanly to brands and groups.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

---

## SECTION 17  |  SHARING AGREEMENTS

**Observation: [One-line headline on ticket sharing with other Zendesk instances.]**

*Source: `sharing_agreements.json`*

| Metric | Value |
|---|---|
| Sharing agreements | [n] |

[Short prose on who tickets are shared with and the direction of each agreement.]

**Why this matters?**

[Plain explanation of data exposure and stale agreements with former partners.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

---

## SECTION 18  |  DELETION SCHEDULES

**Observation: [One-line headline on scheduled ticket deletion rules.]**

*Source: `deletion_schedules.json`*

| Metric | Value |
|---|---|
| Deletion schedules | [n] |

[Short prose on what is scheduled for deletion and the retention window.]

**Why this matters?**

[Plain explanation of data retention, compliance, and the irreversibility of scheduled deletion.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

---

## SECTION 19  |  TAGS, DYNAMIC CONTENT AND LOCALES

**Observation: [One-line headline on tag volume, translation coverage, and enabled languages.]**

*Sources: `tags.json`, `dynamic_content.json`, `locales.json`*

| Object type | Count |
|---|---|
| Tags | [n] |
| Dynamic content variants | [n] |
| Enabled locales | [n] |

[Short prose. Tags are usually audit-only; dynamic content and locales matter where the customer supports multiple languages.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

---

## SECTION 20  |  TICKET FLOW AND REOPENS

> **HOW TO USE — optional section.** Include only if ticket data was pulled. Otherwise drop this section entirely.

**Observation: [One-line headline on reopens, unassigned, and volume.]**

*Sources: `ticket_events.json`, `ticket_skips.json`, `search_tickets_created.json`, `views_counts.json`*

| Metric | Value |
|---|---|
| [Metric] | [value] |

**Why this matters?**

[Plain explanation tying the metrics to the customer's operational context.]

**Recommendation**

| Observation | Impact | Recommendation |
|---|---|---|
| [Observation] | [Impact] | [Action] |

---

## SECTION 21  |  RECOMMENDATIONS SUMMARY

> **HOW TO USE — assemble from the per-area recommendations. Three groups: quick wins (low-risk, no decision needed), decisions for the customer (things they need to choose), governance (process to keep it clean).**

**Quick wins:**
- [Action]
- [Action]

**Decisions for [Customer]:**
- [Question for the customer]
- [Question for the customer]

**Governance:**
- [Process recommendation]
- [Process recommendation]

---
