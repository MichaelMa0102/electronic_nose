"""Extract one reproducible feature row from a controlled trial."""

from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import numpy as np
import pandas as pd


MEASUREMENT_COLUMNS = ["elapsed_ms", "temp_c", "humidity_pct", "pressure_hpa", "gas_ohm"]
GAS_FEATURES = ["gas_peak_drop_pct", "gas_mean_drop_pct", "gas_late_recovery_delta_pct"]
ENV_FEATURES = ["humidity_mean_delta_pp", "humidity_peak_delta_pp", "temperature_mean_delta_c"]
FEATURE_SETS = {"gas": GAS_FEATURES, "environment": ENV_FEATURES, "combined": GAS_FEATURES + ENV_FEATURES}
FEATURE_VERSION = 1
OBSERVATION_MS = 60_000
MAX_GAP_MS = 6_000


@dataclass(frozen=True)
class TrialTiming:
    exposure_start_ms: int
    recovery_start_ms: int
    baseline_start_ms: int | None = None
    baseline_end_ms: int | None = None
    end_ms: int | None = None


def load_measurements(path: Path | BinaryIO) -> pd.DataFrame:
    data = pd.read_csv(path, encoding="utf-8-sig")
    missing = set(MEASUREMENT_COLUMNS) - set(data.columns)
    if missing:
        raise ValueError(f"measurement columns missing: {', '.join(sorted(missing))}")
    data = data[MEASUREMENT_COLUMNS].apply(pd.to_numeric, errors="raise")
    if data.empty or not np.isfinite(data.to_numpy()).all():
        raise ValueError("measurements are empty or contain missing/nonfinite fields")
    elapsed = data["elapsed_ms"].to_numpy()
    if (elapsed < 0).any() or not np.equal(elapsed, np.floor(elapsed)).all() or (np.diff(elapsed) <= 0).any():
        raise ValueError("elapsed_ms must contain strictly increasing, nonnegative integer board timestamps")
    if (data["gas_ohm"] <= 0).any() or (data["pressure_hpa"] <= 0).any():
        raise ValueError("gas resistance and pressure must be positive")
    if not data["humidity_pct"].between(0, 100).all():
        raise ValueError("relative humidity must be between 0 and 100")
    return data


def window(data: pd.DataFrame, start_ms: int, end_ms: int, name: str) -> pd.DataFrame:
    segment = data[data["elapsed_ms"].between(start_ms, end_ms, inclusive="left")]
    intervals = np.diff(np.r_[start_ms, segment["elapsed_ms"].to_numpy(), end_ms])
    if len(segment) < 5 or intervals.max() > MAX_GAP_MS:
        raise ValueError(f"{name} ({start_ms}–{end_ms} ms) has incomplete coverage or a sampling gap above {MAX_GAP_MS} ms")
    return segment


def extract_features(path: Path | BinaryIO, timing: TrialTiming) -> dict[str, float]:
    data = load_measurements(path)
    placement, removal = timing.exposure_start_ms, timing.recovery_start_ms
    begin = placement - 50_000 if timing.baseline_start_ms is None else timing.baseline_start_ms
    baseline_end = placement - 10_000 if timing.baseline_end_ms is None else timing.baseline_end_ms
    end = int(data["elapsed_ms"].iloc[-1]) if timing.end_ms is None else timing.end_ms
    if not 0 <= begin < baseline_end <= placement < removal < end:
        raise ValueError("expected baseline_start < baseline_end <= placement < removal < end with nonnegative timestamps")
    if baseline_end - begin < 20_000:
        raise ValueError("baseline window must cover at least 20 seconds")
    if removal - placement < OBSERVATION_MS or end - removal < OBSERVATION_MS:
        raise ValueError("provide at least 60 seconds each for exposure and recovery")

    data = data[data["elapsed_ms"] <= end]
    baseline = window(data, begin, baseline_end, "baseline")
    exposure = window(data, placement, placement + OBSERVATION_MS, "exposure")
    recovery = window(data, removal, removal + OBSERVATION_MS, "recovery")
    late_recovery = recovery.loc[recovery["elapsed_ms"] >= removal + 45_000, "gas_ohm"]
    reference_gas = baseline["gas_ohm"].median()
    reference_humidity = baseline["humidity_pct"].median()
    reference_temperature = baseline["temp_c"].median()

    return {
        "gas_peak_drop_pct": float(100 * (1 - exposure["gas_ohm"].min() / reference_gas)),
        "gas_mean_drop_pct": float(100 * (1 - exposure["gas_ohm"].mean() / reference_gas)),
        "gas_late_recovery_delta_pct": float(100 * (late_recovery.median() / reference_gas - 1)),
        "humidity_mean_delta_pp": float(exposure["humidity_pct"].mean() - reference_humidity),
        "humidity_peak_delta_pp": float(exposure["humidity_pct"].max() - reference_humidity),
        "temperature_mean_delta_c": float(exposure["temp_c"].mean() - reference_temperature),
    }
