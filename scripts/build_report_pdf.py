#!/usr/bin/env python3
"""Render a Markdown report to a Trakya University FBE-formatted PDF.

The layout follows the 2025 Trakya University Fen Bilimleri Enstitusu thesis
guide: A4 paper, 3 cm top / 2 cm right / 3 cm bottom / 4 cm left margins,
Times New Roman 12 pt at 1.5 line spacing, justified paragraphs with a
1.25 cm first-line indent, 14 pt bold chapter openings on a new page, 12 pt
bold subsections, and bottom-centre page numbers.

Scope: this renders a project report, not a full thesis submission.  There is
no cover page, declaration, Ozet/Abstract front matter, contents page or
reference list, and tables keep their source captions (none).  Chapter labels
are English ("CHAPTER n") because the report body is English.

Markdown -> HTML is handled locally (no third-party packages).  The HTML is
printed by the Chrome/Edge copy already installed on the machine.

Usage:
    python scripts/build_report_pdf.py
    python scripts/build_report_pdf.py --input docs/REPORT.md --output docs/REPORT.pdf
"""

from __future__ import annotations

import argparse
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CHROME_CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)

CSS = r"""
@page {
  size: A4;
  margin: 3cm 2cm 3cm 4cm;
  @bottom-center {
    content: counter(page);
    font-family: "Times New Roman", Times, serif;
    font-size: 10pt;
    color: #000;
  }
}

* { box-sizing: border-box; }

html { font-size: 12pt; }

body {
  margin: 0;
  font-family: "Times New Roman", Times, serif;
  font-size: 12pt;
  line-height: 1.5;
  color: #000;
  text-align: justify;
  hyphens: auto;
}

p {
  margin: 0 0 6pt 0;
  text-indent: 1.25cm;
  orphans: 2;
  widows: 2;
}

p.subtitle {
  text-align: center;
  text-indent: 0;
  margin: 0 0 24pt 0;
}

h1.doctitle {
  font-size: 14pt;
  font-weight: bold;
  text-align: center;
  text-transform: uppercase;
  line-height: 1.5;
  margin: 0 0 12pt 0;
  page-break-after: avoid;
  break-after: avoid;
}

h2.frontmatter-title {
  font-size: 14pt;
  font-weight: bold;
  text-align: center;
  text-transform: uppercase;
  line-height: 1.5;
  margin: 24pt 0 18pt 0;
  page-break-after: avoid;
  break-after: avoid;
}

.chapter-head {
  page-break-before: always;
  break-before: page;
  page-break-inside: avoid;
  break-inside: avoid;
  padding-top: 36pt;
  margin: 0 0 36pt 0;
  text-align: center;
}

.chapter-label {
  font-size: 14pt;
  font-weight: bold;
  line-height: 1.5;
  text-transform: uppercase;
}

.table-group {
  page-break-inside: avoid;
  break-inside: avoid;
}

h2.chapter-title {
  font-size: 14pt;
  font-weight: bold;
  line-height: 1.5;
  text-align: center;
  text-transform: uppercase;
  margin: 36pt 0 0 0;
  page-break-after: avoid;
  break-after: avoid;
}

h3 {
  font-size: 12pt;
  font-weight: bold;
  text-align: left;
  line-height: 1.5;
  margin: 18pt 0 12pt 0;
  page-break-after: avoid;
  break-after: avoid;
}

h4 {
  font-size: 12pt;
  font-weight: bold;
  font-style: italic;
  text-align: left;
  line-height: 1.5;
  margin: 12pt 0 6pt 0;
  page-break-after: avoid;
  break-after: avoid;
}

ul, ol {
  margin: 0 0 6pt 0;
  padding-left: 1.9cm;
  text-align: justify;
}

li {
  margin: 0 0 3pt 0;
}

strong { font-weight: bold; }
em { font-style: italic; }

a {
  color: #000;
  text-decoration: none;
}

code {
  font-family: Consolas, "Courier New", monospace;
  font-size: 10pt;
  line-height: 1.2;
  hyphens: none;
}

pre {
  font-family: Consolas, "Courier New", monospace;
  font-size: 10pt;
  line-height: 1.25;
  text-align: left;
  text-indent: 0;
  background: #f7f7f7;
  border: 0.5pt solid #999;
  padding: 6pt 8pt;
  margin: 6pt 0 12pt 0;
  white-space: pre-wrap;
  overflow-wrap: break-word;
  page-break-inside: avoid;
  break-inside: avoid;
}

pre code {
  font-size: 10pt;
  background: none;
  border: 0;
  padding: 0;
}

table {
  width: 100%;
  border-collapse: collapse;
  margin: 6pt 0 12pt 0;
  font-size: 9.5pt;
  line-height: 1.25;
  text-align: left;
  page-break-inside: avoid;
  break-inside: avoid;
}

table.wide {
  font-size: 8pt;
}

table.wide th,
table.wide td {
  padding: 2pt 3pt;
}

thead {
  display: table-header-group;
}

tr {
  page-break-inside: avoid;
  break-inside: avoid;
}

th, td {
  padding: 3pt 4pt;
  vertical-align: top;
  overflow-wrap: break-word;
}

th {
  font-weight: bold;
  white-space: nowrap;
  border-top: 1pt solid #000;
  border-bottom: 0.75pt solid #000;
}

table.wide th {
  white-space: normal;
}

td {
  border-bottom: 0.4pt solid #aaa;
}

td:last-child {
  white-space: nowrap;
}

tbody tr:last-child td {
  border-bottom: 1pt solid #000;
}

.num {
  text-align: right;
}

hr {
  border: 0;
  border-top: 0.5pt solid #000;
  margin: 12pt 0 12pt 0;
}

blockquote {
  margin: 6pt 0 6pt 1.25cm;
}

blockquote p {
  text-indent: 0;
  font-size: 11pt;
  line-height: 1.2;
}
"""


