"""Record a BME688 experiment and turn its manual markers into a trial manifest."""

import argparse
from collections import deque
import csv
from datetime import date, datetime
import json
import math
import os
from pathlib import Path
from queue import Empty, Queue
import re
from statistics import mean, median, stdev
import sys
from threading import Thread
import time


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ("elapsed_ms", "temp_c", "humidity_pct", "pressure_hpa", "gas_ohm")
HEADER = ",".join(SAMPLES)
STARTUP_PREFIX = "# START bme688_logger"
LABELS = ("orange_peel", "dry_sham", "humidity_only", "coffee", "peppermint")
EVENTS = ("start", "placed", "removed", "end")
MANIFEST = (
    "trial_id", "path", "label", "day_id", "block_id", "baseline_start_ms",
    "baseline_end_ms", "exposure_start_ms", "recovery_start_ms", "end_ms", "status", "source",
)
BASELINE_START_MS = 50_000
BASELINE_END_MS = 90_000
EARLIEST_END_MS = 300_000
GAP_TO_REVIEW_MS = 6_000
BASELINE_PREVIEW_MS = 40_000


def parse_sample(line):
    parts = line.split(",")
    if len(parts) != len(SAMPLES):
        return None
    try:
        clock = int(parts[0])
        values = tuple(float(item) for item in parts[1:])
    except ValueError:
        return None
    _, humidity, pressure, gas = values
    if clock < 0 or not all(map(math.isfinite, values)) or not 0 <= humidity <= 100 or pressure <= 0 or gas <= 0:
        return None
    return (clock, *values)


