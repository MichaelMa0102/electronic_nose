import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

from train_baseline import CLASSES, train
from trial_features import MEASUREMENT_COLUMNS, TrialTiming, extract_features


SCRIPT_DIR = Path(__file__).resolve().parent
TIMING = TrialTiming(100_000, 200_000, 50_000, 90_000, 300_000)
HOLDOUT = "2026-12-04"


class ControlledBaselineTest(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.directory = Path(scratch.name)
        self.manifest = self.directory / "manifest.csv"
        self.rows = []
        for day in range(1, 5):
            for class_index, label in enumerate(CLASSES):
                trial_id = f"day{day}_{label}"
                path = self.directory / f"{trial_id}.csv"
                self.write_fixture(path, day, class_index)
                self.rows.append({
                    "trial_id": trial_id, "path": path.name, "label": label,
                    "day_id": f"2026-12-0{day}", "block_id": f"b{day}",
                    "baseline_start_ms": TIMING.baseline_start_ms,
                    "baseline_end_ms": TIMING.baseline_end_ms,
                    "exposure_start_ms": TIMING.exposure_start_ms,
                    "recovery_start_ms": TIMING.recovery_start_ms, "end_ms": TIMING.end_ms,
                })

    @staticmethod
    def write_fixture(path, day, class_index):
        base = 330_000 + day * 1000
        drop_pct = [58, 5, 27][class_index]
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(MEASUREMENT_COLUMNS)
            for ms in range(0, 300_001, 2_000):
                exposed = 100_000 <= ms < 200_000
                recovering = 200_000 <= ms < 260_000
                gas = base * (1 - drop_pct / 100 * (exposed + 0.2 * recovering))
                humidity = 50 + [6, 0, 8][class_index] * exposed
                writer.writerow([ms, 24 + 0.1 * class_index * exposed, humidity, 1012, gas])

    def save_manifest(self):
        pd.DataFrame.from_records(self.rows).to_csv(self.manifest, index=False)

    def predict_with_saved_model(self, result_dir):
        process = subprocess.run([
            sys.executable, str(SCRIPT_DIR / "predict_trial.py"), str(self.directory / result_dir / "model.joblib"),
            str(self.directory / "day4_orange_peel.csv"),
            "--exposure-start-ms", "100000", "--recovery-start-ms", "200000",
            "--baseline-start-ms", "50000", "--baseline-end-ms", "90000", "--end-ms", "300000",
        ], capture_output=True, text=True, check=True)
        return json.loads(process.stdout)

    def test_binary_scores_humidity_only_on_the_fixed_holdout(self):
        self.save_manifest()
        result = train(self.manifest, self.directory / "binary", CLASSES[:2], [HOLDOUT])
        self.assertNotIn(HOLDOUT, result["training_days"])
        self.assertEqual(result["training_trials"], 6)
        self.assertEqual(result["holdout_trials"], 3)
        paired = result["paired_orange_vs_dry"]
        self.assertEqual(paired["training"]["complete_pairs"], 3)
        self.assertEqual(paired["fixed_holdout"]["complete_pairs"], 1)
        self.assertAlmostEqual(paired["training"]["median_peak_drop_difference_pp"], 53.0)
        challenge = result["holdout"]["gas"]["unseen_humidity_challenge"]
        self.assertEqual(challenge["trials"], 1)
        predicted = pd.read_csv(self.directory / "binary/held_out_predictions.csv")
        self.assertEqual(set(predicted.loc[predicted["split"].eq("fixed_holdout"), "day_id"]), {HOLDOUT})
        self.assertTrue(predicted["trial_id"].is_unique)

    def test_three_class_fit_and_prediction_accept_the_same_windows(self):
        self.save_manifest()
        result = train(self.manifest, self.directory / "three", CLASSES, [HOLDOUT])
        self.assertEqual(result["training_trials"], 9)
        self.assertEqual(sum(map(sum, result["holdout"]["gas"]["confusion_matrix"])), 3)
        predicted = self.predict_with_saved_model("three")
        self.assertEqual(set(predicted["class_scores"]), set(CLASSES))
        self.assertAlmostEqual(sum(predicted["class_scores"].values()), 1.0)
        self.assertAlmostEqual(predicted["features"]["gas_peak_drop_pct"], 58.0)

    def test_frozen_threshold_keeps_rejections_in_report_denominators(self):
        self.save_manifest()
        result = train(self.manifest, self.directory / "threshold", CLASSES[:2], [HOLDOUT], min_score=1.0)
        holdout = result["holdout"]["gas"]
        self.assertEqual(holdout["rejected"], 2)
        self.assertEqual(holdout["confusion_matrix"], [[0, 0, 1], [0, 0, 1]])
        self.assertEqual(holdout["balanced_accuracy"], 0.0)
        self.assertEqual(holdout["unseen_humidity_challenge"]["rejected"], 1)
        predicted = self.predict_with_saved_model("threshold")
        self.assertEqual(predicted["minimum_gas_score"], 1.0)
        self.assertEqual(predicted["predicted_condition"], "uncertain")

    def test_one_class_or_replay_is_rejected(self):
        self.rows = [row for row in self.rows if row["label"] == "orange_peel"]
        self.save_manifest()
        with self.assertRaisesRegex(ValueError, r"dry_sham=0 day"):
            train(self.manifest, self.directory / "missing-control", CLASSES, [])
        self.rows[0]["source"] = "replay"
        self.save_manifest()
        with self.assertRaisesRegex(ValueError, "source=serial"):
            train(self.manifest, self.directory / "replay", CLASSES, [])

    def test_duplicate_measurements_and_exposure_gap_are_rejected(self):
        self.rows[1]["path"] = self.rows[0]["path"]
        self.save_manifest()
        with self.assertRaisesRegex(ValueError, "identical measurement data"):
            train(self.manifest, self.directory / "duplicate", CLASSES, [])
        raw = self.directory / "day1_orange_peel.csv"
        incomplete = pd.read_csv(raw)
        incomplete = incomplete[~incomplete["elapsed_ms"].between(120_000, 131_000)]
        incomplete.to_csv(raw, index=False)
        with self.assertRaisesRegex(ValueError, r"exposure .* gap"):
            extract_features(raw, TIMING)


if __name__ == "__main__":
    unittest.main()
