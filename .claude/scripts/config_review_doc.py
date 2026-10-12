#!/usr/bin/env python3
"""
Shared rendering engine for Zendesk configuration review .docx builds.

Each account's review build script imports this module and supplies the content
(findings, figures, prose). The engine handles the Word rendering: tables, bar
charts, recommendation boxes, brand styling, and page setup.

Pattern mirrors zdeck.py: a shared engine, one _build.py per account carrying
only that account's content.

Usage:
    from config_review_doc import ConfigReviewDoc
    doc = ConfigReviewDoc(account="<display name>", date="<delivery date>")
    doc.kicker("Section 2  |  Scope")
    doc.heading("Twenty-nine object types were read")
    doc.body("The configuration was pulled ...")
    doc.data_table(headers, rows, widths)
    doc.rec_box(text="...", bullets=["..."], source="Article title")
    doc.bar_chart([("Label", pct, "value"), ...])
    doc.new_page()
    doc.save("<CODE>_Configuration-Review_YYYY-MM-DD.docx")

Layout notes, learned the hard way on the first production build:
  - Word ignores cell widths unless the table has tblLayout fixed AND an
    explicit tblGrid. Without both, the bar chart label column collapses to
    one character per line. _setup_table does both.
  - Rows split across pages unless cantSplit is set.
  - The recommendation panel is one full-width cell. It was two columns with a
    black spine and the spine read as an empty block.

Convert with Word's File > Save As > PDF. Never macOS Print to PDF.
"""

import os

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

# ---------------------------------------------------------------- brand

INK = RGBColor(0x16, 0x14, 0x0C)
SLATE = RGBColor(0x5C, 0x59, 0x51)
PAPER = RGBColor(0xFF, 0xFF, 0xFF)
LIME_TEXT = RGBColor(0xDE, 0xF9, 0x91)
MUTE_TEXT = RGBColor(0xC8, 0xC6, 0xBE)

LIME = "DEF991"
LIME_DEEP = "C8F046"
LIME_PALE = "F8FEE9"
GREY_HAIR = "E6E4DE"
GREY_HEAD = "16140C"
SLATE_FILL = "5C5951"

FONT = "Helvetica Neue"

HEAD_PT = 18
BODY_PT = 12
TABLE_PT = 11
SMALL_PT = 10

CONTENT_W = 10.09


# ---------------------------------------------------------------- xml helpers

def _shade(cell, hex_fill):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    cell._tc.get_or_add_tcPr().append(shd)


def _cell_margins(cell, top=0, start=0, bottom=0, end=0):
    mar = OxmlElement("w:tcMar")
    for tag, val in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        el = OxmlElement(f"w:{tag}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    cell._tc.get_or_add_tcPr().append(mar)


def _setup_table(table, widths, borders=None):
    """Rebuilds tblPr in schema order and writes an explicit tblGrid.

    Word re-fits columns by content unless the layout is fixed and the grid is
    declared. Both are required. Schema order inside tblPr is tblW, tblBorders,
    tblLayout, tblLook, and Word rejects any other order.
    """
    tbl = table._tbl
    old = tbl.tblPr
    new = OxmlElement("w:tblPr")

    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:w"), str(int(sum(widths) * 1440)))
    tblW.set(qn("w:type"), "dxa")
    new.append(tblW)

    if borders:
        b = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            el = OxmlElement(f"w:{edge}")
            if borders == "hairline":
                el.set(qn("w:val"), "single")
                el.set(qn("w:sz"), "4")
                el.set(qn("w:space"), "0")
                el.set(qn("w:color"), GREY_HAIR)
            else:
                el.set(qn("w:val"), "none")
                el.set(qn("w:sz"), "0")
            b.append(el)
        new.append(b)

    lay = OxmlElement("w:tblLayout")
    lay.set(qn("w:type"), "fixed")
    new.append(lay)

    look = OxmlElement("w:tblLook")
    look.set(qn("w:val"), "04A0")
    new.append(look)

    tbl.replace(old, new)

    grid = tbl.find(qn("w:tblGrid"))
    if grid is not None:
        tbl.remove(grid)
    grid = OxmlElement("w:tblGrid")
    for w in widths:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(int(w * 1440)))
        grid.append(gc)
    new.addnext(grid)

    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False


def _no_split(row):
    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))


def _row_height(row, inches):
    trPr = row._tr.get_or_add_trPr()
    h = OxmlElement("w:trHeight")
    h.set(qn("w:val"), str(int(inches * 1440)))
    h.set(qn("w:hRule"), "exact")
    trPr.append(h)


