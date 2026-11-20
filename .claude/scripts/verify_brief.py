#!/usr/bin/env python3
"""
verify_brief.py — mechanical self-checks for DAILY_BRIEF.md.

Replaces checks 1-9 of BRIEF_TEMPLATE.md's "Self-check before finishing" list.
Those nine are greps and counts, so a script does them in under a second and
never miscounts. Checks 10 (named-owner test) and 11 (radar column check) are
NOT here on purpose: the template says both need reading meaning rather than
matching strings, so they stay with the model.

Usage:
    python3 .claude/scripts/verify_brief.py
    python3 .claude/scripts/verify_brief.py --brief path/to/DAILY_BRIEF.md
    python3 .claude/scripts/verify_brief.py --json

Exit code 0 = all mechanical checks pass. 1 = at least one FAIL.
Built 7 August 2026, moving the mechanical half of the self-check out of the
model's reasoning after the run hit 39 min against a 40 min watchdog.
"""

import argparse
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BRIEF = REPO / "Claude | Admin" / "DAILY_BRIEF.md"

# Check 1. The ten headings, exact strings, in this order. Meetings and Wins
# carry a variable tail, so they are matched on prefix.
HEADINGS = [
    ("## 📧 Email", "exact"),
    ("## ⏱️ Calendar Hours (your time)", "exact"),
    ("## 📅 Today's Meetings", "prefix"),
    ("## 📊 Client Activity Channels", "exact"),
    ("## 📡 Product Update Radar", "exact"),
    ("## 🔄 Profile Updates Suggested", "exact"),
    ("## 📢 Internal Channels (FYI, 24h)", "exact"),
    ("## 🏆 Last Week's Wins", "prefix"),   # Mondays only
    ("## 📋 Next Actions", "exact"),
    ("## 🎯 Top Priorities Today", "exact"),
]

# Check 5. The .md names allowed to appear backticked (footer, no link by
# design). Anything else backticked is a link that should have been pasted.
# slack-channels.md is backticked in BRIEF_TEMPLATE.md's own footer, so it is
# legitimate — verified against the template on 7 August 2026 rather than
# assumed. email_age.py used to be on this list via the email note; that note
# was removed from the output the same day. TASK_OVERRIDES.md came off on
# 8 August 2026: phase 3 retired the task-list rebuild, so the footer no longer
# names it and a brief that mentions it is now a fault worth failing on.
ALLOWED_BACKTICKED = {
    "client-interests.md",
    "slack-channels.md",
}

# Check 4. Expected column counts per table.
TABLE_COLS = {
    "Client Activity Channels": 5,
    "Next Actions": 3,
    "Today's Meetings": 4,
}


class Result:
    def __init__(self):
        self.rows = []
        self.failed = 0

    def add(self, num, name, ok, detail="", warn=False):
        state = "PASS" if ok else ("WARN" if warn else "FAIL")
        if not ok and not warn:
            self.failed += 1
        self.rows.append(
            {"check": num, "name": name, "state": state, "detail": detail}
        )


def split_sections(text):
    """Map heading line -> body text, for per-section checks."""
    out, cur, buf = {}, None, []
    for line in text.split("\n"):
        if line.startswith("## "):
            if cur is not None:
                out[cur] = "\n".join(buf)
            cur, buf = line.strip(), []
        else:
            buf.append(line)
    if cur is not None:
        out[cur] = "\n".join(buf)
    return out


def weekday_count(year, month, upto_day=None):
    """Mon-Fri days in a month, optionally only up to and including a day."""
    d = date(year, month, 1)
    last = upto_day or (
        (date(year + (month == 12), (month % 12) + 1, 1) - timedelta(days=1)).day
    )
    n = 0
    while d.day <= last and d.month == month:
        if d.weekday() < 5:
            n += 1
        try:
            d += timedelta(days=1)
        except OverflowError:
            break
        if d.month != month:
            break
    return n


