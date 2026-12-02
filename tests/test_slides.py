"""Sanity tests for slides/HPC_Optimization_IIT_Jammu.{html,pptx,pdf} and assets."""

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SLIDES_DIR = REPO_ROOT / "slides"
SLIDES_HTML = SLIDES_DIR / "HPC_Optimization_IIT_Jammu.html"
SLIDES_PPTX = SLIDES_DIR / "HPC_Optimization_IIT_Jammu.pptx"
SLIDES_PDF = SLIDES_DIR / "HPC_Optimization_IIT_Jammu.pdf"


class TestSlidesDeck(unittest.TestCase):
    def test_slide_count_and_profiler_outputs_present(self) -> None:
        html = SLIDES_HTML.read_text(encoding="utf-8")
        slides = re.findall(r'<section class="slide[^"]*"', html)
        self.assertEqual(len(slides), 36)

        # Ensure no raw markdown backticks remain inside slide HTML sections
        body_section = html.split("<script>")[0]
        self.assertNotIn("`", body_section)

        for expected in [
            "Samir Shaikh",
            "Scientist, HPC-Tech Group, C-DAC Pune",
            "samirs@cdac.in",
            "7.58",
            "8.35",
            "7.99",
            "10.66",
            "79.95",
            "50.91",
            "337.22",
            "15.72",
            "25,809",
            "6,411",
            "Wait + Recv. PME F",
            "DICPCG",
        ]:
            self.assertIn(expected, html, f"Missing expected benchmark figure: {expected}")

    def test_pptx_pdf_and_charts_exist(self) -> None:
        for asset in [
            "01_roofline_contrast.png",
            "02_openfoam_scaling.png",
            "03_gromacs_hybrid_wallcycle.png",
            "04_gromacs_a100_offload.png",
        ]:
            p = SLIDES_DIR / "assets" / asset
            self.assertTrue(p.is_file() and p.stat().st_size > 10_000, f"Missing/empty chart: {p}")

        self.assertTrue(SLIDES_PPTX.is_file() and SLIDES_PPTX.stat().st_size > 100_000)
        self.assertTrue(SLIDES_PDF.is_file() and SLIDES_PDF.stat().st_size > 100_000)
        self.assertTrue(SLIDES_PDF.read_bytes().startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
