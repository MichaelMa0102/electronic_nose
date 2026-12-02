import csv
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ARCHIVE = Path(__file__).resolve().parents[1] / "electronic_nose_10_trials_github_update"
SUMMARY = Path("data/processed/orange_trials_10_summary.csv")


class OrangeTrialAnalysisTest(unittest.TestCase):
    def test_reproduces_all_ten_trials_and_reports_synchronized_humidity(self):
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            result = subprocess.run(
                [sys.executable, str(ARCHIVE / "ml/analyze_orange_trials.py"),
                 "--output-dir", str(output_dir)],
                cwd=output_dir,
                env={**os.environ, "MPLBACKEND": "Agg"},
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            with (output_dir / SUMMARY).open(newline="", encoding="utf-8") as file:
                actual = list(csv.DictReader(file))
            self.assertTrue((output_dir / "figures/orange_10_trials_gas_drop.svg").is_file())

        with (ARCHIVE / SUMMARY).open(newline="", encoding="utf-8") as file:
            archived = list(csv.DictReader(file))
        self.assertEqual([row["trial_id"] for row in actual],
                         [f"orange_{i:03d}" for i in range(1, 11)])
        for row, original in zip(actual, archived):
            with self.subTest(trial_id=row["trial_id"]):
                for field in ("gas_drop_pct", "humidity_increase_pp"):
                    self.assertAlmostEqual(float(row[field]), float(original[field]))

        trial_008 = actual[7]
        self.assertAlmostEqual(float(trial_008["humidity_at_min_gas_pct"]), 61.725)
        self.assertAlmostEqual(float(trial_008["humidity_at_min_gas_increase_pp"]), 17.1935517241)
        self.assertEqual(int(trial_008["humidity_peak_delay_ms"]), 90354)
