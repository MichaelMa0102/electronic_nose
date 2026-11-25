#!/usr/bin/env python3
"""SVD component audit and out-of-time gas-concentration benchmark.

The study uses the Saarland MOS sensor drift dataset (Zenodo 15423482).
Each SGP40 device is treated as one four-pixel electronic nose. Repeated
temperature cycles from the same unique gas mixture (UGM) are aggregated
before any model fitting to avoid pseudo-replication.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib-drift-svd")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy.io import loadmat
from sklearn.cross_decomposition import PLSRegression
from sklearn.decomposition import PCA
from sklearn.linear_model import Ridge
from sklearn.metrics import r2_score
from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler


COMMON_GASES = ("acetone", "ethanol", "formaldehyde", "hydrogen", "toluene")
DISPLAY_GASES = {
    "acetone": "Acetone",
    "ethanol": "Ethanol",
    "formaldehyde": "Formaldehyde",
    "hydrogen": "Hydrogen",
    "toluene": "Toluene",
}
TARGET_RANGES = np.array([300.0, 300.0, 300.0, 1500.0, 300.0])
EXPECTED_MD5 = {
    "Zenodo_First_Calibration.mat": "0205135ec71cf52c9b33fe1215d61cd5",
    "Zenodo_Second_Calibration.mat": "e0b15cfb6d3fffdefd3ac76ebdec379a",
}
K_VALUES = (1, 2, 4, 8, 16, 32, 64, 96, 128)
PLS_K_VALUES = (2, 4, 8, 16)
ALPHAS = (0.1, 1.0, 10.0, 100.0, 1000.0)


@dataclass
class DeviceData:
    X: np.ndarray
    y: np.ndarray
    humidity: np.ndarray
    state: np.ndarray
    unix_time: np.ndarray


def md5sum(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(chunk_size), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_raw_files(raw_dir: Path) -> None:
    for name, expected in EXPECTED_MD5.items():
        path = raw_dir / name
        if not path.exists():
            raise FileNotFoundError(
                f"Missing {path}. Download it from https://zenodo.org/records/15423482"
            )
        observed = md5sum(path)
        if observed != expected:
            raise ValueError(f"MD5 mismatch for {name}: {observed} != {expected}")


def segment_mean_slope(raw: np.ndarray) -> np.ndarray:
    """Extract mean and least-squares slope from each one-second segment.

    Input shape: cycles x 1440, sampled at 10 Hz for 144 seconds.
    Output shape: cycles x 288 (mean and slope for 144 segments).
    """
    if raw.ndim != 2 or raw.shape[1] != 1440:
        raise ValueError(f"Expected (n_cycles, 1440), received {raw.shape}")
    blocks = raw.astype(np.float64, copy=False).reshape(raw.shape[0], 144, 10)
    means = blocks.mean(axis=2)
    t = np.arange(10, dtype=np.float64) / 10.0
    centered_t = t - t.mean()
    slopes = np.einsum("nsi,i->ns", blocks, centered_t) / np.dot(
        centered_t, centered_t
    )
    features = np.empty((raw.shape[0], 288), dtype=np.float32)
    features[:, 0::2] = means
    features[:, 1::2] = slopes
    return features


def _device_id(field_name: str) -> str:
    return field_name.split("_sensor")[0].replace("SGP40_", "")


def load_and_aggregate(path: Path) -> dict[str, DeviceData]:
    data = loadmat(
        path, variable_names=["sensor", "target", "time"], simplify_cells=True
    )
    target = data["target"]
    states_all = np.asarray(target["states"], dtype=float)
    valid = np.isfinite(states_all)
    states = states_all[valid].astype(int)
    unique_states = np.unique(states)

    y_cycles = np.column_stack(
        [np.asarray(target[gas], dtype=float)[valid] for gas in COMMON_GASES]
    )
    humidity_cycles = np.asarray(target["water"], dtype=float)[valid]
    time_cycles = np.asarray(data["time"]["unixtime"], dtype=float)[valid]

    y_state = np.vstack([np.median(y_cycles[states == s], axis=0) for s in unique_states])
    humidity_state = np.array(
        [np.median(humidity_cycles[states == s]) for s in unique_states]
    )
    time_state = np.array([np.median(time_cycles[states == s]) for s in unique_states])

    fields = sorted(data["sensor"])
    device_ids = sorted({_device_id(name) for name in fields})
    result: dict[str, DeviceData] = {}
    for device in device_ids:
        pixel_fields = [f"SGP40_{device}_sensor{i}" for i in range(4)]
        cycle_features = np.concatenate(
            [
                segment_mean_slope(np.asarray(data["sensor"][field])[valid])
                for field in pixel_fields
            ],
            axis=1,
        )
        X_state = np.vstack(
            [np.median(cycle_features[states == s], axis=0) for s in unique_states]
        ).astype(np.float32)
        result[device] = DeviceData(
            X=X_state,
            y=y_state.astype(np.float32),
            humidity=humidity_state.astype(np.float32),
            state=unique_states.astype(np.int16),
            unix_time=time_state,
        )
    return result


def save_cache(
    cache_path: Path,
    first: dict[str, DeviceData],
    second: dict[str, DeviceData],
) -> None:
    arrays: dict[str, np.ndarray] = {}
    for year, collection in (("2023", first), ("2024", second)):
        for device, item in collection.items():
            prefix = f"{year}__{device}__"
            arrays[prefix + "X"] = item.X
            arrays[prefix + "y"] = item.y
            arrays[prefix + "humidity"] = item.humidity
            arrays[prefix + "state"] = item.state
            arrays[prefix + "unix_time"] = item.unix_time
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache_path, **arrays)


def load_cache(cache_path: Path) -> tuple[dict[str, DeviceData], dict[str, DeviceData]]:
    archive = np.load(cache_path)
    output: dict[str, dict[str, DeviceData]] = {"2023": {}, "2024": {}}
    devices = sorted({key.split("__")[1] for key in archive.files})
    for year in output:
        for device in devices:
            prefix = f"{year}__{device}__"
            output[year][device] = DeviceData(
                X=archive[prefix + "X"],
                y=archive[prefix + "y"],
                humidity=archive[prefix + "humidity"],
                state=archive[prefix + "state"],
                unix_time=archive[prefix + "unix_time"],
            )
    return output["2023"], output["2024"]


def get_or_create_features(
    raw_dir: Path, cache_path: Path
) -> tuple[dict[str, DeviceData], dict[str, DeviceData]]:
    verify_raw_files(raw_dir)
    if cache_path.exists():
        return load_cache(cache_path)
    first = load_and_aggregate(raw_dir / "Zenodo_First_Calibration.mat")
    second = load_and_aggregate(raw_dir / "Zenodo_Second_Calibration.mat")
    save_cache(cache_path, first, second)
    return first, second


def squared_corr(x: np.ndarray, y: np.ndarray) -> float:
    if np.std(x) == 0 or np.std(y) == 0:
        return 0.0
    value = np.corrcoef(x, y)[0, 1]
    return float(value * value)


def standardized_within_year_time(
    t_2023: np.ndarray, t_2024: np.ndarray
) -> np.ndarray:
    pieces = []
    for values in (t_2023, t_2024):
        values = np.asarray(values, dtype=float)
        pieces.append((values - values.mean()) / values.std())
    return np.concatenate(pieces)


def component_audit(
    first: dict[str, DeviceData],
    second: dict[str, DeviceData],
    max_components: int = 128,
) -> pd.DataFrame:
    rows: list[dict[str, float | int | str]] = []
    for device in sorted(first):
        a, b = first[device], second[device]
        X = np.vstack([a.X, b.X])
        y = np.vstack([a.y, b.y])
        humidity = np.concatenate([a.humidity, b.humidity])
        year = np.concatenate([np.zeros(len(a.X)), np.ones(len(b.X))])
        time_within_year = standardized_within_year_time(a.unix_time, b.unix_time)

        Xz = StandardScaler().fit_transform(X)
        n_components = min(max_components, Xz.shape[0] - 1, Xz.shape[1])
        pca = PCA(n_components=n_components, svd_solver="full")
        scores = pca.fit_transform(Xz)
        for j in range(n_components):
            gas_r2 = {
                gas: squared_corr(scores[:, j], y[:, idx])
                for idx, gas in enumerate(COMMON_GASES)
            }
            rows.append(
                {
                    "device": device,
                    "component": j + 1,
                    "explained_variance_ratio": pca.explained_variance_ratio_[j],
                    "year_r2": squared_corr(scores[:, j], year),
                    "humidity_r2": squared_corr(scores[:, j], humidity),
                    "within_year_time_r2": squared_corr(
                        scores[:, j], time_within_year
                    ),
                    "max_gas_r2": max(gas_r2.values()),
                    "mean_gas_r2": float(np.mean(list(gas_r2.values()))),
                    **{f"{gas}_r2": value for gas, value in gas_r2.items()},
                }
            )
    return pd.DataFrame(rows)


def _scaled_rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(np.mean(np.sqrt(np.mean(((y_true - y_pred) / TARGET_RANGES) ** 2, axis=0))))


def cross_validate_models(
    X: np.ndarray,
    y: np.ndarray,
    random_state: int,
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    splitter = KFold(n_splits=5, shuffle=True, random_state=random_state)
    raw_losses = {(alpha,): [] for alpha in ALPHAS}
    pca_losses = {(k, alpha): [] for k in K_VALUES for alpha in ALPHAS}
    pls_losses = {(k,): [] for k in PLS_K_VALUES}

    for train_index, valid_index in splitter.split(X):
        scaler = StandardScaler().fit(X[train_index])
        X_train = scaler.transform(X[train_index])
        X_valid = scaler.transform(X[valid_index])
        y_train, y_valid = y[train_index], y[valid_index]
        y_scaler = StandardScaler().fit(y_train)
        y_train_scaled = y_scaler.transform(y_train)

        for alpha in ALPHAS:
            model = Ridge(alpha=alpha).fit(X_train, y_train)
            raw_losses[(alpha,)].append(_scaled_rmse(y_valid, model.predict(X_valid)))

        max_k = min(max(K_VALUES), len(train_index) - 1, X.shape[1])
        pca = PCA(
            n_components=max_k,
            svd_solver="randomized",
            random_state=random_state,
        )
        Z_train = pca.fit_transform(X_train)
        Z_valid = pca.transform(X_valid)
        for k in K_VALUES:
            if k > max_k:
                continue
            for alpha in ALPHAS:
                model = Ridge(alpha=alpha).fit(Z_train[:, :k], y_train)
                pca_losses[(k, alpha)].append(
                    _scaled_rmse(y_valid, model.predict(Z_valid[:, :k]))
                )
        for k in PLS_K_VALUES:
            model = PLSRegression(n_components=k, scale=False, max_iter=1000).fit(
                X_train, y_train_scaled
            )
            predicted = y_scaler.inverse_transform(model.predict(X_valid))
            pls_losses[(k,)].append(_scaled_rmse(y_valid, predicted))

    rows = [
        {
            "method": "Raw Ridge",
            "k": X.shape[1],
            "alpha": alpha,
            "cv_nrmse": np.mean(losses),
        }
        for (alpha,), losses in raw_losses.items()
    ]
    rows.extend(
        {
            "method": "Top-k SVD + Ridge",
            "k": k,
            "alpha": alpha,
            "cv_nrmse": np.mean(losses),
        }
        for (k, alpha), losses in pca_losses.items()
        if losses
    )
    rows.extend(
        {
            "method": "PLS (supervised)",
            "k": k,
            "alpha": np.nan,
            "cv_nrmse": np.mean(losses),
        }
        for (k,), losses in pls_losses.items()
    )
    frame = pd.DataFrame(rows)
    raw_best = frame[frame["method"] == "Raw Ridge"].sort_values("cv_nrmse").iloc[0]
    pca_best = (
        frame[frame["method"] == "Top-k SVD + Ridge"]
        .sort_values("cv_nrmse")
        .iloc[0]
    )
    pls_best = (
        frame[frame["method"] == "PLS (supervised)"]
        .sort_values("cv_nrmse")
        .iloc[0]
    )
    choice = {
        "raw_alpha": float(raw_best["alpha"]),
        "pca_alpha": float(pca_best["alpha"]),
        "pca_k": int(pca_best["k"]),
        "raw_cv_nrmse": float(raw_best["cv_nrmse"]),
        "pca_cv_nrmse": float(pca_best["cv_nrmse"]),
        "pls_k": int(pls_best["k"]),
        "pls_cv_nrmse": float(pls_best["cv_nrmse"]),
    }
    return frame, choice


def remove_direction(
    X_source: np.ndarray, X_target: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Remove the source-to-target mean-shift direction from both domains."""
    direction = X_target.mean(axis=0) - X_source.mean(axis=0)
    norm_sq = float(np.dot(direction, direction))
    if norm_sq == 0:
        return X_source.copy(), X_target.copy()
    source_projection = np.outer(X_source @ direction / norm_sq, direction)
    target_projection = np.outer(X_target @ direction / norm_sq, direction)
    return X_source - source_projection, X_target - target_projection


