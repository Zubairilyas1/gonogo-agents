"""Build the final report PDF from report.html.

    python docs/report/final/build_report.py

1. Chrome (headless) prints report.html to a PDF; internal links stay clickable.
2. The headings' pages are found in that PDF, written into the table of contents,
   and the HTML is printed again (two passes, so the page numbers are right).
3. Page numbers ("Page N of M") are stamped on every page except the title page,
   and a bookmark outline is added (one entry per section).
"""

import io
import re
import subprocess
import sys
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent
HTML = HERE / "report.html"
OUT = HERE / "gonogo-agents-final-report.pdf"
CHROME = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def chrome() -> str:
    for path in CHROME:
        if Path(path).is_file():
            return path
    sys.exit("Chrome or Edge not found")


def print_pdf(html: Path, pdf: Path) -> None:
    subprocess.run(
        [
            chrome(),
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            "--allow-file-access-from-files",
            f"--print-to-pdf={pdf}",
            html.as_uri(),
        ],
        check=True,
        capture_output=True,
        timeout=180,
    )


def headings(html: str) -> list[tuple[str, str, int]]:
    """(anchor id, title, level) for every h1/h2 with an id, in order."""
    found = []
    for m in re.finditer(r'<h([12]) id="([^"]+)"[^>]*>(.*?)</h\1>', html, re.S):
        title = re.sub(r"<[^>]+>", "", m.group(3)).strip()
        found.append((m.group(2), title, int(m.group(1))))
    return found


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def find_pages(pdf: Path, heads: list[tuple[str, str, int]]) -> dict[str, int]:
    """Page (1-based) on which each heading first appears after the contents pages."""
    texts = [norm(p.extract_text() or "") for p in PdfReader(pdf).pages]
    pages: dict[str, int] = {}
    start = 2  # skip the title page and the contents page(s)
    for anchor, title, _ in heads:
        key = norm(title)[:60]
        for i in range(start, len(texts)):
            if key in texts[i]:
                pages[anchor] = i + 1
                start = i
                break
    return pages


def fill_toc(html: str, pages: dict[str, int]) -> str:
    def repl(m: re.Match[str]) -> str:
        anchor = m.group(1)
        return f'<span class="pg" data-for="{anchor}">{pages.get(anchor, "")}</span>'

    return re.sub(r'<span class="pg" data-for="([^"]+)">[^<]*</span>', repl, html)


def stamp(src: Path, dst: Path, heads: list[tuple[str, str, int]], pages: dict[str, int]) -> None:
    reader = PdfReader(src)
    writer = PdfWriter()
    total = len(reader.pages)
    for i, source in enumerate(reader.pages):
        # Stamp the writer's copy: pypdf 7 refuses to merge into a page without a writer.
        page = writer.add_page(source)
        if i > 0:  # no number on the title page
            buf = io.BytesIO()
            w, h = float(page.mediabox.width), float(page.mediabox.height)
            c = canvas.Canvas(buf, pagesize=(w, h) if w else A4)
            c.setFont("Times-Roman", 9.5)
            c.drawCentredString(w / 2, 20, f"Page {i + 1} of {total}")
            c.setFont("Times-Italic", 9)
            c.drawString(48, h - 24, "gonogo-agents | CS4032 Semester Project | Final Report")
            c.setLineWidth(0.5)
            c.line(48, h - 29, w - 48, h - 29)
            c.save()
            buf.seek(0)
            page.merge_page(PdfReader(buf).pages[0])
    parents: dict[int, object] = {}
    for anchor, title, level in heads:
        if anchor not in pages:
            continue
        parent = parents.get(1) if level == 2 else None
        item = writer.add_outline_item(title=title, page_number=pages[anchor] - 1, parent=parent)
        if level == 1:
            parents[1] = item
    writer.add_metadata(
        {
            "/Title": "gonogo-agents: Final Report",
            "/Author": "Zubair Ilyas (24I-3142), Samiullah (24I-3070)",
            "/Subject": "CS4032 Software Construction and Development, Semester Project",
        }
    )
    writer.page_mode = "/UseOutlines"
    with dst.open("wb") as f:
        writer.write(f)


def main() -> None:
    html = HTML.read_text(encoding="utf-8")
    heads = headings(html)
    tmp_html = HERE / "_pass.html"
    tmp_pdf = HERE / "_pass.pdf"
    pages: dict[str, int] = {}
    for _ in range(2):  # second pass: page numbers in the contents do not move headings
        tmp_html.write_text(fill_toc(html, pages), encoding="utf-8")
        print_pdf(tmp_html, tmp_pdf)
        pages = find_pages(tmp_pdf, heads)
    tmp_html.write_text(fill_toc(html, pages), encoding="utf-8")
    print_pdf(tmp_html, tmp_pdf)
    stamp(tmp_pdf, OUT, heads, pages)
    tmp_html.unlink()
    tmp_pdf.unlink()
    missing = [t for a, t, _ in heads if a not in pages]
    print(f"wrote {OUT} ({len(PdfReader(OUT).pages)} pages); headings without a page: {missing}")


if __name__ == "__main__":
    main()
