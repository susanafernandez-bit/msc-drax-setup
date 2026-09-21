# Z3N Knowledge Base

This directory contains curated reference materials for Z3N, your Zendesk expert assistant.

## Directory Structure

### `/guides/`
Comprehensive guides and training materials:
- Implementation guides
- Feature documentation
- Training materials from internal sources
- Best practice documents

**Example files**:
- `ocr-implementation-guide.md`
- `custom-agent-training.pdf`
- `enterprise-setup-patterns.md`

### `/patterns/`
Reusable configuration patterns and templates:
- Trigger templates
- Routing patterns
- Automation workflows
- Configuration examples

**Example files**:
- `trigger-templates.json`
- `routing-patterns.md`
- `capacity-rules-examples.md`

### `/troubleshooting/`
Troubleshooting guides and known issues:
- Common error messages
- Resolution steps
- Debugging guides
- Known limitations

**Example files**:
- `common-issues.md`
- `ocr-troubleshooting.md`
- `error-messages-reference.txt`

### `/screenshots/`
Visual references and diagrams:
- Configuration screenshots
- Dashboard views
- Flow diagrams
- UI examples

**Example files**:
- `ocr-dashboard.png`
- `capacity-config-screenshot.jpg`
- `routing-flow-diagram.png`

### `/examples/`
Code and configuration examples:
- API call examples
- Webhook configurations
- Integration patterns
- Script templates

**Example files**:
- `api-examples.js`
- `webhook-configs.json`
- `integration-patterns.yaml`

## How to Add Content

1. **Save files in appropriate folders** based on type
2. **Use descriptive filenames** (e.g., `ocr-routing-best-practices.md`)
3. **Prefer Markdown (.md)** for text content - it's most readable
4. **Include source/date** at top of files for reference

## How Z3N Uses This

When you ask Z3N a question:
1. Z3N checks if relevant files exist here
2. Reads applicable files using the Read tool
3. Combines local knowledge with:
   - Zendesk Help Center (support.zendesk.com)
   - Developer docs (developer.zendesk.com, via WebFetch)
   - Community (community.zendesk.com)
   - Slack #ask-* channels
   - Unleash (internal resources) is **paused from 6 August 2026**, returns 401, not called
4. Provides comprehensive answer citing all sources

## Quick Start

The correct base path is `.claude/skills/z3n/knowledge/`. An earlier version of this file said `.claude/agents/z3n-knowledge/`, which does not exist, so anything saved there would have been invisible to z3n.

```
.claude/skills/z3n/knowledge/troubleshooting/ocr-reassign-through-queues.md
.claude/skills/z3n/knowledge/patterns/vip-routing-trigger.json
.claude/skills/z3n/knowledge/guides/chat-eol-and-messaging-migration.md
```

## What is in here now

