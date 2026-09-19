#!/usr/bin/env python3
"""Zendesk-branded slide builder that emits a .pptx and a .png from one pass.

Why this exists. The deliverable has to be a real PowerPoint, but nothing on
this Mac converts pptx to an image: there is no LibreOffice, and Keynote is not
installed. Previewing a deck therefore meant opening PowerPoint, which defeats
the "PNG preview before it becomes a deliverable" rule. Maintaining a separate
HTML mock alongside the pptx was the other option and it drifts the moment one
of the two gets edited.

So every drawing call here writes to both backends at once: python-pptx for the
file the client sees, and absolutely-positioned HTML that headless Chrome
screenshots for review. One set of coordinates, one set of copy, no drift.

Coordinates are inches, matching python-pptx. Font sizes are points. HTML
multiplies by SCALE (127.5 px per inch), so a 13.333 x 7.5 inch slide renders
at 1700 x 960, the same size as the TIC preview PNGs.

Usage:
    from zdeck import Deck, BLACK, LIME, INK

    d = Deck()
    s = d.slide()
    s.rect(0, 0, 13.333, 7.5, fill=PAPER)
    s.text(0.55, 0.6, 9.6, 0.62, [("Assist Utilisation", True)], size=27)
    d.save("out/GYG_Hours-Slide")     # writes .pptx and _preview.png

Known limits, all deliberate:
  - Text is measured by the renderer, not by this module, so a box that only
    just fits in one backend can wrap differently in the other. Check the PNG.
  - No shadows, gradients or images beyond `picture`.
  - `valign="middle"` is honoured by both; "bottom" is not implemented.
"""
import html as _html
import os
import shutil
import subprocess
import tempfile

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# ---------------------------------------------------------------- palette
# Zendesk black and lime, as sampled from the Assist template render and used
# on the TIC hours slide.
BLACK = RGBColor(0x16, 0x14, 0x0C)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
LIME = RGBColor(0xDE, 0xF9, 0x91)
LIME_BRIGHT = RGBColor(0xC8, 0xF0, 0x46)
LIME_PALE = RGBColor(0xF8, 0xFE, 0xE9)
YELLOW = RGBColor(0xFE, 0xF3, 0x80)
GREY_CARD = RGBColor(0xF5, 0xF5, 0xF2)
GREY_TEXT = RGBColor(0x5C, 0x5C, 0x57)
DARK_GREEN = RGBColor(0x15, 0x47, 0x34)
GREEN = RGBColor(0x26, 0x72, 0x26)
OLIVE = RGBColor(0x78, 0xAA, 0x00)
RED = RGBColor(0xB8, 0x2A, 0x1F)
CORAL = RGBColor(0xE2, 0x5A, 0x4F)
# The lighter statement palette from the TIC hours slide.
INK = RGBColor(0x16, 0x20, 0x2B)
MID = RGBColor(0x6B, 0x72, 0x78)
HAIR = RGBColor(0xDD, 0xDD, 0xD8)
PAPER = RGBColor(0xF7, 0xF6, 0xF3)
SLATE = RGBColor(0xC4, 0xC9, 0xCD)

FONT = "Helvetica Neue"
SCALE = 127.5          # px per inch in the HTML render
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

_ALIGN = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER,
          "right": PP_ALIGN.RIGHT}


def _hex(c):
    return "#%02X%02X%02X" % (c[0], c[1], c[2])


def _px(v):
    return round(v * SCALE, 2)


