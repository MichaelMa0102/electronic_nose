import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import joblib
import pandas as pd

from blind_validation import BINARY, freeze, predict, prepare, reveal
from train_baseline import FOUR_CLASSES, MODEL_NAME, train
from trial_features import MEASUREMENT_COLUMNS


class BlindValidationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name)
        dev = cls.root / "development"
        dev.mkdir()
        records = [
            cls.sample(dev, i * 2 + j, i, f"development_{i}", label, 55 if j == 0 else 4)
            for i in range(1, 4) for j, label in enumerate(BINARY)
        ]
        cls.development = dev / "manifest.csv"
        pd.DataFrame(records).to_csv(cls.development, index=False)
        cls.model_dir = cls.root / "model"
        train(cls.development, cls.model_dir, BINARY, [])

    def setUp(self):
        self.directory = self.root / self._testMethodName
        self.directory.mkdir()
        self.frozen = self.directory / "frozen"
        self.receipt = freeze(self.model_dir / MODEL_NAME, self.frozen)
        self.lab_manifest = self.directory / "operator.csv"
        self.truth = self.directory / "operator_truth.csv"
        self.packet = self.directory / "packet"
        self.prediction_file = self.directory / "sealed_predictions.json"
        self.report = self.directory / "reveal.json"
        self.rows = [
            self.sample(self.directory, 100 + i, day, pair, label, drop)
            for i, (day, pair, label, drop) in enumerate([
                (8, "block_1", "orange_peel", 55), (8, "block_1", "dry_sham", 4),
                (9, "block_2", "orange_peel", 55), (9, "block_2", "dry_sham", 4),
                (9, "block_3", "orange_peel", 55), (9, "block_3", "dry_sham", 55),
                (9, "challenge", "humidity_only", 60),
            ])
        ]

    @staticmethod
    def sample(directory, number, day, block, label, drop):
        name = f"sample_{number}_{label}.csv"
        path = directory / name
        base = 325_000 + number * 943
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(MEASUREMENT_COLUMNS)
            for stamp in range(0, 300_001, 2_000):
                exposed = 100_000 <= stamp < 200_000
                recovering = 200_000 <= stamp < 260_000
                gas = base * (1 - drop / 100 * (exposed + 0.1 * recovering))
                humidity = 50 + (9 if label == "humidity_only" else 2) * exposed
                writer.writerow([stamp, 24, humidity, 1013, gas])
        return {
            "trial_id": path.stem, "path": name, "label": label, "day_id": f"2026-12-{day:02d}",
            "block_id": block, "baseline_start_ms": 50_000, "baseline_end_ms": 90_000,
            "exposure_start_ms": 100_000, "recovery_start_ms": 200_000, "end_ms": 300_000,
            "status": "complete", "source": "serial", "measurement_sha256": sha256(path.read_bytes()).hexdigest(),
        }

    def prepare_records(self):
        pd.DataFrame(self.rows).to_csv(self.lab_manifest, index=False)
        prepare(self.lab_manifest, self.packet, self.truth)
        return self.packet / "manifest.csv"

    def seal_predictions(self):
        return predict(
            self.frozen, self.prepare_records(), self.prediction_file, self.receipt["policy_sha256"]
        )["predictions_sha256"]

    def test_running_model_without_truth_and_revealing_five_of_six_passes(self):
        packet = self.prepare_records()
        exported = pd.read_csv(packet)
        self.assertNotIn("label", exported)
        self.assertNotIn("source_trial_id", exported)
        self.assertEqual(len(list((self.packet / "measurements").glob("blind_*.csv"))), 7)
        self.assertTrue(all("orange" not in value and "sham" not in value for value in exported["path"]))
        hidden_truth = self.directory / "separate_operator_only.csv"
        self.truth.rename(hidden_truth)
        sealed = predict(self.frozen, packet, self.prediction_file, self.receipt["policy_sha256"])
        self.assertNotIn("label", self.prediction_file.read_text(encoding="utf-8"))
        result = reveal(self.frozen, self.prediction_file, hidden_truth, self.report, sealed["predictions_sha256"])
        self.assertEqual(result["result"], "pass")
        self.assertEqual(result["complete_pairs"], 3)
        self.assertEqual(result["paired_days"], ["2026-12-08", "2026-12-09"])
        self.assertAlmostEqual(result["classification"]["balanced_accuracy"], 5 / 6)
        self.assertEqual(result["classification"]["class_metrics"]["dry_sham"]["correct"], 2)
        self.assertEqual(result["humidity_only_challenge"]["orange_predictions"], 1)
        self.assertEqual(result["humidity_only_challenge"]["humidity_peak_delta_pp_range"], [9.0, 9.0])
        with self.assertRaises(FileExistsError):
            predict(self.frozen, packet, self.prediction_file)

    def test_modified_model_policy_or_seal_is_rejected(self):
        packet = self.prepare_records()
        with self.assertRaisesRegex(ValueError, "frozen policy differs"):
            predict(self.frozen, packet, self.prediction_file, "0" * 64)
        sealed = predict(self.frozen, packet, self.prediction_file)
        self.prediction_file.write_bytes(self.prediction_file.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "differs from the SHA-256"):
            reveal(self.frozen, self.prediction_file, self.directory / "absent_truth.csv", self.report,
                   sealed["predictions_sha256"])
        model = self.frozen / MODEL_NAME
        model.write_bytes(model.read_bytes() + b"edition")
        with self.assertRaisesRegex(ValueError, "frozen model hash mismatch"):
            predict(self.frozen, packet, self.directory / "more_predictions.json")

    def test_dates_content_reuse_and_truth_subset_are_rejected(self):
        packet = self.prepare_records()
        rows = pd.read_csv(packet)
        first_id = rows.iloc[0]["trial_id"]
        rows.loc[rows["block_id"].eq(rows.iloc[0]["block_id"]), "day_id"] = "2026-12-01"
        rows.to_csv(packet, index=False)
        with self.assertRaisesRegex(ValueError, "blind dates overlap development"):
            predict(self.frozen, packet, self.prediction_file)

        rows.loc[rows["day_id"].eq("2026-12-01"), "day_id"] = "2026-12-10"
        rows.to_csv(packet, index=False)
        target = self.packet / "measurements" / f"{first_id}.csv"
        previous = target.read_bytes()
        development_csv = pd.read_csv(self.development).iloc[0]["path"]
        target.write_bytes((self.development.parent / development_csv).read_bytes())
        with self.assertRaisesRegex(ValueError, "development data"):
            predict(self.frozen, packet, self.prediction_file)
        target.write_bytes(previous)
        sealed = predict(self.frozen, packet, self.prediction_file)
        pd.read_csv(self.truth).iloc[:1].to_csv(self.truth, index=False)
        with self.assertRaisesRegex(ValueError, "all and only"):
            reveal(self.frozen, self.prediction_file, self.truth, self.report, sealed["predictions_sha256"])

    def test_pair_coverage_cannot_be_earned_by_humidity_only_or_unmatched_runs(self):
        self.rows = [row for row in self.rows if row["day_id"] == "2026-12-08" or row["label"] == "humidity_only"]
        sealed = self.seal_predictions()
        result = reveal(self.frozen, self.prediction_file, self.truth, self.report, sealed)
        self.assertEqual(result["result"], "insufficient")
        self.assertEqual(result["complete_pairs"], 1)
        self.assertEqual(result["paired_days"], ["2026-12-08"])
        self.assertEqual(result["classification"]["balanced_accuracy"], 1.0)

    def test_rejections_remain_in_known_class_denominators(self):
        bundle = joblib.load(self.model_dir / MODEL_NAME)
        bundle["minimum_gas_score"] = 1.0
        model = self.directory / "hard_threshold.joblib"
        joblib.dump(bundle, model)
        self.frozen = self.directory / "second_freeze"
        self.receipt = freeze(model, self.frozen)
        sealed = self.seal_predictions()
        result = reveal(self.frozen, self.prediction_file, self.truth, self.report, sealed)
        self.assertEqual(result["result"], "fail")
        self.assertEqual(result["classification"]["confusion_matrix"], [[0, 0, 3], [0, 0, 3]])
        self.assertEqual(result["classification"]["balanced_accuracy"], 0)
        self.assertEqual(result["humidity_only_challenge"]["rejected"], 1)

    def test_four_class_cli_is_explicit_and_uses_a_separate_acceptance_policy(self):
        records = [
            self.sample(self.directory, 10 * day + idx, day, f"block_{day}", label, 60 - 17 * idx)
            for day in range(11, 14) for idx, label in enumerate(FOUR_CLASSES)
        ]
        pd.DataFrame(records).to_csv(self.lab_manifest, index=False)
        script = Path(__file__).with_name("train_baseline.py")
        four_model = self.directory / "four"
        result = subprocess.run([
            sys.executable, "-W", "ignore::DeprecationWarning", str(script), str(self.lab_manifest),
            "--output-dir", str(four_model), "--classes", *FOUR_CLASSES,
        ], check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(result.stdout)["classes"], FOUR_CLASSES)
        self.assertTrue((four_model / MODEL_NAME).is_file())
        with self.assertRaisesRegex(ValueError, "two-class"):
            freeze(four_model / MODEL_NAME, self.directory / "ineligible_freeze")


if __name__ == "__main__":
    unittest.main()
