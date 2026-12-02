"""Unit tests for 02_gromacs_lab/scripts/parse_mdlog.py."""

import csv
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PARSER_PATH = REPO_ROOT / "02_gromacs_lab" / "scripts" / "parse_mdlog.py"
REF_DIR = REPO_ROOT / "reference_results" / "gromacs"

SPEC = importlib.util.spec_from_file_location("parse_mdlog", PARSER_PATH)
assert SPEC and SPEC.loader
parse_mdlog = importlib.util.module_from_spec(SPEC)
sys.modules["parse_mdlog"] = parse_mdlog
SPEC.loader.exec_module(parse_mdlog)


class TestParseGROMACSLog(unittest.TestCase):
    def test_parse_reference_logs_including_split_pme_and_a100(self) -> None:
        logs = sorted(REF_DIR.glob("*.log"))
        self.assertEqual(len(logs), 8)
        runs = [parse_mdlog.parse_mdlog(p) for p in logs]
        parse_mdlog.compute_speedups(runs, baseline_idx=0)

        # 48 MPI x 1 OpenMP (32 PP + 16 PME split with asterisk labels)
        self.assertEqual(runs[0].hybrid_tag, "48x1")
        self.assertEqual(runs[0].simd, "AVX_512")
        self.assertAlmostEqual(runs[0].ns_per_day, 79.946)
        self.assertAlmostEqual(runs[0].pct("Force"), 48.7)
        self.assertAlmostEqual(runs[0].pct("PME mesh"), 28.3)

        # 6 MPI x 8 OpenMP with -npme 1 (5 PP + 1 PME bottleneck)
        self.assertEqual(runs[4].label, "05_6mpi_8omp_npme1")
        self.assertAlmostEqual(runs[4].pct("PME mesh"), 14.2)
        self.assertAlmostEqual(runs[4].pct("Wait + Recv. PME F"), 34.8)

        # Real A100 GPU-resident run on rkgpu001
        self.assertEqual(runs[7].label, "08_a100_gpu_resident")
        self.assertEqual(runs[7].gpus_selected, 1)
        self.assertEqual(runs[7].simd, "AVX_512")
        self.assertAlmostEqual(runs[7].ns_per_day, 337.219)
        self.assertAlmostEqual(runs[7].pct("PME GPU mesh"), 10.4)

    def test_resolve_dir_and_write_csv_and_svg(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            run_dir = tmp / "6mpi_8omp"
            run_dir.mkdir()
            mdlog = run_dir / "md.log"
            mdlog.write_text(
                (REF_DIR / "02_6mpi_8omp.log").read_text(encoding="utf-8"),
                encoding="utf-8",
            )

            resolved = parse_mdlog.resolve_mdlogs([str(run_dir)])
            self.assertEqual(resolved, [mdlog])

            parsed = parse_mdlog.parse_mdlog(mdlog)
            self.assertEqual(parsed.label, "6mpi_8omp")
            self.assertEqual(parsed.mpi_ranks, 6)
            self.assertEqual(parsed.omp_threads, 8)

            csv_out = tmp / "gromacs.csv"
            parse_mdlog.write_csv([parsed], csv_out)
            with csv_out.open(encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["simd"], "AVX_512")

            svg_out = tmp / "gromacs.svg"
            parse_mdlog.write_plot([parsed], svg_out)
            self.assertTrue(svg_out.is_file())
            self.assertIn("<svg", svg_out.read_text(encoding="utf-8"))

    def test_missing_performance_raises_value_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad = Path(tmpdir) / "md.log"
            bad.write_text("GROMACS version: 2026.1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                parse_mdlog.parse_mdlog(bad)


if __name__ == "__main__":
    unittest.main()
