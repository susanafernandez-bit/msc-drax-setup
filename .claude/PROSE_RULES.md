# Prose rules for written output

**Single definition of how Drax writes anything Lexie or a client reads.** WIP notes, the Slack update, account summaries, the daily brief, EAC and internal notes, profile entries, drafted email. Read this before writing prose in any of those, and do not paraphrase it back into a skill file: two copies means the stale one gets followed.

Set 19 August 2026, after Lexie read the daily brief and said it *"does have a lot of unnecessary words and phrases"*. `CLAUDE.md` had governed how Drax talks to her in conversation since July, and every written output had been quietly exempting itself. The examples below are all real, all from the 19 August brief, because that is the output the rules were extracted from.

## The seven rules

| Rule | Do this | Not this |
|---|---|---|
| Start with the subject | "Jaz Salazar's People Systems email needs a reply this morning." | "The thing that needs to land before the day gets away is Jaz Salazar's People Systems email." |
| Do not label an item before naming it | "GYG is projected at 27.6h against the 28h cap." | "The unusual item is GYG, now projected at roughly 27.6h." |
| State a cause, do not announce one | "Three July packs are unbuilt because no account has a monthly review booked." | "Three July packs are unbuilt, and the reason is that no account has a monthly review booked to present them at." |
| One fact once, in the section that owns it | The GYG cap figure in the hours section. Elsewhere: "hold the line on GYG hours." | The same figure and the same unbooked onsite in three sections. |
| No corrections in the output | "Paul presents the 14:00 roadmap session; Lexie observes." | "That is Paul's, not hers (**corrected 19 August 2026**)." |
| No trailing justification once the point is made | "Ask Sofie Wetterbrandt for a monthly slot on GYG." | "...starting with Sofie on GYG, because none of the three has a review booked and a pack with no audience is why these three were never built." |
| Capitalise after a colon in label lines | "Paul E: Curate the truncated list..." / "QA: Managed in its own fortnightly session..." | "Paul E: curate the truncated list..." / "QA: managed in its own fortnightly session..." |

**The colon rule applies to label-prefixed lines**: the WIP Slack post's Next Steps (`Owner: Action`) and Active Workstreams label lines (`Approach: Sentence`, `Status: Sentence`, etc.), and the same patterns in notes. Capitalise the first letter after the colon consistently, not only when a name follows. Set 2 September 2026, updated 15 September 2026 for the label set.

**One named exception to rule 2, and it is the only one.** The WIP Slack post's **⚙️ Active Workstreams** sections open with a workstream name (`QA:`, `Migration:`, `AI features roadmap:`, etc.) followed by label-led bullets on that track. That is the agreed format for that field, set 15 September 2026, replacing the flat workstream-prefix bullet format set 2 September, which itself replaced the `Delivered:/Continued:/Settled:/Changed:/Open:` label format set 21 August. It is not a fault to be corrected. The rule targets padding in front of a subject ("The unusual item is GYG..."), where the label carries nothing the sentence does not. The workstream name carries something the sentence needs a moment to surface: which track this is. **The definitions and the format live in `process-wip/skill.md`**, Step 3 Output 2, and are not copied here.

**Written down because it was got wrong.** On 26 August 2026 a pass over `process-wip/skill.md` read the earlier label format as a breach of rule 2 and added a quality check banning the labels by name, five days after Lexie approved them. The next WIP was then drafted back to the old layout and defended as correct, because the file said so. An exception that lives only in a Slack post gets re-derived as a fault by the next person applying the rules honestly.

**Banned phrases**, because each one delays the subject by a clause: *the thing that*, *the unusual item is*, *worth flagging*, *worth noting*, *the reason is that*, *which is exactly why*, *bear in mind*, *as a reminder*, and any `(corrected ...)` note. Two more belong here and are deliberately not grep-tested, since both have honest uses: *what needs to* and *it is worth*. Both are still padding in front of a subject.

**No metaphors, asked for directly on 19 August 2026.** Naming an equivalent in a clause is fine and useful, so "that's a macro" stays. Building a picture to explain something does not. The test before writing a comparison: **am I describing the thing, or describing something else that resembles it?** The second gets cut. No invented scenarios, no imagery, and never a picture standing in place of the plain statement.

**A correction belongs in the source, never in the output.** Where the last note or brief had something wrong, the new one states the current position and says nothing about the change. The audit trail lives in the account profile, or in `Claude | Admin/agent-roadmap.md` for a Drax fault.

## Length

**A prose block is two sentences unless its own skill sets a number.** Where a skill sets a tighter one, that number wins and this file does not restate it. The ones that exist:

| Surface | Cap | Set in |
|---|---|---|
| Daily brief One-line | 3 sentences | `daily-brief/BRIEF_TEMPLATE.md`, tested by `verify_brief.py` check 14 |
| Daily brief hours why-line, ⚠️ client note, each Top Priority, 👀 Watch line | 2 sentences | Same, Watch line tested by check 14 |
| WIP note Active Workstreams labels, Next Steps items | One line each per label bullet | `process-wip/skill.md`, the streamlining rules |
| WIP Slack post Engagement, and each Active Workstreams label bullet | 1-2 sentences each | `process-wip/skill.md` Step 3, Output 2 |
| Account summary Key Updates, Important Context | One line per bullet | The per-account summary skills |

**Shorter is not the goal, and a vague output is worse than a wordy one.** A specific finding earns its words. The test on a clause is whether cutting it removes a fact Lexie does not already have. If it does not, it goes.

## Not repeated here

Four standing rules live in `CLAUDE.md` under "Preferences for AI assistance" and apply to everything in this file. Named so nothing is missed, not restated, so nothing goes stale: **Australian English**, **no em-dashes or hyphens joining clauses**, **no buzzwords or empty filler**, **flat Markdown lists and tables with no nesting**.

## Where this is wired

`daily-brief` (Step 3), `process-wip` (Step 3), `process-eac`, `process-internal`, and the four live account summary skills (`gyg-summary`, `zip-summary`, `cotality-summary`, `pbe-summary`). `ag-summary`, `tic-summary` and `eh-summary` are dormant, their accounts having left the portfolio, so they are deliberately not wired.

**Adding a surface is one pointer line in that skill, next to where it writes.** Not a copy of the rules, and not buried mid-file: a pointer surrounded by prose loses to the prose around it, which cost the 7 August 2026 brief run its whole 40 minutes. `draft-email` is the obvious next candidate and is not wired yet.

**Only the daily brief is mechanically tested** (`verify_brief.py` check 14, covering the banned phrases and two of the caps). Every other surface is held by judgement plus Lexie's review step. Whether that is enough is an open question in `agent-roadmap.md`, phase 2 of the prose trim.
