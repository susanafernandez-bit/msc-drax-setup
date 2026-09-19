# Drax Health Check Skill

You are running a self-check on Drax (Lexie's executive assistant setup) to catch silent failures before they cost her a brief. This exists because on 16–17 July 2026 the Slack MCP token expired and the scheduled daily brief hung silently for two days before it was noticed. The point of this skill is to surface that class of problem early.

## When to run

- On demand ("run a drax health check", "/drax-health", "is drax healthy?").
- Ideally weekly. It can be added to the existing launchd schedule (see the note at the end) — but do NOT create a new scheduled job without Lexie confirming.

## What to check

Run these checks, then produce the report in the format below. Use the Bash tool for the system checks and the MCP tools for auth checks. Keep it fast and read-only — never change config as part of a health check, only report.

### 1. MCP server auth
Run `claude mcp list` and parse the health line for each server. Flag any server showing "Needs authentication" / "requires re-authorization" / "token expired".
- **slack** is the critical one (the daily brief and process-wip depend on it). If slack is unhealthy, that's a 🔴 — the scheduled brief will skip Slack (or, if the graceful-degrade ever regresses, hang).
- **google-calendar** is also brief-critical (hours, meetings). Flag 🔴 if unhealthy.
- Others (researcher, tavily, z2-help-center) are 🟡 if down — used by z3n/research, not the daily brief.
- **unleash is known-down since 6 August 2026** and z3n no longer calls it. It shows as connected in `claude mcp list` because the gateway answers, while Unleash's own API returns 401. Report it as a known pause, not a new 🟡, so it does not become noise every run. If a `search` call ever succeeds, that is worth flagging: it means IT fixed it and z3n can be switched back on.
- **zendeskdev was removed on 31 July 2026** and should no longer appear in the list. If it reappears, that is unexpected: do not treat it as unhealthy, flag that something re-added it.
- Note: right after a reconnect, a server can briefly show "Needs authentication" in the CLI even when it works. If slack shows unhealthy, do a one-shot live probe (read 1 message from `#apac-all`, `C01GBKJQ0JV`) to confirm before calling it 🔴. **Probe a channel that is not tied to the portfolio.** This used TIC's channel until 5 August 2026, which would have reported a Slack outage rather than a departed channel once TIC was handed over. The daily brief's own pre-check uses the same channel for the same reason.

### 2. Scheduled brief job
- Confirm the launchd job is loaded: `launchctl list | grep daily-brief` (expect a line with `com.lexie.daily-brief`).
- Confirm the plist exists: `~/Library/LaunchAgents/com.lexie.daily-brief.plist`.
- 🔴 if the job isn't loaded (the brief won't run at all).

### 3. Did the brief actually run recently?

**Check the dashboard first, not the logs.** `~/.claude/logs/daily-brief_*.log` files are only written when launchd fires. A manual `/daily-brief` run (which Lexie does whenever she opens her laptop after 8:45am) produces a full dashboard and NO log. Judging from logs alone gives a false 🟡 on those days.

- Read the first two lines of `Claude | Admin/DAILY_BRIEF.md` — it records the date it covers and a "Last updated" time.
- Compare that date to the **last completed weekday** (if today is a weekend, that's Friday; if today is a weekday before ~9am, that's the previous weekday).
- 🟢 if the dashboard covers the last completed weekday, regardless of whether a log exists.
- 🟡 if the dashboard is one weekday stale.
- 🔴 if it is two or more weekdays stale, or if the dashboard shows the Slack-skip banner / a degraded section that was never backfilled.

Then check the logs only to tell **scheduled** from **manual**, and to catch broken scheduled runs:
- `ls -t ~/.claude/logs/daily-brief_*.log | head -1` and read its tail. A healthy run ends `=== Exit code: 0` with `timed_out=0`.
- 🔴 if the newest log ends in `timed_out=1` or shows the Slack-skip banner — that is a real failure regardless of the dashboard.
- A missing log with a current dashboard = ran manually. Report as 🟢 with the note "ran manually, Mac likely asleep at 8:45am". This is normal and needs no action.
- Only mention the missed *scheduled* run if the dashboard is ALSO stale.

### 4. Token expiry (the Slack PAT)
- Read the recorded expiry date below.
- **Slack MCP Gateway Personal Access Token expiry: ~17 July 2027** (created 17 July 2026, set to ~1 year — VERIFY the exact date on the gateway Access Tokens page; this is an estimate).
- 🟡 if within 30 days of expiry, 🔴 if past it. When flagging, give the recreate steps: VPN + Okta → https://mcp-gateway.zende.sk/access-tokens → create token scoped to slack → replace the `Bearer` value in `~/.claude.json`. (See memory [[daily-brief-slack-auth]].)
- Once Lexie recreates the token, update the expiry date in this skill file.

### 5. Output files fresh
- Confirm `Claude | Admin/DAILY_BRIEF.md` was modified recently (this week). 🟡 if stale. **Do not check `TASK_LIST.md`**: it was retired to `Claude | Admin/.backups/` on 14 August 2026 and no longer exists at its old path, having stopped being rebuilt on 8 August. Do not check `COMPLETED.md` for freshness either: it is an archive, so a quiet fortnight is a correct state and staleness means nothing.

