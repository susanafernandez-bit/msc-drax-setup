---
name: personalise
description: First-run step for an adopter. Swaps the original consultant's name, email and Slack channels across every Drax file so the setup reads as theirs. Asks for the five values in chat.
user-invocable: true
---

# Personalise Skill

This wraps `.claude/scripts/personalise.py` so the adopter's first-run personalisation runs through the chat like every other Drax command, not as a raw terminal command.

## When to use this

Once, immediately after cloning the Drax repo, before filling in config templates or running any other skill. It turns the original consultant's name, email and Slack channels into the adopter's across every file.

The original consultant never runs this. Her files already hold her own values.

## What it changes

Five values, swapped everywhere they appear in `.claude/`:

| Original | Replaced with |
|---|---|
| "Lexie" | the adopter's casual name |
| "Alexis Smith" | the adopter's full name |
| alexis.smith@zendesk.com | the adopter's email |
| #lexie-assistant | the adopter's assistant channel |
| #lexie-customer-wips | the adopter's customer-wip staging channel |

It does not touch config placeholders (webhook URLs, account codes, portfolio rows). Those are filled in from the templates afterwards.

## Your task

1. **Collect the five values in chat.** Ask for: casual name (replaces "Lexie"), full name (replaces "Alexis Smith"), email, assistant channel name without the #, customer-wip staging channel name without the #.

2. **Confirm the replacements back** in one block before running, showing each old → new pair.

3. **Run the script** with all values as flags. Use the Bash tool:

   ```
   python3 .claude/scripts/personalise.py --yes \
     --name "Jane" --full-name "Jane Doe" \
     --email "jane.doe@zendesk.com" \
     --assistant-channel "jane-assistant" \
     --wip-channel "jane-customer-wips"
   ```

   Always pass every flag and `--yes`. Never omit a flag: the script prompts the terminal for any missing value, and the terminal cannot read input from this chat, so the run dies with an EOFError.

4. **Offer a dry-run first.** If the adopter wants to preview before writing, run the same command with `--dry-run` added and no `--yes`, then run the real one once they confirm.

5. **Relay the next steps** the script prints: copy `CLAUDE.md.template` to `CLAUDE.md` and fill in the portfolio, copy `PROSE_RULES.md.template` to `PROSE_RULES.md` (or keep the generic version as-is), copy `DRAX_CONFIG.md.template` to `DRAX_CONFIG.md` (or keep the generic version as-is), copy `.consultant.template` to `.consultant` and fill in your email, Certinia resource name and Salesforce Contact ID, copy the config templates to their real filenames and fill in values, authenticate the MCP connections, then run `/scaffold-account` when the first account lands.

## Notes

- The script skips `.bak` files and its own file.
- Channel names are passed without the `#`; the script adds it where the original had one and leaves it off where the original did not (config keys, path fragments).
- This is a one-time run. If a value was wrong, re-run with the corrected values rather than editing files by hand.
