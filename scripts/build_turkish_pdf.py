"""Render the Turkish class report to PDF.

Usage:
    python scripts/build_turkish_pdf.py

Source: docs/SUNUM_TR.md
Output: docs/SUNUM_TR.pdf

The HTML is printed with the Chrome/Edge already installed on the machine.
Images are embedded as data URIs so the temporary HTML is self-contained.
"""
from __future__ import annotations

import argparse
import base64
import html
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "SUNUM_TR.md"
OUTPUT = ROOT / "docs" / "SUNUM_TR.pdf"

CHROME_CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)

CSS = r"""
@page {
  size: A4;
  margin: 17mm 17mm 18mm 17mm;
}

* { box-sizing: border-box; }

html {
  font-size: 10.6pt;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}

body {
  margin: 0;
  font-family: "Times New Roman", "Liberation Serif", serif;
  font-size: 10.6pt;
  line-height: 1.42;
  color: #111;
  text-align: justify;
  hyphens: auto;
}

.cover {
  text-align: center;
  padding-top: 36mm;
  page-break-after: avoid;
}

h1.doctitle {
  font-size: 25pt;
  line-height: 1.18;
  color: #1f3864;
  margin: 0 0 7pt 0;
  letter-spacing: 0.2pt;
}

h1.doctitle::after {
  content: "";
  display: block;
  width: 52mm;
  border-bottom: 2.2pt solid #1f3864;
  margin: 9mm auto 0 auto;
}

p.subtitle {
  font-size: 14pt;
  color: #333;
  margin: 8mm 0 0 0;
  line-height: 1.35;
}

p.meta {
  margin-top: 22mm;
  font-size: 10.5pt;
  color: #666;
}

.pagebreak {
  page-break-before: always;
  break-before: page;
}

h2 {
  font-size: 14.2pt;
  color: #1f3864;
  margin: 13pt 0 5pt 0;
  padding-bottom: 2.5pt;
  border-bottom: 1.3pt solid #1f3864;
  page-break-after: avoid;
  break-after: avoid;
}

h3 {
  font-size: 11.6pt;
  color: #1f3864;
  margin: 9pt 0 3pt 0;
  page-break-after: avoid;
  break-after: avoid;
}

p {
  margin: 0 0 5.5pt 0;
  orphans: 2;
  widows: 2;
}

ul, ol {
  margin: 0 0 6pt 0;
  padding-left: 18pt;
}

li {
  margin: 0 0 2.5pt 0;
}

strong { color: #111; }

code {
  font-family: "Consolas", "Courier New", monospace;
  font-size: 9.2pt;
  background: #f2f2f2;
  padding: 0 2pt;
  border-radius: 2pt;
}

table {
  width: 100%;
  border-collapse: collapse;
  margin: 5pt 0 9pt 0;
  font-size: 8.55pt;
  line-height: 1.28;
  page-break-inside: avoid;
  break-inside: avoid;
}

thead { display: table-header-group; }

th {
  background: #dbe5f1;
  color: #1f3864;
  font-weight: bold;
  text-align: left;
  border: 0.55pt solid #8ea9c9;
  padding: 3.2pt 4pt;
}

td {
  border: 0.55pt solid #b4c6e7;
  padding: 2.8pt 4pt;
  vertical-align: top;
}

tr { page-break-inside: avoid; break-inside: avoid; }

figure {
  margin: 7pt 0 9pt 0;
  text-align: center;
  page-break-inside: avoid;
  break-inside: avoid;
}

figure img {
  max-width: 100%;
  max-height: 125mm;
  object-fit: contain;
  border: 0.5pt solid #cfcfcf;
}

figcaption {
  margin-top: 3pt;
  font-size: 8.3pt;
  color: #555;
  font-style: italic;
  text-align: center;
}

blockquote {
  margin: 6pt 0;
  padding: 5pt 8pt;
  border-left: 3pt solid #8ea9c9;
  background: #f5f8fc;
  color: #222;
}

hr {
  border: none;
  border-top: 0.6pt solid #cccccc;
  margin: 8pt 0;
}

a { color: #1f3864; text-decoration: none; }
"""


