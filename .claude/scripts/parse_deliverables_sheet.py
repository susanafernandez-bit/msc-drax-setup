#!/usr/bin/env python3
"""Turn the exported deliverables workbook into the sync snapshot.

The spreadsheet is private and its data tab is not the first tab, so the
CSV export carries only Definitions. The route that works (found
20 November 2026): the google-drive MCP's download_file_content with
exportMimeType xlsx returns the WHOLE workbook as base64; the response is
larger than the context window, so the harness saves it verbatim to a
tool-results file. This script takes that file (or any .xlsx), decodes
it, and writes the snapshot sync_deliverables_sheet.py reads.

Usage:
  python3 .claude/scripts/parse_deliverables_sheet.py <tool-results.txt | .xlsx> \
      [--sheet "ASSIST CUSTOMERS"] [--notes-out <file>]

Account matching is by salesforce_account_id from
hours_ledger_config.json (column A of the data tab). An account with no
SF id (a shared-subscription member, e.g. two airlines on one row) rides
the row of its cap_group member that has one, and if the cell carries a
per-account sub-block ("Account: <name> (CODE)") that block's own rating
wins.

Rating and note come from the LATEST monthly column with content
(headers like "October '26", columns AF onward). The rating is the
"Assist Health:" line's word (GREEN/AMBER/RED/YELLOW, bracket notes
kept); the note is the rating bracket, else the first Risks line, so
the banner carries a reason without inventing one.

Exit codes: 0 ok · 2 bad input
"""

import argparse
import base64
import datetime as dt
import json
import re
import sys
import tempfile
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent.parent
LEDGER_CFG = ROOT / ".claude" / "scripts" / "hours_ledger_config.json"
SNAPSHOT = ROOT / "Claude | Admin" / "deliverables_sheet_snapshot.json"

RATING_RE = re.compile(r"Assist Health:?\s*\(?([A-Za-z]+)\s*([—-]\s*[^)\n]+)?\)?")
SUBBLOCK_RE = re.compile(r"Account:.*\((%s)\)" % "[A-Z]{2,4}")
MONTH_HDR_RE = re.compile(r"^([A-Z][a-z]+)\s*'(\d{2})$")
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def load_workbook_any(path):
    """Accept a tool-results JSON (base64 .content) or a plain .xlsx."""
    raw = Path(path).read_bytes()
    if raw.lstrip().startswith(b"{"):
        content = json.loads(raw).get("content") or ""
        raw = base64.b64decode(content)
    f = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
    f.write(raw)
    f.close()
    return openpyxl.load_workbook(f.name, read_only=True, data_only=True)


