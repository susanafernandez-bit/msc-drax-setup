#!/usr/bin/env python3
"""
scaffold_brief.py — lay out the empty shape of DAILY_BRIEF.md on disk.

Why this exists. On 11 August 2026 the scheduled brief was killed by the
watchdog having written nothing, and BRIEF_TEMPLATE.md had been read FIVE times
in full: 140,320 characters of the same 28,064-char file, because a compaction
drops the instructions and the write step needs the shape back. This script
removes the reason to hold the shape in context at all. The run fills blanks in
a file that is already the right shape, instead of re-reading how to draw the
form.

The template is NOT copied into this script, on purpose. It is read from
BRIEF_TEMPLATE.md every run, so that file stays the single definition of the
output shape. Two copies means one goes stale and the stale one gets followed —
the failure that moved the template out of SKILL.md on 29 July 2026, and the
failure that cost the 7 August run when a buried pointer lost to the prose
around it. Same pattern as hours_ledger.py and email_age.py: the script reads
the big file, the session sees only what it needs.

What it does:
  1. Reads the fenced ```markdown block out of BRIEF_TEMPLATE.md.
  2. Drops the alternative Hours form that today does not use, so the written
     file carries exactly one of the two valid shapes (check 2 fails on both).
  3. Drops the 🏆 Last Week's Wins section Tue-Fri, heading and rule together.
  4. Drops the two conditional blockquotes unless told to keep them.
  5. Stamps the date and time from the system clock (see stamp_clock below).
  6. Writes the result to DAILY_BRIEF.md, and prints the placeholder inventory
     so the run knows exactly what it has to fill.

What it deliberately does NOT do: decide anything. Which Hours form, whether the
health-note or pack blockquote is due, what goes in a placeholder — all
judgement, all still the model's. This script only draws the form, and fills the
three blanks that are a clock reading rather than a judgement.

Usage:
    python3 .claude/scripts/scaffold_brief.py                    # default
    python3 .claude/scripts/scaffold_brief.py --hours expanded   # table form
    python3 .claude/scripts/scaffold_brief.py --health-note --packs
    python3 .claude/scripts/scaffold_brief.py --stdout           # print, no write
    python3 .claude/scripts/scaffold_brief.py --json             # inventory only

Exit code 0 = written. 1 = could not (missing template, unparseable block,
refused to overwrite a filled brief without --force).

Built 11 August 2026, fix 1 of the three from that morning's failure.
"""

import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TEMPLATE = REPO / ".claude" / "skills" / "daily-brief" / "BRIEF_TEMPLATE.md"
BRIEF = REPO / "Claude | Admin" / "DAILY_BRIEF.md"

# The marker lines inside the template block that introduce each Hours form.
# Matched on a distinctive prefix rather than the whole line, so rewording the
# explanation in the template does not break the split.
HOURS_DEFAULT_MARKER = "[DEFAULT — no trigger fired."
HOURS_EXPANDED_MARKER = "[EXPANDED — one or more triggers fired."

WINS_HEADING = "## 🏆 Last Week's Wins"
HEALTH_NOTE_MARKER = "> ⏰ **Start this week**:"
PACKS_MARKER = "> 📊 **[Month] packs**:"
UTILISATION_MARKER = "> 📉 **Utilisation**"


def extract_block(template_text):
    """Pull the fenced ```markdown template block out of BRIEF_TEMPLATE.md.

    The file has four other fenced blocks (the verify command, and the two
    failure-message examples under checks 10 and 11), so this matches the
    ```markdown fence specifically and takes the first one.
    """
    m = re.search(r"^```markdown\n(.*?)^```\s*$", template_text,
                  re.S | re.M)
    if not m:
        return None
    return m.group(1)


def strip_hours_form(block, keep):
    """Keep one Hours form, drop the other and both bracketed instruction lines.

    The template carries both shapes under one heading with a bracketed note
    introducing each. A written brief must contain exactly one: verify_brief.py
    check 8 counts the two basis labels and fails when both appear.
    """
    lines = block.split("\n")
    i_def = next((i for i, l in enumerate(lines)
                  if l.startswith(HOURS_DEFAULT_MARKER)), None)
    i_exp = next((i for i, l in enumerate(lines)
                  if l.startswith(HOURS_EXPANDED_MARKER)), None)
    if i_def is None or i_exp is None or i_exp < i_def:
        raise ValueError(
            "could not find both Hours form markers in the template block — "
            "check BRIEF_TEMPLATE.md still introduces them with "
            f"'{HOURS_DEFAULT_MARKER}' and '{HOURS_EXPANDED_MARKER}'"
        )
    # The expanded form runs from its marker to the section's closing rule.
    i_end = next((i for i in range(i_exp, len(lines))
                  if lines[i].strip() == "---"), len(lines))

    if keep == "default":
        # Everything between the default body and the section rule goes.
        kept = lines[:i_def] + lines[i_def + 1:i_exp] + lines[i_end:]
    else:
        kept = lines[:i_def] + lines[i_exp + 1:]
    # Collapse the blank-line run the removal leaves behind.
    out, blanks = [], 0
    for l in kept:
        if l.strip() == "":
            blanks += 1
            if blanks > 1:
                continue
        else:
            blanks = 0
        out.append(l)
    return "\n".join(out)


