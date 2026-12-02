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
EXPECTED_WIDTH_PT = 16 * 72.0   # 1152 pt
EXPECTED_HEIGHT_PT = 9 * 72.0   # 648 pt

# Print CSS overrides applied on top of the HTML's @media print rules
# so the HTML source remains untouched while every slide fits 16in x 9in cleanly.
PRINT_CSS_OVERRIDE = """
@media print {
  @page {
    size: 16in 9in;
    margin: 0;
  }
  .title-hero {
    display: flex !important;
    flex-direction: column;
    justify-content: center;
    flex: 1 1 auto;
    height: auto !important;
    gap: 14pt;
  }
  .title-hero > .module-pill {
    align-self: flex-start;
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
  .badge-strip {
    display: block !important;
    margin-top: 2pt;
  }
  .badge {
    display: inline-block;
    margin: 0 7pt 6pt 0;
    vertical-align: top;
  }
  .card {
    display: block !important;
    overflow: hidden;
  }
  .card > * + * {
    margin-top: 6pt;
  }
  .title-hero .card {
    max-width: 9.8in !important;
    width: 100%;
  }
  /* WeasyPrint miscalculates multi-row CSS Grid heights inside flex columns (Slide 5). */
  .content > .grid-2 {
    display: block !important;
    width: 100%;
  }
  .content > .grid-2 > .card {
    display: inline-block !important;
    vertical-align: top;
    width: 48.5%;
    min-height: 155pt;
    margin: 0 0 14pt 0 !important;
    box-sizing: border-box;
  }
  .content > .grid-2 > .card:nth-child(2n) {
    margin-left: 2% !important;
  }
  .card svg {
    width: 100% !important;
    height: auto !important;
    max-height: 100%;
    display: block;
  }
  pre.prof {
    font-size: 8.8pt !important;
    line-height: 1.35 !important;
    padding: 7pt 9pt !important;
    max-width: 100%;
    box-sizing: border-box;
  }
}
"""


def _prepare_html_for_pdf(html_path: Path) -> str:
    """Read HTML and widen Slide 3's inline SVG viewBox in memory so labels do not clip."""
    html_text = html_path.read_text(encoding="utf-8")
    # Slide 3 SVG text labels extend past x=480 under DejaVu Sans; widen viewBox in memory only.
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
            if abs(rect.width - EXPECTED_WIDTH_PT) > 1.0 or abs(rect.height - EXPECTED_HEIGHT_PT) > 1.0:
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
