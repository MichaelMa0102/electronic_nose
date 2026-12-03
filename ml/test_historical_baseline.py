import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import pandas as pd

from historical_baseline import FEATURES, REPORT_DIR, extract_recorded_features, leave_one_trial_out, score_session
from trial_features import MEASUREMENT_COLUMNS


class HistoricalBaselineTest(unittest.TestCase):
    def test_recomputed_feature_values_and_holdout_scores_match_all_ten_recorded_runs(self):
        measured = extract_recorded_features()
        saved = pd.read_csv(REPORT_DIR / "orange_trial_features.csv")
        self.assertEqual(measured["trial_id"].tolist(), [f"orange_{i:03}" for i in range(1, 11)])
        np.testing.assert_allclose(measured[FEATURES], saved[FEATURES], rtol=5e-8)
        np.testing.assert_allclose(leave_one_trial_out(measured), saved["leave_one_trial_out_score"], rtol=5e-8)

    def test_completed_serial_fixture_uses_exact_windows_and_pinned_reference(self):
        with TemporaryDirectory() as directory:
            session = Path(directory)
            self.write_fixture(session)
            baseline_script = Path(__file__).with_name("historical_baseline.py")
            result = subprocess.run(
                [sys.executable, str(baseline_script), "score", str(session)],
                check=True, text=True, capture_output=True,
            )
            scored = json.loads(result.stdout)
            self.assertAlmostEqual(scored["features"][FEATURES[0]], 70.0)
            self.assertAlmostEqual(scored["features"][FEATURES[1]], 35.0)
            self.assertEqual(scored["windows_ms"]["first_45s_exposure"], [144000, 189000])
            self.assertAlmostEqual(scored["diagnostics"]["humidity_change_at_gas_min_pp"], 8.0)
            self.assertIsNone(scored["decision_threshold"])
            pinned = (REPORT_DIR / "orange_reference.json").read_bytes()
            self.assertEqual(scored["input_sha256"]["orange_reference_json"], hashlib.sha256(pinned).hexdigest())
            reference = json.loads(pinned)
            normalized = [
                (scored["features"][key] - reference["median"][key]) / reference["interquartile_range"][key]
                for key in FEATURES
            ]
            self.assertAlmostEqual(scored["distance_iqr_units"], np.sqrt(np.mean(np.square(normalized))))

    def test_replay_wrong_bracket_and_missing_early_samples_are_rejected(self):
        with TemporaryDirectory() as directory:
            session = Path(directory)
            metadata, samples = self.write_fixture(session)
            reference = REPORT_DIR / "orange_reference.json"
            metadata["source"] = "replay"
            self.write_metadata(session, metadata)
            with self.assertRaisesRegex(ValueError, 'source="serial"'):
                score_session(session, reference)
            metadata["source"] = "serial"
            metadata["markers"]["placed"]["before_ms"] -= 1
            self.write_metadata(session, metadata)
            with self.assertRaisesRegex(ValueError, "marker bracket does not match"):
                score_session(session, reference)
            metadata["markers"]["placed"]["before_ms"] += 1
            incomplete = samples[~samples["elapsed_ms"].between(160000, 170000)]
            incomplete.to_csv(session / "measurements.csv", index=False)
            metadata["sample_count"] = len(incomplete)
            self.write_metadata(session, metadata)
            with self.assertRaisesRegex(ValueError, "sampling gap"):
                score_session(session, reference)

    @staticmethod
    def write_metadata(session, metadata):
        (session / "trial.json").write_text(json.dumps(metadata), encoding="utf-8")

    def write_fixture(self, session):
        rows = []
        for timestamp in range(43000, 346001, 1000):
            early = 144000 <= timestamp < 189000
            late = 189000 <= timestamp <= 244000
            gas = 65 if early else 30 if late else 100
            rows.append([timestamp, 25, 58 if late else 50, 1013, gas])
        samples = pd.DataFrame(rows, columns=MEASUREMENT_COLUMNS)
        samples.to_csv(session / "measurements.csv", index=False)
        metadata = {
            "trial_id": "software_fixture", "source": "serial", "status": "complete",
            "sample_count": len(samples), "baseline_window_ms": [94000, 134000],
            "markers": {
                name: {"estimate_ms": t, "before_ms": t - 1000, "after_ms": t}
                for name, t in (("start", 44000), ("placed", 144000), ("removed", 244000), ("end", 345000))
            },
        }
        self.write_metadata(session, metadata)
        return metadata, samples


if __name__ == "__main__":
    unittest.main()
