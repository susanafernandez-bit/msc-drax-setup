---
name: scaffold-account
description: Add a new Assist account to Drax. Builds the folder tree, starter profile, Slack summary skill, and ledger entry, then prints the manual edits still needed. Asks for the account details in chat.
user-invocable: true
---

# Scaffold Account Skill

Add a new client account to Drax in one run. This wraps `.claude/scripts/scaffold_account.py` so it runs the same way as every other Drax command, through the chat, rather than as a raw terminal command.

## When to use this

- A new account has landed in the portfolio (the manager assigned it, a handover is under way)
- You need the folder tree, starter profile and summary skill in place before the first WIP

Do not use this for an account that already has a folder in `Claude | BoB/`. The script refuses to overwrite, and the manual edits list assumes a fresh add.

## What it automates versus what stays manual

The script handles Phase 1 (folders + starter files), the Slack summary skill copy, and the `hours_ledger_config.json` append. The remaining edits across the shared files (daily-brief, CLAUDE.md, DELIVERABLES.md, the other skills) need the account's real details and some judgement, so the script prints those as a checklist and they are done by hand. The full proven-on-QRS list lives in the `adding-an-account-to-drax` memory.

## Your task

1. **Collect the account details in chat.** Ask Lexie for each, one at a time or all at once, her preference. Required: account code (uppercase, e.g. ABC), account name (e.g. Acme), folder number (e.g. 09), Slack channel name without the # (e.g. cx-acme). Optional: Slack channel ID, customer email domain, Salesforce legal entity / project name, and whether the account runs more than one Zendesk instance. If it does, collect each instance's short name as it will appear in calendar bookings (e.g. GE, RS, Payroll) and its full name. Instances with no active work are fine to include; the dashboard marks them as quiet on Assist. Not knowing yet is fine too: instance names usually surface at the knowledge transfer.

2. **Confirm the values back** in one line before running: `Code: ABC  Name: Acme  Folder: 09  Channel: #cx-acme  Instances: GE, RS` (leave Instances off when single-instance or unknown). Ask whether to proceed.

3. **Run the script** with the collected values as flags. Use the Bash tool:

   ```
   python3 .claude/scripts/scaffold_account.py --yes \
     --code CODE --name "Name" --folder-num NN \
     --channel-name cx-name --channel-id CID \
     --domain "example.com" --entity "Entity Pty Ltd" \
     --instances "GE=Guest Experience,RS=Restaurant Solutions"
   ```

   Always pass every flag, including `--yes`. Use empty strings for `--domain`, `--entity` and `--instances` if Lexie did not supply them (`--domain "" --entity "" --instances ""`). Never omit them: the script prompts the terminal for any missing optional value, and the terminal cannot read input from this chat, so the run dies with an EOFError. `--instances` takes comma-separated `CODE=Full Name` pairs.

4. **Show Lexie the output.** The script prints every action it took and the manual checklist. Relay the manual checklist plainly, because those edits are the rest of the work.

5. **Do not run the script a second time** for the same account. The ledger append refuses a duplicate code, but the folder tree and skill copy will re-run silently. If something went wrong, fix the specific file by hand rather than re-scaffolding.

## Notes

- A new account starts with `Assist Health: rating not recorded`, never green. The starter profile is built that way. Do not change it to green without a rated health note behind it.
- The starter profile ends with `_Last major profile update: [date]_`. The daily brief's staleness check reads that line, so leave it in.
- The summary skill is copied from `_template-account-summary` with the tokens filled and the account-specific reading notes left as a placeholder. Populate that section after the first few WIPs.
- Four things need no work after an add: `check_rolling_files.py`, `check_profile_dates.py`, `hours_ledger.py` and `drax-health` all discover accounts from the folders and config.