class Slide:
    """One slide, drawn to a pptx slide and an HTML fragment together."""

    def __init__(self, pptx_slide):
        self._s = pptx_slide
        self._html = []

    # ------------------------------------------------------------ shapes
    def rect(self, left, top, width, height, fill=None, line=None,
             line_width=0.75, radius=None, dash=False):
        """A rectangle, optionally rounded. `radius` is the pptx adjustment
        value: a fraction of half the shorter side, so 0.5 gives a pill."""
        shape = MSO_SHAPE.ROUNDED_RECTANGLE if radius is not None else MSO_SHAPE.RECTANGLE
        sh = self._s.shapes.add_shape(shape, Inches(left), Inches(top),
                                      Inches(width), Inches(height))
        if radius is not None:
            sh.adjustments[0] = radius
        if fill is None:
            sh.fill.background()
        else:
            sh.fill.solid()
            sh.fill.fore_color.rgb = fill
        if line is None:
            sh.line.fill.background()
        else:
            sh.line.color.rgb = line
            sh.line.width = Pt(line_width)
            if dash:
                sh.line.dash_style = 2
        sh.shadow.inherit = False

        css = [f"left:{_px(left)}px", f"top:{_px(top)}px",
               f"width:{_px(width)}px", f"height:{_px(height)}px"]
        if fill is not None:
            css.append(f"background:{_hex(fill)}")
        if line is not None:
            style = "dashed" if dash else "solid"
            # Chrome draws borders outside the box model unless we compensate.
            bw = max(1, round(line_width * SCALE / 72))
            css.append(f"border:{bw}px {style} {_hex(line)}")
            css.append("box-sizing:border-box")
        if radius is not None:
            css.append(f"border-radius:{_px(radius * min(width, height))}px")
        self._html.append(f'<div class="s" style="{";".join(css)}"></div>')
        return sh

    def oval(self, left, top, width, height, fill=None, line=None):
        sh = self._s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(left), Inches(top),
                                      Inches(width), Inches(height))
        if fill is None:
            sh.fill.background()
        else:
            sh.fill.solid()
            sh.fill.fore_color.rgb = fill
        if line is None:
            sh.line.fill.background()
        else:
            sh.line.color.rgb = line
        sh.shadow.inherit = False
        css = [f"left:{_px(left)}px", f"top:{_px(top)}px",
               f"width:{_px(width)}px", f"height:{_px(height)}px",
               "border-radius:50%"]
        if fill is not None:
            css.append(f"background:{_hex(fill)}")
        self._html.append(f'<div class="s" style="{";".join(css)}"></div>')
        return sh

    def picture(self, path, left, top, width=None, height=None):
        kw = {}
        if width is not None:
            kw["width"] = Inches(width)
        if height is not None:
            kw["height"] = Inches(height)
        pic = self._s.shapes.add_picture(path, Inches(left), Inches(top), **kw)
        w = pic.width / 914400
        h = pic.height / 914400
        css = [f"left:{_px(left)}px", f"top:{_px(top)}px",
               f"width:{_px(w)}px", f"height:{_px(h)}px"]
        self._html.append(
            f'<img class="s" style="{";".join(css)}" src="file://{path}">')
        return pic

    # -------------------------------------------------------------- text
    def text(self, left, top, width, height, runs, size=12, bold=False,
             colour=INK, align="left", valign="top", spacing=1.15,
             space_after=0, caps=False, italic=False, font=FONT):
        """Add a text box.

        `runs` may be:
          - a string, for one line
          - a list of strings or (string, opts_dict), one paragraph each
          - a list of lists, where the inner list holds (string, bold) runs
            that sit inside one paragraph
        """
        tb = self._s.shapes.add_textbox(Inches(left), Inches(top),
                                        Inches(width), Inches(height))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE if valign == "middle" else MSO_ANCHOR.TOP
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0

        paras = runs if isinstance(runs, list) else [runs]
        out = []
        for i, para in enumerate(paras):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = _ALIGN[align]
            p.line_spacing = spacing
            p.space_after = Pt(space_after)

            # Normalise this paragraph into a list of (text, opts).
            if isinstance(para, str):
                pieces = [(para, {})]
            elif isinstance(para, tuple):
                body, opts = para
                pieces = [(body, opts if isinstance(opts, dict) else {"bold": opts})]
            else:                                    # list of runs
                pieces = [(t, o if isinstance(o, dict) else {"bold": o})
                          for t, o in para]

            spans = []
            for body, opts in pieces:
                shown = body.upper() if opts.get("caps", caps) else body
                r = p.add_run()
                r.text = shown
                r.font.name = opts.get("font", font)
                r.font.size = Pt(opts.get("size", size))
                r.font.bold = opts.get("bold", bold)
                r.font.italic = opts.get("italic", italic)
                r.font.color.rgb = opts.get("colour", colour)
                link = opts.get("link")
                if link:
                    r.hyperlink.address = link

                st = [f"font-size:{_px(opts.get('size', size) / 72)}px",
                      f"color:{_hex(opts.get('colour', colour))}"]
                if opts.get("bold", bold):
                    st.append("font-weight:700")
                if opts.get("italic", italic):
                    st.append("font-style:italic")
                if opts.get("caps", caps):
                    st.append("letter-spacing:0.03em")
                spans.append(f'<span style="{";".join(st)}">'
                             f'{_html.escape(shown)}</span>')

            pstyle = [f"line-height:{spacing}", "margin:0"]
            if space_after:
                pstyle.append(f"margin-bottom:{_px(space_after / 72)}px")
            out.append(f'<p style="{";".join(pstyle)}">{"".join(spans)}</p>')

        css = [f"left:{_px(left)}px", f"top:{_px(top)}px",
               f"width:{_px(width)}px", f"height:{_px(height)}px",
               f"text-align:{align}", f"font-family:'{font}',Helvetica,Arial",
               "overflow:visible"]
        if valign == "middle":
            css += ["display:flex", "flex-direction:column",
                    "justify-content:center"]
        self._html.append(
            f'<div class="s" style="{";".join(css)}">{"".join(out)}</div>')
        return tb

    def bullets(self, left, top, width, height, items, size=12, gap=7,
                marker="●  ", colour=INK, marker_colour=None,
                spacing=1.18, bold=False):
        """A bulleted list. Items may be strings or (string, bold) pairs.

        The marker is part of the run rather than a real list, matching how the
        Assist template does it, so the wrap is a hanging-indent-free block.
        """
        paras = []
        for it in items:
            b = bold
            if isinstance(it, tuple):
                it, b = it
            runs = []
            if marker_colour is not None:
                runs.append((marker, {"colour": marker_colour, "bold": True}))
                runs.append((it, {"bold": b}))
            else:
                runs.append((f"{marker}{it}", {"bold": b}))
            paras.append(runs)
        return self.text(left, top, width, height, paras, size=size,
                         colour=colour, spacing=spacing, space_after=gap)

    # ------------------------------------------------------- template bits
    def chip(self, label, left=0.83, top=0.83):
        """The pale lime section chip used top-left on Assist template slides."""
        w = 0.42 + 0.115 * len(label)
        self.rect(left, top, w, 0.42, fill=LIME_PALE, line=LIME,
                  line_width=1.25, radius=0.5)
        self.text(left, top, w, 0.42, label, size=11, bold=True, colour=BLACK,
                  align="center", valign="middle")

    def logo(self, left=0.83, top=6.25, colour=BLACK):
        self.text(left, top, 2.2, 0.7, "zendesk", size=30, bold=True,
                  colour=colour)

    def _fragment(self):
        return "".join(self._html)