### 6. Slack channel registry resolves
The registry `Claude | Admin/slack-channels.md` is the single source of truth for monitored channels, so a stale ID there silently breaks every skill that reads it (empty summary, no error). Verify it:
- Read the registry and collect every channel ID from **every table in it**, retired rows included. A retired summary source still gets verified, because two of them are not idle: `#apac-all` is the daily brief's auth probe, and a `channel_not_found` there would fail the probe and skip every Slack read in the brief.
- For each ID, do a cheap `mcp__slack__slack_read_channel` with `limit: 1`, `response_format: concise`.
- 🔴 if any ID fails to resolve (`channel_not_found`) or the channel is archived — name the channel and the account it belongs to.
- 🟡 if a channel returns a different name than the registry records (a rename; harmless for reads but the registry should be updated) or if a client row's summaries folder path does not exist on disk.
- Skip this check entirely if the Slack auth check in step 1 already failed — it would report false 🔴s. Say "not checked, Slack auth down" instead.
- Do NOT edit the registry as part of this check. Report the fix and let Lexie decide.

### 7. Rolling-file pairs consistent
Every account's Slack summaries live in a pair: `_LATEST.md` (full detail for 14 days, compressed after) and `_ARCHIVE.md` (full detail forever, never pruned). They are written in two separate steps, so one can be skipped or fail silently and the files still look complete on disk. Because `_LATEST.md` compresses at 14 days, an archive gap becomes unrecoverable on a two-week delay rather than being noticed.

- Run `python3 .claude/scripts/check_rolling_files.py` from the workspace root.
- 🟢 exit 0, all pairs consistent.
- 🔴 exit 1, one or more entries are in a `_LATEST.md` and missing from its `_ARCHIVE.md`. Name the account and the dates. The fix is to copy each entry from `_LATEST.md` into `_ARCHIVE.md`, newest first, keeping full detail.
- 🔴 exit 2, structural problem (an `_ARCHIVE.md` is missing entirely, or no summaries folders were found).
- **The check is one-directional and that is deliberate.** The archive holding entries the `_LATEST.md` does not is correct, because the archive is a superset by design. Do not report that as a gap.
- The comparison is on the date in each `## ` heading, not the whole heading, so a reworded headline between the two files is not a finding. Dates are compared as a multiset, so two entries sharing a date (TIC has two for 13 July 2026) are handled.
- **Do NOT backfill as part of the health check.** This skill reports and stops. Tell Lexie which entries are missing and let her decide, since the fix writes into an account profile folder.
- Found by hand 31 July 2026: both GYG and TIC were missing their 29 July entry. That is what prompted this check.

### 8. Profile staleness markers readable
The daily brief's Step 2c decides whether an account is stale by reading `_Last major profile update: [date]_` from the bottom of each profile. Two ways that returns a wrong answer without erroring, both found live on 4 August 2026: the line is **absent** (PBE, added that morning, so there was nothing to read on the newest account), or the line is **present but no longer the newest stamp** because a later `_Updated [date]_` line was added above it (ZM read 29 July while the footer's newest stamp was 30 July). In both cases the brief still prints a date, so the output looks fine.

- Run `python3 .claude/scripts/check_profile_dates.py` from the workspace root.
- 🟢 exit 0, every profile carries a marker and it is the newest stamp in the file.
- 🔴 exit 1, one or more markers are missing or behind. The script names the account and the gap in days.
- 🔴 exit 2, no profiles found, so it was run from the wrong directory.
- **Only update stamps are compared, never every date in the file.** Profiles carry meeting dates, due dates and deadlines in prose. A candidate line has to be italic and say updated, rebuilt or prior updates. The first version compared all footer dates and reported GYG 150 days stale off a "next WIP 25 December" line.
- **Reports only, never edits.** The fix writes into a curated profile, so it is Lexie's.
- EH and AG are checked but reported as notes rather than faults, since neither is Lexie's account.
- **When a new account is added, this is the check that catches the missing line.** PBE had every other piece of wiring on day one and not this, which is why it is a script rather than a line in the add-an-account checklist.

## Report format

```
## 🩺 Drax Health Check — [date]

Overall: [🟢 Healthy / 🟡 Attention / 🔴 Action needed]

| Check | Status | Detail |
|-------|--------|--------|
| MCP auth (slack) | [🟢/🟡/🔴] | [detail] |
| MCP auth (calendar) | [🟢/🟡/🔴] | [detail] |
| MCP auth (other) | [🟢/🟡/🔴] | [detail] |
| Scheduled brief job | [🟢/🟡/🔴] | [loaded? / last exit] |
| Last brief run | [🟢/🟡/🔴] | [date + exit code] |
| Slack token expiry | [🟢/🟡/🔴] | [days remaining] |
| Output files fresh | [🟢/🟡/🔴] | [last modified] |
| Channel registry | [🟢/🟡/🔴] | [N of N IDs resolved] |
| Rolling-file pairs | [🟢/🔴] | [N of N accounts consistent] |
| Profile staleness markers | [🟢/🔴] | [N of N profiles readable] |

**Action needed:** [only the 🔴/🟡 items, with the exact fix for each. If all 🟢, say "Nothing — Drax is healthy."]
```

## Notes

- Read-only. This skill never edits config, tokens, or schedules — it only reports and tells Lexie the fix.
- If nothing is wrong, keep it short — a green table and "Nothing needed."
- **To schedule weekly:** the existing `~/Library/LaunchAgents/com.lexie.daily-brief.plist` runs the brief weekdays 8:45am. A weekly health check could be a second launchd job (e.g. Monday 8:00am, before the brief) calling a health script — but confirm with Lexie before creating it, since launchd only fires when the Mac is awake and scheduling has caveats.