class TrialCapture:
    def __init__(self, append_sample, announce=print, live=False):
        self.append_sample = append_sample
        self.announce = announce
        self.latest = None
        self.pending = None
        self.markers = {}
        self.notes = []
        self.status = "recording"
        self.reason = ""
        self.diagnostics = 0
        self.malformed_lines = 0
        self.sample_count = 0
        self.max_gap_ms = 0
        self.firmware_startup = ""
        self.recent = deque()
        self.live = live
        self.last_live_ms = None

    def stop(self, status, reason):
        self.status = status
        self.reason = reason

    def request(self, command, requested_at):
        action, _, note = command.partition(" ")
        if action == "abort":
            self.stop("aborted", note or "操作员结束采集")
        elif action == "note" and note:
            self.notes.append({"text": note, "near_ms": self.latest[1][0] if self.latest else None})
        elif action == "status":
            latest = self.latest[1] if self.latest else None
            age = time.monotonic() - self.latest[0] if self.latest else None
            self.announce(f"最近样本 {latest}，接收至今 {age:.1f} s" if latest else "等待串口读数")
        elif action == "baseline":
            self.show_baseline(requested_at)
        elif self.pending:
            self.announce(f"已发出 {self.pending[0]}，等待下一帧确认时间。")
        elif action != EVENTS[len(self.markers)]:
            self.announce(f"下一命令为 {EVENTS[len(self.markers)]}。也可输入 note、status、baseline 或 abort。")
        elif not self.latest or requested_at - self.latest[0] > GAP_TO_REVIEW_MS / 1000:
            self.announce("最近没有有效串口样本。等恢复读数后再标记，必要时结束本轮。")
        else:
            self.pending = (action, requested_at)

    def save_sample(self, sample):
        self.append_sample(sample)
        self.sample_count += 1

    def show_baseline(self, requested_at):
        if not self.latest or requested_at - self.latest[0] > GAP_TO_REVIEW_MS / 1000 or len(self.recent) < 2:
            self.announce("暂无足够的近期有效样本，确认串口连续读数后再查看基线。")
            return
        times, temp, humidity, _, gas = zip(*self.recent)
        mid = len(gas) // 2
        gas_mean = mean(gas)
        drift = 100 * (mean(gas[-mid:]) - mean(gas[:mid])) / gas_mean
        gap = max(after - before for before, after in zip(times, times[1:]))
        self.announce(
            f"近 {(times[-1] - times[0]) / 1000:.1f} s 的 {len(times)} 条有效数据，最长间隔 {gap / 1000:.1f} s。"
            f"气阻 CV {100 * stdev(gas) / gas_mean:.2f}%，前后半段气阻变化 {drift:+.2f}%，"
            f"温度范围 {min(temp):.2f}–{max(temp):.2f} °C，湿度范围 {min(humidity):.2f}–{max(humidity):.2f}%RH。"
        )

    def display_live(self, sample):
        clock, temp, humidity, _, gas = sample
        if self.last_live_ms is None or clock - self.last_live_ms >= 5_000:
            self.last_live_ms = clock
            origin = self.markers.get("start", {}).get("estimate_ms")
            timing = f"板上 {clock / 1000:.1f} s" if origin is None else f"本轮 {(clock - origin) / 1000:.1f} s"
            self.announce(f"{timing} · {gas / 1000:.1f} kΩ · {temp:.2f} °C · {humidity:.2f}%RH")

    def accept(self, line, received_at):
        if line == HEADER or line.startswith(STARTUP_PREFIX):
            if line != HEADER:
                self.firmware_startup = line
            if self.latest and (self.markers or self.pending):
                self.stop("interrupted", "采集期间收到固件启动信息或重复表头")
            self.latest = None
            self.recent.clear()
            self.last_live_ms = None
            return
        if line.startswith("#"):
            self.diagnostics += 1
            self.announce(line)
            return
        sample = parse_sample(line)
        if sample is None:
            self.malformed_lines += bool(line)
            return

        previous = self.latest
        if previous and sample[0] <= previous[1][0]:
            if self.markers or self.pending:
                self.stop("interrupted", "板上时间重复或回退")
                return
            previous = None
            self.recent.clear()
            self.last_live_ms = None
        self.latest = (received_at, sample)
        self.recent.append(sample)
        while sample[0] - self.recent[0][0] > BASELINE_PREVIEW_MS:
            self.recent.popleft()
        marking_now = self.pending and received_at >= self.pending[1]
        starting = marking_now and self.pending[0] == "start"
        if starting:
            self.save_sample(previous[1])
        if self.markers or starting:
            self.save_sample(sample)
            self.max_gap_ms = max(self.max_gap_ms, sample[0] - previous[1][0])
        if marking_now:
            self.mark(previous, self.latest)
        if "start" in self.markers:
            self.announce_targets(previous[1][0], sample[0])
        if previous is None:
            self.announce(f"已收到有效样本，板上时间 {sample[0] / 1000:.1f} s。")
        if self.live:
            self.display_live(sample)

    def announce_targets(self, before_ms, after_ms):
        start = self.markers["start"]["estimate_ms"]
        targets = ((100, "placed", "可放入样本并输入 placed"),
                   (200, "removed", "可移除样本并输入 removed"),
                   (300, "end", "可在充分恢复后输入 end"))
        for seconds, action, instruction in targets:
            if action not in self.markers and before_ms < start + seconds * 1000 <= after_ms:
                self.announce(f"试验计时 {seconds} s，{instruction}。")

    def mark(self, before, after):
        action, requested_at = self.pending
        self.pending = None
        before_ms, after_ms = before[1][0], after[1][0]
        if after_ms - before_ms > GAP_TO_REVIEW_MS:
            self.stop("interrupted", f"{action} 前后的板上读数间隔过大，无法可靠定位事件")
            return
        span = after[0] - before[0]
        ratio = min(1, max(0, (requested_at - before[0]) / span)) if span > 0 else 0.5
        estimate = round(before_ms + ratio * (after_ms - before_ms))
        if action == "end" and estimate - self.markers["start"]["estimate_ms"] < EARLIEST_END_MS:
            self.announce("本轮尚未满 300 s。继续恢复记录，到时再输入 end，或输入 abort 保存中止记录。")
            return
        self.markers[action] = {"estimate_ms": estimate, "before_ms": before_ms, "after_ms": after_ms}
        trial_ms = estimate - self.markers["start"]["estimate_ms"]
        self.announce(f"{action} 已记录，试验计时 {trial_ms / 1000:.1f} s，板上估计 {estimate} ms。")
        if action == "start":
            self.announce("约 100 s 放入样本并输入 placed，约 200 s 移除并输入 removed。")
        if action == "end":
            self.finish()

    def finish(self):
        start, placed, removed, end = (self.markers[action]["estimate_ms"] for action in EVENTS)
        if not start + BASELINE_END_MS <= placed < removed < end:
            self.stop("review_required", "动作时间顺序有误或放入时间早于基线窗口结束")
        elif removed - placed < 60_000 or end - removed < 60_000:
            self.stop("review_required", "暴露或恢复不足 60 s，达不到当前模型的窗口要求")
        elif self.max_gap_ms > GAP_TO_REVIEW_MS:
            self.stop("review_required", "采集期间出现超过 6 s 的读数间隔，请审核原始串口记录")
        else:
            self.stop("complete", "标记和基本时间检查通过")

    def manifest(self, params):
        start = self.markers["start"]["estimate_ms"]
        return {
            "trial_id": params.trial_id, "path": "measurements.csv", "label": params.label,
            "day_id": params.day_id, "block_id": params.block_id,
            "baseline_start_ms": start + BASELINE_START_MS, "baseline_end_ms": start + BASELINE_END_MS,
            "exposure_start_ms": self.markers["placed"]["estimate_ms"],
            "recovery_start_ms": self.markers["removed"]["estimate_ms"],
            "end_ms": self.markers["end"]["estimate_ms"], "status": self.status, "source": "serial",
        }