# ---------------------------------------------------------------------------
# Inline Markdown
# ---------------------------------------------------------------------------

def _inline(text: str) -> str:
    """Render inline Markdown after escaping the source text."""
    placeholders: list[str] = []

    def keep_code(match: re.Match[str]) -> str:
        placeholders.append(f"<code>{match.group(1)}</code>")
        return f"\x00C{len(placeholders) - 1}\x00"

    out = html.escape(text, quote=False)
    out = re.sub(r"`([^`]+)`", keep_code, out)
    out = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda m: (
            f'<a href="{html.escape(html.unescape(m.group(2)), quote=True)}">'
            f"{m.group(1)}</a>"
        ),
        out,
    )
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(
        r"(?<![\w*])\*(?!\*)(.+?)(?<!\*)\*(?![\w*])",
        r"<em>\1</em>",
        out,
    )
    for index, snippet in enumerate(placeholders):
        out = out.replace(f"\x00C{index}\x00", snippet)
    return out


# ---------------------------------------------------------------------------
# Block Markdown
# ---------------------------------------------------------------------------

def _split_row(line: str) -> list[str]:
    row = line.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [cell.strip() for cell in row.split("|")]


def _is_separator(line: str) -> bool:
    if not line.lstrip().startswith("|"):
        return False
    cells = _split_row(line)
    return bool(cells) and all(
        re.fullmatch(r":?-{3,}:?", cell) for cell in cells
    )


def _looks_numeric(value: str) -> bool:
    text = re.sub(r"<[^>]+>", "", value)
    text = text.replace("&nbsp;", "").replace("`", "").replace("*", "").strip()
    if not text or text in {"-", "\u2013", "\u2014"}:
        return False
    return bool(
        re.fullmatch(
            r"[+\-\u2212\u2013\u2014]?\d[\d.,]*"
            r"(?:\s*(?:%|\u00b1\s*[\d.,]+|[\-\u2013\u2014]\s*[\d.,]+))?",
            text,
        )
    )


def _render_table(lines: list[str]) -> str:
    header = _split_row(lines[0])
    aligns: list[str] = []
    for cell in _split_row(lines[1]):
        cell = cell.strip()
        if cell.startswith(":") and cell.endswith(":"):
            aligns.append("center")
        elif cell.endswith(":"):
            aligns.append("right")
        else:
            aligns.append("left")

    rows: list[list[str]] = []
    for line in lines[2:]:
        cells = _split_row(line)
        if len(cells) < len(header):
            cells += [""] * (len(header) - len(cells))
        rows.append(cells[: len(header)])

    numeric: list[bool] = []
    for index in range(len(header)):
        values = [row[index] for row in rows if row[index].strip()]
        mostly_numeric = bool(values) and (
            sum(_looks_numeric(value) for value in values) / len(values) >= 0.6
        )
        numeric.append(aligns[index] == "right" or mostly_numeric)

    table_class = ' class="wide"' if len(header) >= 9 else ""
    parts = [f"<table{table_class}>", "<thead><tr>"]
    for index, cell in enumerate(header):
        cell_class = ' class="num"' if numeric[index] else ""
        parts.append(f"<th{cell_class}>{_inline(cell)}</th>")
    parts.append("</tr></thead><tbody>")
    for row in rows:
        parts.append("<tr>")
        for index, cell in enumerate(row):
            cell_class = ' class="num"' if numeric[index] else ""
            parts.append(f"<td{cell_class}>{_inline(cell)}</td>")
        parts.append("</tr>")
    parts.append("</tbody></table>")
    return "".join(parts)


