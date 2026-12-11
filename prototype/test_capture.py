import csv
import io
from pathlib import Path
from queue import Queue
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from capture import HEADER, TrialCapture, merge_manifests, probe_serial, read_serial, write_manifest


def measurement(clock):
    return f"{clock},23.0,45.0,1020.0,300000"


class CaptureTest(unittest.TestCase):
    def setUp(self):
        self.samples = []
        self.recorder = TrialCapture(self.samples.append, lambda _: None)

    def test_markers_bracket_keyboard_time_and_keep_raw_window(self):
        self.recorder.accept(HEADER, 0)
        final = 302
        markers = {0: "start", 100: "placed", 200: "removed", 299: "end", 301: "end"}
        for second in range(final + 1):
            self.recorder.accept(measurement(second * 1000), second)
            if second in markers:
                self.recorder.request(markers[second], second + 0.25)
        self.assertEqual(self.recorder.status, "complete")
        self.assertEqual(self.recorder.markers["start"], {"estimate_ms": 250, "before_ms": 0, "after_ms": 1000})
        fields = self.recorder.manifest(SimpleNamespace(trial_id="one", label="dry_sham", day_id="2026-12-04", block_id="p01"))
        self.assertEqual(fields["baseline_start_ms"], 50250)
        self.assertEqual(fields["baseline_end_ms"], 90250)
        self.assertEqual(fields["exposure_start_ms"], 100250)
        self.assertEqual(fields["recovery_start_ms"], 200250)
        self.assertEqual(fields["end_ms"], 301250)
        self.assertEqual((self.samples[0][0], self.samples[-1][0]), (0, 302000))

    def test_firmware_reset_interrupts_a_marked_trial(self):
        self.recorder.accept(measurement(1000), 1)
        self.recorder.request("start", 1.25)
        self.recorder.accept(measurement(2000), 2)
        self.recorder.accept("# START bme688_logger_v1", 3)
        self.assertEqual(self.recorder.status, "interrupted")
        self.assertEqual(self.recorder.firmware_startup, "# START bme688_logger_v1")

    def test_raw_serial_retains_fragments_without_reading_a_truncated_clock(self):
        commands = Queue()
        data = [b"82,23.0,45.0,1020.0,300000\r\n", b"1000,23.", b"0,45.0,1020.0,300000\r\n"]

        def read_until(size):
            if data:
                return data.pop(0)
            commands.put(("abort test", 2))
            return b""

        raw = io.BytesIO()
        with patch("capture.time.monotonic", return_value=1):
            read_serial(SimpleNamespace(read_until=read_until), raw, self.recorder, commands)
        self.assertIn(b"82,23.0", raw.getvalue())
        self.assertEqual(self.recorder.latest[1][0], 1000)
        self.assertEqual(self.recorder.status, "aborted")

    def test_command_arriving_during_serial_read_brackets_the_current_line(self):
        commands = Queue()
        data = [b"# live stream\n", b"1000,23.0,45.0,1020.0,300000\n", b"2000,23.0,45.0,1020.0,300000\n"]

        def read_until(size):
            if len(data) == 1:
                commands.put(("start", 1.50))
            if data:
                return data.pop(0)
            commands.put(("abort test", 2.1))
            return b""

        with patch("capture.time.monotonic", side_effect=(0.5, 1, 2, 2.1)):
            read_serial(SimpleNamespace(read_until=read_until), io.BytesIO(), self.recorder, commands)
        self.assertEqual(self.recorder.markers["start"], {"estimate_ms": 1500, "before_ms": 1000, "after_ms": 2000})

    def test_collection_manifest_ignores_nonserial_and_interrupted_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for source, status, name, folder in [("serial", "complete", "one", "regular"),
                                                  ("replay", "complete", "two", "regular"),
                                                  ("serial", "interrupted", "three", "blind"),
                                                  ("serial", "complete", "four", "blind")]:
                trial = root / folder / name
                trial.mkdir(parents=True)
                (trial / "measurements.csv").touch()
                write_manifest(trial / "manifest.csv", [dict(trial_id=name, path="measurements.csv", status=status, source=source)])
            output = root / "processed" / "manifest.csv"
            merge_manifests([root / "blind", root / "regular"], output)
            with output.open(newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual({row["trial_id"] for row in rows}, {"one", "four"})
            self.assertTrue(all((output.parent / row["path"]).is_file() for row in rows))

    def check_probe(self, fragments, duration=None):
        stream = iter(fragments)
        elapsed = 0

        def read_until(size):
            nonlocal elapsed
            elapsed += 1
            return next(stream, b"")

        port = SimpleNamespace(port="test", baudrate=115200, read_until=read_until)
        with patch("capture.time.monotonic", side_effect=lambda: elapsed):
            return probe_serial(port, duration or len(fragments) + 1)

    def test_probe_checks_fragmented_reads_and_nominal_cadence(self):
        result = self.check_probe([
            b"88,23.0,45.0,1020.0,300000\n", b"# START bme688_logger_v1\r\n", (HEADER + "\r\n").encode(),
            b"369,23.0,45.", b"0,1020.0,300000\r\n", (measurement(1738) + "\n").encode(),
            (measurement(3107) + "\n").encode(),
        ])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["samples"], 3)
        self.assertEqual(result["firmware"], "bme688_logger_v1")
        self.assertEqual(result["median_gap_ms"], 1369)

    def test_probe_requests_review_after_reset_or_sensor_warning(self):
        result = self.check_probe([
            (HEADER + "\n").encode(), (measurement(1000) + "\n").encode(),
            b"# WARNING: invalid measurement\n", b"# START bme688_logger_v1\n", (HEADER + "\n").encode(),
            (measurement(1) + "\n").encode(), (measurement(1300) + "\n").encode(),
        ])
        self.assertEqual(result["samples"], 3)
        self.assertEqual(result["status"], "review")
        self.assertEqual(result["resets"], 1)
        self.assertEqual(result["board_messages"], ["# WARNING: invalid measurement"])

    def test_probe_detects_stream_stopping_before_the_check_ends(self):
        result = self.check_probe([
            (HEADER + "\n").encode(), *((measurement(clock) + "\n").encode() for clock in (500, 1500, 2500)),
        ], duration=12)
        self.assertEqual(result["samples"], 3)
        self.assertEqual(result["status"], "review")
        self.assertEqual(result["silence_at_end_s"], 8)

    def test_live_baseline_window_is_recent_and_does_not_cross_reset(self):
        messages = []
        rec = TrialCapture(self.samples.append, messages.append, live=True)
        for second in range(65):
            rec.accept(measurement(second * 1000), second)
        rec.request("baseline", 64.25)
        self.assertIn("41 valid readings over the last 40.0 s", messages[-1])
        self.assertIn("Gas resistance CV 0.00%", messages[-1])
        self.assertTrue(any("Board time 60.0 s · 300.0 kΩ" in line for line in messages))
        rec.accept("# START bme688_logger_v1", 65)
        rec.accept(measurement(1000), 66)
        rec.request("baseline", 66.1)
        self.assertIn("Not enough recent valid readings", messages[-1])


if __name__ == "__main__":
    unittest.main()
