# Chat end of life and the messaging migration

**Source**: `[Internal] Chat EOL FAQ`, document owners Courtney Giglio, Arpan Nagdeve, Naina Mathur.
**Extracted**: 25 July 2026. Internal document, so treat detail as internal-only unless it appears in customer-facing material.
**Why it is here**: no public equivalent exists yet, and it sets a hard deadline on any account still on Chat.
**Companion file**: `chat-to-messaging-field-notes.md` covers what actually breaks during a migration (the inactive conversation timer, broadcast mode and queue fairness, AnswerBot deprecation), drawn from live migrations rather than from this FAQ.

---

## The short version

Chat is being deprecated over 18 months. It is a forced migration to messaging, and Zendesk expects some churn.

| Date | What happens |
|------|--------------|
| 4 August 2026 | Public announcement to customers |
| 15 July 2026 | Migration hub available internally |
| 4 August 2026 | Migration hub available to customers |
| September 2026 | Product team auto-migrates Chat settings and data for Groups 2 and 3 |
| 25 August 2026, 3pm AEST | APAC chat-to-messaging webinar |
| 31 January 2028 | Deadline for Groups 2 and 3 to finish migrating themselves |
| January 2028 | Chat infrastructure shuts down |
| July 2028 | Chat Dashboard retired (6 months after sunset), so export before then |
| July 2028 | Group 4 deadline to upgrade plan and migrate |

Chat has had no feature investment in 6 years and is in maintenance mode. The internal positioning is that messaging is the path to Zendesk AI, so the migration is framed as an AI strategy conversation rather than a forced move.

## The groups

Which group an account is in determines what it receives and what it must do. The group list is an internal spreadsheet linked from the FAQ, so **check it rather than inferring from ARR**.

| Group | Size | What they do |
|-------|------|--------------|
| 1 (top 3,000) | 450 accounts, $157M ARR | Self-migrate using the migration setup wizard released April 2026. Encouraged to engage their CSM. CSMs should proactively contact these accounts |
| 2 (non-top 3,000, Chat + Agent Workspace) | 2,500 accounts, $40M ARR | Settings and data auto-migrated September 2026, then finish the rest themselves by 31 Jan 2028 |
| 3 (non-top 3,000, Chat + Support, Chat-only agents) | 140 accounts, $1.3M ARR | Two-step auto-migration September 2026: to Agent Workspace, then Chat settings and data. Then as Group 2 |
| 4 (plan-ineligible) | 6,300 accounts, $5.2M ARR | Cannot migrate on current plan (Chat Team/Professional/Enterprise). Separate comms from 2027, until July 2028 to upgrade and migrate |

**Critical point for Groups 2 and 3**: a settings migration is NOT the same as migrating to messaging. Customers cannot wait for the auto-migration and assume they are done. There are configurations required for a successful migration.

## What the account team gets asked

**Extensions**: granted on request, added to the next scheduled batch. **The January 2028 EOL is enforced regardless of extensions.**

**Data**: Chat Dashboard is maintained until July 2028. CSV export from the Chat Dashboard for history and analytics. Explore and past ticket data follow the normal retention policy.

**Migration help, in order of cost**:
- Zendesk Professional Services, available for purchase
- Zendesk partners
- CX Acceleration, free for Cohort 4 (note: **Cohort** 4, which is a different thing from **Group** 4)

Zendesk-sponsored hands-on migration help may be available for accounts with $100-500K+ ARR on Chat **and no existing TAM, Zendesk Assist or partner engagement**. Assist accounts are therefore excluded from that free help.

For accounts over $500K, the play is a free scoping call with the advisory team, with a typical 2-month engagement costing around $100K. Route via Heal Desk. If paid services are a friction point, Heal Desk can assess GRR investment eligibility.

The 100% sunco discount from last year still applies to encourage migration.

**Cohorts are not groups.** The FAQ is explicit that cohorts are a separate concept and CSMs already know about them. If cohorts are unfamiliar, they do not apply to you.

## Segments (in-product comms differ by these)

| Segment | Meaning |
|---------|---------|
| Not migrated | Messaging flag off, Chat traffic only |
| Partially migrated | Messaging flag on but widget not deployed, so still Chat traffic only |
| Mixed mode | Receiving both Chat and messaging traffic |

Email and Help Centre announcements go out by **group**. In-product banners and IPMs vary by **segment**.

## Portfolio relevance as at 25 July 2026

**Cotality**: on legacy chat, and migrating to messaging is their Priority 1, owned by Lexie and guided with Rhys. Currently blocked because their sandbox has not received the AI agents UI update (Premier Support ticket open, no engineering timeframe). The EOL announcement lands 4 August, so the client is likely to hear about the deadline from Zendesk before that blocker clears. Their group has not been confirmed against the internal spreadsheet.

**Zip**: already on messaging, so not affected.

Not verified for TIC, GYG or AG.