def strip_wins(block):
    """Remove the 🏆 section and the --- rule above it. Tue-Fri only.

    The template says the rule goes with the heading. Leaving it behind puts two
    consecutive rules in the file, which reads as a missing section.
    """
    lines = block.split("\n")
    i = next((i for i, l in enumerate(lines)
              if l.startswith(WINS_HEADING)), None)
    if i is None:
        return block
    # Walk back to the rule that opened the section.
    start = i
    for j in range(i - 1, -1, -1):
        if lines[j].strip() == "---":
            start = j
            break
        if lines[j].strip():
            break
    # Forward to the rule that closes it.
    end = next((j for j in range(i + 1, len(lines))
                if lines[j].strip() == "---"), len(lines))
    return "\n".join(lines[:start] + lines[end:])


def strip_blockquote(block, marker):
    """Drop one conditional blockquote and the blank line after it."""
    lines = block.split("\n")
    i = next((i for i, l in enumerate(lines) if l.startswith(marker)), None)
    if i is None:
        return block
    end = i + 1
    while end < len(lines) and lines[end].startswith(">"):
        end += 1
    while end < len(lines) and lines[end].strip() == "":
        end += 1
    return "\n".join(lines[:i] + lines[end:])


def stamp_clock(block, now=None):
    """Fill the three blanks that are a clock reading, not a judgement.

    Why this is here and not left to the run. On 17 August 2026 the brief
    stamped itself 9:24am in both the header and the footer, having been written
    at 9:08 and finished before 9:14. The time was invented, not read, because
    the template offered it as a [placeholder] like any other and a placeholder
    is filled from the model's sense of the moment. A stamp nobody can trust is
    worse than no stamp: the whole point of it is answering "is this brief
    today's, or is it Friday's still sitting there".

    The date has the same failure available to it, so it is stamped too. It has
    always come out right, which is luck rather than design.

    Timezone comes from %Z, so it prints AEDT over summer instead of asserting
    AEST all year. The rest of the workspace says AEST because most of it was
    written in winter.

    The stamp is the moment the scaffold is written, which is a few minutes
    before the run finishes filling it. That is a knowable few minutes early,
    not an unknowable amount wrong.
    """
    now = now or datetime.now().astimezone()
    tz = now.strftime("%Z")
    clock = f"{now.strftime('%I:%M%p').lstrip('0').lower()} {tz}"
    stamps = {
        "[Weekday D Month YYYY]": now.strftime("%A ") + str(now.day)
                                  + now.strftime(" %B %Y"),
        "[H:MMam/pm] AEST": clock,
        "[timestamp]": f"{now.day}{now.strftime(' %B %Y, ')}{clock}",
    }
    for placeholder, value in stamps.items():
        block = block.replace(placeholder, value)
    return block


def inventory(block):
    """Every placeholder the run has to fill, with its line number.

    A placeholder is a [bracketed] span that is not a markdown link and not a
    checkbox. This is what makes the scaffold usable without the template in
    context: the run gets the shape on disk and the fill-list in one 800-char
    return, instead of 28,064 characters of file.
    """
    out = []
    for n, line in enumerate(block.split("\n"), 1):
        for m in re.finditer(r"\[[^\]\n]*\]", line):
            span = m.group(0)
            after = line[m.end():m.end() + 1]
            if after == "(":
                continue                      # markdown link text
            if span in ("[x]", "[ ]", "[-]"):
                continue                      # checkbox
            out.append({"line": n, "placeholder": span})
    return out


def looks_filled(text):
    """Has this brief already been written? Used to refuse a blind overwrite.

    A scaffold is nearly all placeholders; a finished brief has none. So the
    test is a real one and not a guess. It exists because this script writes to
    the same path the finished brief lives at, and a mistimed second call would
    erase a completed morning's work.
    """
    if not text.strip():
        return False
    return len(inventory(text)) < 5