def write_manifest(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST)
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def merge_manifests(sessions, output):
    rows = []
    seen = set()
    manifests = {path.resolve() for root in sessions for path in root.glob("*/manifest.csv")}
    for path in sorted(manifests):
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("status") != "complete" or row.get("source") != "serial":
                    continue
                trial = row["trial_id"]
                if trial in seen:
                    raise ValueError(f"重复 trial_id {trial}，请检查 {path}")
                seen.add(trial)
                if not row.get("path"):
                    raise ValueError(f"缺少测量文件路径 {path}")
                samples = (path.parent / row["path"]).resolve(strict=True)
                try:
                    row["path"] = os.path.relpath(samples, start=output.resolve().parent)
                except ValueError:
                    row["path"] = str(samples)
                rows.append({key: row[key] for key in MANIFEST})
    if not rows:
        raise ValueError("会话目录里暂无通过基本检查的实机试验")
    write_manifest(output, rows)
    print(f"已汇总 {len(rows)} 轮实机试验至 {output.resolve()}")


def queue_commands(commands):
    for line in sys.stdin:
        commands.put((line.strip(), time.monotonic()))
    commands.put(("abort 输入已关闭", time.monotonic()))


def consume_commands(commands, recorder):
    while recorder.status == "recording":
        try:
            command, requested_at = commands.get_nowait()
        except Empty:
            return
        if command:
            recorder.request(command, requested_at)


class SerialLineBuffer:
    def __init__(self):
        self.partial = b""
        self.initial = True
        self.discarding = False
        self.overlong_lines = 0

    def feed(self, chunk):
        if not chunk:
            return None
        if self.discarding:
            self.discarding = not chunk.endswith(b"\n")
            return None
        self.partial += chunk
        if len(self.partial) >= 8192 and not self.partial.endswith(b"\n"):
            self.partial = b""
            self.discarding = True
            self.overlong_lines += 1
            return None
        if not self.partial.endswith(b"\n"):
            return None
        line = self.partial.decode("ascii", errors="replace").strip()
        self.partial = b""
        initial = self.initial
        self.initial = False
        # Connecting mid-stream can leave a numerically plausible first fragment.
        return line if not initial or line == HEADER or line.startswith("#") else None


