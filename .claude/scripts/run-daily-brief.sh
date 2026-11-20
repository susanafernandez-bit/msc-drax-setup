#!/bin/bash
# Runs the daily-brief skill headlessly for launchd (unattended morning run).
# launchd starts processes in a bare environment, so set explicit paths.

export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"

PROJECT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
BRIEF_FILE="$PROJECT_DIR/Claude | Admin/DAILY_BRIEF.md"
LOG_DIR="$HOME/.claude/logs"
mkdir -p "$LOG_DIR"
STAMP="$(date '+%Y-%m-%d_%H%M%S')"
LOG="$LOG_DIR/daily-brief_${STAMP}.log"
# --- Wait for Google Drive to be mounted/ready (up to ~15 min) ---
# The project lives in Google Drive. If the job fires before Drive has
# finished mounting, the run dies. Poll until the folder is readable.
DRIVE_READY=0
# 15 min, not 5. Found live 29 Sep 2026: the 8:45 job fired on wake at 8:48 and
# Drive was still not mounted 5 minutes later (wake + VPN + Drive sign-in can
# outlast it), so the run aborted and the morning had no brief. The Mac can also
# sleep mid-poll, which stretches the wall-clock window further, so this must
# cover the full wake-up sequence, not just the Drive app alone.
for i in $(seq 1 90); do
  if [ -d "$PROJECT_DIR" ] && [ -r "$PROJECT_DIR" ]; then
    DRIVE_READY=1
    break
  fi
  sleep 10
done