def inline(text: str) -> str:
    """Escape text and apply a small, predictable Markdown inline subset."""
    out = html.escape(text.strip())
    codes: list[str] = []

    def keep_code(match: re.Match[str]) -> str:
        codes.append(match.group(1))
        return f"\x00{len(codes) - 1}\x00"

    out = re.sub(r"`([^`]+)`", keep_code, out)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(
        r"(?<![\w*])\*(?!\*)(.+?)(?<!\*)\*(?![\w*])",
        r"<em>\1</em>",
        out,
    )
    out = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        r'<a href="\2">\1</a>',
        out,
    )
    for index, code in enumerate(codes):
        out = out.replace(
            f"\x00{index}\x00", f"<code>{code}</code>"
        )
    return out


def _split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _is_separator(line: str) -> bool:
    cells = _split_row(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells)


def render_table(lines: list[str]) -> str:
    header = _split_row(lines[0])
    body = [_split_row(line) for line in lines[1:] if not _is_separator(line)]
    parts = ["<table>", "<thead><tr>"]
    parts.extend(f"<th>{inline(cell)}</th>" for cell in header)
    parts.append("</tr></thead><tbody>")
    for row in body:
        parts.append("<tr>")
        parts.extend(f"<td>{inline(cell)}</td>" for cell in row)
        parts.append("</tr>")
    parts.append("</tbody></table>")
    return "".join(parts)


def _mime_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        return "image/jpeg"
    if suffix == ".svg":
        return "image/svg+xml"
    return "image/png"


def _resolve_image(raw_path: str, source_dir: Path) -> Path:
    path = Path(raw_path)
    candidates = [path] if path.is_absolute() else [source_dir / path, ROOT / path]
    for candidate in candidates:
        if candidate.exists():
            return candidate.resolve()
    raise FileNotFoundError(f"Image not found: {raw_path}")


def image_html(alt: str, raw_path: str, source_dir: Path) -> str:
    path = _resolve_image(raw_path, source_dir)
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    source = f"data:{_mime_type(path)};base64,{encoded}"
    return (
        "<figure>"
        f'<img src="{source}" alt="{html.escape(alt)}">'
        f"<figcaption>{inline(alt)}</figcaption>"
        "</figure>"
    )


def _is_block_start(lines: list[str], index: int) -> bool:
    line = lines[index]
    return (
        not line.strip()
        or line.startswith("#")
        or line.startswith("<!--")
        or line.startswith("> ")
        or line.startswith("|")
        or re.match(r"^\s*!\[.*?\]\(.*?\)\s*$", line) is not None
        or re.match(r"^\s*[-*]\s+", line) is not None
        or re.match(r"^\s*\d+\.\s+", line) is not None
    )