def read_serial(serial_port, raw, recorder, commands):
    buffer = SerialLineBuffer()
    while recorder.status == "recording":
        consume_commands(commands, recorder)
        if recorder.status != "recording":
            return
        chunk = serial_port.read_until(size=4096)
        received_at = time.monotonic()
        if not chunk:
            continue
        raw.write(chunk)
        raw.flush()
        before = buffer.overlong_lines
        line = buffer.feed(chunk)
        recorder.malformed_lines += buffer.overlong_lines - before
        if line is None:
            continue
        # An operator may have pressed Enter while the serial read was blocking.
        consume_commands(commands, recorder)
        if recorder.status != "recording":
            return
        recorder.accept(line, received_at)


def probe_serial(serial_port, duration):
    """Observe logger continuity without opening an experimental session."""
    buffer = SerialLineBuffer()
    end = time.monotonic() + duration
    last = None
    latest_received_at = None
    gaps = []
    problems = []
    counts = dict(samples=0, resets=0, invalid_clocks=0, diagnostics=0, non_csv_lines=0)
    firmware = None
    while time.monotonic() < end:
        line = buffer.feed(serial_port.read_until(size=4096))
        if not line:
            continue
        if line == HEADER or line.startswith(STARTUP_PREFIX):
            counts["resets"] += last is not None
            last = None
            if line != HEADER:
                firmware = line.removeprefix("# START ")
            continue
        if line.startswith("#"):
            counts["diagnostics"] += 1
            if len(problems) < 5 and line.startswith(("# ERROR", "# WARNING")) and line not in problems:
                problems.append(line)
            continue
        sample = parse_sample(line)
        if sample is None:
            counts["non_csv_lines"] += 1
            continue
        counts["samples"] += 1
        if last is not None:
            elapsed = sample[0] - last[0]
            if elapsed > 0:
                gaps.append(elapsed)
            else:
                counts["invalid_clocks"] += 1
        last = sample
        latest_received_at = time.monotonic()

    max_gap = max(gaps, default=None)
    silence = round(max(0, end - latest_received_at), 3) if latest_received_at is not None else None
    issues = []
    if counts["samples"] < 3:
        issues.append("连续读数不足三条。可确认 logger 是否烧录、串口是否选对及波特率是否为 115200。")
    if counts["resets"] or counts["invalid_clocks"]:
        issues.append("收到新的启动信息或板上时间重复、回退。")
    if max_gap is not None and max_gap > GAP_TO_REVIEW_MS:
        issues.append("最长板上读数间隔超过 6 秒。")
    if silence is not None and silence > GAP_TO_REVIEW_MS / 1000:
        issues.append("检查结束前已超过 6 秒没有收到有效读数。")
    if problems:
        issues.append("板上报告了传感器或采集警告。")
    counts["non_csv_lines"] += buffer.overlong_lines
    return {
        "port": serial_port.port, "baud": serial_port.baudrate, "duration_s": duration,
        "status": "review" if issues else "ok", **counts, "firmware": firmware,
        "median_gap_ms": median(gaps) if gaps else None, "max_gap_ms": max_gap,
        "silence_at_end_s": silence,
        "latest": dict(zip(SAMPLES, last)) if last is not None else None,
        "issues": issues, "board_messages": problems,
    }