| File | What it answers | Source type |
|------|-----------------|-------------|
| `guides/chat-eol-and-messaging-migration.md` | Chat EOL dates, groups, segments, what the account team gets asked | Internal FAQ document |
| `guides/chat-to-messaging-field-notes.md` | What actually breaks during a migration: inactive conversation timer, broadcast mode fairness, AnswerBot deprecation | Mixed. Sections 1, 2 and 4 peer experience, unverified. **Section 3 (the Dec 2026 AI agents legacy deadline) verified against internal KB 10746989744538** |
| `guides/chat-to-messaging-component-mapping.md` | What each chat component becomes in messaging (departments, shortcuts, triggers, widget, dashboard), proactive message mechanics, the cannot-bypass-AI-agent finding, remember/forget history scope | Peer experience from one migration, approximately three years old. Verify before quoting to a customer |
| `guides/ocr-cutover-playbook.md` | How to run an OCR go-live, hybrid account handling, pre-cutover checklist | Peer experience, from a completed go-live |
| `guides/agent-skills-at-scale.md` | Skills limits, management gaps, syncing from an HR system | Peer experience, unverified |
| `guides/zendesk-acronyms.md` | Internal and product acronyms | Reference |
| `guides/multibrand-user-separation-and-private-groups.md` | End-user separation EAP, the private groups CC and follower flaw, separate instance versus one instance | Peer experience. The private groups flaw is Steven Levy's, taken to product repeatedly. Roadmap dates are unverified |
| `guides/ai-agent-advanced-access-and-templates.md` | The three AI agent access levels (set per user, not per role), the two unrelated features both called "templates", what embedded templates actually fix (the procedure-to-dialogue dead end) and the prompt-injection argument for using them | Peer answers from Jarrad Richards, plus Andy McDonald on the 21 July material. Access level definitions approximate; the prompt-injection argument is Andy's own reasoning, hedged |
| `guides/ai-agent-channel-scope-and-pass-control.md` | Bots are locked to one channel at creation, why passing between bots is passive and clunky, and why multiple email bots is the wrong answer | Peer experience from Victor De Ponti, currently building on it. The multi-email-bot guidance is documented publicly |
| `guides/ai-agents-cannot-avoid-llm-after-2026.md` | Why an AI-restricted customer has no compliant bot after 2026: Flow Builder is the only LLM-free option and it dies, no no-generative guarantee is possible on Gen 2 or Gen 3, and dialogue-only builds still use AI on the off-track path. Plus the "could three lines of Python do this" test | Peer experience (Andy McDonald) plus a #tam post by Christos. **Unverified and needs a product answer.** Do not quote as settled |
| `guides/flowbuilder-rebuild-orientation.md` | Why "Web Widget (Classic)" means chat and the channel list cannot tell you the engine. Flow Builder as a post-Ultimate bundling window rather than a product line. The verified concept mapping (answers → **dialogues**, intents → **use cases**, which is not the version usually repeated) and the full step-type translation table. How to tell Essential from legacy by its tabs. **10 December 2026** dated, and why a September 2027 chat date may be a different plan type. **Plus Section 8, how to read the Flow Builder analysis report**: the complexity level counts flows containing an API call node rather than distinct integrations, so it overstates the work, and node counts do the same because Flow Builder duplicates a node per branch | Paul Eccarius, teaching from first principles. **Sections 3 and 4 verified against current Help Centre articles 6 Aug 2026 and quotable as fact.** The lineage and widget framing are peer explanation with no public equivalent. **Section 8 is first-hand observation on one account** (Cotality, 22 flows at Level 5 turning out to be 3 distinct calls), so the check generalises and the ratio does not |
| `guides/flowbuilder-to-ai-agents-metadata-migration.md` | A Sunco metadata fetch at the front of a customised Flow Builder bot gets **deleted**, not rebuilt, because AI agents has a native set metadata action. Plus where to set variables, and why chat widget code is more than a namespace rename | Andy McDonald, who built the original implementation. The native action is checkable in product. **Section 3 updated 11 Aug 2026: the race condition is answered, not open.** Documented async behaviour with a widget-side callback fix |
| `patterns/flowbuilder-to-dialogue-rebuild-method.md` | How to actually do the rebuild: build the skeleton first with parameters that do not resolve yet, why a Customer message block greys out until an AI agent message sits above it, and how to build the metadata fetch as a configured action. **Plus the answer to the race condition**: conversation metadata attaches asynchronously by design and the documented fix is a widget-side callback. **And Section 6, the block-level mechanics**: `Is in` collapses an OR branch into one block instead of several, "API call unsuccessful" becomes the Fallback, there is no variable node at all (`Set variable` is a Conversation action with task `Set`, attached to a block and run before that block's content), why Segment is the wrong tool for a per-conversation value and the one case where it is not, and how to confirm a parameter name when building in sandbox against a prod flow. **Plus Section 6.6, the `Ask for details` decision rule**: that node does two jobs (ask, and write a Zendesk field) and they come apart in AI agents, so buttons are the default and a form template is for multi-field or free-text nodes, with the form field reference, the two different `Templates` items in one sidebar, and the metadata pre-fill behaviour that has no equivalent. **Plus Section 6.7, why a `Link to` can silently do nothing**: it resolves to the *active* dialogue and a new reply is inactive by default, so the conversation drops out to the Default reply system reply and reads as a condition fault. The diagnostic is that when every branch including Fallback behaves identically, the fault is at the shared destination. Carries the two independent switches (reply Active/Inactive, dialogue Saved/Published), which test mode covers what (Test dialogue runs the draft, a `Link to` chain needs Test AI agent with the targets published), why publishing mid-build is safe when activation is the exposure, the bottom-up build order, the rollback route given there is no unpublish, and the two documented non-faults that present the same way (test widget limits, and the three-pass loop limit) | Paul Eccarius, demonstrated live 11 Aug 2026. **The build method is watched behaviour. The action mechanism and the async behaviour are verified against current documentation 11 Aug 2026 and quotable.** One correction to what was said in the room: user metadata and conversation metadata are different stores needing different actions. **Section 6 added 18 Aug 2026 from Lexie's own sandbox build, verified against current Help Centre articles and quotable, with two things flagged unverified: the execution order of two actions on one block, and when a segment is evaluated against the session. Section 6.6 added 19 Aug 2026, same grade, with two more unverified items: whether editing a form template propagates to the dialogues using it, and the button limit on a Customer message block. Section 6.7 added 21 Aug 2026, same grade, with two more unverified items: whether an inactive reply was the actual cause of the Cotality sandbox failure that prompted it, and whether naming a specific reply in the `Link to` block behaves differently to Auto-select** |
| `patterns/ai-agent-metadata-action-build-notes.md` | **Six separate faults all present as an empty value and all six are silent**: wrong store, asynchronous attach, caching, parameter name mismatch, a field ID from the wrong instance, and (Section 7) a drop-down passed its label instead of its tag. Four of them are new here. **Section 7 also carries the tag-list check that separates a wrong tag string from a wrong field ID**, which the rest of the file calls indistinguishable, plus why a custom action has no drop-down input type and Text is the right answer. Plus placement (all fields once in the welcome reply, and keep the rest of that reply light), parameter naming rules and the picker that will not offer the name until it is saved and used, why every conditional needs an absent-value branch, and why promoting a sandbox build means re-entering every field ID by hand. **And Section 8, the native write route**: a metadata action cannot write a Zendesk custom field at all, so a drop-down goes through `Add conversation tags` instead, which also survives sandbox-to-prod where a field ID does not. Carries the all-or-nothing trap (one empty parameter loses every tag in that action, not just its own), the `(Metadata)` Key syntax per action, and a correction to Section 3 | Andy McDonald, 18 Aug 2026, who wrote the original implementation. **Configured live for one field but never fired against a real conversation, so nothing is a tested result.** Caching and `Clear Cache` are product features and checkable. **Section 6 flags an unresolved conflict with the 11 Aug record** on whether one action can carry every field, and it also sets the size of the field ID rework. **Sections 7 and 8 added 19 Aug 2026 from Lexie's own build**: the tag behaviour is verified against current Help Centre articles and quotable, the tag-list diagnostic in Section 7 is an untested inference from it and is flagged in place. **Section 8 is documented throughout**, with one inference flagged (whether the `zen:ticket_field:` key format is valid on the update side as well as the retrieve side), and it corrects Section 3, which said there was one clear-cache action when there are two, one per store |
| `patterns/action-flow-change-requester.md` | How to change the requester on an API-created ticket using an Action Flow, and the CC variant | Tested live twice by Teresa Rosado-Sanna. Field availability not checked beyond two test accounts |
| `patterns/action-flow-lookup-ticket-first.md` | Why nearly every Action Flow needs a Look Up Ticket step first: trigger events carry only some ticket attributes | Steven Levy, peer experience, stated as intentional behaviour |
| `troubleshooting/custom-agent-error-output-and-attribution.md` | How to output a custom agent's actual error, the result-of-execution variable, why actions do not appear as ticket events, and the internal-note attribution workaround | Andy McDonald, Alisha Strawbridge, Steven Levy. Peer experience with screenshots. Logging gap is being worked on |
| `examples/admin-copilot-team-member-export.md` | Admin Copilot prompt for a CSV of admins, agents, roles and custom roles, and why the config-audit extension does not cover it | Alisha Strawbridge, suggested approach with a screen recording, not a tested procedure |
| `troubleshooting/ocr-reassign-through-queues.md` | Why previously-assigned tickets land in the standard queue, three configuration traps including primary/secondary group assignment, **the offer-order logic (skills, queue priority, SLA breach; ticket priority is not a direct factor)**, **why removing an assignee via automation does not reliably re-trigger OCR routing**, plus the messaging routing-channel ineligibility that pairs with it, and **why a custom voice status "defaults to Online" despite an Offline idle timeout** (disconnection status overrides idle; check the per-status row) | Confirmed by product and engineering. The primary/secondary trap is a peer answer. **Offer-order and automation-unassign sections added 2 Sep 2026: offer order from Niall Colfer plus Help Centre article 6712096584090 (quotable); automation-unassign from Edgar Comper/Audrey Susanto, peer-confirmed and unverified by product, with one thread counter-observation flagged in place. Custom-status-defaults-to-Online section added 10 Sep 2026: mechanism documented in article 5286614817562 (quotable); the symptom-to-cause diagnostic is the added value; corroborated by the MudFlap `#ask-voice` report 27 June 2026 (inverse symptom)** |
| `troubleshooting/api-token-eol-and-ai-agent-private-article-import.md` | The 30-day unused token rule and April 2027 removal, and the AI agent private article import that depends on tokens | Peer discussion, **unresolved**. Open question, not an answer |
| `troubleshooting/ai-agent-reply-and-frt-sla.md` | AI agent public reply stops FRT SLA on email/webform, no native exclusion; messaging AI agent replies do not stop native FRT. Channel difference not in public docs | Marisa Spencer (Zendesk), Slack #ext-cdbaby-zendesk, 2 September 2026. **Unleash paused, so internal view cannot be reverified.** |
| `guides/procedures-versus-dialogues-and-the-email-bot.md` | When to use a procedure and when a dialogue, the 20% versus 50% automated resolution figures behind the direction, three ways to force exact wording, and why email is a different build | Peer answers from Jarrad Richards, with Lars Lichon and Andy McDonald. The use-when rule is safe guidance. **The AR figures are second hand and hedged, and the verbatim behaviour is untested** |
| `troubleshooting/pci-credit-card-redaction-over-redacts.md` | Why out-of-the-box credit card redaction also redacts customer reference numbers, that redaction is permanent, and four untested workarounds | Peer discussion, **unresolved**. The over-redaction and permanence are reliable (Andy McDonald cites the documentation). The workarounds are suggestions, and whether redaction beats entity detection is an open question |
| `guides/lisbon-conversational-help-centre-theme.md` | Lisbon, the new conversational Help Centre theme, and Messenger embedded in ChatGPT | Peer report, **unverified**. Nobody in the room had it enabled. Both items are early stage, so availability has moved |
| `guides/consolidating-multiple-knowledge-bases-for-ai-agents.md` | How to think about merging several knowledge bases before an AI agents migration: the motive question, multi-placement, the unanswered duplicate-content risk, and the regulatory-content trap | Peer reasoning, **no established best practice**. CJ knows of no customer who has done it. Records how the team thought about it, not a method |
| `guides/wem-licensing-and-zendesk-qa-scoring.md` | **WEM is three purchasable things** (WFM alone, QA alone, WEM bundle), so buying QA never included WFM, and an add-on is bought for every agent. Then how a Zendesk QA score is actually produced: the review score formula, why weights totalling 100 is a convention rather than a rule, **the critical-category rule that zeroes an entire review when one category falls below 50%**, how N/A changes the divisor, and IQS versus AQS (an autoscore does not touch the IQS until a human submits a review). Plus **the four of eight AutoQA system categories that stop working entirely when LLM-based AutoQA is off**, the two separate settings that switch scoring off in different ways, the five conditions that all have to be true before a category scores anything, and why voice gets five categories at best and one with the LLM setting off. Carries the AutoQA Reasoning EAP with its **Deep evaluation and validation** settings label and its no-voice limit, and reviewer QA assignments (Aug 2026). **Section 6 transcription sourcing note added 15 Sep 2026: a Monitor setup condition, whether the customer has Amazon Contact Lens streaming live transcripts to Zendesk, and the two Monitor flags (`callTranscriptions`, `talkTranscriptionsEnabled`) that make QA consume that stream instead of re-transcribing the ticket audio and billing Voice/Talk credits, the duplicate-billing trap on CCaaS accounts; from one account's fix, verify before quoting** | **Verified against nine current Help Centre articles 24 Aug 2026, every ID cited inline, Sections 1 to 7 quotable to a customer.** Section 8 is the gap list found when checking a specialist's verbal advice against the documentation, so it is a checklist not a product fact. **Re-verify the EAP in Section 6 before quoting it** |
| `guides/sla-ticket-reassignment-behaviour.md` | **Standard SLA metrics (periodic update, next reply, pausable update) restart on comment replies, not ticket reassignments or group changes.** When tickets move between groups, the original policy continues to apply if conditions still match. This causes inherited measurements: a ticket reassigned from Customer Care to FHA shows Customer Care's metrics even though FHA's policy doesn't include them. Group SLAs exist to measure per-group handling time (Group Ownership Time resets on reassignment). Includes when to use standard vs Group SLAs, configuration impact, and what to recommend | **Verified against Help Centre article 4408829459866 and confirmed by Fang team (Wilfried Hounyo) in Slack #ask-fang, multiple threads Oct 2024 to Feb 2025. Account tested on Zip AU Aug 2026, quotable to customers** |
| `troubleshooting/automation-date-conditions-and-csat-throttling.md` | Why a date field condition in an automation cannot express "more than 30 days old": the operator list stops at within-previous and within-next, and before/after only take a fixed calendar date. So a per-user CSAT throttle cannot be built as an automation, and a present-or-absent tag fails because it cannot separate "never surveyed" from "surveyed years ago". Plus the near-two-hour spread between consecutive automation runs, and the Action Flow route: **native in every account, not an AI add-on**, custom code step does date arithmetic, but it needs a trigger event or a once-daily schedule rather than an hourly sweep | Consultant standup 25 Aug 2026. Susana Fernandez tested the condition limitation in the account, so **Section 3 is reliable**. **The requirement was unresolved when the call ended.** The Action Flow route is Andy McDonald's recommendation, not built or tested. **Section 7 is two unverified asides**, that automations will be retired and that new CSAT has the same gap, neither quotable |
| `guides/change-checklists-by-product.md` | What to check before changing a configuration, in six areas with no other coverage here: triggers and SLAs, forms and fields, email and support addresses, Talk and IVR, Knowledge permissions, messaging. Feeds the Build check section of the z3n skill. **Plus two verified subsections under Forms and fields.** The first: more than one ticket form needs Suite Growth or above or Support Enterprise, ticket field properties are field-level so a field cannot be required on one form and optional on another, and there is no per-group default form. The second: **making a form default makes it end-user visible and that cannot be turned off**, the old default stays visible until **Form name for end users** is deselected by hand, **conditions are separate sets per user type** so an agent-side condition does nothing on the end-user side and every condition has to be built twice, and only a field permission of **Agents can edit** actually guarantees a field is hidden. Plus two documented non-faults: conditional logic applies to the submission form only, so hidden fields reappear on the end user's Requests page, and **Required to submit a request** is field level, so a missing end-user condition blocks submission on a field end users were never meant to see | Patrick Fonseca's Codex plugin, 19 Aug 2026. **Peer-authored, no provenance per line, unverified except where marked.** Every item is a question to ask, not a product fact. Nothing tested on Lexie's accounts. **The first Forms and fields subsection, added 19 Aug 2026, is verified against Help Centre article 4408846520858 and quotable**, and it is there because both facts were missed on the GYG PS build check. **The second, added 25 Aug 2026 from Lexie's own forms build, is verified against articles 4408836460698, 4408834799770 and 4408883152794, every ID cited inline, and quotable.** One thing it does not establish: that an empty end-user condition set was the actual cause of the field appearing on that build. Nothing was checked in the instance, so that remains the documented explanation for the behaviour rather than a confirmed diagnosis |
| `guides/jwt-authentication-external-id-requirements.md` | JWT messaging authentication requires external ID as a hard requirement, no exceptions. When customers have multiple systems with different external IDs, the workaround is using email as the external ID, with its email-change limitation. Brand-separated messaging allows same email with different external IDs per brand (available now). Full end user separation (any number of profiles sharing email with different external IDs) expected by end of 2026. Data cleanup required when switching approaches on existing instances | Consultant standup 27 Aug 2026. Andy McDonald and Jarrad Richards. Peer experience, unverified |
| `troubleshooting/ai-agent-ticket-creation-and-ar-billing.md` | Creating tickets at end of AI agent dialogue via API call or Sunco "create ticket" action causes auto-resolution billing, inflating AR rates (seen 90% reported when true rate is 45%). Always use the escalation block when handing off to human. Only use API ticket creation for parallel tickets mid-dialogue, never as final step. The Sunco create ticket action should not be used at all | Consultant standup 27 Aug 2026. Andy McDonald, Jarrad Richards, Lars Lichon. Peer experience from multiple accounts, unverified by product |
| `guides/ai-agent-procedure-builder-tool.md` | Internal tool (Eric Gao, Platform Architecture) that converts AI Agent dialogues into generative procedures and migrates them between messaging, Gen2/Gen3 email and voice bots. Uses Playwright, runs via Codex Desktop or Claude Code. Pointer file only: setup guide PDF and GitHub repo are the source of truth for installation | Setup guide PDF and GitHub repository. Lars Lichon tested it 27 Aug 2026 |
| `guides/explore-custom-reporting-feasibility.md` | Which fields in a custom agent/ticket reporting spec Explore can deliver natively, which need custom metrics, and which are not available at all. **Corrected against Slack 1 Sep 2026:** post-assignment timings and handling time are NOT achievable even with custom metrics (event-sequencing gap, UserVoice logged), and agent online time IS in Explore via the Agent state daily dataset. Plus Bulk Replies, Interactions, the two date-filter modes as two reports, the OCR engagements dataset exception, and the real-time dashboards being read-only | **Verified against six Help Centre articles plus nine Slack threads 1 Sep 2026, all cited inline.** Two fields corrected from peer-confirmed Slack; the live customer request (ticket 1280323) is in the file |

Files sourced from peer conversation say so at the top. Verify before quoting any of them to a customer.

## What belongs here, and what does not

This folder earns its keep on things the documentation cannot tell you. Everything else is already covered by z3n's four live sources (Help Centre, developer docs, community, Internal Note) plus `#ask-*` search. Unleash was a fifth until 6 August 2026 and is paused, so the internal view is currently missing rather than covered. That raises the value of anything saved here that came from an internal document.

**Worth saving:**
- A limitation you hit and had confirmed by the product or engineering team, especially where the obvious workaround does not work
- An internal document that has no public equivalent (deprecation plans, internal FAQs, glossaries)
- A workaround that worked, with enough detail to repeat it
- An answer from an `#ask-*` channel that took a thread of back-and-forth to reach

**Not worth saving:**
- Copies of public Help Centre articles. They go stale here and z3n can already search the live version
- Slide decks kept whole. Extract the two useful facts instead
- PDFs where the text cannot be extracted. z3n cannot read an image-only PDF any more than the Read tool can

**Always record**: the source (thread link, document owner), the date, and whether a status or ETA in the file is likely to change. A stale ETA quoted to a client is worse than no file.

---

**Created**: 10 July 2026
**Owner**: Alexis Smith
**Skill**: z3n (`.claude/skills/z3n/skill.md`)
