#!/usr/bin/env python3
"""Render DAILY_BRIEF.md to DAILY_BRIEF.html, the browser reading copy.

The markdown file stays the master: verify_brief.py checks it, the brief
skill writes it, and this script only converts it. The HTML is regenerated
on every render and never hand-edited. Links: http(s) links stay live, and
local .html links stay live too (HTML-to-HTML links resolve in the
browser, the path percent-encoded so spaces and the pipe in folder names
resolve); every other local file link is flattened to plain text, because
a browser shows those as raw text or a download. Styling matches the
portfolio dashboard and the Drax demo brief.
"""
import argparse
import html
import re
import sys
from urllib.parse import quote

import markdown

CSS = """  :root {
    --ink: #161616;
    --lime: #C3D82E;
    --paper: #FFFFFF;
    --muted: #6B6B6B;
    --line: #E5E5E0;
    --wash: #F6F7F2;
  }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
    background: var(--paper);
    color: var(--ink);
    line-height: 1.55;
  }
  header {
    background: var(--ink);
    color: var(--paper);
    padding: 44px 56px 36px;
  }
  header .kicker {
    color: var(--lime);
    font-size: 13px;
    font-weight: 600;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    margin-bottom: 8px;
  }
  header h1 { font-size: 40px; font-weight: 700; letter-spacing: -0.02em; }
  main { max-width: 1000px; margin: 0 auto; padding: 40px 56px 64px; }
  h2 {
    font-size: 20px;
    font-weight: 700;
    margin: 36px 0 14px;
    padding-bottom: 6px;
    border-bottom: 2px solid var(--ink);
  }
  h2:first-child { margin-top: 0; }
  p { margin: 10px 0; font-size: 15.5px; }
  strong { font-weight: 600; }
  blockquote {
    background: var(--wash);
    border-left: 4px solid var(--lime);
    padding: 10px 16px;
    margin: 14px 0;
    font-size: 15px;
  }
  blockquote p { margin: 4px 0; }
  ul { margin: 10px 0 10px 22px; font-size: 15.5px; }
  li { margin: 4px 0; }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 14.5px;
    margin: 14px 0;
  }
  th {
    text-align: left;
    font-size: 11.5px;
    font-weight: 600;
    letter-spacing: 0.07em;
    text-transform: uppercase;
    color: var(--muted);
    border-bottom: 2px solid var(--ink);
    padding: 7px 12px 7px 0;
  }
  td {
    border-bottom: 1px solid var(--line);
    padding: 8px 12px 8px 0;
    vertical-align: top;
  }
  tr:nth-child(even) td { background: var(--wash); }
  hr { border: none; border-top: 1px solid var(--line); margin: 28px 0; }
  a { color: var(--ink); text-decoration: underline; text-decoration-color: var(--lime); text-underline-offset: 3px; }
"""

PAGE = """<!DOCTYPE html>
<html lang="en-AU">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
{css}</style>
</head>
<body>
<header>
  <div class="kicker">Drax &middot; Generated 8:45am weekdays, headless</div>
  <h1>Daily Brief</h1>
</header>
<main>
{body}
</main>
</body>
</html>
"""


def _fix_links(body: str) -> str:
    # Every live link opens in a new tab, so the brief page stays open.
    def repl(m):
        href, inner = m.group(1), m.group(2)
        if href.lower().endswith(".html"):
            return '<a href="%s" target="_blank" rel="noopener">%s</a>' % (
                quote(href, safe="/"),
                inner,
            )
        return inner

    body = re.sub(
        r'<a href="(?!https?://)([^"]*)"[^>]*>(.*?)</a>', repl, body, flags=re.S
    )
    return re.sub(
        r'<a href="(https?://[^"]*)"',
        r'<a href="\1" target="_blank" rel="noopener"',
        body,
    )


def _split_lists(md_text: str) -> str:
    # The brief writes "**Label**" directly over its bullet blocks with no
    # blank line between, and python-markdown then treats label plus every
    # bullet as one paragraph. Insert the blank line it needs, render-side
    # only, so the master md keeps its compact shape. A bullet inside a
    # blockquote (the health line) gets a bare ">" so the quote stays one
    # block.
    bullet = re.compile(r"^(?:> )?- ")
    prev_bullet = re.compile(r"^(?:> )?\s*- ")
    lines = md_text.split("\n")
    out: list[str] = []
    for line in lines:
        if (
            bullet.match(line)
            and out
            and out[-1].strip()
            and not prev_bullet.match(out[-1])
        ):
            out.append(">" if line.startswith(">") else "")
        out.append(line)
    return "\n".join(out)


def _escape_leading_hash(md_text: str) -> str:
    # python-markdown reads "#word" (no space) as an ATX heading, so a Slack
    # channel name opening a line ("#cx-gyg", "#ps-amaysim-...") renders as
    # an h1 in the middle of the brief. Real headings in the brief are always
    # "# " with a space, so escape any other leading "#" render-side only;
    # the master md keeps its plain channel names. Found 12 Nov 2026, when
    # the third health-line bullet rendered as a giant h1.
    return re.sub(
        r"^((?:>\s*)*(?:-\s*)?)#(?=[^ #\t])",
        r"\1\\#",
        md_text,
        flags=re.MULTILINE,
    )


def render(md_text: str) -> str:
    m = re.search(r"^#\s+(.+)$", md_text, re.MULTILINE)
    title = html.escape(m.group(1).strip()) if m else "Daily Brief"
    body = markdown.markdown(
        _escape_leading_hash(_split_lists(md_text)), extensions=["tables"]
    )
    body = _fix_links(body)
    return PAGE.format(title=title, css=CSS, body=body)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--md", default="Claude | Admin/DAILY_BRIEF.md")
    ap.add_argument("--html", default="Claude | Admin/DAILY_BRIEF.html")
    args = ap.parse_args()
    try:
        md_text = open(args.md, encoding="utf-8").read()
    except OSError as e:
        print(f"render_brief_html: cannot read {args.md}: {e}", file=sys.stderr)
        return 1
    with open(args.html, "w", encoding="utf-8") as f:
        f.write(render(md_text))
    print(f"brief html written: {args.html}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
