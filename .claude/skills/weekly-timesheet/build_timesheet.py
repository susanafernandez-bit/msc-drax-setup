#!/usr/bin/env python3
"""
Build the two-tab weekly timesheet .xlsx (Summary + Detailed).

Usage:
    python3 build_timesheet.py payload.json /path/to/Timesheet_DDMmmYYYY-DDMmmYYYY.xlsx

The caller (the weekly-timesheet skill) is responsible for fetching the calendar,
categorising events, resolving overlaps, merging same-category blocks, and rounding.
This script only renders the workbook, so both tabs reconcile by construction:
the Detailed "Day total" is taken from the Summary day totals, NOT re-summed.

Caller rules to remember (see skill.md for full detail):
  - Rounding is to the NEAREST QUARTER HOUR: round(minutes / 15) * 0.25
    (15m=0.25, 30m=0.5, 45m=0.75, 60m=1.0, 1h45m=1.75).
  - Plain-titled meetings with attendees but no prefix/client keyword are
    Internal Meetings — do NOT drop them (standups, 1:1s, AMAs).

payload.json schema:
{
  "days": ["Mon","Tue","Wed","Thu","Fri"],              # order, weekdays only
  "date_hdr": {"Mon":"MON 20/07", ...},                  # column headers
  "day_full": {"Mon":"Monday 20/07", ...},               # Detailed tab day headers
  "categories": [                                         # row order; label as it appears
    {"key":"Admin","label":"Admin (2026)"},
    {"key":"Internal","label":"Internal Meetings (2026)"},
    {"key":"Training","label":"Training (2026)"},
    {"key":"ABC","label":"Client - Example A (2026)"},
    {"key":"DEF","label":"Client - Example B (2026)"}
  ],
  "sum_hours": {"Mon|TIC": 10.5, "Tue|Admin": 3.0, ...}, # merged-block hours per day|catkey
  "desc_map":  {"Tue|Admin": ["Email / Slack ...", ...], ...},   # detail lines per day|catkey
  "detail_rows": {                                       # resolved sequential timeline per day
    "Mon": [["05:30", 1.0, "C", "Example A", "Go Live Prod Set Up"], ...],
    ...
  }
}
Keys in sum_hours/desc_map are "Day|CategoryKey". Categories with no hours on a day are omitted.
"""
import json, sys
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side


def fmt(h):
    return "%.2f" % h


