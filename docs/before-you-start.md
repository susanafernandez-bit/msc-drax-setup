# Before you start

Everything you need that happens outside the `/setup` wizard. The wizard itself runs inside Claude Code once you've opened the folder; this page covers the steps before and around it.

If you're testing an early version, you may find some of these steps incomplete. Let the person who shared this with you know what dead-ended so it can be finished.

---

## 1. Install Claude Code

Drax runs inside Claude Code. You need it before anything in this setup works. If `claude` already runs on your machine, skip to the next section.

At Zendesk, Claude Code runs through the AI Gateway, not a personal Claude account, so install it the Zendesk way:

1. Connect the VPN (Global Protect). Nothing below works without it.
2. Open https://ai-gateway.zende.sk/claude-code, tap Regenerate, and copy the command it shows. Paste it into Terminal and press Enter. That installs Claude Code with the gateway configured.
3. If Terminal then says `claude` is not found, run this and try again:

```
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
```

To work in VS Code as well, install the Claude Code extension from the marketplace (publisher: Anthropic). It reads the same setup, nothing extra to configure.

The full internal guides, including the manual route (Homebrew plus a gateway token in `~/.claude/settings.json`) and troubleshooting for 401 and 403 errors: [Installing Claude Code, MCP servers & Cursor](https://docs.google.com/document/d/1d-NegR_3sNn0OQ9qdMfWthog8TTxMmIo13eyPvf5HJk/edit) and [Setting up Claude Code in Terminal](https://docs.google.com/document/d/1FYDbhMcp2d5IIFqgh_Nsc6l8HFpz1G4i_9u-9RPz5q0/edit).

## 2. Clone this repo

Clone it to wherever you want to keep it. If you use Google Drive desktop and want the same path structure as the original, put it under My Drive in a folder name of your choosing. Anywhere else works too, the `/personalise` step detects where you put it and updates the scripts automatically.

```
git clone <repo URL> "your-folder-name"
```

Then open that folder in Claude Code.

## 3. Let the wizard run

When you open the folder, the setup wizard should trigger on its own (it detects a fresh clone). If it doesn't, type `/setup`. The wizard walks you through the rest. The sections below are the detail it reads from, so you can do any step ahead of time if you prefer.

---

## 4. The Zendesk MCP gateway (six servers)

These six all sit on the same internal gateway. Once you're authed with the gateway, they all work. Add each one, they differ only in the name at the end of the URL:

```
claude mcp add --transport http google-calendar https://mcp-gateway.zende.sk/mcps/google-calendar
claude mcp add --transport http tavily https://mcp-gateway.zende.sk/mcps/tavily
claude mcp add --transport http researcher https://mcp-gateway.zende.sk/mcps/researcher
claude mcp add --transport http z2-help-center https://mcp-gateway.zende.sk/mcps/z2-help-center
claude mcp add --transport http society https://mcp-gateway.zende.sk/mcps/society
claude mcp add --transport http zendesk-search-mcp https://mcp-gateway.zende.sk/mcps/zendesk-search-mcp
```

If a command's flag differs in your version of Claude Code, check `claude mcp add --help`. The URL pattern is the part that matters.

`unleash` is deliberately not included. It returns 401 and IT has not confirmed a fix.

## 5. Slack

Slack is the one connection with two parts, because reading and posting use different routes.

### Reading (the MCP)

Add the Slack MCP through the same gateway as the other six. There are two ways:

- **Token route (recommended).** More reliable, stays connected. With VPN on, sign in via Okta at https://mcp-gateway.zende.sk/access-tokens and create a Personal Access Token. Then add the Slack MCP with that token as an `Authorization: Bearer` header. The exact flag for passing a header is in `claude mcp add --help`; the URL is `https://mcp-gateway.zende.sk/mcps/slack`.
- **Plain MCP route.** Add it the same way as the other six, no token. Simpler, but it disconnects often, which breaks the headless daily brief.

The token lasts about a year. The `drax-health` skill flags it when it's near expiry.

### Posting (webhooks)

The skills that post to Slack (process-wip, session-recap) use incoming webhooks, not the MCP. So you need to create one webhook for your assistant channel and one for your customer-wip staging channel, then paste the two URLs into `.claude/slack-webhook-config.json` (copy from `slack-webhook-config.template.json` first).

To create a webhook in Slack: go to the channel, Integrations, Add an app, Incoming Webhooks (or use Workflow Builder). Copy the URL it gives you.

## 6. Apple Mail (email)

The email triage reads your local Mac mail client, not a Claude connector. Add your Zendesk Google account to Apple Mail:

1. Open Apple Mail.
2. Mail menu, Add Account.
3. Choose Google.
4. Sign in with your Zendesk email address.
5. Enable Mail.

This is a standard Google Workspace connection, no Zendesk-specific step.

## 7. Salesforce, via tam-ops

Your hours refresh runs through the internal tam-ops toolkit. If you have access:

```
git clone https://github.com/zendesk/tam-ops ~/repos/tam-ops
```

Then bootstrap it. The venv must be built on Python 3.12, not the default, or every HTTPS call fails with a certificate error that looks like an auth problem (Netskope's corporate certificate and Python 3.13+ strict verification). Build with:

```
cd ~/repos/tam-ops
rm -rf venv && TAM_PYTHON=/opt/homebrew/opt/python@3.12/bin/python3.12 ./scripts/bootstrap.sh --email YOUR.EMAIL@zendesk.com --skip-salesforce-auth
```

Then sign in to Salesforce through the repo-local CLI when prompted. Run `tam_doctor` before any live workflow to confirm auth is valid (it treats a check as good for about 15 minutes).

If you don't have access to the tam-ops repo, skip this. You'll pull your Salesforce hours export by hand each week and drop the CSV into the account's Salesforce Exports folder, which `milestone_hours.py` reads unchanged. All hours reporting still works.

## 8. Scheduled daily brief (optional)

The daily brief can run itself at 8:45am each weekday. It only fires if your Mac is awake at that moment; if it's asleep, it skips that morning and you run `/daily-brief` yourself.

To install the scheduled job:

1. Copy the plist template to your LaunchAgents folder:
   `cp .claude/scripts/com.drax.daily-brief.plist.template ~/Library/LaunchAgents/com.YOURNAME.daily-brief.plist`
2. Edit the copy to replace `YOURNAME` with a short name (e.g. `jane`) and `YOUR_USERNAME` with your Mac username. The `/setup` wizard does this for you if you let it install the scheduled brief.
3. Load it:
   `launchctl load ~/Library/LaunchAgents/com.YOURNAME.daily-brief.plist`

If you'd rather run the brief manually, skip this entirely. Run `/daily-brief` whenever you want the dashboard.

## 9. Asana (optional)

If you track work in Asana the way this setup expects, create `.claude/asana-config.json` with your personal access token and board IDs. The `/setup` wizard walks you through this if you say yes to the Asana step. If you don't use Asana, skip it; the Asana-dependent parts of process-wip stay off.

---

## What to do after setup

When your first account lands, run `/scaffold-account`. It builds the folder tree, starter profile and summary skill for that account in one run, and prints a checklist of the manual edits still needed across the shared files.