def open_serial(args):
    try:
        import serial
    except ImportError as exc:
        raise ValueError("请先运行 python -m pip install -r prototype/requirements.txt") from exc

    if args.command == "ports":
        from serial.tools import list_ports

        ports = sorted(list_ports.comports())
        if not ports:
            print("未发现串口。")
        for port in ports:
            print(f"{port.device}\t{port.description}\t{port.hwid}")
        return 0

    with serial.Serial(args.port, 115200, timeout=0.25) as port:
        if args.command == "probe":
            report = probe_serial(port, args.seconds)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["status"] == "ok" else 1
        directory = args.sessions / args.trial_id
        directory.mkdir(parents=True, exist_ok=False)
        print(f"采集位置 {directory.resolve()}", flush=True)
        print("预热和清空气稳定后输入 start。放入后输入 placed，移除后输入 removed。满 300 s 后输入 end。", flush=True)
        print("status 看最近数据，baseline 看近期基线，note 内容 保存观察，abort 原因 结束并保留记录。", flush=True)
        started = datetime.now().astimezone().isoformat(timespec="seconds")
        commands = Queue()
        with (directory / "serial.txt").open("wb") as raw, (directory / "measurements.csv").open(
            "w", encoding="utf-8", newline="", buffering=1
        ) as samples:
            writer = csv.writer(samples)
            writer.writerow(SAMPLES)
            recorder = TrialCapture(writer.writerow, lambda message: print(message, flush=True), live=args.live)
            Thread(target=queue_commands, args=(commands,), daemon=True).start()
            try:
                read_serial(port, raw, recorder, commands)
            except KeyboardInterrupt:
                recorder.stop("aborted", "操作员按下 Ctrl+C")
            except (serial.SerialException, OSError) as exc:
                recorder.stop("interrupted", str(exc))
        metadata = {
            "trial_id": args.trial_id, "label": args.label, "day_id": args.day_id, "block_id": args.block_id,
            "port": args.port, "source": "serial", "status": recorder.status, "reason": recorder.reason,
            "opened_at": started, "closed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "sensor_id": args.sensor_id, "fixture_id": args.fixture_id, "firmware_id": args.firmware_id,
            "firmware_startup": recorder.firmware_startup, "notes": recorder.notes, "markers": recorder.markers,
            "sample_count": recorder.sample_count, "max_gap_ms": recorder.max_gap_ms,
            "diagnostics": recorder.diagnostics, "malformed_lines": recorder.malformed_lines,
        }
        if "start" in recorder.markers:
            start = recorder.markers["start"]["estimate_ms"]
            metadata["baseline_window_ms"] = [start + BASELINE_START_MS, start + BASELINE_END_MS]
        (directory / "trial.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if recorder.status == "complete":
            write_manifest(directory / "manifest.csv", [recorder.manifest(args)])
        print(f"{recorder.status}，{recorder.reason}。已保存 {recorder.sample_count} 条试验数据。")
        return 0 if recorder.status == "complete" else 1


def identifier(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", value):
        raise argparse.ArgumentTypeError("使用字母、数字、下划线或连字符，首字符为字母或数字")
    return value


def day_id(value):
    try:
        result = date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("日期格式为 YYYY-MM-DD") from exc
    if value != result.isoformat():
        raise argparse.ArgumentTypeError("日期格式为 YYYY-MM-DD")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ports", help="列出可用串口")
    probe = commands.add_parser("probe", help="短时读取串口并检查 logger 读数连续性")
    probe.add_argument("--port", required=True)
    probe.add_argument("--seconds", type=int, default=15)
    capture = commands.add_parser("capture", help="记录一轮串口实验")
    capture.add_argument("--port", required=True)
    capture.add_argument("--trial-id", type=identifier, required=True)
    capture.add_argument("--day-id", type=day_id, required=True)
    capture.add_argument("--block-id", type=identifier, required=True)
    capture.add_argument("--label", choices=LABELS, required=True)
    capture.add_argument("--sensor-id", default="")
    capture.add_argument("--fixture-id", default="")
    capture.add_argument("--firmware-id", default="")
    capture.add_argument("--sessions", type=Path, default=ROOT / "data" / "sessions")
    capture.add_argument("--live", action="store_true", help="在终端每约 5 秒显示一次气阻、温度和湿度")
    merge = commands.add_parser("manifest", help="合并通过检查的真实串口试验索引")
    merge.add_argument("--sessions", type=Path, action="append")
    merge.add_argument("--output", type=Path, default=ROOT / "data" / "processed" / "trial_manifest.csv")
    args = parser.parse_args()
    try:
        if args.command == "probe" and args.seconds < 1:
            raise ValueError("检查时长至少为 1 秒")
        if args.command == "manifest":
            merge_manifests(args.sessions or [ROOT / "data" / "sessions"], args.output)
            return 0
        return open_serial(args)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(2, f"错误：{exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