def cap_group_leader(cfg, code):
    """The first cap_group member with a salesforce_account_id."""
    acct = next((a for a in cfg["accounts"] if a["code"] == code), {})
    g = acct.get("cap_group")
    if not g:
        return None
    for a in cfg["accounts"]:
        if a.get("cap_group") == g and a.get("salesforce_account_id"):
            return a["code"]
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("source", help="tool-results .txt (base64 JSON) or .xlsx path")
    ap.add_argument("--sheet", default="ASSIST CUSTOMERS")
    ap.add_argument("--notes-out", help="also write the full monthly cells here")
    a = ap.parse_args()

    cfg = json.loads(LEDGER_CFG.read_text(encoding="utf-8"))
    wb = load_workbook_any(a.source)
    if a.sheet not in wb.sheetnames:
        print(f"🔴 sheet '{a.sheet}' not in workbook; have: {wb.sheetnames[:8]}...")
        return 2
    ws = wb[a.sheet]

    # header row + rows keyed by SF id
    header, rows_by_id = None, {}
    for row in ws.iter_rows(values_only=True):
        if header is None:
            if row and row[0] and "SFDC" in str(row[0]):
                header = list(row)
            continue
        if row and row[0]:
            # Salesforce IDs come in 15- and 18-char forms (the 18th is a
            # checksum); the sheet and the ledger config can differ, so key
            # on the 15-char prefix.
            rows_by_id[str(row[0]).strip()[:15]] = list(row)
    if header is None:
        print("🔴 no SFDC ID header row found")
        return 2

    # monthly columns: headers like "October '26"
    monthly = {j: f"{m.group(1)} 20{m.group(2)}"
               for j, h in enumerate(header)
               for m in [MONTH_HDR_RE.match(str(h or "").strip())] if m}

    codes = [x["code"] for x in cfg["accounts"] if x.get("active")]
    sfid = {x["code"]: (x.get("salesforce_account_id") or "").strip()[:15]
            for x in cfg["accounts"]}

    health, notes_dump = {}, []
    for code in codes:
        row = rows_by_id.get(sfid[code])
        via = ""
        if row is None:
            leader = cap_group_leader(cfg, code)
            if leader and rows_by_id.get(sfid[leader]):
                row = rows_by_id[sfid[leader]]
                via = f" (rides the {leader} row)"
            else:
                print(f"⚠️  {code}: no row in the sheet, skipped")
                continue
        # latest monthly column with content
        latest = None
        for j in sorted(monthly):
            if j < len(row) and row[j] not in (None, ""):
                latest = j
        if latest is None:
            print(f"⚠️  {code}: no monthly cell with content, skipped")
            continue
        month = monthly[latest]
        text = str(row[latest] or "")
        chunk = text
        # per-account sub-block ("Account: <name> (CODE)") wins when present
        for part in re.split(r"\n\s*-{5,}\s*\n", text):
            m = re.search(r"Account:.*\((%s)\)" % code, part)
            if m:
                chunk = part
                break
        rm = RATING_RE.search(chunk)
        if not rm:
            print(f"⚠️  {code}: no Assist Health line in the {month} cell, skipped")
            continue
        rating = rm.group(1).title()
        if rating == "Yellow":
            rating = "Amber"
        note = (rm.group(2) or "").strip().lstrip("—- ").strip()
        if not note:
            risks = re.search(r"Risks:\s*\n\s*[-*]?\s*(.+)", chunk)
            note = risks.group(1).strip() if risks else ""
        # Zendesk team (AE O=15, CSM/Success P=16, TAM Q=17) and customer
        # contacts (S=19), straight off the row.
        team_bits = []
        for label, col in (("AE", 15), ("CSM", 16), ("TAM", 17)):
            v = str(row[col - 1]).strip() if len(row) >= col and row[col - 1] else ""
            if v and v.lower() not in ("n/a", "na", "-"):
                team_bits.append(f"{label} {v}")
        contacts_raw = str(row[18]).strip() if len(row) >= 19 and row[18] else ""
        contacts = " · ".join(p.strip(" ,;") for p in re.split(r"[;\n]", contacts_raw) if p.strip(" ,;"))
        if via:
            # A shared-row member inherits the Zendesk team (same people) but
            # NOT the row's customer contacts: those belong to the row's named
            # account, not to the co-member.
            contacts = ""
        health[code] = {"rating": rating, "note": note, "month": month}
        if team_bits:
            health[code]["team"] = " · ".join(team_bits)
        if contacts:
            health[code]["contacts"] = contacts
        print(f"✅ {code}{via}: {rating} ({month})" + (f" · {note}" if note else ""))
        notes_dump.append((code, month, chunk.strip()))

    snap = {
        "as_at": dt.date.today().isoformat(),
        "source": f"deliverables spreadsheet ({a.sheet} tab) exported as xlsx "
                  "via google-drive MCP",
        "health": health,
    }
    SNAPSHOT.write_text(json.dumps(snap, indent=2, ensure_ascii=False),
                        encoding="utf-8")
    print(f"\nsnapshot written: {SNAPSHOT} · {len(health)} account(s)")

    if a.notes_out:
        p = Path(a.notes_out)
        body = [f"# Monthly health-note cells — pulled {snap['as_at']}\n"]
        for code, month, chunk in notes_dump:
            body += [f"\n## {code} — {month}\n", "```\n" + chunk + "\n```\n"]
        p.write_text("".join(body), encoding="utf-8")
        print(f"notes written: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
