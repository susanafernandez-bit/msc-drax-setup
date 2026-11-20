#!/usr/bin/env python3
"""
Standard client-facing deliverable builder: md > HTML > PDF (the
account-review skill's shipped builder, built on the Pacific Blue Energy
review, October 2026, and the standard for every client-facing document
from October 2026: reviews, assessments, recommendations, readouts).

Copy this file into the deliverable's project folder (build_review.py or
any name that suits it) and set the constants below. The CSS, the table
of contents, the section-reference anchor links and the Supporting
documents block are carried by this script; the markdown draft never
carries them, and the CSS is not rebuilt per account (method doc: the
first production review's document is the structure source; this
template is that structure, shipped).

The markdown must follow the client-facing deliverable template
(`Claude | BoB/TEMPLATE_Client-Facing-Deliverable.md`): title as the
first H1, Prepared by / Date as the meta lines, `## CONTENTS` with a
placeholder paragraph, and `SECTION N  |  TITLE` body headings.

Usage:
    python3 build_review.py           # HTML only
    python3 build_review.py --pdf     # HTML + PDF via html_to_pdf.sh

WORKBOOK_URL and REPORTS_URL stay empty until the workbooks are built and
delivered. The Supporting documents block in the Overview is injected only
once both URLs are set.
"""

import re
import subprocess
import sys
from pathlib import Path
import markdown as mdlib
from markdown.extensions.toc import slugify_unicode

# ── Account constants: set these per deliverable ─────────────────
ACCOUNT_DISPLAY = "Client Name"          # e.g. "Pacific Blue Energy"
DOC_TYPE        = "Zendesk Configuration Review"  # the document type, for the HTML title
CODE            = "XX"                   # the account code, for file names
MONTH_YEAR      = "2026-10"              # for generated file names
# Customer folder — the delivery destination, not a working copy. Ask the
# consultant where customer-facing copies live and set this to that folder;
# leave it as None until the folder exists (the script skips the customer
# write until it does).
CUSTOMER_DIR    = None
# CUSTOMER_DIR = PROJ.parents[4] / "01 BoBs/Assist | NN Client/... | Requests/XYZID-NN (Card Title)"
CUSTOMER_HTML   = None
CUSTOMER_PDF    = None
# ──────────────────────────────────────────────────────────────────

PROJ = Path(__file__).parent
DRAFT = PROJ / f"{CODE}_Configuration-Review_DRAFT.md"
OUT_HTML = PROJ / f"{CODE}_Configuration-Review_{MONTH_YEAR}.html"
OUT_PDF  = PROJ / f"{CODE}_Configuration-Review_{MONTH_YEAR}.pdf"

if CUSTOMER_DIR is not None:
    CUSTOMER_DIR = Path(CUSTOMER_DIR)
    CUSTOMER_HTML = CUSTOMER_DIR / f"Zendesk | {ACCOUNT_DISPLAY} Configuration Review | {MONTH_YEAR.replace('-', ' ')}.html"
    CUSTOMER_PDF  = CUSTOMER_DIR / f"Zendesk | {ACCOUNT_DISPLAY} Configuration Review | {MONTH_YEAR.replace('-', ' ')}.pdf"

# html_to_pdf.sh lives at the workspace root, however deep the project sits.
PDF_SCRIPT = None
for p in [PROJ, *PROJ.parents]:
    if (p / ".claude/scripts/html_to_pdf.sh").exists():
        PDF_SCRIPT = p / ".claude/scripts/html_to_pdf.sh"
        break

# ──────────────────────────────────────────────────────────────
# Workbook Drive share URLs — set after the workbooks are uploaded.
# ──────────────────────────────────────────────────────────────
WORKBOOK_URL = ""
REPORTS_URL  = ""

# ──────────────────────────────────────────────────────────────
# Section reference → anchor ID map, derived from the toc tokens at
# build time. Never hand-written: a wrong ID is a silent dead link.
# ──────────────────────────────────────────────────────────────
def build_section_ids(toc_tokens):
    ids = {}
    def walk(tokens):
        for t in tokens:
            text = re.sub(r"<[^>]+>", "", t["html"])
            m = re.match(r"^SECTION\s+([\d.]+)", text)
            if m:
                ids[m.group(1)] = t["id"]
            m = re.match(r"^([\d.]+)\s", text)
            if m:
                ids.setdefault(m.group(1), t["id"])
            walk(t.get("children", []))
    walk(toc_tokens)
    return ids