{
  echo "=== Daily brief headless run: $(date '+%A %d %B %Y, %I:%M:%S %p %Z') ==="

  if [ "$DRIVE_READY" -ne 1 ]; then
    echo "=== ABORT: Google Drive not ready after 15 min ==="
    osascript -e 'display notification "Google Drive was not ready. Brief did not run." with title "Daily Brief failed" sound name "Basso"' 2>/dev/null
    exit 1
  fi

  cd "$PROJECT_DIR" || { echo "cd failed"; exit 1; }

  # --- Daily official utilisation pull (added 10 Nov 2026) ---
  # One cheap Certinia query (Utilization Result object) so the morning's
  # utilisation figures are never more than a day old. Best-effort by
  # design: a failed pull (expired sf session, Certinia slow) logs a
  # warning and the brief reads the previous copy, because a live query
  # must never be able to fail the morning run.
  python3 "$PROJECT_DIR/.claude/scripts/refresh_personal_utilisation.py" \
      --official-only >/dev/null 2>&1 \
    && echo "Official utilisation CSV refreshed" \
    || echo "WARN: official utilisation pull failed; brief reads the previous copy (fix: sf org login web --alias prod)"

  # --- Run with a watchdog so a hung run can never stall forever ---
  # macOS has no `timeout` binary, so run claude in the background and
  # kill it if it exceeds the limit. A hang (e.g. an MCP server waiting on
  # interactive auth) is then reported as a failure instead of silently
  # running for hours.
  TIMEOUT_SECS=2400  # 40 minutes. Raised from 1500 (25 min) on 27 Jul 2026
                     # after the Monday run was killed at the limit and wrote
                     # nothing. Measured durations: 20 Jul (Mon) 20m28s,
                     # 21 Jul 20m08s, 22 Jul 20m03s, 23 Jul 18m33s. So healthy
                     # runs were using ~80% of a 25 min budget, and Mondays are
                     # the longest because the lookback goes back to Friday
                     # (10 channels x 3 days instead of 1).
                     #
                     # 12 Oct 2026: briefly raised to 3000 (50 min) after the
                     # Monday scheduled run was killed at the limit mid-work,
                     # then REVERTED THE SAME DAY at the consultant's call: raising the
                     # limit treated the symptom before the gap was explained.
                     # The measured facts: healthy scheduled runs finish in
                     # 13-16 min (8 and 9 Oct logs), and the 12 Oct run had
                     # written everything through the wins block by ~9:05
                     # (brief at 9:01, 16 min in), then spent 20+ minutes
                     # unseen before the kill. The only named suspect in its
                     # own notes is Asana board reads failing on the
                     # intermittent SSL certificate fault during the dashboard
                     # rebuild (inferred, not verified); gather_dashboard.py
                     # now bounds each board read at 90s, so a repeat costs at
                     # most ~9 min there instead of the morning. If a run times
                     # out again, read the output files' timestamps (brief,
                     # triage, _LATEST, radar, wins, dashboard html) to see
                     # where the minutes went BEFORE touching this number.
                     #
                     # Later the same day: the dashboard rebuild was suspended out of the
                     # brief entirely (skill Step 3d) for that diagnostic. RESTORED 16 October
                     # 2026 once the diagnostic closed: four timed runs without it finished
                     # clean in 11-17 min, and the suspect Asana reads are bounded at 90s each
                     # inside gather_dashboard.py, so Step 3d runs inside this budget again.

  TIMED_OUT=0

  # Signal to the skill that this is the scheduled (wrapped) run, so it skips
  # its own completion pop-up — this wrapper posts the macOS notification below.
  export DAILY_BRIEF_VIA_WRAPPER=1

  PROMPT="Run the daily-brief skill now (Drax's Daily Brief capability). Run fully autonomously: do NOT ask any clarifying questions, do NOT wait for confirmation, just produce and deliver the brief end to end following the daily-brief skill exactly. If today is Monday, the Slack and activity lookback window must cover Saturday and Sunday as well (roughly the last 72 hours) instead of the usual 24 hours; on other weekdays use the standard 24-hour window. Save output to the locations defined in the skill, and ALWAYS write those files fresh even if a file dated today already exists — DAILY_BRIEF.md is overwritten every run, so an existing same-day file is not evidence the work is done and must not cause you to skip writing. Do NOT inspect the existing outputs, judge them complete and exit; regenerate and overwrite. The Product Update Radar (Step 1d) is EMAIL ONLY. Do NOT run 'python3 .claude/scripts/helpcentre_radar.py': the help centre was retired as a daily source on 14 August 2026, because the API exposes no true publication date and the script was silently reporting about half of what published. Do NOT read the #announcements-product Slack channel either: that source was retired on 11 August 2026 because it was being truncated to its first 2KB on most runs. The radar's only source is the dedicated mail query in Step 1d. The help centre is now swept ad hoc, prompted by the '_Product announcements checked:_' stamp that Step 2c part 3 reads from each profile: raise ONE row for all accounts when the oldest stamp is more than 14 days old, and do NOT call the help centre to produce that row. Internal Slack channels are ONE channel now, #apac-managed-services-team: do NOT read or summarise #apac-cx or #apac-all, both retired as summary sources on 12 August 2026. #apac-all is still read once for the Step 2 Slack auth probe and for nothing else, so discard that message and do not write it into the brief. Before writing DAILY_BRIEF.md you MUST run 'python3 .claude/scripts/scaffold_brief.py' with the flags today needs (--hours expanded if an hours trigger fired, --health-note and/or --packs if either is due) and then fill in the [bracketed] blanks in the file it writes. Do NOT read BRIEF_TEMPLATE.md: the script reads it for you and lays out the exact headings, fixed section order and every link already correct, and reading it whole is what killed the 11 August run. Then run 'python3 .claude/scripts/verify_brief.py' until it exits clean, and do checks 10 and 11 by hand from the skill file. After verify_brief.py exits clean, post the compact Slack summary to the assistant channel exactly as the daily-brief skill's Output step specifies: a short plain-text digest (title line with weekday and date, the one-line summary, the Drax health line with its colour, the email urgent count, the hours one-liner including cap_group accounts as one combined cap row, today's meeting count, one line per account from the Slack section, the top 3 next actions with owners, and a pointer to the full brief file), posted via '.claude/scripts/post-to-slack.sh' with the digest text as its single quoted argument — the script's default channel is the assistant channel. Never post the full brief to Slack, and post nothing else to Slack. If the Slack post fails, the brief is still complete: note the failure and continue. Note: DAILY_BRIEF_VIA_WRAPPER is set, so per Step 4 of the skill, SKIP the display-alert pop-up — this wrapper handles the notification."

  # --- Model fallback chain ---
  # Added 21 Aug 2026. The 20 Aug run died in seconds with "The model
  # global.anthropic.claude-opus-5 is not available on your bedrock
  # deployment", wrote nothing, and there was no fallback so the morning had
  # no brief at all. Opus 5 was available again the next day, so treat it as
  # intermittent on the Zendesk Bedrock gateway rather than switched off.
  #
  # First attempt takes whatever the CLI default is (no --model), so the brief
  # tracks the best available model without this script needing maintenance
  # every time the default moves. Only if that attempt fails ON MODEL
  # AVAILABILITY does it retry down the chain. An empty entry means "no
  # --model flag".
  #
  # The retry is deliberately narrow: it fires only when the output carries
  # the Bedrock availability error. A timeout or any other failure breaks out
  # immediately, because a run that got far enough to write files must never
  # be started a second time, and retrying a 40 minute hang would just move
  # the failure an hour later.
  #
  # 25 Aug 2026: the CLI default moved to Sonnet 5 ("model": "sonnet" in
  # ~/.claude/settings.json). 26 Aug 2026: switched first attempt to sonnet[1m]
  # (extended thinking) after standard Sonnet misidentified Wednesday as Monday
  # and generated a completely incorrect brief. The brief is complex (124KB
  # skill, multiple data sources) and needs the extended reasoning to handle
  # it correctly.
  #
  # 3 Sep 2026: reverted to the CLI default (single empty entry, no --model
  # flag) and removed the fallback chain, at the consultant's request. Verified today
  # that the CLI default resolves to anthropic.glm-5.2[1m] in this Bedrock
  # setup, not Sonnet: settings.json says "sonnet" but the Bedrock gateway has
  # no sonnet alias mapping (only ANTHROPIC_DEFAULT_OPUS_MODEL=glm-5.2[1m] and
  # ANTHROPIC_DEFAULT_FABLE_MODEL=kimi-k3), so the default falls through to the
  # opus-tier model. If the run fails, the run is triggered manually rather than
  # falling back to another model. The empty entry also fixes the notification
  # mislabel: USED_MODEL becomes "CLI default", so the "Brief written by
  # fallback model" branch below no longer fires for the primary.
  MODEL_CHAIN=("")
  RC=1
  USED_MODEL=""
  MODEL_UNAVAILABLE=0
  ATTEMPT=0

  for MODEL in "${MODEL_CHAIN[@]}"; do
    ATTEMPT=$((ATTEMPT + 1))
    ATTEMPT_OUT="$LOG_DIR/.brief_attempt_$$.out"

    if [ -z "$MODEL" ]; then
      echo "--- Attempt: CLI default model ---"
      claude -p "$PROMPT" --permission-mode bypassPermissions >"$ATTEMPT_OUT" 2>&1 &
    else
      echo "--- Attempt: --model $MODEL ---"
      claude -p "$PROMPT" --model "$MODEL" --permission-mode bypassPermissions >"$ATTEMPT_OUT" 2>&1 &
    fi
    CLAUDE_PID=$!

    # Watchdog: wait up to TIMEOUT_SECS, then kill the run if still alive.
    ( sleep "$TIMEOUT_SECS"; kill -0 "$CLAUDE_PID" 2>/dev/null && kill -TERM "$CLAUDE_PID" 2>/dev/null; sleep 5; kill -0 "$CLAUDE_PID" 2>/dev/null && kill -KILL "$CLAUDE_PID" 2>/dev/null ) &
    WATCHDOG_PID=$!

    wait "$CLAUDE_PID" 2>/dev/null
    RC=$?
    # If the run was killed by the watchdog, RC reflects the signal (>128).
    if [ "$RC" -gt 128 ]; then TIMED_OUT=1; fi
    # Stop the watchdog if the run finished on its own.
    kill "$WATCHDOG_PID" 2>/dev/null

    # Fold this attempt's output into the log, then test why it failed.
    cat "$ATTEMPT_OUT"
    MODEL_UNAVAILABLE=0
    if grep -qi "is not available on your bedrock deployment" "$ATTEMPT_OUT"; then
      MODEL_UNAVAILABLE=1
    fi
    rm -f "$ATTEMPT_OUT"

    if [ "$RC" -eq 0 ]; then
      USED_MODEL="${MODEL:-CLI default}"
      break
    fi

    if [ "$TIMED_OUT" -eq 1 ] || [ "$MODEL_UNAVAILABLE" -ne 1 ]; then
      break
    fi

    if [ "$ATTEMPT" -lt "${#MODEL_CHAIN[@]}" ]; then
      echo "=== Model unavailable on Bedrock, falling back to the next model in the chain ==="
    else
      echo "=== Model unavailable on Bedrock and the chain is exhausted ==="
    fi
  done

  echo "=== Exit code: $RC (timed_out=$TIMED_OUT, model=${USED_MODEL:-none succeeded}) ==="

  # --- Notify + auto-open on success ---
  if [ "$TIMED_OUT" -eq 1 ]; then
    echo "=== TIMEOUT: run exceeded ${TIMEOUT_SECS}s and was killed ==="
    osascript -e "display notification \"Timed out after $((TIMEOUT_SECS / 60)) min and was stopped. No brief written. Run /daily-brief manually.\" with title \"Daily Brief failed (timeout)\" sound name \"Basso\"" 2>/dev/null
  elif [ "$RC" -eq 0 ]; then
    # Slack may have been skipped (token expired) — the brief still ran. Detect
    # the skip banner the skill writes so the notification tells you to reconnect.
    if grep -q "Slack section skipped" "$BRIEF_FILE" 2>/dev/null; then
      echo "=== Slack skipped (token expired) — brief delivered without Slack ==="
      osascript -e 'display notification "Brief ready (Slack skipped — token expired). Reconnect: /mcp reconnect slack, then /daily-brief --slack-backfill." with title "📬 Daily Brief Ready (Slack pending)" sound name "Glass"' 2>/dev/null
    elif [ -n "$USED_MODEL" ] && [ "$USED_MODEL" != "CLI default" ]; then
      # A fallback model produced the brief. Say which one, because the default
      # was unavailable and the brief may read thinner than usual.
      echo "=== Brief written by fallback model: $USED_MODEL ==="
      osascript -e "display notification \"Brief ready, written by $USED_MODEL because the default was unavailable. Opening it now.\" with title \"📬 Daily Brief Ready (fallback model)\" sound name \"Glass\"" 2>/dev/null
    else
      osascript -e 'display notification "Your morning brief is ready. Opening it now." with title "📬 Daily Brief Ready" sound name "Glass"' 2>/dev/null
    fi
    # Open the brief's HTML reading copy in the default browser (the consultant's call,
    # 9 Oct design, wired 16 Oct): the md stays the master, the HTML is what
    # gets read each morning. Re-render here first so the copy always matches the final md
    # even if the model's own render call was skipped (pure script, free).
    # Fall back to the md in VS Code if the render or the file is missing:
    # a bare `open` on .md follows Cursor on this Mac, so the app is named.
    HTML_FILE="$PROJECT_DIR/Claude | Admin/DAILY_BRIEF.html"
    python3 "$PROJECT_DIR/.claude/scripts/render_brief_html.py" \
      --md "$BRIEF_FILE" --html "$HTML_FILE" 2>/dev/null
    if [ -f "$HTML_FILE" ]; then
      open "$HTML_FILE"
    else
      open -a "Visual Studio Code" "$BRIEF_FILE" 2>/dev/null || open "$BRIEF_FILE" 2>/dev/null
    fi
  elif [ "$MODEL_UNAVAILABLE" -eq 1 ]; then
    echo "=== ABORT: no model in the fallback chain was available on Bedrock ==="
    osascript -e 'display notification "No model in the fallback chain was available on Bedrock. No brief written. Run /daily-brief manually." with title "Daily Brief failed (no model)" sound name "Basso"' 2>/dev/null
  else
    osascript -e 'display notification "The brief run hit an error. Check the log." with title "Daily Brief failed" sound name "Basso"' 2>/dev/null
  fi
} >"$LOG" 2>&1