def markdown_to_html(markdown: str, source_dir: Path) -> str:
    lines = markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    index = 0
    parts: list[str] = []

    # Cover: title, subtitle, meta.
    while index < len(lines) and not lines[index].strip():
        index += 1
    if index < len(lines) and lines[index].startswith("# "):
        title = lines[index][2:].strip()
        index += 1
        while index < len(lines) and not lines[index].strip():
            index += 1
        subtitle = ""
        if index < len(lines) and lines[index].startswith("## "):
            subtitle = lines[index][3:].strip()
            index += 1
        while index < len(lines) and not lines[index].strip():
            index += 1
        meta = ""
        if index < len(lines) and lines[index].startswith("> "):
            meta_lines = []
            while index < len(lines) and lines[index].startswith("> "):
                meta_lines.append(lines[index][2:].strip())
                index += 1
            meta = " ".join(meta_lines)
        parts.append('<section class="cover">')
        parts.append(f'<h1 class="doctitle">{inline(title)}</h1>')
        if subtitle:
            parts.append(f'<p class="subtitle">{inline(subtitle)}</p>')
        if meta:
            parts.append(f'<p class="meta">{inline(meta)}</p>')
        parts.append("</section>")

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped:
            index += 1
            continue

        if stripped in {"<!-- pagebreak -->", "<!--pagebreak-->"}:
            parts.append('<div class="pagebreak"></div>')
            index += 1
            continue

        if stripped.startswith("# "):
            parts.append(f"<h1>{inline(stripped[2:])}</h1>")
            index += 1
            continue
        if stripped.startswith("## "):
            parts.append(f"<h2>{inline(stripped[3:])}</h2>")
            index += 1
            continue
        if stripped.startswith("### "):
            parts.append(f"<h3>{inline(stripped[4:])}</h3>")
            index += 1
            continue
        if stripped.startswith("#### "):
            parts.append(f"<h4>{inline(stripped[5:])}</h4>")
            index += 1
            continue

        image_match = re.match(r"^\s*!\[(.*?)\]\((.*?)\)\s*$", line)
        if image_match:
            parts.append(
                image_html(image_match.group(1), image_match.group(2), source_dir)
            )
            index += 1
            continue

        if stripped.startswith("|") and index + 1 < len(lines):
            table_lines = [line]
            index += 1
            while index < len(lines) and lines[index].strip().startswith("|"):
                table_lines.append(lines[index])
                index += 1
            parts.append(render_table(table_lines))
            continue

        if re.match(r"^\s*[-*]\s+", line):
            items = []
            while index < len(lines) and re.match(r"^\s*[-*]\s+", lines[index]):
                items.append(re.sub(r"^\s*[-*]\s+", "", lines[index]).strip())
                index += 1
            parts.append("<ul>" + "".join(f"<li>{inline(item)}</li>" for item in items) + "</ul>")
            continue

        if re.match(r"^\s*\d+\.\s+", line):
            items = []
            while index < len(lines) and re.match(r"^\s*\d+\.\s+", lines[index]):
                items.append(re.sub(r"^\s*\d+\.\s+", "", lines[index]).strip())
                index += 1
            parts.append("<ol>" + "".join(f"<li>{inline(item)}</li>" for item in items) + "</ol>")
            continue

        if stripped.startswith("> "):
            quote = []
            while index < len(lines) and lines[index].strip().startswith("> "):
                quote.append(lines[index].strip()[2:].strip())
                index += 1
            parts.append(f"<blockquote>{inline(' '.join(quote))}</blockquote>")
            continue

        if stripped == "---":
            parts.append("<hr>")
            index += 1
            continue

        paragraph = [stripped]
        index += 1
        while index < len(lines) and not _is_block_start(lines, index):
            paragraph.append(lines[index].strip())
            index += 1
        parts.append(f"<p>{inline(' '.join(paragraph))}</p>")

    return "\n".join(parts)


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
    raise SystemExit("Chrome or Edge not found. Pass --browser PATH or set CHROME_PATH.")


def render_pdf(document: str, output: Path, browser: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="flowclassifier-tr-pdf-") as tmp:
        tmp_dir = Path(tmp)
        html_path = tmp_dir / "sunum_tr.html"
        html_path.write_text(document, encoding="utf-8")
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
            "--virtual-time-budget=10000",
            f"--user-data-dir={profile}",
            f"--print-to-pdf={output.resolve()}",
            html_path.resolve().as_uri(),
        ]
        result = subprocess.run(command, capture_output=True, text=True, timeout=240)
        if not output.exists() or output.stat().st_size < 10_000:
            details = (result.stderr or result.stdout or "").strip()
            raise SystemExit(
                "Chrome did not produce a usable PDF.\n"
                f"Exit code: {result.returncode}\n{details[-2000:]}"
            )


def build_document(body: str, title: str) -> str:
    return (
        "<!doctype html>\n"
        '<html lang="tr">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        f"<title>{html.escape(title)}</title>\n"
        f"<style>{CSS}</style>\n"
        "</head>\n"
        f"<body>\n{body}\n</body>\n</html>\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(SOURCE))
    parser.add_argument("--output", default=str(OUTPUT))
    parser.add_argument("--browser", default=os.environ.get("CHROME_PATH"))
    parser.add_argument("--keep-html", default=None)
    args = parser.parse_args()

    source = Path(args.input)
    if not source.exists():
        raise SystemExit(f"Input not found: {source}")
    markdown = source.read_text(encoding="utf-8")
    body = markdown_to_html(markdown, source.parent)
    title_match = re.search(r"^#\s+(.+?)\s*$", markdown, re.MULTILINE)
    title = title_match.group(1) if title_match else source.stem
    document = build_document(body, title)

    if args.keep_html:
        Path(args.keep_html).write_text(document, encoding="utf-8")
        print(f"[html] {args.keep_html}")

    browser = find_browser(args.browser)
    output = Path(args.output)
    print(f"[browser] {browser}")
    print(f"[pdf] {output}")
    render_pdf(document, output, browser)

    data = output.read_bytes()
    pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
    print(f"[done] {output} ({output.stat().st_size:,} bytes, ~{pages} pages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
