#!/bin/bash
# Posts a message to a Lexie Slack channel via a Workflow Builder webhook.
#
# Usage:
#   post-to-slack.sh "message text"
#   post-to-slack.sh --blocks '<json array>'
#   post-to-slack.sh --fields '<json object>'
#   post-to-slack.sh --fields --channel lexie-customer-wips '<json object>'
#
# Defaults to the #lexie-assistant webhook. Use --channel to target a different
# channel key defined in slack-webhook-config.json. The script refuses to send
# anywhere that is not a Slack hooks URL. It exists so the permission allowlist
# can permit posting to Slack without allowing arbitrary curl.

set -euo pipefail

CHANNEL="lexie-assistant"

# Parse flags before the main argument.
MODE="text"
while [ $# -gt 0 ]; do
  case "$1" in
    --blocks) MODE="blocks"; shift ;;
    --fields) MODE="fields"; shift ;;
    --channel) CHANNEL="$2"; shift 2 ;;
    *) break ;;
  esac
done

MSG="${1:-}"
if [ -z "$MSG" ]; then
  echo "Usage: post-to-slack.sh [--blocks|--fields] [--channel <key>] '<payload>'" >&2
  exit 1
fi

CONFIG="/Users/alexis.smith/Library/CloudStorage/GoogleDrive-alexis.smith@zendesk.com/My Drive/00 AVS Claude Code/.claude/slack-webhook-config.json"

URL=$(python3 -c "import json; print(json.load(open('$CONFIG'))['$CHANNEL']['webhook_url'])")

# Safety gate: only ever post to a Slack webhook, never anywhere else.
case "$URL" in
  https://hooks.slack.com/*) ;;
  *) echo "Refusing to send: '$URL' is not a Slack webhook URL." >&2; exit 1 ;;
esac

# Build the JSON payload safely (handles newlines, quotes, emoji correctly).
if [ "$MODE" = "blocks" ]; then
  # Validate the blocks JSON and wrap it; fall back cleanly if it isn't valid JSON.
  PAYLOAD=$(python3 -c "
import json, sys
blocks = json.loads(sys.argv[1])
print(json.dumps({'blocks': blocks}))
" "$MSG") || { echo "Invalid --blocks JSON payload." >&2; exit 1; }
elif [ "$MODE" = "fields" ]; then
  # Pass the JSON object straight through as the webhook body. Keys must match
  # the variables defined on the Workflow Builder webhook trigger.
  PAYLOAD=$(python3 -c "
import json, sys
obj = json.loads(sys.argv[1])
print(json.dumps(obj))
" "$MSG") || { echo "Invalid --fields JSON payload." >&2; exit 1; }
else
  PAYLOAD=$(python3 -c "import json,sys; print(json.dumps({'text': sys.argv[1]}))" "$MSG")
fi

curl -s -X POST "$URL" -H "Content-Type: application/json" -d "$PAYLOAD"
echo ""