def fit_predict_methods(
    first: DeviceData,
    second: DeviceData,
    choice: dict[str, float | int],
    random_state: int,
) -> dict[str, np.ndarray]:
    scaler = StandardScaler().fit(first.X)
    X_source = scaler.transform(first.X)
    X_target = scaler.transform(second.X)

    raw = Ridge(alpha=float(choice["raw_alpha"])).fit(X_source, first.y)
    predictions = {"Raw Ridge": raw.predict(X_target)}

    centered_target = X_target - X_target.mean(axis=0, keepdims=True)
    predictions["Raw + target centering"] = raw.predict(centered_target)

    source_removed, target_removed = remove_direction(X_source, X_target)
    removed_model = Ridge(alpha=float(choice["raw_alpha"])).fit(
        source_removed, first.y
    )
    predictions["Mean-shift direction removed"] = removed_model.predict(
        target_removed
    )

    k = int(choice["pca_k"])
    pca = PCA(n_components=k, svd_solver="full", random_state=random_state)
    Z_source = pca.fit_transform(X_source)
    pca_model = Ridge(alpha=float(choice["pca_alpha"])).fit(Z_source, first.y)
    predictions["Top-k SVD + Ridge"] = pca_model.predict(pca.transform(X_target))
    predictions["Top-k SVD + target centering"] = pca_model.predict(
        pca.transform(centered_target)
    )

    y_scaler = StandardScaler().fit(first.y)
    pls = PLSRegression(
        n_components=int(choice["pls_k"]), scale=False, max_iter=1000
    ).fit(X_source, y_scaler.transform(first.y))
    predictions["PLS (supervised)"] = y_scaler.inverse_transform(
        pls.predict(X_target)
    )
    predictions["PLS + target centering"] = y_scaler.inverse_transform(
        pls.predict(centered_target)
    )
    return predictions