SECTION_IDS = {}

# ──────────────────────────────────────────────────────────────
# ToC
# ──────────────────────────────────────────────────────────────
def _token_to_li(token, depth=0):
    lines = []
    hid  = token["id"]
    text = token["html"]
    level = token["level"]

    # Overview-internal headings stay out of the ToC regardless of the
    # document type (review, assessment, readout), so the skip list
    # matches prefixes rather than exact titles.
    skip_id_prefixes = ("overview", "contents", "how-to-read-this",
                        "how-the-analysis-was-done", "what-this",
                        "supporting-documents")
    if hid.startswith(skip_id_prefixes):
        return []
    if level == 1:
        return []

    display = re.sub(r"\s*\|", " |", text)

    indent = "  " * depth
    lines.append(f'{indent}<li><a href="#{hid}">{display}</a>')
    if token.get("children"):
        lines.append(f'{indent}  <ul>')
        for child in token["children"]:
            lines.extend(_token_to_li(child, depth + 2))
        lines.append(f'{indent}  </ul>')
    lines.append(f'{indent}</li>')
    return lines


def build_toc_html(toc_tokens):
    top = toc_tokens
    if len(top) == 1 and top[0]["level"] == 1:
        top = top[0].get("children", [])

    lines = ['<nav class="toc" aria-label="Table of contents">']
    lines.append("  <ul>")
    for token in top:
        lines.extend(_token_to_li(token, depth=2))
    lines.append("  </ul>")
    lines.append("</nav>")
    return "\n".join(lines)


# ──────────────────────────────────────────────────────────────
# Section N references in <td> cells → anchor links
# ──────────────────────────────────────────────────────────────
_SEC_REF_PATTERN = re.compile(r"Sections?\s+([\d.]+(?:,\s*[\d.]+)*)")


def _refs_to_links(text):
    def _replace(m):
        parts = [p.strip() for p in m.group(1).split(",")]
        linked = []
        for p in parts:
            hid = SECTION_IDS.get(p)
            if hid:
                linked.append(f'<a href="#{hid}">Section {p}</a>')
            else:
                linked.append(f"Section {p}")
        return ", ".join(linked)
    return _SEC_REF_PATTERN.sub(_replace, text)


def fix_inline_lists(html_body):
    def _split(m):
        lead = m.group(1).strip()
        raw  = m.group(2)
        items = re.split(r'\n(?=- )', raw.strip())
        def _li(item):
            return '<li>' + re.sub(r'^-\s*', '', item).strip() + '</li>'
        lis = '\n'.join(_li(item) for item in items if item.strip())
        return f'<p>{lead}</p>\n<ul>\n{lis}\n</ul>'

    return re.sub(
        r'<p>(<(?:strong|em)>[^<]*</(?:strong|em)>[^-\n]*)\n((?:- [^\n]+\n?)+)</p>',
        _split,
        html_body,
    )


def fix_cell_lists(html_body):
    # Multi-point table cells are written as "- item<br>- item" in the markdown
    # (a table row is one line, so <br> is the only break). python-markdown
    # treats cell content as inline, leaving literal hyphens; convert any cell
    # made entirely of those items into a real <ul>.
    def _cell(m):
        inner = m.group(1)
        items = [i.strip() for i in inner.split('<br>')]
        if not items or not all(i.startswith('- ') for i in items):
            return m.group(0)
        lis = '\n'.join('<li>' + re.sub(r'^-\s*', '', i) + '</li>' for i in items)
        return f'<td><ul>\n{lis}\n</ul></td>'

    return re.sub(r'<td>((?:[^<]|<br>)+)</td>', _cell, html_body)


def add_section21_links(html_body):
    def replace_td(m):
        inner = m.group(1)
        linked = _refs_to_links(inner)
        return f"<td>{linked}</td>"
    return re.sub(r"<td>(Sections?[^<]+)</td>", replace_td, html_body)


