"""Audit recorded bench runs, describe humidity coverage, and export reviewed data."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from historical_baseline import load_completed_session, read_json_object
from trial_features import MAX_GAP_MS, OBSERVATION_MS, window


ROOT = Path(__file__).resolve().parents[1]
LABELS = {"orange_peel", "dry_sham", "humidity_only", "coffee", "peppermint"}
META = ("label", "day_id", "block_id", "sensor_id", "fixture_id", "firmware_id")
MANIFEST = (
    "trial_id", "path", "label", "day_id", "block_id", "baseline_start_ms", "baseline_end_ms",
    "exposure_start_ms", "recovery_start_ms", "end_ms", "status", "source", "measurement_sha256",
)
HUMIDITY_BINS = tuple(f"humidity_delta_{sec}_{sec + 15}s_pp" for sec in range(0, 60, 15))
HUMIDITY_COVERAGE = ("baseline_humidity_pct", "humidity_peak_delta_pp", *HUMIDITY_BINS, "temperature_delta_c")
REVIEW = (
    "trial_id", *META, "directory", "capture_status", "quality", "reason", "review_flags", "decision",
    "samples", "max_gap_ms", "baseline_gas_cv_pct", "baseline_gas_change_pct", "gas_drop_pct",
    "gas_late_recovery_delta_pct", "humidity_at_gas_min_delta_pp", *HUMIDITY_COVERAGE,
)
DECISIONS = ("trial_id", "decision", "reason")


def response_summary(capture):
    data = capture.data
    begin, baseline_end = capture.baseline_limits
    placed, removed, end = (capture.markers[key] for key in ("placed", "removed", "end"))
    if baseline_end - begin < 20_000 or min(removed - placed, end - removed) < OBSERVATION_MS:
        raise ValueError("requires 20 s baseline and at least 60 s each of exposure and recovery")
    max_gap = int(data["elapsed_ms"].diff().dropna().max())
    if max_gap > MAX_GAP_MS:
        raise ValueError(f"capture has a {max_gap} ms gap above the {MAX_GAP_MS} ms limit")
    baseline = window(data, begin, baseline_end, "baseline")
    exposure = window(data, placed, removed, "full exposure")
    first_minute = window(data, placed, placed + OBSERVATION_MS, "first minute of exposure")
    recovery = window(data, removed, removed + OBSERVATION_MS, "first minute of recovery")
    late_gas = recovery.loc[recovery["elapsed_ms"] >= removed + 45_000, "gas_ohm"]
    gas = baseline["gas_ohm"]
    half = len(gas) // 2
    gas_mean = gas.mean()
    rh = baseline["humidity_pct"].mean()
    at_min_gas = exposure.loc[exposure["gas_ohm"].idxmin()]
    metrics = {
        "samples": len(data), "max_gap_ms": max_gap,
        "baseline_gas_cv_pct": 100 * gas.std() / gas_mean,
        "baseline_gas_change_pct": 100 * (gas.iloc[-half:].mean() - gas.iloc[:half].mean()) / gas_mean,
        "gas_drop_pct": 100 * (1 - at_min_gas["gas_ohm"] / gas_mean),
        "gas_late_recovery_delta_pct": 100 * (late_gas.median() / gas_mean - 1),
        "baseline_humidity_pct": rh,
        "humidity_at_gas_min_delta_pp": at_min_gas["humidity_pct"] - rh,
        "humidity_peak_delta_pp": exposure["humidity_pct"].max() - rh,
        "temperature_delta_c": first_minute["temp_c"].mean() - baseline["temp_c"].mean(),
    }
    for start, field in zip(range(0, 60, 15), HUMIDITY_BINS):
        mask = first_minute["elapsed_ms"].between(placed + start * 1000, placed + (start + 15) * 1000, inclusive="left")
        metrics[field] = first_minute.loc[mask, "humidity_pct"].mean() - rh
    return {key: float(value) if key not in {"samples", "max_gap_ms"} else value for key, value in metrics.items()}


def audit_session(directory):
    row = {"trial_id": directory.name, "directory": str(directory), "quality": "invalid"}
    try:
        metadata, _ = read_json_object(directory / "trial.json")
        row.update({field: metadata.get(field, "") for field in META})
        row["capture_status"] = metadata.get("status", "")
        if metadata.get("trial_id") != directory.name:
            raise ValueError("directory name and trial.json trial_id differ")
        if metadata.get("source") != "serial":
            raise ValueError("trial.json source is not serial")
        if row["capture_status"] != "complete":
            row.update(quality="incomplete", reason=metadata.get("reason", "capture did not complete"))
            return row, None
        if row["label"] not in LABELS or not isinstance(row["block_id"], str) or not row["block_id"].strip():
            raise ValueError("missing block ID or unknown condition")
        if date.fromisoformat(row["day_id"]).isoformat() != row["day_id"]:
            raise ValueError("day_id must be YYYY-MM-DD")
        if not (directory / "serial.txt").stat().st_size:
            raise ValueError("raw serial.txt is empty")
        capture = load_completed_session(directory)
        row.update(response_summary(capture))
        flags = [field + " missing" for field in META[3:] if not row[field]]
        for field in ("diagnostics", "malformed_lines"):
            if metadata.get(field):
                flags.append(f"{field}={metadata[field]}")
        row.update(quality="review", review_flags=" | ".join(flags))
        baseline_start, baseline_end = capture.baseline_limits
        manifest = {
            "trial_id": row["trial_id"], "path": capture.measurements_path,
            "label": row["label"], "day_id": row["day_id"], "block_id": row["block_id"],
            "baseline_start_ms": baseline_start, "baseline_end_ms": baseline_end,
            "exposure_start_ms": capture.markers["placed"], "recovery_start_ms": capture.markers["removed"],
            "end_ms": capture.markers["end"], "status": "complete", "source": "serial",
            "measurement_sha256": hashlib.sha256(capture.measurements_path.read_bytes()).hexdigest(),
        }
        return row, manifest
    except (OSError, TypeError, ValueError) as exc:
        row["reason"] = str(exc)
        return row, None


def load_decisions(path, known):
    decisions = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not set(DECISIONS).issubset(reader.fieldnames or []):
            raise ValueError("review CSV requires trial_id,decision,reason headers")
        for row in reader:
            name = row["trial_id"]
            if name not in known or name in decisions:
                raise ValueError(f"unknown or duplicate reviewed trial: {name}")
            decision = (row["decision"] or "").strip().lower()
            reason = (row["reason"] or "").strip()
            if decision not in {"", "include", "exclude"} or (decision and not reason):
                raise ValueError(f"{name}: use include/exclude with a reason, or leave unreviewed blank")
            decisions[name] = {"decision": decision or "pending", "reason": reason}
    return decisions


def humidity_comparison(rows):
    orange = [row for row in rows if row["label"] == "orange_peel"]
    humidity = [row for row in rows if row["label"] == "humidity_only"]
    comparison = {"orange_runs": len(orange), "humidity_runs": len(humidity), "envelopes": {}, "orange_outside": []}
    if not orange or not humidity:
        comparison["status"] = "missing_orange_or_humidity_runs"
        return comparison
    comparison["status"] = "descriptive_only"
    for metric in HUMIDITY_COVERAGE:
        control_low, control_high = min(row[metric] for row in humidity), max(row[metric] for row in humidity)
        comparison["envelopes"][metric] = {
            "orange_range": [min(row[metric] for row in orange), max(row[metric] for row in orange)],
            "humidity_range": [control_low, control_high],
            "orange_inside_count": sum(control_low <= row[metric] <= control_high for row in orange),
        }
    for row in orange:
        outside = [name for name, values in comparison["envelopes"].items()
                   if not values["humidity_range"][0] <= row[name] <= values["humidity_range"][1]]
        if outside:
            comparison["orange_outside"].append({"trial_id": row["trial_id"], "metrics": outside})
    return comparison


def accepted_pairs(rows):
    by_block = defaultdict(list)
    for row in rows:
        if row["label"] in {"orange_peel", "dry_sham"}:
            by_block[row["block_id"]].append(row)
    matches = {block: group[0]["day_id"] for block, group in by_block.items()
               if Counter(row["label"] for row in group) == {"orange_peel": 1, "dry_sham": 1}
               and len({row["day_id"] for row in group}) == 1}
    return matches, sorted(set(by_block) - set(matches))


def save_document(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            write(file)
        except BaseException:
            file.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def save_csv(path, fields, rows):
    def write(file):
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    save_document(path, write)


def relative_path(path, root):
    try:
        return os.path.relpath(path, root)
    except ValueError:  # Windows can place an imported batch on another drive.
        return str(path)


def review(sessions, output, decisions_path=None):
    output_names = {"trial_review.csv", "review_decisions_template.csv", "summary.json", "humidity_coverage.json", "training_manifest.csv"}
    if decisions_path and decisions_path.resolve() in {(output / name).resolve() for name in output_names}:
        raise ValueError("save or copy the review decisions to a separate file outside the generated reports")
    roots = sorted({root.resolve() for root in sessions})
    directories = sorted({path.resolve() for root in roots if root.is_dir() for path in root.iterdir() if path.is_dir()})
    audited = [audit_session(directory) for directory in directories]
    names = Counter(row["trial_id"] for row, _ in audited)
    hashes = Counter(item["measurement_sha256"] for _, item in audited if item)
    decisions = load_decisions(decisions_path, set(names)) if decisions_path else {}
    accepted = []
    eligible = []
    rows = []
    for row, item in audited:
        key = row["trial_id"]
        if names[key] > 1 or (item and hashes[item["measurement_sha256"]] > 1):
            row.update(quality="invalid", reason="duplicate trial ID or identical measurement bytes")
            item = None
        decision = decisions.get(key, {"decision": "pending", "reason": ""})
        row.update(decision=decision["decision"], review_reason=decision["reason"])
        rows.append(row)
        if item:
            eligible.append(row)
        if row["decision"] == "include":
            if item is None:
                raise ValueError(f"cannot include {key}: {row.get('reason', row['quality'])}")
            accepted.append(item)

    chosen = [row for row in eligible if row["decision"] == "include"]
    pairs, incomplete = accepted_pairs(chosen)
    comparison = humidity_comparison(chosen if decisions_path else eligible)
    comparison["basis"] = "reviewed_inclusions" if decisions_path else "technically_valid_preview"
    comparison["interpretation"] = "Per-metric ranges are descriptive envelopes across runs, not simultaneous trajectory matches."
    summary = {
        "session_dirs": len(directories), "absent_roots": [str(root) for root in roots if not root.is_dir()],
        "quality_counts": dict(Counter(row["quality"] for row in rows)), "included": len(chosen),
        "pending": sum(row["decision"] == "pending" for row in eligible),
        "included_labels": dict(Counter(row["label"] for row in chosen)),
        "matched_pairs": pairs, "matched_pair_days": sorted(set(pairs.values())), "unpaired_blocks": incomplete,
        "current_plan_pair_count_met": len(pairs) >= 10 and len(set(pairs.values())) >= 4,
        "manifest_written": decisions_path is not None,
    }
    save_csv(output / "trial_review.csv", (*REVIEW, "review_reason"), rows)
    save_csv(output / "review_decisions_template.csv", DECISIONS, [{"trial_id": key} for key in sorted(names)])
    for name, value in (("summary.json", summary), ("humidity_coverage.json", comparison)):
        save_document(output / name, lambda file: json.dump(value, file, indent=2, ensure_ascii=False, allow_nan=False))
    if decisions_path:
        for row in accepted:
            row["path"] = relative_path(row["path"], output.resolve())
        save_csv(output / "training_manifest.csv", MANIFEST, accepted)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", action="append", type=Path, help="session root, repeat for additional roots")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data" / "processed" / "development_review")
    parser.add_argument("--decisions", type=Path, help="explicit trial_id,decision,reason review CSV for training export")
    args = parser.parse_args()
    try:
        summary = review(args.sessions or [ROOT / "data" / "sessions"], args.output_dir, args.decisions)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(
        f"Reviewed {summary['session_dirs']} sessions. "
        f"{summary['included']} trials passed manual review. "
        f"Report: {args.output_dir.resolve()}"
    )


if __name__ == "__main__":
    main()
