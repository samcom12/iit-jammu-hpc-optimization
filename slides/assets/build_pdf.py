#!/usr/bin/env python3
"""Export HPC_Optimization_IIT_Jammu.html to a 36-page 16:9 PDF via WeasyPrint."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

import fitz  # PyMuPDF
import weasyprint


SLIDES_DIR = Path(__file__).resolve().parent.parent
DEFAULT_HTML = SLIDES_DIR / "HPC_Optimization_IIT_Jammu.html"
DEFAULT_PDF = SLIDES_DIR / "HPC_Optimization_IIT_Jammu.pdf"

EXPECTED_PAGES = 36
EXPECTED_WIDTH_PT = 13.333 * 72.0   # 959.98 pt (matches 13.333 x 7.5 in PPTX)
EXPECTED_HEIGHT_PT = 7.5 * 72.0     # 540.00 pt

# Print CSS overrides applied on top of the HTML's @media print rules
# so every slide fills 13.333in x 7.5in with readable fonts and no empty voids.
PRINT_CSS_OVERRIDE = """
@media print {
  @page {
    size: 13.333in 7.5in;
    margin: 0;
  }
  html, body {
    width: 13.333in !important;
    margin: 0 !important;
  }
  .deck-viewport {
    width: 13.333in !important;
  }
  .slide {
    width: 13.333in !important;
    height: 7.5in !important;
    padding: 0.30in 0.44in 0.26in !important;
    justify-content: space-between !important;
  }
  .slide-header {
    padding-bottom: 6pt !important;
    margin-bottom: 8pt !important;
  }
  .module-pill, .stage-step, .badge {
    display: inline-block !important;
    white-space: nowrap !important;
    font-size: 8.8pt !important;
  }
  .stage-bar {
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    align-items: center !important;
    gap: 5pt !important;
    white-space: nowrap !important;
  }
  h1 { font-size: 29pt !important; line-height: 1.14 !important; }
  h2 { font-size: 20.5pt !important; line-height: 1.18 !important; margin-bottom: 8pt !important; }
  h3 { font-size: 11.8pt !important; margin-bottom: 5pt !important; }
  p, li { font-size: 13.2pt !important; line-height: 1.44 !important; }
  li { margin-bottom: 5.5pt !important; }
  table { font-size: 11.4pt !important; }
  th { padding: 7pt 9pt !important; }
  td { padding: 6.5pt 9pt !important; }
  .slide-footer {
    font-size: 9.2pt !important;
    padding-top: 6pt !important;
    margin-top: 6pt !important;
  }
  .title-hero {
    display: flex !important;
    flex-direction: column;
    justify-content: center;
    flex: 1 1 auto !important;
    height: auto !important;
    gap: 11pt;
  }
  .title-hero > .module-pill {
    align-self: flex-start;
  }
  .subtitle {
    font-size: 14pt !important;
    line-height: 1.42 !important;
    max-width: 92% !important;
  }
  .presenter-bar {
    display: inline-block !important;
    width: auto !important;
    align-self: flex-start;
    padding: 7pt 12pt !important;
    font-size: 11.2pt !important;
  }
  .presenter-bar > * {
    margin-right: 6pt;
  }
  .kpi-row {
    display: flex !important;
    flex-direction: row;
    gap: 10pt;
    width: 100%;
    align-items: stretch;
  }
  .kpi {
    flex: 1 1 0;
    min-width: 0;
    width: auto;
    padding: 9pt 11pt;
  }
  .kpi .val { font-size: 23pt !important; }
  .kpi .lbl { font-size: 9.8pt !important; line-height: 1.3 !important; }
  .badge-strip {
    display: block !important;
    margin-top: 2pt;
  }
  .badge {
    margin: 0 7pt 5pt 0;
    padding: 4.5pt 9pt !important;
    vertical-align: top;
  }
  /* Center content vertically between header+h2 and footer instead of top-cramming */
  .content {
    flex: 1 1 auto !important;
    display: flex !important;
    flex-direction: column !important;
    justify-content: center !important;
    gap: 10pt !important;
  }
  /* Single-row multi-column content grids become equal-stretch flex rows centered vertically */
  .content.grid-2,
  .content.grid-3,
  .content.grid-60-40,
  .content.grid-65-35,
  .title-hero .grid-60-40 {
    display: flex !important;
    flex-direction: row !important;
    flex: 0 0 auto !important;
    margin-top: auto !important;
    margin-bottom: auto !important;
    align-items: stretch !important;
    gap: 12pt !important;
    width: 100% !important;
  }
  .title-hero .grid-60-40 {
    margin-top: 2pt !important;
    margin-bottom: 2pt !important;
  }
  .content.grid-2 > *,
  .content.grid-3 > * {
    flex: 1 1 0 !important;
    min-width: 0 !important;
  }
  .content.grid-60-40 > *:first-child,
  .title-hero .grid-60-40 > *:first-child {
    flex: 1.48 1 0 !important;
    min-width: 0 !important;
  }
  .content.grid-60-40 > *:last-child,
  .title-hero .grid-60-40 > *:last-child {
    flex: 1 1 0 !important;
    min-width: 0 !important;
  }
  .content.grid-65-35 > *:first-child {
    flex: 1.55 1 0 !important;
    min-width: 0 !important;
  }
  .content.grid-65-35 > *:last-child {
    flex: 1 1 0 !important;
    min-width: 0 !important;
  }
  /* Right-side stacked column inside grid-60-40 / grid-65-35 */
  .content.grid-60-40 > div:not(.card),
  .content.grid-65-35 > div:not(.card) {
    display: flex !important;
    flex-direction: column !important;
    justify-content: space-between !important;
    gap: 9pt !important;
  }
  .content.grid-60-40 > div:not(.card) > .card,
  .content.grid-65-35 > div:not(.card) > .card {
    flex: 1 1 auto !important;
  }
  .card {
    display: block !important;
    overflow: hidden;
    padding: 12pt 14pt !important;
  }
  .card > * + * {
    margin-top: 7pt;
  }
  /* Slide 5 nested 2x2 grid inside .content */
  .content > .grid-2 {
    display: block !important;
    width: 100% !important;
    overflow: hidden !important;
    flex: 0 0 auto !important;
    margin-top: auto !important;
    margin-bottom: auto !important;
  }
  .content > .grid-2 > .card {
    float: left !important;
    width: 48.6% !important;
    height: 158pt !important;
    margin: 0 0 11pt 0 !important;
    box-sizing: border-box !important;
  }
  .content > .grid-2 > .card:nth-child(2n+1) {
    clear: left !important;
  }
  .content > .grid-2 > .card:nth-child(2n) {
    margin-left: 2.8% !important;
  }
  .content > .grid-2 > .card p,
  .content > .grid-2 > .card li {
    font-size: 12.2pt !important;
    line-height: 1.38 !important;
  }
  .card svg {
    width: 100% !important;
    height: auto !important;
    max-height: 100%;
    display: block;
  }
  .chart-card {
    padding: 8pt !important;
    max-height: 5.05in !important;
  }
  .chart-card img {
    max-height: 4.80in !important;
    width: 100% !important;
    height: auto !important;
    object-fit: contain;
  }
  pre.prof {
    font-size: 9.2pt;
    line-height: 1.38 !important;
    padding: 8pt 10pt !important;
    max-width: 100%;
    box-sizing: border-box;
  }
}
"""


def _prepare_html_for_pdf(html_path: Path) -> str:
    """Prepare HTML for 13.333x7.5in WeasyPrint export with width-safe <pre> scaling."""
    import html as html_mod
    import re

    html_text = html_path.read_text(encoding="utf-8")
    # Ensure Slide 3 inline SVG has full width so right-edge labels never clip.
    html_text = html_text.replace(
        '<svg viewBox="0 0 480 265"',
        '<svg viewBox="0 0 520 265"',
        1,
    )
    html_text = html_text.replace(
        '<rect x="0" y="0" width="480" height="265"',
        '<rect x="0" y="0" width="520" height="265"',
        1,
    )

    # Size each <pre class="prof..."> dynamically so wide profiler tables stay single-line
    # while shorter code blocks render crisp and large.
    def _tune_pre(match: re.Match[str]) -> str:
        open_tag, body, close_tag = match.group(1), match.group(2), match.group(3)
        plain = html_mod.unescape(re.sub(r"<[^>]+>", "", body))
        lines = plain.splitlines() or [""]
        max_c = max(len(line) for line in lines)
        n_lines = len(lines)
        if max_c >= 88:
            pt = 7.6
        elif max_c >= 76:
            pt = 8.2
        elif max_c >= 66 or n_lines >= 12:
            pt = 8.9
        else:
            pt = 9.8
        if 'style="' in open_tag:
            open_tag = re.sub(r'style="([^"]*)"', rf'style="\1;font-size:{pt}pt !important;"', open_tag, count=1)
        else:
            open_tag = open_tag[:-1] + f' style="font-size:{pt}pt !important;">'
        return open_tag + body + close_tag

    html_text = re.sub(
        r'(<pre class="prof[^"]*">)(.*?)(</pre>)',
        _tune_pre,
        html_text,
        flags=re.S,
    )
    return html_text


def build_pdf(html_path: Path, pdf_path: Path) -> None:
    """Render HTML slides to PDF using WeasyPrint with print CSS overrides."""
    html_str = _prepare_html_for_pdf(html_path)
    html = weasyprint.HTML(string=html_str, base_url=str(html_path.parent))
    css = weasyprint.CSS(string=PRINT_CSS_OVERRIDE)
    html.write_pdf(str(pdf_path), stylesheets=[css])


def verify_pdf(pdf_path: Path, qa_dir: Path | None = None, pages: list[int] | None = None) -> bool:
    """Verify PDF page count and dimensions, and optionally render QA PNGs."""
    ok = True
    doc = fitz.open(str(pdf_path))
    try:
        page_count = len(doc)
        print(f"PDF: {pdf_path} ({pdf_path.stat().st_size:,} bytes), pages: {page_count}")
        if page_count != EXPECTED_PAGES:
            print(f"ERROR: Expected {EXPECTED_PAGES} pages, got {page_count}", file=sys.stderr)
            ok = False

        bad_dims = []
        for idx, page in enumerate(doc, start=1):
            rect = page.rect
            if abs(rect.width - EXPECTED_WIDTH_PT) > 2.0 or abs(rect.height - EXPECTED_HEIGHT_PT) > 2.0:
                bad_dims.append((idx, rect.width, rect.height))
        if bad_dims:
            print(f"ERROR: Unexpected page dimensions: {bad_dims}", file=sys.stderr)
            ok = False
        else:
            r0 = doc[0].rect
            print(f"Page dimensions OK: {r0.width:.1f} x {r0.height:.1f} pt")

        if qa_dir is not None:
            qa_dir.mkdir(parents=True, exist_ok=True)
            target_pages = pages if pages else list(range(1, page_count + 1))
            mat = fitz.Matrix(150 / 72.0, 150 / 72.0)
            for pno in target_pages:
                if 1 <= pno <= page_count:
                    pix = doc[pno - 1].get_pixmap(matrix=mat, alpha=False)
                    out_png = qa_dir / f"page_{pno:02d}.png"
                    pix.save(str(out_png))
            print(f"Rendered {len(target_pages)} QA PNG(s) to {qa_dir}")
    finally:
        doc.close()
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description="Build 16:9 PDF from HTML slides.")
    parser.add_argument("--html", type=Path, default=DEFAULT_HTML, help="Input HTML path")
    parser.add_argument("--pdf", type=Path, default=DEFAULT_PDF, help="Output PDF path")
    parser.add_argument("--qa-dir", type=Path, default=None, help="Optional directory for rendered PNGs")
    parser.add_argument("--pages", type=int, nargs="*", default=None, help="1-based page numbers to render")
    args = parser.parse_args()

    build_pdf(args.html, args.pdf)
    ok = verify_pdf(args.pdf, qa_dir=args.qa_dir, pages=args.pages)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