# ──────────────────────────────────────────────────────────────
# CSS — taken from the Amaysim review document; do not rebuild it.
# ──────────────────────────────────────────────────────────────
CSS = """
:root {
    --accent:   #1f73b7;   /* Zendesk blue */
    --dark:     #1f2937;
    --mid:      #6b7280;
    --light-bg: #f9fafb;
    --border:   #e5e7eb;
    --font:     -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    --mono:     "SFMono-Regular", Consolas, "Liberation Mono", Menlo, monospace;
}

* { box-sizing: border-box; margin: 0; padding: 0; }

body {
    font-family: var(--font);
    font-size: 13px;
    line-height: 1.6;
    color: var(--dark);
    background: #fff;
    max-width: 900px;
    margin: 0 auto;
    padding: 40px 48px;
}

/* ── Title page ── */
.title-page {
    min-height: 70vh;
    display: flex;
    flex-direction: column;
    justify-content: center;
    border-bottom: 3px solid var(--accent);
    padding-bottom: 20px;
    margin-bottom: 20px;
}
.title-page h1 {
    font-size: 26px;
    font-weight: 700;
    color: var(--dark);
    margin-bottom: 28px;
    line-height: 1.2;
}
.title-page .meta {
    font-size: 12px;
    color: var(--dark);
    line-height: 1.8;
}

/* ── Headings ── */
h1, h2, h3, h4 {
    font-weight: 700;
    color: var(--dark);
    margin-top: 28px;
    margin-bottom: 10px;
}
h2 {
    font-size: 16px;
    border-bottom: 2px solid var(--border);
    padding-bottom: 6px;
    margin-top: 40px;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}
h3 {
    font-size: 14px;
    color: var(--accent);
    margin-top: 24px;
}
h4 {
    font-size: 13px;
    margin-top: 16px;
}

/* ── HR ── */
hr {
    border: none;
    border-top: 1px solid var(--border);
    margin: 32px 0;
}

/* ── Tables ── */
table {
    width: 100%;
    border-collapse: collapse;
    margin: 14px 0 18px;
    font-size: 12.5px;
}
th {
    background: var(--dark);
    color: #fff;
    text-align: left;
    padding: 7px 10px;
    font-weight: 600;
    font-size: 12px;
}
td {
    padding: 6px 10px;
    border-bottom: 1px solid var(--border);
    vertical-align: top;
}
tr:nth-child(even) td { background: var(--light-bg); }
tr:hover td { background: #eef6ff; }

/* ── Lists ── */
ul, ol {
    margin: 8px 0 12px 22px;
}
li {
    margin-bottom: 4px;
}

/* ── Paragraphs ── */
p {
    margin-bottom: 10px;
}

/* ── Inline elements ── */
strong { font-weight: 700; }
em { font-style: italic; }
code {
    background: var(--light-bg);
    border: 1px solid var(--border);
    border-radius: 3px;
    padding: 1px 4px;
    font-family: var(--mono);
    font-size: 11.5px;
}
a {
    color: var(--accent);
    text-decoration: none;
}
a:hover { text-decoration: underline; }

/* ── ToC ── */
.toc {
    background: var(--light-bg);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 20px 28px;
    margin: 12px 0 32px;
}
.toc ul {
    list-style: none;
    margin: 0;
    padding: 0;
}
.toc > ul > li {
    margin-bottom: 4px;
}
.toc li ul {
    margin: 2px 0 2px 18px;
    list-style: none;
    padding: 0;
}
.toc li ul li {
    font-size: 12px;
    margin-bottom: 2px;
}
.toc a {
    color: var(--dark);
    font-size: 13px;
}
.toc a:hover { color: var(--accent); }

/* ── Section 21 recommendation tables ── */
#section-21-recommendations-summary table th {
    background: var(--accent);
}

/* ── Print ── */
@media print {
    body { padding: 60px 28px; max-width: none; }
    .toc { break-inside: avoid; }
    h2 { break-before: page; }
    h3 { break-after: avoid; }
    hr { display: none; }
    table { break-inside: avoid; break-before: avoid; }
    p:has(strong) { break-after: avoid; }
    a { color: var(--accent); text-decoration: underline; }
    .toc a { text-decoration: none; }
}
"""


