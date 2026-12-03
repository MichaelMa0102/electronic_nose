import csv
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from review_sessions import DECISIONS, review, save_csv
from trial_features import MEASUREMENT_COLUMNS


def session_at(root, trial, label, block, bump, *, status="complete"):
    folder = root / trial
    folder.mkdir(parents=True)
    start, placed, removed, end = 20_500, 120_500, 220_500, 321_500
    metadata = {
        "trial_id": trial, "label": label, "day_id": "2026-12-07", "block_id": block,
        "source": "serial", "status": status, "reason": "software fixture", "sample_count": 303,
        "sensor_id": "test-device", "fixture_id": "test-fixture", "firmware_id": "test-logger",
        "baseline_window_ms": [start + 50000, start + 90000],
        "markers": {name: {"before_ms": time - 500, "estimate_ms": time, "after_ms": time + 500}
                    for name, time in (("start", start), ("placed", placed), ("removed", removed), ("end", end))},
    }
    (folder / "trial.json").write_text(json.dumps(metadata), encoding="utf-8")
    if status == "complete":
        with (folder / "measurements.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(MEASUREMENT_COLUMNS)
            for time in range(20000, 322001, 1000):
                exposed = placed <= time < removed
                writer.writerow([time, 23, 50 + (bump if exposed else 0), 1015, 300000 - (bump * 1000 if exposed else 0)])
        (folder / "serial.txt").write_text("Temporary software fixture\n", encoding="utf-8")
    return folder


class ReviewSessionsTest(unittest.TestCase):
    def test_review_reports_no_data_then_keeps_pending_separate_from_approved(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            sessions, out = root / "sessions", root / "reports"
            self.assertEqual(review([sessions], out)["session_dirs"], 0)
            orange = session_at(sessions, "b01_o", "orange_peel", "b01", 8)
            session_at(sessions, "b01_s", "dry_sham", "b01", 0)
            session_at(sessions, "wet01", "humidity_only", "h01", 3)
            session_at(sessions, "failed", "dry_sham", "b02", 0, status="interrupted")
            pending = review([sessions], out)
            self.assertEqual(pending["quality_counts"], {"review": 3, "incomplete": 1})
            self.assertEqual(pending["pending"], 3)
            self.assertFalse((out / "training_manifest.csv").exists())
            self.assertIn("wet01", (out / "review_decisions_template.csv").read_text())
            decisions = root / "decisions.csv"
            save_csv(decisions, DECISIONS, [dict(trial_id=name, decision="include", reason="software fixture check")
                                            for name in ("b01_o", "b01_s", "wet01")])
            checked = review([sessions], out, decisions)
            self.assertEqual(checked["matched_pairs"], {"b01": "2026-12-07"})
            self.assertFalse(checked["current_plan_pair_count_met"])
            coverage = json.loads((out / "humidity_coverage.json").read_text())
            self.assertEqual(coverage["envelopes"]["humidity_peak_delta_pp"]["humidity_range"], [3, 3])
            self.assertEqual(coverage["envelopes"]["humidity_delta_0_15s_pp"]["orange_inside_count"], 0)
            with (out / "training_manifest.csv").open(newline="", encoding="utf-8") as file:
                manifest = list(csv.DictReader(file))
            approved = next(row for row in manifest if row["trial_id"] == "b01_o")
            self.assertEqual((out / approved["path"]).resolve(), orange / "measurements.csv")
            self.assertEqual(approved["measurement_sha256"], hashlib.sha256((orange / "measurements.csv").read_bytes()).hexdigest())

    def test_inclusion_fails_when_the_same_bytes_appear_twice(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            sessions = root / "sessions"
            session_at(sessions, "one", "dry_sham", "b01", 0)
            session_at(sessions, "two", "dry_sham", "b02", 0)
            decisions = root / "decisions.csv"
            save_csv(decisions, DECISIONS, [dict(trial_id="one", decision="include", reason="duplicate fixture")])
            with self.assertRaisesRegex(ValueError, "identical measurement bytes"):
                review([sessions], root / "out", decisions)
            self.assertFalse((root / "out" / "training_manifest.csv").exists())


if __name__ == "__main__":
    unittest.main()