def build(hours, is_monday, health_note, packs, utilisation=False):
    if not TEMPLATE.exists():
        raise FileNotFoundError(f"template not found at {TEMPLATE}")
    block = extract_block(TEMPLATE.read_text(encoding="utf-8"))
    if block is None:
        raise ValueError(
            "no ```markdown block found in BRIEF_TEMPLATE.md — the template "
            "block is the thing this script exists to read, so this is a stop, "
            "not a warning"
        )
    block = strip_hours_form(block, hours)
    if not is_monday:
        block = strip_wins(block)
    if not health_note:
        block = strip_blockquote(block, HEALTH_NOTE_MARKER)
    if not packs:
        block = strip_blockquote(block, PACKS_MARKER)
    if not utilisation:
        block = strip_blockquote(block, UTILISATION_MARKER)
    block = stamp_clock(block)
    return block.rstrip() + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", choices=("default", "expanded"),
                    default="default",
                    help="which Hours form to keep (Step 1b-ii decides)")
    ap.add_argument("--health-note", action="store_true",
                    help="keep the ⏰ health-notes blockquote (Step 2f decides)")
    ap.add_argument("--packs", action="store_true",
                    help="keep the 📊 monthly-packs blockquote (Step 2g decides)")
    ap.add_argument("--utilisation", action="store_true",
                    help="keep the 📉 utilisation line (Step 1b-iii decides; "
                         "only when rolling billable %% is below floor)")
    ap.add_argument("--monday", action="store_true",
                    help="force the 🏆 Wins section in (default: real weekday)")
    ap.add_argument("--out", default=str(BRIEF))
    ap.add_argument("--stdout", action="store_true",
                    help="print the scaffold instead of writing it")
    ap.add_argument("--json", action="store_true",
                    help="print the placeholder inventory as JSON")
    ap.add_argument("--force", action="store_true",
                    help="overwrite a brief that already looks filled in")
    ap.add_argument("--verbose", action="store_true",
                    help="list every placeholder with its line number")
    a = ap.parse_args()

    is_monday = a.monday or date.today().weekday() == 0

    try:
        block = build(a.hours, is_monday, a.health_note, a.packs, a.utilisation)
    except (FileNotFoundError, ValueError) as e:
        print(f"FAIL: {e}")
        return 1

    inv = inventory(block)

    if a.json:
        print(json.dumps({"placeholders": len(inv),
                          "chars": len(block),
                          "hours_form": a.hours,
                          "monday": is_monday,
                          "items": inv}, indent=2, ensure_ascii=False))
        return 0

    if a.stdout:
        print(block, end="")
        return 0

    p = Path(a.out)
    if p.exists() and looks_filled(p.read_text(encoding="utf-8")) and not a.force:
        print(f"FAIL: {p.name} already looks written (fewer than 5 placeholders "
              "left). Refusing to overwrite a finished brief. Use --force if "
              "starting over is genuinely what you want.")
        return 1
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(block, encoding="utf-8")

    print(f"scaffold_brief.py — wrote {p.name}, {len(block)} chars, "
          f"{len(inv)} placeholders to fill")
    print(f"  Hours form: {a.hours} · "
          f"🏆 Wins: {'in' if is_monday else 'omitted, not Monday'} · "
          f"⏰ health note: {'in' if a.health_note else 'omitted'} · "
          f"📊 packs: {'in' if a.packs else 'omitted'} · "
          f"📉 utilisation: {'in' if a.utilisation else 'omitted'}")
    # Default output is deliberately terse. The full inventory is ~5,000 chars
    # of the same bracketed text that is now sitting in the file being edited,
    # so printing it every run would put a third copy of the template into the
    # conversation and undo most of the saving. --verbose is there for building
    # and debugging, not for the morning run.
    print("\nEvery [bracketed] span in that file is a blank to fill. Fill them "
          "in place and change nothing else: no heading, no link, no ordering.")
    print("The title date, the **Last updated** time and the footer's Generated "
          "stamp are already written from the system clock. Leave all three "
          "exactly as they are — do not retype them to the time you think it is.")
    print("Instruction lines in brackets (an [If none: ...] empty state, for "
          "example) are decisions, so they resolve to one of their options or "
          "come out entirely — they are never left in the written brief.")
    if a.verbose:
        print()
        for it in inv:
            print(f"  L{it['line']:>3}  {it['placeholder']}")
    print("\nThen run: python3 .claude/scripts/verify_brief.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