# ──────────────────────────────────────────────────────────────
# Main build
# ──────────────────────────────────────────────────────────────
def build():
    global SECTION_IDS
    src = DRAFT.read_text(encoding="utf-8")

    md = mdlib.Markdown(extensions=["tables", "toc"], extension_configs={
        "toc": {
            "slugify": slugify_unicode,
            "permalink": False,
        }
    })
    body_html = md.convert(src)
    toc_tokens = md.toc_tokens
    SECTION_IDS = build_section_ids(toc_tokens)

    toc_html = build_toc_html(toc_tokens)

    body_html = re.sub(
        r'<h2 id="contents">CONTENTS</h2>\s*<p>.*?</p>',
        f'<h2 id="contents">CONTENTS</h2>\n{toc_html}',
        body_html,
        flags=re.DOTALL,
    )

    body_html = fix_inline_lists(body_html)
    body_html = fix_cell_lists(body_html)
    body_html = add_section21_links(body_html)

    # Supporting documents block — only once both workbook URLs are set.
    if WORKBOOK_URL and REPORTS_URL:
        supporting_docs = (
            '<h3 id="supporting-documents">Supporting documents</h3>\n'
            '<ul>\n'
            f'<li><a href="{WORKBOOK_URL}" target="_blank">Configuration review workbook</a>'
            ': full object lists behind each section, with a progress tracker for the recommendations</li>\n'
            f'<li><a href="{REPORTS_URL}" target="_blank">Reports workbook</a>'
            ': the Explore data cited in this review, with an index mapping each figure to its source</li>\n'
            '</ul>\n'
        )
        body_html = body_html.replace(
            '</ul>\n<hr />\n<h2 id="contents">',
            '</ul>\n' + supporting_docs + '<hr />\n<h2 id="contents">',
            1,
        )

    # ── Title page ──
    body_html = re.sub(
        r'(<h1[^>]*>)(.*?)(</h1>)',
        r'<div class="title-page">\1\2\3',
        body_html,
        count=1,
    )
    body_html = re.sub(
        r'(<div class="title-page">.*?</h1>)(.*?)(<hr />)',
        lambda m: (
            m.group(1)
            + '\n<div class="meta">'
            + m.group(2).strip()
            + '</div>\n</div>\n'
        ),
        body_html,
        count=1,
        flags=re.DOTALL,
    )

    # ── Open external links in a new tab ──
    body_html = re.sub(
        r'<a (href="https?://[^"]+")>',
        r'<a \1 target="_blank" rel="noopener">',
        body_html,
    )

    html_out = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{ACCOUNT_DISPLAY} | {DOC_TYPE}</title>
<style>
{CSS}
</style>
</head>
<body>
{body_html}
</body>
</html>
"""

    OUT_HTML.write_text(html_out, encoding="utf-8")
    print(f"wrote {OUT_HTML}")
    if CUSTOMER_DIR is not None and CUSTOMER_DIR.exists():
        CUSTOMER_HTML.write_text(html_out, encoding="utf-8")
        print(f"wrote {CUSTOMER_HTML}")
    return OUT_HTML


def build_pdf(html_path):
    if not PDF_SCRIPT:
        print("pdf script not found", file=sys.stderr)
        return
    result = subprocess.run(
        ["bash", str(PDF_SCRIPT), str(html_path), str(OUT_PDF)],
        capture_output=True, text=True,
    )
    print(result.stdout)
    if result.returncode != 0:
        print(result.stderr, file=sys.stderr)
    if CUSTOMER_DIR is not None and CUSTOMER_DIR.exists():
        subprocess.run(
            ["bash", str(PDF_SCRIPT), str(html_path), str(CUSTOMER_PDF)],
            capture_output=True, text=True,
        )
        print(f"wrote {CUSTOMER_PDF}")


if __name__ == "__main__":
    html_path = build()
    if "--pdf" in sys.argv:
        build_pdf(html_path)