def _repeat_header(row):
    row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))


def _keep_together(paragraph, keep_next=True):
    pPr = paragraph._p.get_or_add_pPr()
    pPr.append(OxmlElement("w:keepLines"))
    if keep_next:
        pPr.append(OxmlElement("w:keepNext"))


# ---------------------------------------------------------------- text helpers

def _runs(paragraph, text, size, colour, bold=False, italic=False):
    """Writes text, honouring **bold** spans."""
    for i, chunk in enumerate(text.split("**")):
        if not chunk:
            continue
        run = paragraph.add_run(chunk)
        run.font.size = Pt(size)
        run.font.color.rgb = colour
        run.bold = bold or (i % 2 == 1)
        run.italic = italic
        rPr = run._element.get_or_add_rPr()
        rf = rPr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts")
            rPr.insert(0, rf)
        for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rf.set(qn(attr), FONT)
    return paragraph


# ---------------------------------------------------------------- the engine

class ConfigReviewDoc:
    """A Zendesk-branded A4-landscape configuration review document.

    Construct with the account name (for the footer) and the date string, then
    call the content methods in order. The account build script owns the cover
    and every section's content; this class owns the rendering.
    """

    def __init__(self, account, date):
        self.account = account
        self.date = date
        self.doc = Document()

        st = self.doc.styles["Normal"]
        st.font.name = FONT
        st.font.size = Pt(BODY_PT)
        st.font.color.rgb = INK
        st.paragraph_format.space_after = Pt(6)
        st._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)

        sec = self.doc.sections[0]
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width = Inches(11.69)
        sec.page_height = Inches(8.27)
        sec.left_margin = Inches(0.8)
        sec.right_margin = Inches(0.8)
        sec.top_margin = Inches(0.6)
        sec.bottom_margin = Inches(0.5)

        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.LEFT
        _runs(fp, f"{account}  |  Zendesk configuration review  |  {date}  |  Zendesk Assist",
              SMALL_PT - 1, SLATE)

    # -- low-level -----------------------------------------------

    def _para(self, before=0, after=6, indent=None):
        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.space_after = Pt(after)
        if indent is not None:
            p.paragraph_format.left_indent = Inches(indent)
        return p

    # -- text blocks ---------------------------------------------

    def kicker(self, text):
        p = self._para(after=2)
        _runs(p, text.upper(), SMALL_PT - 1, SLATE, bold=True)
        _keep_together(p)

    def heading(self, text):
        p = self._para(after=8)
        _runs(p, text, HEAD_PT, INK, bold=True)
        _keep_together(p)

    def subhead(self, text):
        p = self._para(before=7, after=3)
        _runs(p, text, BODY_PT, INK, bold=True)
        _keep_together(p)

    def body(self, text, size=BODY_PT, after=6, keep=False):
        p = self._para(after=after)
        _runs(p, text, size, INK)
        if keep:
            _keep_together(p)

    def bullet(self, text, size=BODY_PT, after=4):
        p = self._para(after=after, indent=0.20)
        _runs(p, "•  " + text, size, INK)
        _keep_together(p, keep_next=False)

    def note(self, text, before=7):
        p = self._para(before=before, after=0)
        _runs(p, text, SMALL_PT, SLATE, italic=True)
        _keep_together(p, keep_next=False)

    def spacer(self, pts=8):
        p = self._para(after=0)
        p.add_run("").font.size = Pt(pts)

    def new_page(self):
        p = self._para(after=0)
        p.add_run().add_break(WD_BREAK.PAGE)

    # -- structural blocks ---------------------------------------

    def data_table(self, headers, rows, widths, size=TABLE_PT, right_from=None):
        t = self.doc.add_table(rows=1, cols=len(headers))
        _setup_table(t, widths, borders="hairline")

        for j, (h, w) in enumerate(zip(headers, widths)):
            c = t.rows[0].cells[j]
            c.width = Inches(w)
            _shade(c, GREY_HEAD)
            _cell_margins(c, top=40, start=90, bottom=40, end=90)
            p = c.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            if right_from is not None and j >= right_from:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            _runs(p, h, size - 1, PAPER, bold=True)
        _repeat_header(t.rows[0])
        _no_split(t.rows[0])

        for i, row in enumerate(rows):
            cells = t.add_row().cells
            _no_split(t.rows[-1])
            for j, (val, w) in enumerate(zip(row, widths)):
                c = cells[j]
                c.width = Inches(w)
                if i % 2 == 1:
                    _shade(c, LIME_PALE)
                _cell_margins(c, top=40, start=90, bottom=40, end=90)
                p = c.paragraphs[0]
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                if right_from is not None and j >= right_from:
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                _runs(p, val, size, INK)
        return t

    def rec_box(self, text=None, bullets=None, label="Recommendation", source=None):
        """Full-width lime panel. One cell, never splits across a page."""
        t = self.doc.add_table(rows=1, cols=1)
        _setup_table(t, [CONTENT_W], borders="none")
        _no_split(t.rows[0])

        panel = t.rows[0].cells[0]
        panel.width = Inches(CONTENT_W)
        _shade(panel, LIME)
        _cell_margins(panel, top=120, start=170, bottom=120, end=170)

        p = panel.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(4)
        _runs(p, label.upper(), SMALL_PT - 1, INK, bold=True)

        if text:
            p = panel.add_paragraph()
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(3 if bullets else 0)
            _runs(p, text, BODY_PT, INK)

        for i, b in enumerate(bullets or []):
            p = panel.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.18)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(3 if i < len(bullets) - 1 else 0)
            _runs(p, "•  " + b, BODY_PT, INK)

        if source:
            p = panel.add_paragraph()
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(0)
            _runs(p, "Zendesk documentation: " + source, SMALL_PT - 1, INK, italic=True)
        return t

    def bar_chart(self, rows, cells=20, label_w=3.30, value_w=1.35,
                  fill=None, track=None):
        """Bars drawn as shaded cells. No chart library on the build machine,
        and a table stays editable in Word where an image would not.

        fill and track are explicit because the first build used lime for the
        filled portion on every chart, which made lime mean "inactive" on one
        section and "achieved" on another. Lime is now reserved for the good
        direction, a bad share is filled in slate, and the value column carries
        the word so colour is never load-bearing.
        """
        fill = fill or LIME_DEEP
        track = track or GREY_HAIR
        track_w = CONTENT_W - label_w - value_w
        cell_w = track_w / cells
        widths = [label_w] + [cell_w] * cells + [value_w]

        t = self.doc.add_table(rows=0, cols=2 + cells)
        _setup_table(t, widths, borders="none")

        for label, pct, value in rows:
            cs = t.add_row().cells
            _no_split(t.rows[-1])
            _row_height(t.rows[-1], 0.28)

            cs[0].width = Inches(label_w)
            _cell_margins(cs[0], top=20, start=0, bottom=20, end=100)
            p = cs[0].paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            _runs(p, label, TABLE_PT, INK)

            filled = max(1, round(pct / 100 * cells)) if pct > 0 else 0
            for k in range(cells):
                c = cs[1 + k]
                c.width = Inches(cell_w)
                _cell_margins(c)
                _shade(c, fill if k < filled else track)
                cp = c.paragraphs[0]
                cp.paragraph_format.space_before = Pt(0)
                cp.paragraph_format.space_after = Pt(0)
                _runs(cp, "", 2, INK)

            cs[1 + cells].width = Inches(value_w)
            _cell_margins(cs[1 + cells], top=20, start=110, bottom=20, end=0)
            vp = cs[1 + cells].paragraphs[0]
            vp.paragraph_format.space_before = Pt(0)
            vp.paragraph_format.space_after = Pt(0)
            _runs(vp, value, TABLE_PT, INK, bold=True)
        return t

    # -- cover helper (optional; bespoke covers can be built by hand) ----

    def cover(self, code, title, subtitle):
        """A dark full-width cover panel. code is the short uppercase account
        code (e.g. 'AMY'), title is the large white line, subtitle is the muted
        line beneath (usually the date or a one-line framing)."""
        t = self.doc.add_table(rows=1, cols=1)
        _setup_table(t, [CONTENT_W], borders="none")
        _no_split(t.rows[0])
        c = t.rows[0].cells[0]
        c.width = Inches(CONTENT_W)
        _shade(c, GREY_HEAD)
        _cell_margins(c, top=240, start=200, bottom=240, end=200)
        p = c.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(4)
        _runs(p, code, 13, LIME_TEXT, bold=True)
        p = c.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        _runs(p, title, 25, PAPER, bold=True)
        p = c.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(0)
        _runs(p, subtitle, 12, MUTE_TEXT)

    # -- output --------------------------------------------------

    def save(self, out_path):
        self.doc.save(out_path)
        print(f"wrote {out_path}  ({os.path.getsize(out_path) / 1024:.0f} KB)")
