"""Sanity tests for slides/HPC_Optimization_IIT_Jammu.html."""

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SLIDES_HTML = REPO_ROOT / "slides" / "HPC_Optimization_IIT_Jammu.html"


class TestSlidesDeck(unittest.TestCase):
    def test_slide_count_and_profiler_outputs_present(self) -> None:
        html = SLIDES_HTML.read_text(encoding="utf-8")
        slides = re.findall(r'<section class="slide[^"]*"', html)
        self.assertEqual(len(slides), 36)

        # Verify key verbatim cluster profiler figures are embedded
        for expected in [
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


if __name__ == "__main__":
    unittest.main()
