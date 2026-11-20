#!/usr/bin/env python3
"""
Builds the blank configuration-review workbook template.

Output: Claude | BoB/TEMPLATE_Configuration-Review_Workbook.xlsx

One tab per section in TEMPLATE_Configuration-Review.md, in the same order, each
carrying a header row ready for that section's supporting list. The template
holds the standard section set only. A real review adds subsection tabs on top
of these (e.g. Zip's SLA section splitting into per-group tabs) as the review
needs them.

Re-run to regenerate the blank template. Does not touch any account's workbook.
"""

import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
OUT = os.path.join(ROOT, "Claude | BoB", "TEMPLATE_Configuration-Review_Workbook.xlsx")

HEAD_FILL = PatternFill("solid", fgColor="16140C")
HEAD_FONT = Font(name="Helvetica Neue", bold=True, color="FFFFFF")
BODY_FONT = Font(name="Helvetica Neue")
WRAP = Alignment(wrap_text=True, vertical="top")

# One entry per doc section. Tab name, header columns, column widths.
TABS = [
    ("1 Scope", ["Object type", "Count", "Source"], [28, 10, 16]),
    ("2 Whole Instance", ["Object type", "Total", "Active", "Inactive", "% Inactive", "Source"], [28, 10, 10, 10, 12, 16]),
    ("3 Account Settings", ["Setting", "Value", "Notes"], [32, 20, 50]),
    ("4 Roles and Agents", ["Role", "Permission level", "Agents assigned", "Notes"], [28, 18, 16, 50]),
    ("5 Groups", ["Group", "Agents", "Memberships", "Solved (window)", "Named in SLA", "Notes"], [28, 10, 14, 16, 14, 50]),
    ("6 SLA Policies", ["Policy", "Position", "Metric(s)", "Target(s)", "Clock", "Groups", "Notes"], [24, 10, 20, 20, 16, 20, 50]),
    ("7 Triggers", ["Trigger", "Active", "Category", "Fires (30d)", "Priority set", "Notes"], [28, 10, 18, 12, 14, 50]),
    ("8 Automations", ["Automation", "Active", "Fires (30d)", "Notes"], [28, 10, 12, 50]),
    ("9 Webhooks and Targets", ["Endpoint", "Type", "Active", "Referenced by", "Notes"], [28, 14, 10, 24, 50]),
    ("10 Views and Macros", ["Name", "Object", "Active", "Usage (30d)", "Restricted to", "Notes"], [28, 12, 10, 12, 20, 50]),
    ("11 Forms and Fields", ["Name", "Type", "Active", "Required", "On forms", "Notes"], [28, 14, 10, 12, 18, 50]),
    ("12 Workspaces", ["Workspace", "Form", "Group", "Notes"], [24, 20, 20, 50]),
    ("13 Custom Statuses", ["Status", "Active", "Notes"], [24, 10, 50]),
    ("14 Apps", ["App", "Built by", "Status", "Notes"], [24, 16, 12, 50]),
    ("15 Help Center", ["Article", "Section", "Status", "Notes"], [32, 24, 12, 50]),
    ("16 Brands", ["Brand", "Subdomain", "Support address", "Notes"], [24, 20, 24, 50]),
    ("17 Sharing Agreements", ["Partner", "Direction", "Status", "Notes"], [24, 14, 12, 50]),
    ("18 Deletion Schedules", ["Schedule", "Retention", "Notes"], [24, 18, 50]),
    ("19 Tags and Locales", ["Item", "Type", "Notes"], [24, 18, 50]),
    ("20 Ticket Flow", ["Metric", "Value", "Notes"], [28, 14, 50]),
    ("21 Recommendations", ["Area", "Recommendation", "Type", "Status"], [20, 60, 18, 14]),
]

# Recommendations "Type" values
REC_TYPES = '"Quick win,Decision,Governance"'
REC_STATUS = '"Not started,In progress,Done,Dropped"'
# General status dropdown for the Active-style columns is left free-text since
# values vary by section (active/inactive, on/off, etc.).


def build():
    wb = Workbook()
    wb.remove(wb.active)

    for name, headers, widths in TABS:
        ws = wb.create_sheet(title=name[:31])

        for col, (h, w) in enumerate(zip(headers, widths), start=1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.fill = HEAD_FILL
            cell.font = HEAD_FONT
            cell.alignment = WRAP
            ws.column_dimensions[get_column_letter(col)].width = w

        ws.freeze_panes = "A2"
        ws.row_dimensions[1].height = 22

        # Data-validation dropdowns on the Recommendations tab.
        if name.startswith("21"):
            from openpyxl.worksheet.datavalidation import DataValidation
            dv_type = DataValidation(type="list", formula1=REC_TYPES, allow_blank=True)
            dv_status = DataValidation(type="list", formula1=REC_STATUS, allow_blank=True)
            ws.add_data_validation(dv_type)
            ws.add_data_validation(dv_status)
            dv_type.add(f"C2:C1000")
            dv_status.add(f"D2:D1000")

    wb.save(OUT)
    print(f"wrote {OUT}  ({os.path.getsize(OUT) / 1024:.1f} KB, {len(TABS)} tabs)")


if __name__ == "__main__":
    build()