def _attach_table(parts: list[str], table_html: str) -> None:
    """Keep a short lead-in paragraph with its table."""
    if (
        parts
        and parts[-1].startswith("<p")
        and 'class="subtitle"' not in parts[-1]
    ):
        lead_in = parts.pop()
        parts.append(f'<div class="table-group">{lead_in}{table_html}</div>')
    else:
        parts.append(table_html)


def _is_block_start(lines: list[str], index: int) -> bool:
    line = lines[index]
    if re.match(r"^#{1,6}\s+", line):
        return True
    if line.startswith("```"):
        return True
    if re.match(r"^\s*([-*_])\1{2,}\s*$", line):
        return True
    if re.match(r"^\s*[-*]\s+", line):
        return True
    if re.match(r"^\s*\d+\.\s+", line):
        return True
    if line.lstrip().startswith(">"):
        return True
    if (
        line.lstrip().startswith("|")
        and index + 1 < len(lines)
        and _is_separator(lines[index + 1])
    ):
        return True
    return False


def _render_heading(level: int, text: str) -> str:
    if level == 1:
        return f'<h1 class="doctitle">{_inline(text)}</h1>'
    if level == 2:
        match = re.match(r"^(\d+)\.\s+(.+)$", text)
        if match:
            number, title = match.groups()
            return (
                '<div class="chapter-head">'
                f'<div class="chapter-label">Chapter {number}</div>'
                f'<h2 class="chapter-title">{_inline(title)}</h2>'
                "</div>"
            )
        return f'<h2 class="frontmatter-title">{_inline(text)}</h2>'
    if level == 3:
        match = re.match(r"^(\d+(?:\.\d+)+)\.?\s+(.*)$", text)
        if match:
            text = f"{match.group(1)}. {match.group(2)}"
        return f"<h3>{_inline(text)}</h3>"
    return f"<h4>{_inline(text)}</h4>"


def markdown_to_html(markdown: str) -> str:
    lines = markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    parts: list[str] = []
    index = 0
    subtitle_pending = False

    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue

        fence = re.match(r"^```(\w*)\s*$", line)
        if fence:
            language = fence.group(1)
            index += 1
            body: list[str] = []
            while index < len(lines) and not re.match(r"^```\s*$", lines[index]):
                body.append(lines[index])
                index += 1
            if index < len(lines):
                index += 1
            class_attr = f' class="language-{language}"' if language else ""
            parts.append(
                f"<pre><code{class_attr}>"
                f"{html.escape(chr(10).join(body))}"
                "</code></pre>"
            )
            subtitle_pending = False
            continue

        heading = re.match(r"^(#{1,6})\s+(.*?)\s*$", line)
        if heading:
            level = len(heading.group(1))
            text = heading.group(2)
            parts.append(_render_heading(level, text))
            subtitle_pending = level == 1
            index += 1
            continue

        if (
            line.lstrip().startswith("|")
            and index + 1 < len(lines)
            and _is_separator(lines[index + 1])
        ):
            table_lines = [line]
            index += 1
            while index < len(lines) and lines[index].lstrip().startswith("|"):
                table_lines.append(lines[index])
                index += 1
            _attach_table(parts, _render_table(table_lines))
            subtitle_pending = False
            continue

        unordered = re.match(r"^\s*[-*]\s+(.*)$", line)
        ordered = re.match(r"^\s*\d+\.\s+(.*)$", line)
        if unordered or ordered:
            tag = "ul" if unordered else "ol"
            item_pattern = r"^\s*[-*]\s+(.*)$" if unordered else r"^\s*\d+\.\s+(.*)$"
            items: list[str] = []
            current: str | None = None
            while index < len(lines):
                candidate = lines[index]
                if not candidate.strip():
                    break
                match = re.match(item_pattern, candidate)
                if match:
                    if current is not None:
                        items.append(current)
                    current = match.group(1).strip()
                    index += 1
                    continue
                if (
                    current is not None
                    and re.match(r"^\s{2,}\S", candidate)
                    and not re.match(r"^\s*[-*]\s+", candidate)
                    and not re.match(r"^\s*\d+\.\s+", candidate)
                ):
                    current += " " + candidate.strip()
                    index += 1
                    continue
                break
            if current is not None:
                items.append(current)
            rendered = "".join(f"<li>{_inline(item)}</li>" for item in items)
            parts.append(f"<{tag}>{rendered}</{tag}>")
            subtitle_pending = False
            continue

        if line.lstrip().startswith(">"):
            quote: list[str] = []
            while index < len(lines) and lines[index].lstrip().startswith(">"):
                quote.append(re.sub(r"^\s*>\s?", "", lines[index]))
                index += 1
            parts.append(f"<blockquote><p>{_inline(' '.join(quote))}</p></blockquote>")
            subtitle_pending = False
            continue

        if re.match(r"^\s*([-*_])\1{2,}\s*$", line):
            parts.append("<hr>")
            index += 1
            subtitle_pending = False
            continue

        paragraph: list[str] = []
        while index < len(lines):
            candidate = lines[index]
            if not candidate.strip():
                break
            if paragraph and _is_block_start(lines, index):
                break
            paragraph.append(candidate.strip())
            index += 1
        css_class = ' class="subtitle"' if subtitle_pending else ""
        parts.append(f"<p{css_class}>{_inline(' '.join(paragraph))}</p>")
        subtitle_pending = False

    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Printing
