"""Build the historical orange-peel reference or score one completed bench session."""

import argparse
from dataclasses import dataclass
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from trial_features import MAX_GAP_MS, load_measurements, window


ARCHIVE = Path(__file__).resolve().parents[1] / "electronic_nose_10_trials_github_update"
REPORT_DIR = Path(__file__).parent / "reports"
FEATURES = ["gas_drop_pct", "gas_mean_drop_first_45s_pct"]
REFERENCE_KIND = "single-condition historical consistency reference"
REFERENCE_VERSION = 1
EARLY_MS = 45_000


def archive_analyzer():
    spec = importlib.util.spec_from_file_location("archive_analysis", ARCHIVE / "ml" / "analyze_orange_trials.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def response_features(baseline: pd.DataFrame, exposure: pd.DataFrame, placement_ms: int) -> dict[str, float]:
    reference_gas = baseline["gas_ohm"].mean()
    early = exposure.loc[exposure["elapsed_ms"] < placement_ms + EARLY_MS, "gas_ohm"]
    if early.empty:
        raise ValueError("no measurements in the first 45 seconds of exposure")
    return {
        FEATURES[0]: float((reference_gas - exposure["gas_ohm"].min()) / reference_gas * 100),
        FEATURES[1]: float(100 * (1 - early.mean() / reference_gas)),
    }


def extract_recorded_features() -> pd.DataFrame:
    analysis = archive_analyzer()
    rows = []
    for trial_id, settings in analysis.CONFIG.items():
        filename = f"{trial_id}.csv"
        archived = analysis.RAW / filename
        path = archived if archived.is_file() else analysis.REPOSITORY_RAW / filename
        samples = pd.read_csv(path)
        summary = analysis.summarize(trial_id, samples, settings)
        start = summary["exposure_start_ms"]
        baseline = samples.loc[samples["elapsed_ms"].between(
            summary["baseline_window_start_ms"], summary["baseline_window_end_ms"], inclusive="left"
        )]
        exposure = samples.loc[samples["elapsed_ms"].between(start, summary["exposure_end_ms"])]
        summary.update(response_features(baseline, exposure, start))
        rows.append(summary)
    return pd.DataFrame.from_records(rows)


def fit_reference(train: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    data = train[FEATURES]
    center = data.median()
    spread = data.quantile(0.75) - data.quantile(0.25)
    if not np.isfinite(spread.to_numpy()).all() or spread.le(0).any():
        raise ValueError("reference needs positive interquartile ranges")
    return center, spread


def leave_one_trial_out(trials: pd.DataFrame) -> list[float]:
    scores = []
    for index, trial in trials.iterrows():
        center, spread = fit_reference(trials.drop(index))
        scores.append(reference_score(trial[FEATURES].astype(float), center, spread))
    return scores


def reference_score(features: pd.Series, center: pd.Series, spread: pd.Series) -> float:
    deviations = (features - center) / spread
    return float(np.sqrt(deviations.pow(2).mean()))


def read_json_object(path: Path) -> tuple[dict, str]:
    raw = path.read_bytes()
    value = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return value, hashlib.sha256(raw).hexdigest()


def board_ms(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("expected nonnegative integer board timestamps")
    return value


def observed_markers(metadata: dict, board_times: pd.Series) -> dict[str, int]:
    markers = metadata.get("markers")
    if not isinstance(markers, dict):
        raise ValueError("trial.json must contain capture markers")
    values = {}
    observed = set(board_times)
    for name in ("start", "placed", "removed", "end"):
        marker = markers.get(name)
        if not isinstance(marker, dict):
            raise ValueError(f"missing capture marker: {name}")
        before, estimate, after = (
            board_ms(marker.get(field)) for field in ("before_ms", "estimate_ms", "after_ms")
        )
        if not (before <= estimate <= after and 0 < after - before <= MAX_GAP_MS):
            raise ValueError(f"invalid marker bracket: {name}")
        if before not in observed or after not in observed:
            raise ValueError(f"marker bracket does not match measurements.csv: {name}")
        values[name] = estimate
    return values


@dataclass(frozen=True)
class CompletedCapture:
    metadata: dict
    metadata_sha256: str
    measurements_path: Path
    data: pd.DataFrame
    markers: dict[str, int]
    baseline_limits: tuple[int, int]


def load_completed_session(session: Path) -> CompletedCapture:
    metadata, metadata_hash = read_json_object(session / "trial.json")
    if metadata.get("source") != "serial" or metadata.get("status") != "complete":
        raise ValueError('trial.json must have source="serial" and status="complete"')
    trial_id = metadata.get("trial_id")
    if not isinstance(trial_id, str) or not trial_id.strip():
        raise ValueError("trial.json must contain a trial_id")
    measurements_path = session / "measurements.csv"
    data = load_measurements(measurements_path)
    if metadata.get("sample_count") != len(data):
        raise ValueError("trial.json sample_count differs from measurements.csv")
    elapsed = data["elapsed_ms"]
    markers = observed_markers(metadata, elapsed)
    start, placed, removed, end = (markers[name] for name in ("start", "placed", "removed", "end"))
    baseline_limits = metadata.get("baseline_window_ms")
    if not isinstance(baseline_limits, list) or len(baseline_limits) != 2:
        raise ValueError("trial.json must contain baseline_window_ms with two endpoints")
    baseline_start, baseline_end = map(board_ms, baseline_limits)
    if not start <= baseline_start < baseline_end <= placed < removed < end:
        raise ValueError("invalid baseline and event order")
    return CompletedCapture(metadata, metadata_hash, measurements_path, data, markers, (baseline_start, baseline_end))


def score_session(session: Path, reference_path: Path) -> dict:
    capture = load_completed_session(session)
    metadata = capture.metadata
    placed, removed = (capture.markers[name] for name in ("placed", "removed"))
    baseline_start, baseline_end = capture.baseline_limits
    early_end = placed + EARLY_MS
    if baseline_end - baseline_start < 20_000 or removed < early_end:
        raise ValueError("scoring requires at least 20 s of baseline and 45 s of exposure")

    data = capture.data
    baseline = window(data, baseline_start, baseline_end, "baseline")
    window(data, placed, removed, "exposure")
    window(data, placed, early_end, "first 45 seconds of exposure")
    # The archive treats a sample exactly at removal as part of the exposure.
    exposure = data.loc[data["elapsed_ms"].between(placed, removed)]
    features = response_features(baseline, exposure, placed)
    min_gas_index = exposure["gas_ohm"].idxmin()
    humidity_delta = exposure.loc[min_gas_index, "humidity_pct"] - baseline["humidity_pct"].mean()

    reference, reference_hash = read_json_object(reference_path)
    if (
        reference.get("kind") != REFERENCE_KIND
        or reference.get("feature_version", REFERENCE_VERSION) != REFERENCE_VERSION
        or reference.get("features") != FEATURES
        or reference.get("decision_threshold") is not None
    ):
        raise ValueError("incompatible historical reference schema")
    if any(not isinstance(reference.get(field), dict) for field in ("median", "interquartile_range")):
        raise ValueError("reference requires per-feature medians and interquartile ranges")
    center = pd.Series(reference["median"], index=FEATURES, dtype=float)
    spread = pd.Series(reference["interquartile_range"], index=FEATURES, dtype=float)
    if not np.isfinite(center).all() or not np.isfinite(spread).all() or spread.le(0).any():
        raise ValueError("reference requires finite medians and positive interquartile ranges")
    duration_ms = removed - placed
    historical_duration = reference.get("recorded_exposure_duration_ms")
    notes = []
    if historical_duration is not None:
        if not isinstance(historical_duration, list) or len(historical_duration) != 2:
            raise ValueError("invalid recorded exposure duration range in the reference")
        min_duration, max_duration = map(board_ms, historical_duration)
        if not min_duration <= duration_ms <= max_duration:
            notes.append("Exposure duration is outside the recorded range used by this reference.")
    return {
        "trial_id": metadata["trial_id"],
        "source": metadata["source"],
        "status": metadata["status"],
        "provenance": {key: metadata.get(key) for key in ("day_id", "sensor_id", "fixture_id", "firmware_id")},
        "input_sha256": {
            "trial_json": capture.metadata_sha256,
            "measurements_csv": hashlib.sha256(capture.measurements_path.read_bytes()).hexdigest(),
            "orange_reference_json": reference_hash,
        },
        "reference": {
            "kind": REFERENCE_KIND,
            "feature_version": REFERENCE_VERSION,
            "trials": reference.get("trials", []),
        },
        "windows_ms": {
            "baseline": [baseline_start, baseline_end],
            "exposure": [placed, removed],
            "first_45s_exposure": [placed, early_end],
        },
        "features": features,
        "diagnostics": {
            "baseline_gas_cv_pct": float(100 * baseline["gas_ohm"].std() / baseline["gas_ohm"].mean()),
            "humidity_change_at_gas_min_pp": float(humidity_delta),
            "exposure_duration_ms": duration_ms,
            "notes": notes,
        },
        "distance_iqr_units": reference_score(pd.Series(features), center, spread),
        "decision_threshold": None,
    }


def save_plot(trials: pd.DataFrame, output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    fig, (response, reference) = plt.subplots(1, 2, figsize=(11, 4.4), layout="constrained")
    ids = trials["trial_id"].str[-3:]
    response.scatter(trials["humidity_at_min_gas_increase_pp"], trials["gas_drop_pct"], color="#176E67", s=42)
    for _, row in trials.iterrows():
        response.annotate(
            row["trial_id"][-3:],
            (row["humidity_at_min_gas_increase_pp"], row["gas_drop_pct"]),
            xytext=(5, -9) if row["trial_id"] == "orange_010" else (5, 5),
            textcoords="offset points",
            fontsize=8,
        )
    response.margins(x=0.12, y=0.13)
    response.set(xlabel="Humidity change at gas minimum (percentage points)", ylabel="Peak gas-resistance drop (%)")
    reference.bar(ids, trials["leave_one_trial_out_score"], color="#176E67")
    reference.set(xlabel="Orange trial", ylabel="Held-out distance (IQR units)")
    for axis in (response, reference):
        axis.grid(axis="y", alpha=0.22)
        axis.set_axisbelow(True)
    fig.suptitle("Recorded orange peel trials | Response and single-condition reference", x=0.02, ha="left", weight="bold")
    fig.savefig(output, dpi=170)
    plt.close(fig)


def write_report(trials: pd.DataFrame, output: Path) -> None:
    gas = trials["gas_drop_pct"]
    humidity = trials["humidity_increase_pp"]
    synchronous = trials["humidity_at_min_gas_increase_pp"]
    minimum = trials["leave_one_trial_out_score"].min()
    maximum = trials["leave_one_trial_out_score"].max()
    largest = trials.loc[trials["leave_one_trial_out_score"].idxmax(), "trial_id"]
    lines = [
        "# Ten recorded orange-peel trials: response and reference model",
        "",
        f"Results were recalculated from {len(trials)} original CSV files. "
        f"Gas resistance fell in {int(gas.gt(0).sum())} of {len(trials)} trials during exposure. "
        f"Drops ranged from {gas.min():.1f}% to {gas.max():.1f}%, with a median of {gas.median():.1f}% "
        f"and a mean of {gas.mean():.1f}%. "
        f"The largest coefficient of variation in a historical baseline window was "
        f"{trials['baseline_gas_cv_pct'].max():.3f}%.",
        "",
        f"Peak relative humidity during exposure rose by {humidity.min():.1f} to {humidity.max():.1f} "
        f"percentage points. Relative humidity at the sample with minimum gas resistance changed by "
        f"{synchronous.min():.1f} to {synchronous.max():.1f} percentage points.",
        "",
        "## Leave-one-trial-out historical reference",
        "",
        "Two features describe each trial: the largest gas-resistance drop across the full exposure window "
        "and the mean drop in the first 45 seconds after exposure begins. "
        "For each feature, the other nine trials provide a median and interquartile range. "
        "The score is the root-mean-square distance of the held-out trial's two features from those medians, "
        "after scaling each distance by its interquartile range. A higher score indicates that the "
        "gas-resistance response differs more from the historical reference.",
        "",
        f"Leave-one-trial-out scores ranged from {minimum:.2f} to {maximum:.2f}. "
        f"{largest} had the highest score. The score helps prioritize historical waveforms for review. "
        "The current sample covers orange peel only. Classification, false-positive rates for unknown odors, "
        "and decision thresholds require control experiments. Formal evaluation needs actual sample-placement "
        "and removal markers and dry-sham and humidity controls collected across multiple days.",
        "",
        "| Trial | Largest gas-resistance drop | Humidity change at minimum gas resistance | Held-out score |",
        "| --- | ---: | ---: | ---: |",
    ]
    for _, row in trials.iterrows():
        lines.append(
            f"| {row['trial_id']} | {row['gas_drop_pct']:.1f}% | {row['humidity_at_min_gas_increase_pp']:+.1f} pp | "
            f"{row['leave_one_trial_out_score']:.2f} |"
        )
    lines.extend([
        "",
        "Sample placement in orange_002 is uncertain by about 9 seconds, and the historical baseline in "
        "orange_003 spans just 23 seconds. The air conditioner was turned off at the start of orange_006, "
        "and humidity changed substantially during orange_008. The per-trial CSV lists time windows, "
        "humidity timing differences, and experiment notes.",
        "",
        "![Recorded trial responses and held-out reference scores](orange_consistency.png)",
        "",
    ])
    output.write_text("\n".join(lines), encoding="utf-8")


def rebuild_reference(output: Path) -> None:
    trials = extract_recorded_features()
    trials["leave_one_trial_out_score"] = leave_one_trial_out(trials)
    center, spread = fit_reference(trials)
    output.mkdir(parents=True, exist_ok=True)
    trials.to_csv(output / "orange_trial_features.csv", index=False, float_format="%.8g")
    durations = trials["exposure_end_ms"] - trials["exposure_start_ms"]
    reference = {
        "kind": REFERENCE_KIND,
        "feature_version": REFERENCE_VERSION,
        "label": "orange_peel",
        "trials": trials["trial_id"].tolist(),
        "recorded_exposure_duration_ms": [int(durations.min()), int(durations.max())],
        "features": FEATURES,
        "median": center.to_dict(),
        "interquartile_range": spread.to_dict(),
        "score": "root-mean-square of feature distances from the median in IQR units",
        "decision_threshold": None,
    }
    (output / "orange_reference.json").write_text(json.dumps(reference, indent=2) + "\n", encoding="utf-8")
    save_plot(trials, output / "orange_consistency.png")
    write_report(trials, output / "orange_baseline.md")
    print(f"Recomputed {len(trials)} measured orange-peel trials. Reports: {output.resolve()}")


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["score"]:
        parser = argparse.ArgumentParser(prog=f"{Path(__file__).name} score", description="Score a completed serial session.")
        parser.add_argument("session", type=Path, help="directory containing measurements.csv and trial.json")
        parser.add_argument("--reference", type=Path, default=REPORT_DIR / "orange_reference.json")
        args = parser.parse_args(argv[1:])
        try:
            result = score_session(args.session, args.reference)
        except (OSError, TypeError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps(result, indent=2, allow_nan=False))
        return

    parser = argparse.ArgumentParser(description=__doc__, epilog="Use 'score --help' for the session scoring command.")
    parser.add_argument("--output-dir", type=Path, default=REPORT_DIR)
    args = parser.parse_args(argv)
    rebuild_reference(args.output_dir)


if __name__ == "__main__":
    main()