def build(payload, out_path):
    DAYS = payload["days"]
    DATEHDR = payload["date_hdr"]
    DAYFULL = payload["day_full"]
    CATS = payload["categories"]
    sum_hours = payload["sum_hours"]
    desc_map = payload["desc_map"]
    detail_rows = payload["detail_rows"]

    def sh(day, key):
        return float(sum_hours.get(f"{day}|{key}", 0.0))

    def dl(day, key):
        return desc_map.get(f"{day}|{key}", [])

    day_total = {d: sum(sh(d, c["key"]) for c in CATS) for d in DAYS}

    hdr_fill = PatternFill("solid", fgColor="1F3864")
    hdr_font = Font(color="FFFFFF", bold=True)
    tot_fill = PatternFill("solid", fgColor="D9E1F2")
    sub_fill = PatternFill("solid", fgColor="D9E1F2")
    bold = Font(bold=True)
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    center = Alignment(horizontal="center")
    wrap = Alignment(wrap_text=True, vertical="top")
    left_top = Alignment(horizontal="left", vertical="top")

    wb = Workbook()

    # ---------- Summary ----------
    ws = wb.active
    ws.title = "Summary"
    n = len(DAYS)
    # Columns are interleaved: each day's hours sit immediately left of that day's
    # detail cell, so a day can be copied out as one adjacent pair. SUM is last.
    hdr = ["Project/Assignment"]
    for d in DAYS:
        hdr += [DATEHDR[d], DATEHDR[d] + " — Detail"]
    hdr += ["SUM"]
    ws.append(hdr)
    for cell in ws[1]:
        cell.fill = hdr_fill; cell.font = hdr_font; cell.alignment = center; cell.border = border

    hour_cols = [2 + 2 * j for j in range(n)]        # 1-indexed sheet columns
    detail_cols = [3 + 2 * j for j in range(n)]
    sum_col = 2 + 2 * n
    last_col = sum_col

    for c in CATS:
        hours = [sh(d, c["key"]) for d in DAYS]
        row = [c["label"]]
        for d, h in zip(DAYS, hours):
            row += [fmt(h), "\n".join(dl(d, c["key"]))]
        row += [fmt(sum(hours))]
        ws.append(row)

    ws.append([])
    dt = [day_total[d] for d in DAYS]
    trow = ["DAILY TOTALS"]
    for x in dt:
        trow += [fmt(x), ""]
    trow += [fmt(sum(dt))]
    ws.append(trow)

    nrows = ws.max_row
    for r in range(2, nrows + 1):
        for ci in hour_cols + [sum_col]:
            cell = ws.cell(row=r, column=ci)
            cell.border = border; cell.alignment = center
        for ci in detail_cols:
            cell = ws.cell(row=r, column=ci); cell.alignment = wrap; cell.border = border
        ws.cell(row=r, column=1).border = border
    for ci in range(1, last_col + 1):
        c = ws.cell(row=nrows, column=ci); c.font = bold; c.fill = tot_fill
    ws.cell(row=1, column=1).alignment = Alignment(horizontal="left")
    for r in range(2, nrows + 1):
        ws.cell(row=r, column=1).alignment = left_top

    from openpyxl.utils import get_column_letter
    ws.column_dimensions["A"].width = 26
    for i in hour_cols + [sum_col]:
        ws.column_dimensions[get_column_letter(i)].width = 10
    for i in detail_cols:
        ws.column_dimensions[get_column_letter(i)].width = 48
    ws.freeze_panes = "B2"

    # ---------- Detailed ----------
    wd = wb.create_sheet("Detailed")
    for d in DAYS:
        wd.append([DAYFULL[d], "", "", "", ""]); r = wd.max_row
        wd.cell(row=r, column=1).font = Font(bold=True, size=12)
        for ci in range(1, 6):
            wd.cell(row=r, column=ci).fill = sub_fill
        wd.append(["Time", "Duration (h)", "Code", "Client", "Description"])
        for cell in wd[wd.max_row]:
            cell.font = bold; cell.border = border
        for row in detail_rows.get(d, []):
            tm, dur, code, client, desc = row
            wd.append([tm, round(float(dur), 2), code, client, desc])
            for ci in range(1, 6):
                wd.cell(row=wd.max_row, column=ci).border = border
        wd.append(["", "", "", "Day total:", "%s h" % fmt(day_total[d])])
        rr = wd.max_row
        wd.cell(row=rr, column=4).font = bold; wd.cell(row=rr, column=5).font = bold
        wd.append([])

    wd.append(["WEEKLY SUMMARY BY CATEGORY", "", "", "", ""]); r = wd.max_row
    wd.cell(row=r, column=1).font = Font(bold=True, size=12)
    for ci in range(1, 6):
        wd.cell(row=r, column=ci).fill = sub_fill
    wd.append(["Category", "Hours", "", "", ""])
    for cell in wd[wd.max_row][:2]:
        cell.font = bold
    grand = 0.0
    for c in CATS:
        h = sum(sh(d, c["key"]) for d in DAYS)
        grand += h
        wd.append([c["label"].replace(" (2026)", ""), fmt(h), "", "", ""])
    wd.append(["TOTAL", fmt(grand), "", "", ""])
    for cell in wd[wd.max_row][:2]:
        cell.font = bold

    wd.column_dimensions["A"].width = 14
    wd.column_dimensions["B"].width = 12
    wd.column_dimensions["C"].width = 8
    wd.column_dimensions["D"].width = 14
    wd.column_dimensions["E"].width = 70

    wb.save(out_path)
    return grand


if __name__ == "__main__":
    payload = json.load(open(sys.argv[1]))
    out = sys.argv[2]
    total = build(payload, out)
    print("saved %s (%.2f h)" % (out, total))
