"""Unit tests for 01_openfoam_lab/scripts/parse_times.py."""

import csv
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PARSER_PATH = REPO_ROOT / "01_openfoam_lab" / "scripts" / "parse_times.py"
REF_DIR = REPO_ROOT / "reference_results" / "openfoam"

SPEC = importlib.util.spec_from_file_location("parse_times", PARSER_PATH)
assert SPEC and SPEC.loader
parse_times = importlib.util.module_from_spec(SPEC)
sys.modules["parse_times"] = parse_times
SPEC.loader.exec_module(parse_times)


class TestParseOpenFOAMTimes(unittest.TestCase):
    def test_parse_reference_logs_and_speedup(self) -> None:
        logs = sorted(REF_DIR.glob("*.log"))
        self.assertEqual(len(logs), 4)
        runs = [parse_times.parse_openfoam_log(p) for p in logs]
        parse_times.compute_speedups(runs, baseline_idx=0)

        self.assertEqual(runs[0].nprocs, 48)
        self.assertEqual(runs[0].iterations, 300)
        self.assertAlmostEqual(runs[0].exec_time_s, 7.58)
        self.assertAlmostEqual(runs[0].speedup, 1.0)
        self.assertTrue(runs[0].completed)

        self.assertEqual(runs[2].label, "03_scotch_pinned_48c")
        self.assertAlmostEqual(runs[2].exec_time_s, 7.99)
        self.assertGreater(runs[3].exec_time_s, runs[2].exec_time_s)
        self.assertEqual(runs[3].nprocs, 24)

    def test_incomplete_single_step_log_and_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            run_dir = tmp / "partial_run"
            run_dir.mkdir()
            log_file = run_dir / "log.simpleFoam"
            log_file.write_text(
                "nProcs : 4\nTime = 1\nExecutionTime = 2.5 s  ClockTime = 3 s\n",
                encoding="utf-8",
            )

            resolved = parse_times.resolve_log_paths([str(run_dir)])
            self.assertEqual(resolved, [log_file])

            parsed = parse_times.parse_openfoam_log(log_file)
            self.assertEqual(parsed.label, "partial_run")
            self.assertEqual(parsed.nprocs, 4)
            self.assertFalse(parsed.completed)
            self.assertIsNone(parsed.avg_step_s)

            csv_out = tmp / "out.csv"
            parse_times.write_csv([parsed], csv_out)
            with csv_out.open(encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["label"], "partial_run")
            self.assertEqual(rows[0]["completed"], "False")

            svg_out = tmp / "out.svg"
            parse_times.write_plot([parsed], svg_out)
            self.assertTrue(svg_out.is_file())
            self.assertIn("<svg", svg_out.read_text(encoding="utf-8"))

    def test_missing_timing_raises_value_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_log = Path(tmpdir) / "empty.log"
            bad_log.write_text("Create time\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                parse_times.parse_openfoam_log(bad_log)


if __name__ == "__main__":
    unittest.main()