# ---------------------------------------------------------------------------

def find_browser(explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit)
        if path.exists():
            return path
        raise SystemExit(f"Browser not found: {path}")

    for candidate in CHROME_CANDIDATES:
        path = Path(candidate)
        if path.exists():
            return path

    for name in ("chrome", "chrome.exe", "msedge", "msedge.exe"):
        found = shutil.which(name)
        if found:
            return Path(found)

    raise SystemExit(
        "Chrome or Edge was not found. Pass --browser PATH or set CHROME_PATH."
    )


def render_pdf(html_text: str, output: Path, browser: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="flowclassifier-pdf-") as tmp:
        tmp_dir = Path(tmp)
        html_path = tmp_dir / "report.html"
        html_path.write_text(html_text, encoding="utf-8")
        profile = tmp_dir / "profile"
        command = [
            str(browser),
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-pdf-header-footer",
            "--disable-extensions",
            "--no-first-run",
            "--no-default-browser-check",
            "--virtual-time-budget=5000",
            f"--user-data-dir={profile}",
            f"--print-to-pdf={output.resolve()}",
            html_path.resolve().as_uri(),
        ]
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=180,
        )
        if not output.exists() or output.stat().st_size < 10_000:
            details = (result.stderr or result.stdout or "").strip()
            raise SystemExit(
                "Chrome did not produce a usable PDF.\n"
                f"Exit code: {result.returncode}\n{details[-2000:]}"
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        default="docs/REPORT.md",
        help="Markdown source (default: docs/REPORT.md)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="PDF destination (default: input with .pdf suffix)",
    )
    parser.add_argument(
        "--browser",
        default=os.environ.get("CHROME_PATH"),
        help="Path to Chrome/Edge (default: auto-detect)",
    )
    parser.add_argument(
        "--keep-html",
        default=None,
        help="Also write the intermediate HTML to this path (debugging).",
    )
    args = parser.parse_args(argv)

    source = Path(args.input)
    if not source.exists():
        raise SystemExit(f"Input not found: {source}")

    markdown = source.read_text(encoding="utf-8")
    body = markdown_to_html(markdown)

    title_match = re.search(r"^#\s+(.+?)\s*$", markdown, re.MULTILINE)
    title = title_match.group(1) if title_match else source.stem

    document = (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        f"<title>{html.escape(title)}</title>\n"
        f"<style>\n{CSS}\n</style>\n"
        "</head>\n"
        "<body>\n"
        f"{body}\n"
        "</body>\n"
        "</html>\n"
    )

    if args.keep_html:
        debug_path = Path(args.keep_html)
        debug_path.parent.mkdir(parents=True, exist_ok=True)
        debug_path.write_text(document, encoding="utf-8")

    output = Path(args.output) if args.output else source.with_suffix(".pdf")
    browser = find_browser(args.browser)
    render_pdf(document, output, browser)

    size_kb = output.stat().st_size / 1024
    print(f"Wrote {output} ({size_kb:.1f} KB) using {browser.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