class Deck:
    def __init__(self, width=13.333, height=7.5):
        self.w, self.h = width, height
        self._prs = Presentation()
        self._prs.slide_width = Inches(width)
        self._prs.slide_height = Inches(height)
        self._slides = []

    def slide(self):
        s = Slide(self._prs.slides.add_slide(self._prs.slide_layouts[6]))
        self._slides.append(s)
        return s

    # ------------------------------------------------------------- output
    def save_pptx(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self._prs.save(path)
        return path

    def _page_html(self, indexes):
        pw, ph = _px(self.w), _px(self.h)
        pages = "".join(
            f'<div class="slide">{self._slides[i]._fragment()}</div>'
            for i in indexes)
        return (
            "<!doctype html><html><head><meta charset='utf-8'><style>"
            "*{margin:0;padding:0;box-sizing:content-box}"
            "body{background:#fff}"
            f".slide{{position:relative;width:{pw}px;height:{ph}px;"
            "overflow:hidden;background:#fff}"
            ".s{position:absolute}"
            "p{margin:0}"
            "</style></head><body>" + pages + "</body></html>")

    def save_png(self, path, index=None, scale=1.0):
        """Screenshot one slide (or the whole deck stacked) to PNG.

        Chrome is the only renderer available here, and it shoots the full
        page, so one slide per call keeps the aspect ratio honest.
        """
        if not os.path.exists(CHROME):
            raise RuntimeError(f"Google Chrome not found at {CHROME}")
        idx = range(len(self._slides)) if index is None else [index]
        tmp = tempfile.mkdtemp()
        try:
            src = os.path.join(tmp, "slide.html")
            with open(src, "w") as fh:
                fh.write(self._page_html(idx))
            w = round(_px(self.w) * scale)
            h = round(_px(self.h) * len(list(idx)) * scale)
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            out = os.path.join(tmp, "shot.png")
            subprocess.run(
                [CHROME, "--headless", "--disable-gpu", "--hide-scrollbars",
                 f"--force-device-scale-factor={scale}",
                 f"--screenshot={out}", f"--window-size={w},{h}",
                 f"file://{src}"],
                capture_output=True, check=True)
            if not os.path.exists(out):
                raise RuntimeError("Chrome produced no screenshot")
            shutil.copy(out, path)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return path

    def save(self, stem, preview=True):
        """Write `<stem>.pptx`, plus `<stem>_preview.png` per slide."""
        written = [self.save_pptx(stem + ".pptx")]
        if preview:
            if len(self._slides) == 1:
                written.append(self.save_png(stem + "_preview.png", index=0))
            else:
                for i in range(len(self._slides)):
                    written.append(self.save_png(
                        f"{stem}_preview_{i + 1:02d}.png", index=i))
        for p in written:
            print("wrote", os.path.basename(p))
        return written