def check(text, is_monday, r):
    lines = text.split("\n")
    heads = [l.strip() for l in lines if l.startswith("## ")]
    sections = split_sections(text)

    # --- Check 1: ten headings, exact strings, in order -------------------
    missing, found_order = [], []
    for label, mode in HEADINGS:
        hit = next(
            (h for h in heads if (h == label if mode == "exact" else h.startswith(label))),
            None,
        )
        if hit:
            found_order.append((heads.index(hit), label))
        else:
            # 🏆 Wins is permitted absent Tue-Fri.
            if label.startswith("## 🏆") and not is_monday:
                continue
            missing.append(label)
    ordered = [lbl for _, lbl in sorted(found_order)]
    expected_present = [
        lbl for lbl, _ in HEADINGS
        if lbl in ordered
    ]
    if missing:
        r.add(1, "Ten headings present", False, f"missing: {', '.join(missing)}")
    elif ordered != expected_present:
        r.add(1, "Ten headings present", False,
              f"out of order: got {ordered}")
    else:
        note = "10/10" if is_monday else "9/9 (🏆 omitted, not Monday)"
        r.add(1, "Ten headings present, in order", True, note)

    # --- Check 2: Hours is in one of its two valid forms ------------------
    hours_body = sections.get("## ⏱️ Calendar Hours (your time)")
    if hours_body is None:
        r.add(2, "Hours block valid", False, "## ⏱️ Calendar Hours (your time) heading absent")
    else:
        nums = re.findall(r"(\d+(?:\.\d+)?)\s*h\b", hours_body)
        if not nums:
            r.add(2, "Hours block valid", False, "no hour figures found in body")
        else:
            # Elapsed + remaining must equal the month's weekday total, when
            # the expanded form states both. Only checked when both appear.
            m_el = re.search(r"(\d+(?:\.\d+)?)\s*(?:weekdays?|working days?)\s*(?:elapsed|so far)", hours_body, re.I)
            m_rem = re.search(r"(\d+(?:\.\d+)?)\s*(?:weekdays?|working days?)\s*remaining", hours_body, re.I)
            if m_el and m_rem:
                today = date.today()
                total = weekday_count(today.year, today.month)
                got = float(m_el.group(1)) + float(m_rem.group(1))
                if abs(got - total) > 0.51:
                    r.add(2, "Hours block valid", False,
                          f"elapsed+remaining={got:g} but month has {total} weekdays")
                else:
                    r.add(2, "Hours block valid", True,
                          f"weekday arithmetic checks ({got:g}={total})")
            else:
                r.add(2, "Hours block valid", True,
                      f"{len(nums)} figures, one-line form (no elapsed/remaining pair to verify)")

        # Check the "(through X)" weekday label in the one-line form
        m_through = re.search(r"\(through\s+(\w+)\)", hours_body, re.I)
        if m_through:
            stated_day = m_through.group(1)
            yesterday = date.today() - timedelta(days=1)
            actual_abbrev = yesterday.strftime("%a")  # Mon, Tue, Wed, etc.
            if stated_day.lower().startswith(actual_abbrev.lower()[:3]):
                r.add(2, "(through X) weekday correct", True,
                      f"stated={stated_day}, actual={actual_abbrev}")
            else:
                r.add(2, "(through X) weekday correct", False,
                      f"stated={stated_day}, actual yesterday={actual_abbrev} ({yesterday.strftime('%A %d %B')})")

    # --- Check 3: empty states written, not skipped -----------------------
    # A section is only required to carry its empty-state line when it has no
    # content. "Content" means a real data row: a table row that is neither the
    # header nor the separator, or a bulleted line. Checking for a bare "|" or
    # "→" reads the header row as content and passes an empty section.
    def has_data_row(body):
        for ln in body.split("\n"):
            s = ln.strip()
            if s.startswith("|") and s.endswith("|"):
                inner = s.strip("|")
                if set(inner) <= set("-: "):
                    continue                      # separator
                cells = [c.strip() for c in inner.split("|")]
                # A header row is all short label-ish cells; a data row carries
                # either a long cell or a status glyph.
                if any(len(c) > 40 for c in cells) or any(
                    g in s for g in ("✅", "⚠️", "🔇", "🚨", "🟢", "🟠", "🔴", "⏸️", "⏳")
                ):
                    return True
            elif s.startswith(("- ", "* ", "**")) and len(s) > 12:
                return True
        return False

    empties = {}
    email_b = sections.get("## 📧 Email", "")
    empties["urgent email"] = has_data_row(email_b) or "0 urgent" in email_b
    prof_b = sections.get("## 🔄 Profile Updates Suggested", "")
    empties["profiles"] = has_data_row(prof_b) or "All profiles current" in prof_b
    na_b = sections.get("## 📋 Next Actions", "")
    empties["next actions"] = has_data_row(na_b) or "Nothing pressing" in na_b
    ic_b = sections.get("## 📢 Internal Channels (FYI, 24h)", "")
    empties["internal channels"] = has_data_row(ic_b) or "quiet" in ic_b.lower()

    bad = [k for k, v in empties.items() if not v]
    r.add(3, "Empty states written", not bad,
          "every section carries a data row or its empty-state line" if not bad
          else f"blank with no empty-state line: {', '.join(bad)}")

    # --- Check 4: table columns intact ------------------------------------
    col_problems = []
    for head, body in sections.items():
        for name, want in TABLE_COLS.items():
            if name not in head:
                continue
            for ln in body.split("\n"):
                s = ln.strip()
                if not (s.startswith("|") and s.endswith("|")):
                    continue
                if set(s.replace("|", "").strip()) <= set("-: "):
                    continue  # separator row
                # Escaped pipes (\|) are legitimate inside cells, e.g. a
                # meeting titled "C \| TAM x Assist Sync". Mask them first,
                # or the count reads high and a valid row looks broken.
                masked = s.replace(r"\|", "\x00")
                cells = [c for c in masked.strip("|").split("|")]
                if len(cells) != want:
                    col_problems.append(f"{name}: {len(cells)} cols (want {want}) → {s[:60]}")
    r.add(4, "Table columns intact", not col_problems,
          "all tables match expected column counts" if not col_problems
          else "; ".join(col_problems[:4]))

    # --- Check 5: zero backticked .md paths where a link belongs ----------
    hits = []
    for m in re.finditer(r"`([^`\n]*?\.md)`", text):
        name = m.group(1).split("/")[-1].strip()
        if name not in ALLOWED_BACKTICKED:
            hits.append(m.group(1))
    r.add(5, "No backticked .md where a link belongs", not hits,
          "clean" if not hits else f"{len(hits)} hit(s): {', '.join(hits[:5])}")

    # --- Check 6: no _LATEST.md detail duplicated inline ------------------
    # The template allows one paragraph per ⚠️ client and no others. The ⚠️ sits
    # in the client's TABLE ROW, not in the paragraph, so the check is: which
    # clients are ⚠️, and does any paragraph lead with a client not in that set.
    ca = sections.get("## 📊 Client Activity Channels", "")
    warn_codes = set()
    for ln in ca.split("\n"):
        s = ln.strip()
        if s.startswith("|") and "⚠️" in s:
            for code in re.findall(r"\(([A-Z]{2,4})\)", s):
                warn_codes.add(code)
    stray = []
    for ln in ca.split("\n"):
        s = ln.strip()
        if s.startswith("|") or s.startswith("#") or len(s) < 120:
            continue
        m = re.match(r"\*\*([A-Z]{2,4})\*\*", s)
        if m and m.group(1) not in warn_codes:
            stray.append(m.group(1))
    r.add(6, "No _LATEST detail duplicated inline", not stray,
          f"paragraphs match the ⚠️ clients ({', '.join(sorted(warn_codes)) or 'none'})"
          if not stray
          else f"paragraph(s) for non-⚠️ client(s): {', '.join(stray)}")

    # --- Check 7: staleness dates read from footers, not inferred ---------
    prof = sections.get("## 🔄 Profile Updates Suggested", "")
    has_date = bool(re.search(r"\d{1,2}\s+\w+|\d{4}-\d{2}-\d{2}|date not recorded", prof))
    r.add(7, "Profile staleness dates present", has_date or "✅" in prof,
          "dates or explicit 'date not recorded'" if (has_date or "✅" in prof)
          else "no parseable date and no 'date not recorded in profile'")

    # --- Check 8: hours basis label present, in whichever form -----------
    # The ⚠️ "Not the client-facing number" footnote was removed from the OUTPUT
    # on 7 August 2026 at Lexie's ask: she knows what the figure represents, so
    # a paragraph of derivation under a four-row table was daily noise. The rule
    # it carried now lives in SKILL.md Step 1b-ii, where it is enforced instead
    # of printed. This check therefore only requires the SHORT basis label, and
    # it now FAILS on the footnote being present, so the paragraph cannot creep
    # back in one run at a time.
    one_line = text.count("Lexie's time only, to")
    expanded_head = text.count("Lexie's time, to")
    footnote = text.count("Not the client-facing number")
    if footnote:
        r.add(8, "Hours basis label present", False,
              "the ⚠️ 'Not the client-facing number' footnote is back in the brief — "
              "it was removed 7 Aug 2026; the rule lives in SKILL.md Step 1b-ii, not the output")
    elif one_line == 1 and expanded_head == 0:
        r.add(8, "Hours basis label present", True, "one-line form ✓")
    elif expanded_head >= 1:
        r.add(8, "Hours basis label present", True, "expanded form, column heading ✓")
    else:
        r.add(8, "Hours basis label present", False,
              f"neither form matched (one-line={one_line}, expanded={expanded_head}) — "
              "the short basis label is required in both shapes")

    # --- Check 8b: every cap-watch client carries its MTD figure ----------
    # Added 10 Aug 2026. The one-line form had been printing colours with no
    # numbers, so Lexie could see whether an account was a problem but not where
    # she was up to — the question she actually reads this line for. The figures
    # are already in hand (the colours are derived from them), so a missing one
    # is a formatting regression, never a data problem. Accepts "3.5/28",
    # "nil/28" (no time booked yet) and "?/28" (unreadable, flagged on the
    # health line). See BRIEF_TEMPLATE.md and SKILL.md Step 1b-ii.
    if hours_body is not None and "Lexie's time only, to" in text:
        cap = hours_body.split("Cap watch", 1)[-1]
        # Account codes are read from the ledger config (the same source as
        # check 8c) so a new or retired account needs no edit here; the
        # original hard-coded list was the portfolio of the consultant this
        # template was built from. A cap_group renders as its combined row
        # label (e.g. QAN+JET); the word-boundary match still finds each
        # member code inside that label with its /28 figure. An unreadable
        # config skips the check rather than failing it: like 8c, this is a
        # presentation guard, not an infrastructure one.
        # Non-capturing group is load-bearing: with a capture group, findall
        # returns only the group (the bare code) and throws away the figure this
        # check exists to read, so every client looked as if it had no figure.
        try:
            with open(REPO / ".claude" / "scripts" / "hours_ledger_config.json",
                      encoding="utf-8") as fh:
                cap_codes = [a["code"] for a in json.load(fh)["accounts"]
                             if a.get("active") and a.get("kind") != "eac"]
        except Exception:
            cap_codes = []
        if cap_codes:
            pattern = r"\b(?:" + "|".join(re.escape(c) for c in cap_codes) + r")\b\s*[^·\n]*"
            codes = re.findall(pattern, cap)
            missing = [seg.split()[0] for seg in codes
                       if not re.search(r"(?:\d+(?:\.\d+)?|nil|\?)\s*/\s*28", seg)]
            if not codes:
                r.add("8b", "Cap watch MTD figures", False,
                      "no client codes found after 'Cap watch'")
            elif missing:
                r.add("8b", "Cap watch MTD figures", False,
                      "colour but no X.X/28 figure for: " + ", ".join(missing) +
                      " — the figure is required for every client, not just the "
                      "flagged ones (added 10 Aug 2026 at Lexie's ask)")
            else:
                r.add("8b", "Cap watch MTD figures", True,
                      f"{len(codes)} clients, all carry /28 ✓")

    # --- Check 8c: no EAC engagement in the cap watch ----------------------
    # Added 17 Aug 2026 with the EAC prefix wiring. An Expert Access engagement
    # is billable time with NO 28-hour cap: the entitlement is 2 or 2.5 hours
    # for the lifetime of the engagement, so any `TNG X.X/28` is meaningless
    # whatever the figure, and `nil/28` or `?/28` would read as a real account
    # sitting at zero. Check 8b cannot catch this, because its code list is
    # hard-coded to the Assist Core accounts. Codes are read from the ledger
    # config so a second engagement needs no edit here, and a missing or
    # unreadable config skips the check rather than failing it: this is a
    # presentation guard, not an infrastructure one.
    #
    # This runs on BOTH shapes of the Hours section, unlike 8b above, which is
    # gated on the one-line marker because its /28 regex only makes sense there.
    # The table form is where an EAC row is most likely to appear, since a fifth
    # row costs nothing to add, so gating this the same way as 8b would leave
    # the riskier shape unchecked. Where the section carries no "Cap watch"
    # string at all, the split below returns the whole Hours body, which is the
    # intended scan area: an EAC code has no business anywhere in a cap table.
    if hours_body is not None:
        eac_codes = []
        try:
            with open(REPO / ".claude" / "scripts" / "hours_ledger_config.json",
                      encoding="utf-8") as fh:
                eac_codes = [a["code"] for a in json.load(fh)["accounts"]
                             if a.get("kind") == "eac"]
        except Exception:
            eac_codes = []
        if eac_codes:
            cap = hours_body.split("Cap watch", 1)[-1]
            found = [c for c in eac_codes
                     if re.search(r"\b%s\b" % re.escape(c), cap)]
            if found:
                r.add("8c", "No EAC engagement in cap watch", False,
                      ", ".join(found) + " appears in the cap watch. An Expert "
                      "Access engagement has no 28-hour cap, so no /28 figure "
                      "is meaningful. Report it on its own line under the "
                      "tally instead")
            else:
                r.add("8c", "No EAC engagement in cap watch", True,
                      "%d EAC engagement(s) correctly absent ✓" % len(eac_codes))

    # --- Check 9: email ages business-day banded --------------------------
    # Count the AGE ROWS, not the 🚨 glyph. An age row is any Email-table row
    # whose first cell carries an age band glyph (🟢/🟡/🔴), which is what the
    # brief actually writes; the 🚨 lives in the section heading or prose. The
    # earlier version counted 🚨 rows, found none, and passed a brief whose
    # ages had been banded by hand — the exact fault the check exists to catch.
    #
    # The amber glyph is 🟡, which is what email_age.py returns. Until 8 August
    # 2026 this list held 🟠 instead, so a brief whose urgent items were ALL
    # amber matched no age row and passed as "no age rows in the Email table" —
    # the same blind pass, one glyph further along. Found on the 8 August timed
    # re-run, where both urgent items had aged into 🟡 overnight. 🟠 is kept in
    # the list because it costs nothing and a hand-typed near-miss should still
    # be counted as an age row rather than skipped.
    email_body = sections.get("## 📧 Email", "")
    if re.search(r"(✅\s*)?0 urgent", email_body):
        r.add(9, "Email ages business-day banded", True, "skipped, 0 urgent")
    else:
        age_rows = []
        for ln in email_body.split("\n"):
            s = ln.strip()
            if not (s.startswith("|") and s.endswith("|")):
                continue
            inner = s.strip("|")
            if set(inner) <= set("-: "):
                continue
            first = inner.split("|")[0]
            if any(g in first for g in ("🟢", "🟡", "🟠", "🔴", "🚨")):
                age_rows.append(s)
        banded = len(re.findall(r"business days \(", email_body))
        cal = len(re.findall(r"calendar\)", email_body))
        if not age_rows:
            r.add(9, "Email ages business-day banded", True,
                  "no age rows in the Email table")
        elif banded == 0:
            r.add(9, "Email ages business-day banded", False,
                  f"{len(age_rows)} age row(s) but 0 'business days (' matches — "
                  "ages were banded by hand, run email_age.py")
        elif banded < len(age_rows) or cal < banded:
            r.add(9, "Email ages business-day banded", False,
                  f"{len(age_rows)} age rows but {banded} banded / {cal} carry 'calendar)'")
        else:
            r.add(9, "Email ages business-day banded", True,
                  f"{banded} banded age(s) across {len(age_rows)} row(s), all carry the calendar figure")

    # --- Check 12: no unfilled [placeholder] left in the brief -------------
    # Added 11 August 2026 with scaffold_brief.py, and it exists BECAUSE of it.
    # The scaffold writes the empty shape to DAILY_BRIEF.md so the template does
    # not have to be held in context, which introduces one new failure mode the
    # old way did not have: a run that stops part-way now leaves a file that
    # looks like a brief and is full of brackets, where before it would have
    # left no file at all. A half-filled brief is worse than a missing one,
    # because it reads as done.
    #
    # A placeholder is a [bracketed] span that is not a markdown link and not a
    # checkbox. The finished brief of 11 August contained exactly two bracket
    # spans, `[x]` and `[-]` in the tick-at-source line, so the exclusions are
    # measured against a real brief rather than guessed. Same definition as
    # scaffold_brief.py's inventory(), deliberately: one of them draws the
    # blanks and the other refuses to pass a blank that is still there.
    stray_ph = []
    for n, line in enumerate(text.split("\n"), 1):
        for m in re.finditer(r"\[[^\]\n]*\]", line):
            span = m.group(0)
            if line[m.end():m.end() + 1] == "(":
                continue                      # markdown link text
            if span in ("[x]", "[ ]", "[-]"):
                continue                      # checkbox
            stray_ph.append(f"L{n} {span[:48]}")
    if stray_ph:
        r.add(12, "No unfilled placeholders", False,
              f"{len(stray_ph)} left: " + " · ".join(stray_ph[:5]) +
              (" …" if len(stray_ph) > 5 else "") +
              " — the scaffold was not filled in. An instruction line in "
              "brackets resolves to one of its options or comes out entirely; "
              "it is never left in the output")
    else:
        r.add(12, "No unfilled placeholders", True,
              "every bracket in the file is a link or a checkbox ✓")

    # --- Check 13: no `Hold:` row in Next Actions or Top Priorities ---------
    # Added 19 August 2026, and it exists because the `Hold:` rule was written
    # as prose in daily-brief/SKILL.md and nothing tested it. A parked row that
    # reaches Next Actions produces a brief that looks completely normal, which
    # is the same failure family as the truncated Slack reads and the radar's
    # created_at window: exit 0, clean output, wrong content. Prose that only
    # the model enforces is one skipped paragraph away from not existing.
    #
    # `Hold:` means parked and nobody's action today, so it is excluded from
    # both sections outright. The match needs the colon: "on hold" in a status
    # line is ordinary prose and must not fail, while `**Hold: ...**` is the
    # prefix. Scoped to these two sections deliberately — a hold is allowed to
    # be *named* elsewhere in the brief, and in one case has to be, since a
    # hold whose review date has passed is raised as a decision to make.
    HOLD_PREFIX = re.compile(r"(?:\*\*|\||^|\s)Hold\s*:", re.I)
    hold_hits = []
    for head in ("## 📋 Next Actions", "## 🎯 Top Priorities Today"):
        body = sections.get(head, "")
        for n, line in enumerate(body.split("\n"), 1):
            if HOLD_PREFIX.search(line):
                hold_hits.append(f"{head.split(' ', 1)[1]} → {line.strip()[:70]}")
    if hold_hits:
        r.add(13, "No parked rows in the action sections", False,
              f"{len(hold_hits)} `Hold:` row(s) present: " +
              " · ".join(hold_hits[:3]) +
              (" …" if len(hold_hits) > 3 else "") +
              " — a hold is parked and is nobody's action today, so it belongs "
              "in neither section. Where its review date has passed, the row to "
              "write is the decision, not the work")
    else:
        r.add(13, "No parked rows in the action sections", True,
              "no `Hold:` rows in Next Actions or Top Priorities ✓")

    # --- Check 14: no padding ----------------------------------------------
    # Added 19 August 2026 at Lexie's ask, after she read the brief and said it
    # "does have a lot of unnecessary words and phrases". Three faults, one
    # check, because all three are the same fault: text on the page that carries
    # no fact she does not already have.
    #
    #   (a) Standing documentation. Nine lines were printing inside the fenced
    #       template block every day, unconditionally — the email link's
    #       explanation of itself, the radar's two build notes, the profile
    #       section's two, tick-at-source, the EAC rationale, "one task per
    #       area", "different question from Next Actions", the footer source
    #       list. Each fails the noise test in BRIEF_TEMPLATE.md. This half of
    #       the check is modelled on check 8, which fails on the return of the
    #       hours footnote: a trim with nothing holding it comes back one run at
    #       a time, and each individual restoration looks reasonable.
    #   (b) Padded openers. A clause before the subject. The 19 August brief
    #       opened with "The thing that needs to land before the day gets away
    #       is Jaz Salazar's People Systems email", which is nine words before
    #       the noun.
    #   (c) Sentence caps on the two prose blocks that have a stable prefix.
    #       The One-line is three sentences and each Watch bullet one
    #       (bulleted since 6 November 2026; the pre-bullet single line
    #       ran to five).
    #
    # A correction note is banned outright and lives in (b): "(corrected 19
    # August 2026)" appeared three times in one brief, all three about the same
    # fact. The audit trail belongs in the profile, not in tomorrow's brief.
    REMOVED_STANDING = {
        "This link is the ONLY place": "the email link's self-explanation",
        "Every row is email-sourced": "the radar source-tag note",
        "The `(HC)` tag was dropped": "the radar (HC) history note",
        "No account is named in a row": "check 11's rule, printed as output",
        "never edits profiles automatically": "the profile-section disclaimer",
        "announcements row is ONE row": "the announcements build rationale",
        "Tick at the source": "the tick-at-source how-to",
        "EAC row is present only while": "the EAC row rationale",
        "One task per area": "the Next Actions scope note",
        "Different question from Next Actions": "the Top Priorities scope note",
        "Compiled by Drax. Sources:": "the footer source list",
    }
    back = [why for frag, why in REMOVED_STANDING.items() if frag in text]

    # Deliberately tight. Every phrase here is padding in effectively every
    # sentence it can appear in, because a false failure costs a run more than
    # a missed one: on 6 August a run had to talk itself out of a wrong verdict
    # from this same script. "What needs to" and "it is worth" were considered
    # and left out — both have honest uses ("confirm what needs migrating").
    BANNED_OPENERS = (
        "the thing that", "the unusual item is", "worth flagging",
        "worth noting", "the reason is that", "which is exactly why",
        "bear in mind", "as a reminder", "(corrected",
    )
    padded = []
    for n, line in enumerate(text.split("\n"), 1):
        low = line.lower()
        for phrase in BANNED_OPENERS:
            if phrase in low:
                padded.append(f"L{n} “{phrase}”")
                break

    def sentences(s):
        # Strip the abbreviations that carry a full stop, then split on a stop
        # followed by whitespace or end. A decimal ("27.6h") is safe because its
        # stop is followed by a digit, and a link path is safe for the same
        # reason, but "e.g." and "i.e." are not.
        s = re.sub(r"\b(?:e\.g|i\.e|etc|vs|approx|no)\.", "", s, flags=re.I)
        s = re.sub(r"\[[^\]]*\]\([^)]*\)", "LINK", s)
        return [x for x in re.split(r"[.!?](?:\s|$)", s.strip()) if x.strip()]

    long_blocks = []
    lines = text.split("\n")
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith("**One-line**:"):
            n_sent = len(sentences(s.split(":", 1)[1]))
            if n_sent > 3:
                long_blocks.append(f"One-line {n_sent} sentences (max 3)")
        elif s.startswith("👀 **Watch, not yours**"):
            # Bulleted since 6 November 2026: the header line ends after the
            # bold label and each following "- " bullet is one watch item,
            # capped at one sentence each. Content on the header line itself
            # is the pre-6-Nov single-line format, and it fails the cap.
            parts = []
            if ":" in s and s.split(":", 1)[1].strip():
                parts.append(s.split(":", 1)[1])
            for b in lines[i + 1:]:
                bs = b.strip()
                if not bs.startswith("- "):
                    break
                parts.append(bs[2:])
            for p in parts:
                n_sent = len(sentences(p))
                if n_sent > 1:
                    long_blocks.append(f"Watch item {n_sent} sentences (max 1)")

    problems = []
    if back:
        problems.append("standing text is back: " + "; ".join(back))
    if padded:
        problems.append("padded phrasing: " + " · ".join(padded[:4]) +
                        (" …" if len(padded) > 4 else ""))
    if long_blocks:
        problems.append("; ".join(long_blocks))
    if problems:
        r.add(14, "No padding", False, " | ".join(problems) +
              " — see .claude/PROSE_RULES.md for the rules and "
              "BRIEF_TEMPLATE.md for the sentence caps. Lead with the "
              "subject, state a fact once, and keep documentation out of the "
              "output")
    else:
        r.add(14, "No padding", True,
              "no removed standing text, no banned openers, prose blocks "
              "within their sentence caps ✓")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--brief", default=str(BRIEF))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    p = Path(a.brief)
    if not p.exists():
        print(f"FAIL: brief not found at {p}")
        return 1
    text = p.read_text(encoding="utf-8")

    r = Result()
    check(text, date.today().weekday() == 0, r)

    if a.json:
        print(json.dumps({"failed": r.failed, "checks": r.rows}, indent=2))
    else:
        print(f"verify_brief.py — {p.name}, checks 1-9 + 12-14 (10 and 11 stay with the model)\n")
        for row in r.rows:
            icon = {"PASS": "✅", "WARN": "⚠️ ", "FAIL": "❌"}[row["state"]]
            print(f"{icon} {str(row['check']):>2}. {row['name']}")
            if row["detail"]:
                print(f"       {row['detail']}")
        print()
        if r.failed:
            print(f"❌ {r.failed} mechanical check(s) FAILED — fix and re-run before finishing.")
        else:
            print("✅ All mechanical checks pass (1-9, 8b, 8c, 12-14). Still to do by hand: "
                  "check 10 (named-owner test) and check 11 (radar column check).")
    return 1 if r.failed else 0


if __name__ == "__main__":
    sys.exit(main())