def prediction_metrics(
    first: dict[str, DeviceData],
    second: dict[str, DeviceData],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    cv_frames = []
    choice_rows = []
    metric_rows = []
    prediction_rows = []

    for device_index, device in enumerate(sorted(first)):
        cv_frame, choice = cross_validate_models(
            first[device].X, first[device].y, random_state=100 + device_index
        )
        cv_frame["device"] = device
        cv_frames.append(cv_frame)
        choice_rows.append({"device": device, **choice})
        predictions = fit_predict_methods(
            first[device],
            second[device],
            choice,
            random_state=100 + device_index,
        )
        for method, predicted in predictions.items():
            for gas_index, gas in enumerate(COMMON_GASES):
                actual = second[device].y[:, gas_index]
                estimate = predicted[:, gas_index]
                rmse = float(np.sqrt(np.mean((actual - estimate) ** 2)))
                metric_rows.append(
                    {
                        "device": device,
                        "method": method,
                        "gas": gas,
                        "rmse_ppb": rmse,
                        "nrmse_pct": 100.0 * rmse / TARGET_RANGES[gas_index],
                        "r2": r2_score(actual, estimate),
                    }
                )
                prediction_rows.extend(
                    {
                        "device": device,
                        "state_2024": int(state),
                        "method": method,
                        "gas": gas,
                        "actual_ppb": float(actual_value),
                        "predicted_ppb": float(predicted_value),
                        "squared_normalized_error": float(
                            ((actual_value - predicted_value) / TARGET_RANGES[gas_index])
                            ** 2
                        ),
                    }
                    for state, actual_value, predicted_value in zip(
                        second[device].state, actual, estimate
                    )
                )
    return (
        pd.concat(cv_frames, ignore_index=True),
        pd.DataFrame(choice_rows),
        pd.DataFrame(metric_rows),
        pd.DataFrame(prediction_rows),
    )


def bootstrap_methods(
    predictions: pd.DataFrame, iterations: int = 2000, seed: int = 20260728
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    states = np.sort(predictions["state_2024"].unique())
    methods = sorted(predictions["method"].unique())
    rows = []
    for method in methods:
        subset = predictions[predictions["method"] == method]
        pivot = subset.pivot_table(
            index="state_2024",
            columns=["device", "gas"],
            values="squared_normalized_error",
        ).reindex(states)
        values = pivot.to_numpy()
        estimates = np.empty(iterations)
        for i in range(iterations):
            sample = values[rng.integers(0, len(values), len(values))]
            estimates[i] = 100.0 * np.mean(np.sqrt(np.nanmean(sample, axis=0)))
        point = 100.0 * np.mean(np.sqrt(np.nanmean(values, axis=0)))
        rows.append(
            {
                "method": method,
                "mean_nrmse_pct": point,
                "ci_low_pct": float(np.quantile(estimates, 0.025)),
                "ci_high_pct": float(np.quantile(estimates, 0.975)),
            }
        )
    return pd.DataFrame(rows).sort_values("mean_nrmse_pct")


def paired_bootstrap_vs_raw(
    predictions: pd.DataFrame,
    iterations: int = 2000,
    seed: int = 20260728,
) -> pd.DataFrame:
    """Paired UGM bootstrap of each method's nRMSE difference from Raw Ridge."""
    rng = np.random.default_rng(seed)
    states = np.sort(predictions["state_2024"].unique())
    arrays: dict[str, np.ndarray] = {}
    for method, subset in predictions.groupby("method"):
        arrays[method] = (
            subset.pivot_table(
                index="state_2024",
                columns=["device", "gas"],
                values="squared_normalized_error",
            )
            .reindex(states)
            .to_numpy()
        )

    def score(values: np.ndarray) -> float:
        return 100.0 * float(np.mean(np.sqrt(np.nanmean(values, axis=0))))

    raw = arrays["Raw Ridge"]
    bootstrap_indices = rng.integers(0, len(states), size=(iterations, len(states)))
    rows = []
    for method, values in arrays.items():
        if method == "Raw Ridge":
            continue
        point = score(values) - score(raw)
        differences = np.empty(iterations)
        for i, sample_index in enumerate(bootstrap_indices):
            differences[i] = score(values[sample_index]) - score(raw[sample_index])
        rows.append(
            {
                "method": method,
                "delta_nrmse_vs_raw_pct_points": point,
                "ci_low_pct_points": float(np.quantile(differences, 0.025)),
                "ci_high_pct_points": float(np.quantile(differences, 0.975)),
            }
        )
    return pd.DataFrame(rows).sort_values("delta_nrmse_vs_raw_pct_points")


def make_figures(
    component_df: pd.DataFrame,
    cv_df: pd.DataFrame,
    metrics_df: pd.DataFrame,
    bootstrap_df: pd.DataFrame,
    figure_dir: Path,
) -> None:
    figure_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", context="talk")

    component_summary = (
        component_df.groupby("component")
        .agg(
            explained_variance_ratio=("explained_variance_ratio", "median"),
            year_r2=("year_r2", "median"),
            humidity_r2=("humidity_r2", "median"),
            max_gas_r2=("max_gas_r2", "median"),
            within_year_time_r2=("within_year_time_r2", "median"),
        )
        .reset_index()
    )
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    axes[0].plot(
        component_summary["component"],
        component_summary["explained_variance_ratio"],
        marker="o",
        markersize=3,
    )
    axes[0].set_yscale("log")
    axes[0].set_xlabel("Pooled SVD component")
    axes[0].set_ylabel("Median explained variance ratio")
    axes[0].set_title("Variance falls rapidly")
    for column, label in (
        ("year_r2", "Year / domain"),
        ("max_gas_r2", "Best gas"),
        ("humidity_r2", "Humidity"),
        ("within_year_time_r2", "Within-year date"),
    ):
        axes[1].plot(
            component_summary["component"],
            component_summary[column],
            label=label,
        )
    axes[1].set_xlabel("Pooled SVD component")
    axes[1].set_ylabel(r"Median univariate $R^2$")
    axes[1].set_title("What each component tracks")
    axes[1].legend(fontsize=10)
    fig.tight_layout()
    fig.savefig(figure_dir / "01_component_audit.png", dpi=180)
    plt.close(fig)

    best_cv = (
        cv_df[cv_df["method"] == "Top-k SVD + Ridge"]
        .groupby(["device", "k"], as_index=False)["cv_nrmse"]
        .min()
    )
    curve = best_cv.groupby("k")["cv_nrmse"].agg(["mean", "std"]).reset_index()
    raw = (
        cv_df[cv_df["method"] == "Raw Ridge"]
        .groupby("device")["cv_nrmse"]
        .min()
    )
    fig, ax = plt.subplots(figsize=(8.5, 5.5))
    ax.errorbar(
        curve["k"],
        100 * curve["mean"],
        yerr=100 * curve["std"],
        marker="o",
        capsize=3,
        label="Top-k SVD + Ridge",
    )
    ax.axhline(100 * raw.mean(), color="black", linestyle="--", label="Raw Ridge")
    ax.set_xscale("log", base=2)
    ax.set_xlabel("Retained SVD components (k)")
    ax.set_ylabel("2023 CV mean nRMSE (%)")
    ax.set_title("Does truncation discard predictive information?")
    ax.legend()
    fig.tight_layout()
    fig.savefig(figure_dir / "02_cv_dimension_curve.png", dpi=180)
    plt.close(fig)

    ordered = bootstrap_df["method"].tolist()
    plot_data = bootstrap_df.set_index("method").loc[ordered]
    errors = np.vstack(
        [
            plot_data["mean_nrmse_pct"] - plot_data["ci_low_pct"],
            plot_data["ci_high_pct"] - plot_data["mean_nrmse_pct"],
        ]
    )
    fig, ax = plt.subplots(figsize=(10, 5.8))
    ax.barh(
        ordered,
        plot_data["mean_nrmse_pct"],
        xerr=errors,
        capsize=4,
        color=sns.color_palette("viridis", len(ordered)),
    )
    ax.invert_yaxis()
    ax.set_xlabel("2023 → 2024 mean nRMSE (%)")
    ax.set_title("Out-of-time concentration prediction")
    fig.tight_layout()
    fig.savefig(figure_dir / "03_cross_year_methods.png", dpi=180)
    plt.close(fig)

    heat = (
        metrics_df.groupby(["method", "gas"])["nrmse_pct"]
        .mean()
        .unstack("gas")
        .reindex(ordered)
        .rename(columns=DISPLAY_GASES)
    )
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.heatmap(heat, annot=True, fmt=".1f", cmap="mako_r", ax=ax)
    ax.set_xlabel("")
    ax.set_ylabel("")
    ax.set_title("Mean cross-year nRMSE by gas and method (%)")
    fig.tight_layout()
    fig.savefig(figure_dir / "04_gas_method_heatmap.png", dpi=180)
    plt.close(fig)

    scatter = component_df.copy()
    fig, ax = plt.subplots(figsize=(8.5, 6))
    points = ax.scatter(
        scatter["explained_variance_ratio"],
        scatter["max_gas_r2"],
        c=scatter["year_r2"],
        cmap="plasma",
        alpha=0.65,
        s=24,
    )
    ax.set_xscale("log")
    ax.set_xlabel("Explained variance ratio")
    ax.set_ylabel(r"Best gas association ($R^2$)")
    ax.set_title("Low variance does not imply low gas information")
    fig.colorbar(points, ax=ax, label=r"Year/domain association ($R^2$)")
    fig.tight_layout()
    fig.savefig(figure_dir / "05_variance_vs_gas_information.png", dpi=180)
    plt.close(fig)


def write_summary(
    output_dir: Path,
    first: dict[str, DeviceData],
    second: dict[str, DeviceData],
    component_df: pd.DataFrame,
    choices: pd.DataFrame,
    bootstrap_df: pd.DataFrame,
) -> None:
    first_component = component_df[component_df["component"] == 1]
    gas_in_tail = component_df[
        component_df["component"] >= component_df["component"].quantile(0.75)
    ]
    best = bootstrap_df.iloc[0]
    raw = bootstrap_df[bootstrap_df["method"] == "Raw Ridge"].iloc[0]
    payload = {
        "dataset": {
            "devices": len(first),
            "ugms_2023": int(len(next(iter(first.values())).state)),
            "ugms_2024": int(len(next(iter(second.values())).state)),
            "features_per_device": int(next(iter(first.values())).X.shape[1]),
            "common_gases": list(COMMON_GASES),
        },
        "component_audit": {
            "pc1_median_explained_variance_pct": float(
                100 * first_component["explained_variance_ratio"].median()
            ),
            "pc1_median_year_r2": float(first_component["year_r2"].median()),
            "pc1_median_max_gas_r2": float(first_component["max_gas_r2"].median()),
            "tail_max_observed_gas_r2": float(gas_in_tail["max_gas_r2"].max()),
        },
        "model_selection": {
            "median_selected_k": int(choices["pca_k"].median()),
            "selected_k_by_device": {
                row["device"]: int(row["pca_k"]) for _, row in choices.iterrows()
            },
        },
        "cross_year": {
            "best_method": str(best["method"]),
            "best_mean_nrmse_pct": float(best["mean_nrmse_pct"]),
            "best_ci_95_pct": [
                float(best["ci_low_pct"]),
                float(best["ci_high_pct"]),
            ],
            "raw_mean_nrmse_pct": float(raw["mean_nrmse_pct"]),
            "raw_ci_95_pct": [float(raw["ci_low_pct"]), float(raw["ci_high_pct"])],
        },
        "interpretation_warning": (
            "The 2023-to-2024 domain shift combines sensor aging with changed "
            "mixture composition (CO and ethyl acetate are absent in 2024) and "
            "a slightly different humidity range. It is not pure aging."
        ),
    }
    (output_dir / "summary.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-dir", type=Path, default=Path(__file__).parent)
    parser.add_argument("--skip-md5", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    project_dir = args.project_dir.resolve()
    raw_dir = project_dir / "data" / "raw"
    cache_path = project_dir / "data" / "processed_features.npz"
    output_dir = project_dir / "output"
    table_dir = output_dir / "tables"
    figure_dir = output_dir / "figures"
    table_dir.mkdir(parents=True, exist_ok=True)

    if args.skip_md5 and cache_path.exists():
        first, second = load_cache(cache_path)
    else:
        first, second = get_or_create_features(raw_dir, cache_path)

    component_df = component_audit(first, second)
    cv_df, choices, metrics_df, predictions_df = prediction_metrics(first, second)
    bootstrap_df = bootstrap_methods(predictions_df)
    paired_bootstrap_df = paired_bootstrap_vs_raw(predictions_df)

    component_df.to_csv(table_dir / "component_audit.csv", index=False)
    cv_df.to_csv(table_dir / "cv_dimension_results.csv", index=False)
    choices.to_csv(table_dir / "model_choices.csv", index=False)
    metrics_df.to_csv(table_dir / "cross_year_metrics.csv", index=False)
    predictions_df.to_csv(table_dir / "cross_year_predictions.csv", index=False)
    bootstrap_df.to_csv(table_dir / "bootstrap_method_summary.csv", index=False)
    paired_bootstrap_df.to_csv(
        table_dir / "paired_bootstrap_vs_raw.csv", index=False
    )
    make_figures(component_df, cv_df, metrics_df, bootstrap_df, figure_dir)
    write_summary(output_dir, first, second, component_df, choices, bootstrap_df)

    print(bootstrap_df.to_string(index=False))
    print(f"\nSaved results to {output_dir}")


if __name__ == "__main__":
    main()
