#!/usr/bin/env python3
"""Stage 1: raw-curve SVD denoising for multi-gas concentration regression.

This script deliberately precedes the drift analysis.  It asks whether a
training-only low-rank reconstruction of the *raw four-pixel temperature-cycle
curves* improves within-2023 concentration prediction.  Every split is made at
the Unique Gas Mixture (UGM) level, so repeated cycles from one mixture never
appear on both sides of a fold.

No sensor signals or concentration labels are simulated.  Repeated real cycles
are used only to estimate repeatability; all prediction metrics are computed
from held-out real UGMs.
"""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib-raw-curve-svd")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy.io import loadmat
from sklearn.decomposition import PCA
from sklearn.linear_model import RidgeCV
from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler

from run_study import EXPECTED_MD5, md5sum, segment_mean_slope


GAS_FIELDS = (
    "acetone",
    "carbonMonoxide",
    "ethanol",
    "ethylAcetate",
    "formaldehyde",
    "hydrogen",
    "toluene",
)
GAS_LABELS = {
    "acetone": "Acetone",
    "carbonMonoxide": "Carbon monoxide",
    "ethanol": "Ethanol",
    "ethylAcetate": "Ethyl acetate",
    "formaldehyde": "Formaldehyde",
    "hydrogen": "Hydrogen",
    "toluene": "Toluene",
}
K_VALUES = (1, 2, 4, 8, 16, 32, 64, 96, 128)
RESIDUAL_K_VALUES = (4, 8, 16, 32, 64, 96, 128)
ALPHAS = np.logspace(-2, 4, 13)


@dataclass
class RawDeviceData:
    cycles: np.ndarray
    cycle_states: np.ndarray
    state_curves: np.ndarray
    state_ids: np.ndarray
    y: np.ndarray
    humidity: np.ndarray
    unix_time: np.ndarray


def verify_first_calibration(path: Path) -> None:
    expected = EXPECTED_MD5[path.name]
    observed = md5sum(path)
    if observed != expected:
        raise ValueError(f"MD5 mismatch for {path.name}: {observed} != {expected}")


def _device_id(field_name: str) -> str:
    return field_name.split("_sensor")[0].replace("SGP40_", "")


def load_first_calibration(path: Path) -> dict[str, RawDeviceData]:
    """Load real stable cycles and aggregate them to UGM-level raw curves."""
    verify_first_calibration(path)
    data = loadmat(
        path, variable_names=["sensor", "target", "time"], simplify_cells=True
    )
    target = data["target"]
    states_all = np.asarray(target["states"], dtype=float)
    valid = np.isfinite(states_all)
    states = states_all[valid].astype(int)
    state_ids = np.unique(states)

    y_cycles = np.column_stack(
        [np.asarray(target[field], dtype=float)[valid] for field in GAS_FIELDS]
    )
    y = np.vstack([np.median(y_cycles[states == s], axis=0) for s in state_ids])
    humidity_cycles = np.asarray(target["water"], dtype=float)[valid]
    humidity = np.array(
        [np.median(humidity_cycles[states == s]) for s in state_ids],
        dtype=np.float32,
    )
    time_cycles = np.asarray(data["time"]["unixtime"], dtype=float)[valid]
    unix_time = np.array(
        [np.median(time_cycles[states == s]) for s in state_ids], dtype=float
    )

    fields = sorted(data["sensor"])
    device_ids = sorted({_device_id(name) for name in fields})
    result: dict[str, RawDeviceData] = {}
    for device in device_ids:
        pixel_fields = [f"SGP40_{device}_sensor{i}" for i in range(4)]
        cycles = np.stack(
            [
                np.asarray(data["sensor"][field], dtype=np.float32)[valid]
                for field in pixel_fields
            ],
            axis=1,
        )
        state_curves = np.stack(
            [np.median(cycles[states == s], axis=0) for s in state_ids],
            axis=0,
        ).astype(np.float32)
        result[device] = RawDeviceData(
            cycles=cycles,
            cycle_states=states,
            state_curves=state_curves,
            state_ids=state_ids,
            y=y.astype(np.float32),
            humidity=humidity,
            unix_time=unix_time,
        )
    return result


def curves_to_features(flat_curves: np.ndarray) -> np.ndarray:
    """Convert n x (4*1440) reconstructed curves to 1152 mean/slope features."""
    curves = np.asarray(flat_curves).reshape(-1, 4, 1440)
    return np.concatenate(
        [segment_mean_slope(curves[:, pixel, :]) for pixel in range(4)], axis=1
    )


def fit_predict_ridge(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_test: np.ndarray,
) -> np.ndarray:
    scaler = StandardScaler().fit(X_train)
    train_z = scaler.transform(X_train)
    test_z = scaler.transform(X_test)
    model = RidgeCV(alphas=ALPHAS).fit(train_z, y_train)
    return model.predict(test_z)


def normalized_squared_error(
    y_true: np.ndarray, y_pred: np.ndarray, target_spans: np.ndarray
) -> np.ndarray:
    return ((y_true - y_pred) / target_spans) ** 2


def inner_select_k(
    features_by_k: dict[int, tuple[np.ndarray, np.ndarray]],
    y_train: np.ndarray,
    target_spans: np.ndarray,
    seed: int,
) -> int:
    """Choose k using target labels from outer-training UGMs only."""
    splitter = KFold(n_splits=4, shuffle=True, random_state=seed)
    losses = {k: [] for k in features_by_k}
    for inner_train, inner_valid in splitter.split(y_train):
        for k, (train_features, _) in features_by_k.items():
            pred = fit_predict_ridge(
                train_features[inner_train],
                y_train[inner_train],
                train_features[inner_valid],
            )
            loss = np.sqrt(
                normalized_squared_error(
                    y_train[inner_valid], pred, target_spans
                ).mean(axis=0)
            ).mean()
            losses[k].append(float(loss))
    return min(losses, key=lambda k: (np.mean(losses[k]), k))


def run_device_cv(
    device: str,
    item: RawDeviceData,
    target_spans: np.ndarray,
    n_splits: int,
    seed: int,
    max_k: int,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    state_flat = item.state_curves.reshape(len(item.state_curves), -1)
    raw_features = curves_to_features(state_flat)
    splitter = KFold(n_splits=n_splits, shuffle=True, random_state=seed)

    prediction_rows: list[dict[str, float | int | str]] = []
    repeatability_rows: list[dict[str, float | int | str]] = []
    selection_rows: list[dict[str, float | int | str]] = []
    target_min = item.y.min(axis=0)
    normalized_targets = (item.y - target_min) / target_spans
    mixture_load = normalized_targets.mean(axis=1)
    time_fraction = (item.unix_time - item.unix_time.min()) / (
        item.unix_time.max() - item.unix_time.min()
    )

    for fold, (train_idx, test_idx) in enumerate(splitter.split(state_flat), start=1):
        raw_scaler = StandardScaler().fit(state_flat[train_idx])
        train_z = raw_scaler.transform(state_flat[train_idx])
        test_z = raw_scaler.transform(state_flat[test_idx])
        feasible_k = tuple(
            k
            for k in K_VALUES
            if k <= max_k and k < len(train_idx) and k <= train_z.shape[1]
        )
        pca = PCA(
            n_components=max(feasible_k),
            svd_solver="randomized",
            n_oversamples=15,
            iterated_power=3,
            random_state=seed + fold,
        ).fit(train_z)
        train_scores = pca.transform(train_z)
        test_scores = pca.transform(test_z)

        features_by_k: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        residual_features_by_k: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        for k in feasible_k:
            train_recon_z = train_scores[:, :k] @ pca.components_[:k]
            test_recon_z = test_scores[:, :k] @ pca.components_[:k]
            train_recon = raw_scaler.inverse_transform(train_recon_z)
            test_recon = raw_scaler.inverse_transform(test_recon_z)
            features_by_k[k] = (
                curves_to_features(train_recon),
                curves_to_features(test_recon),
            )
            if k in RESIDUAL_K_VALUES:
                train_residual = (train_z - train_recon_z) * raw_scaler.scale_
                test_residual = (test_z - test_recon_z) * raw_scaler.scale_
                residual_features_by_k[k] = (
                    curves_to_features(train_residual),
                    curves_to_features(test_residual),
                )

        selected_k = inner_select_k(
            features_by_k, item.y[train_idx], target_spans, seed + 1000 + fold
        )
        selection_rows.append(
            {
                "device": device,
                "fold": fold,
                "selected_k": selected_k,
            }
        )

        method_features: dict[str, tuple[np.ndarray, np.ndarray]] = {
            "Raw": (raw_features[train_idx], raw_features[test_idx]),
            **{
                f"Top-{k} reconstruction": pair
                for k, pair in features_by_k.items()
            },
            "CV-selected reconstruction": features_by_k[selected_k],
            **{
                f"Discarded after top-{k}": pair
                for k, pair in residual_features_by_k.items()
            },
        }
        train_mean = item.y[train_idx].mean(axis=0, keepdims=True)
        null_prediction = np.repeat(train_mean, len(test_idx), axis=0)
        for method, (train_features, test_features) in method_features.items():
            predicted = fit_predict_ridge(
                train_features, item.y[train_idx], test_features
            )
            for local_index, state_index in enumerate(test_idx):
                for gas_index, gas in enumerate(GAS_FIELDS):
                    prediction_rows.append(
                        {
                            "device": device,
                            "fold": fold,
                            "state": int(item.state_ids[state_index]),
                            "gas": gas,
                            "method": method,
                            "selected_k": selected_k
                            if method == "CV-selected reconstruction"
                            else np.nan,
                            "true": float(item.y[state_index, gas_index]),
                            "predicted": float(predicted[local_index, gas_index]),
                            "target_fraction": float(
                                normalized_targets[state_index, gas_index]
                            ),
                            "humidity": float(item.humidity[state_index]),
                            "time_fraction": float(time_fraction[state_index]),
                            "mixture_load": float(mixture_load[state_index]),
                            "squared_normalized_error": float(
                                normalized_squared_error(
                                    item.y[state_index, gas_index],
                                    predicted[local_index, gas_index],
                                    target_spans[gas_index],
                                )
                            ),
                        }
                    )
            if method == "Raw":
                for local_index, state_index in enumerate(test_idx):
                    for gas_index, gas in enumerate(GAS_FIELDS):
                        prediction_rows.append(
                            {
                                "device": device,
                                "fold": fold,
                                "state": int(item.state_ids[state_index]),
                                "gas": gas,
                                "method": "Training-mean baseline",
                                "selected_k": np.nan,
                                "true": float(item.y[state_index, gas_index]),
                                "predicted": float(
                                    null_prediction[local_index, gas_index]
                                ),
                                "target_fraction": float(
                                    normalized_targets[state_index, gas_index]
                                ),
                                "humidity": float(item.humidity[state_index]),
                                "time_fraction": float(time_fraction[state_index]),
                                "mixture_load": float(mixture_load[state_index]),
                                "squared_normalized_error": float(
                                    normalized_squared_error(
                                        item.y[state_index, gas_index],
                                        null_prediction[local_index, gas_index],
                                        target_spans[gas_index],
                                    )
                                ),
                            }
                        )

        # Repeatability is measured only on held-out real cycles.  The same
        # training-only transform used for prediction is applied to each cycle.
        held_states = set(item.state_ids[test_idx].tolist())
        held_mask = np.array([s in held_states for s in item.cycle_states])
        held_cycles = item.cycles[held_mask].reshape(np.sum(held_mask), -1)
        held_cycle_states = item.cycle_states[held_mask]
        cycle_z = raw_scaler.transform(held_cycles)
        cycle_scores = pca.transform(cycle_z)
        state_lookup = {
            int(state): test_z[pos] for pos, state in enumerate(item.state_ids[test_idx])
        }
        raw_deviations = np.vstack(
            [row - state_lookup[int(state)] for row, state in zip(cycle_z, held_cycle_states)]
        )
        raw_repeatability = float(np.sqrt(np.mean(raw_deviations**2)))
        repeatability_rows.append(
            {
                "device": device,
                "fold": fold,
                "method": "Raw",
                "k": np.nan,
                "cumulative_explained_variance": 1.0,
                "repeatability_rmse_z": raw_repeatability,
                "ratio_to_raw": 1.0,
            }
        )
        for k in feasible_k:
            cycle_recon_z = cycle_scores[:, :k] @ pca.components_[:k]
            state_recon_lookup = {
                int(state): test_scores[pos, :k] @ pca.components_[:k]
                for pos, state in enumerate(item.state_ids[test_idx])
            }
            deviations = np.vstack(
                [
                    row - state_recon_lookup[int(state)]
                    for row, state in zip(cycle_recon_z, held_cycle_states)
                ]
            )
            value = float(np.sqrt(np.mean(deviations**2)))
            repeatability_rows.append(
                {
                    "device": device,
                    "fold": fold,
                    "method": f"Top-{k} reconstruction",
                    "k": k,
                    "cumulative_explained_variance": float(
                        pca.explained_variance_ratio_[:k].sum()
                    ),
                    "repeatability_rmse_z": value,
                    "ratio_to_raw": value / raw_repeatability,
                }
            )

    return (
        pd.DataFrame(prediction_rows),
        pd.DataFrame(repeatability_rows),
        pd.DataFrame(selection_rows),
    )


def summarize_predictions(predictions: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        predictions.groupby(["method", "device", "gas"], as_index=False)[
            "squared_normalized_error"
        ]
        .mean()
        .rename(columns={"squared_normalized_error": "mean_squared_normalized_error"})
    )
    grouped["nrmse"] = np.sqrt(grouped["mean_squared_normalized_error"])
    summary = (
        grouped.groupby("method", as_index=False)["nrmse"]
        .mean()
        .rename(columns={"nrmse": "mean_nrmse"})
    )
    summary["mean_nrmse_percent"] = 100 * summary["mean_nrmse"]
    return summary.sort_values("mean_nrmse").reset_index(drop=True)


def paired_ugm_bootstrap(
    predictions: pd.DataFrame,
    reference: str = "Raw",
    n_boot: int = 5000,
    seed: int = 20260728,
) -> pd.DataFrame:
    """Cluster-bootstrap UGM ids and compare each method with Raw."""
    rng = np.random.default_rng(seed)
    states = np.sort(predictions["state"].unique())
    methods = sorted(set(predictions["method"]) - {reference})
    pivot = predictions.pivot_table(
        index=["state", "device", "gas"],
        columns="method",
        values="squared_normalized_error",
        aggfunc="first",
    )
    rows = []
    for method in methods:
        available = pivot[[reference, method]].dropna()
        by_state = available.groupby(level="state")
        ref_state = by_state[reference].mean().reindex(states).to_numpy()
        method_state = by_state[method].mean().reindex(states).to_numpy()
        valid = np.isfinite(ref_state) & np.isfinite(method_state)
        ref_state = ref_state[valid]
        method_state = method_state[valid]
        count = len(ref_state)
        diffs = np.empty(n_boot)
        for i in range(n_boot):
            sampled = rng.integers(0, count, count)
            diffs[i] = (
                np.sqrt(method_state[sampled].mean())
                - np.sqrt(ref_state[sampled].mean())
            )
        rows.append(
            {
                "method": method,
                "delta_nrmse_vs_raw": float(
                    np.sqrt(method_state.mean()) - np.sqrt(ref_state.mean())
                ),
                "ci_low": float(np.quantile(diffs, 0.025)),
                "ci_high": float(np.quantile(diffs, 0.975)),
                "n_states": count,
            }
        )
    result = pd.DataFrame(rows)
    for column in ("delta_nrmse_vs_raw", "ci_low", "ci_high"):
        result[column + "_percent_points"] = 100 * result[column]
    return result.sort_values("delta_nrmse_vs_raw").reset_index(drop=True)


def build_exploratory_failure_map(predictions: pd.DataFrame) -> pd.DataFrame:
    """Describe where fixed-rank SVD helps or hurts; this is post-hoc/exploratory."""
    frame = predictions.copy()
    frame["absolute_normalized_error"] = np.sqrt(
        frame["squared_normalized_error"]
    )
    state_covariates = (
        frame.groupby("state", as_index=False)[
            ["humidity", "time_fraction", "mixture_load"]
        ]
        .first()
        .set_index("state")
    )
    for variable, label in (
        ("humidity", "Humidity"),
        ("time_fraction", "Within-run time"),
        ("mixture_load", "Mixture load"),
    ):
        state_covariates[label] = pd.qcut(
            state_covariates[variable],
            q=3,
            labels=["Low", "Middle", "High"],
            duplicates="drop",
        ).astype(str)
        frame[label] = frame["state"].map(state_covariates[label])
    concentration = frame[
        ["state", "gas", "target_fraction"]
    ].drop_duplicates(["state", "gas"])
    concentration["Target concentration"] = concentration.groupby("gas")[
        "target_fraction"
    ].transform(
        lambda values: pd.qcut(
            values.rank(method="first"),
            q=3,
            labels=["Low", "Middle", "High"],
        ).astype(str)
    )
    concentration_lookup = concentration.set_index(["state", "gas"])[
        "Target concentration"
    ]
    frame["Target concentration"] = [
        concentration_lookup.loc[(state, gas)]
        for state, gas in zip(frame["state"], frame["gas"])
    ]

    methods = (
        "Top-8 reconstruction",
        "Top-16 reconstruction",
        "Top-32 reconstruction",
        "Top-64 reconstruction",
        "Top-128 reconstruction",
        "CV-selected reconstruction",
    )
    rows: list[dict[str, float | int | str]] = []
    for variable in (
        "Target concentration",
        "Humidity",
        "Within-run time",
        "Mixture load",
    ):
        for level in ("Low", "Middle", "High"):
            subset = frame[frame[variable] == level]
            raw = subset[subset["method"] == "Raw"][
                "absolute_normalized_error"
            ].mean()
            n_states = subset["state"].nunique()
            for method in methods:
                value = subset[subset["method"] == method][
                    "absolute_normalized_error"
                ].mean()
                rows.append(
                    {
                        "condition": variable,
                        "level": level,
                        "method": method,
                        "mean_absolute_normalized_error": value,
                        "raw_mean_absolute_normalized_error": raw,
                        "delta_mae_vs_raw": value - raw,
                        "delta_mae_vs_raw_percent_points": 100 * (value - raw),
                        "n_states": n_states,
                    }
                )
    return pd.DataFrame(rows)


def plot_results(
    summary: pd.DataFrame,
    repeatability: pd.DataFrame,
    failure_map: pd.DataFrame,
    output_dir: Path,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    top = summary[
        summary["method"].str.startswith("Top-") | (summary["method"] == "Raw")
    ].copy()
    top["k"] = top["method"].str.extract(r"Top-(\d+)")[0].astype(float)
    raw_value = float(
        summary.loc[summary["method"] == "Raw", "mean_nrmse_percent"].iloc[0]
    )

    sns.set_theme(style="whitegrid", context="talk")
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    curve = top.dropna(subset=["k"]).sort_values("k")
    axes[0].plot(
        curve["k"], curve["mean_nrmse_percent"], marker="o", linewidth=2.5
    )
    axes[0].axhline(raw_value, color="#c84b31", linestyle="--", label="Raw")
    axes[0].set_xscale("log", base=2)
    axes[0].set_xlabel("Retained SVD rank k")
    axes[0].set_ylabel("Mean held-out nRMSE (%)")
    axes[0].set_title("Prediction: lower is better")
    axes[0].legend()

    rep = (
        repeatability.dropna(subset=["k"])
        .groupby("k", as_index=False)["ratio_to_raw"]
        .mean()
        .sort_values("k")
    )
    axes[1].plot(
        rep["k"], 100 * rep["ratio_to_raw"], marker="o", linewidth=2.5
    )
    axes[1].axhline(100, color="#c84b31", linestyle="--", label="Raw")
    axes[1].set_xscale("log", base=2)
    axes[1].set_xlabel("Retained SVD rank k")
    axes[1].set_ylabel("Repeatability variation vs raw (%)")
    axes[1].set_title("Real repeated cycles: lower is quieter")
    axes[1].legend()
    fig.suptitle("Raw-curve SVD can reduce variation without preserving prediction")
    fig.tight_layout()
    fig.savefig(output_dir / "06_raw_curve_svd_stage1.png", dpi=180)
    plt.close(fig)

    display_methods = (
        "Top-8 reconstruction",
        "Top-16 reconstruction",
        "Top-32 reconstruction",
        "Top-64 reconstruction",
        "Top-128 reconstruction",
        "CV-selected reconstruction",
    )
    heat = failure_map.copy()
    heat["stratum"] = heat["condition"] + " — " + heat["level"]
    matrix = heat.pivot(
        index="stratum",
        columns="method",
        values="delta_mae_vs_raw_percent_points",
    ).reindex(columns=display_methods)
    fig, ax = plt.subplots(figsize=(12, 8))
    sns.heatmap(
        matrix,
        cmap="vlag",
        center=0,
        annot=True,
        fmt=".1f",
        linewidths=0.5,
        cbar_kws={"label": "Δ normalized MAE vs raw (percentage points)"},
        ax=ax,
    )
    ax.set_xlabel("")
    ax.set_ylabel("")
    ax.set_title("Exploratory SVD failure map (positive = worse than raw)")
    fig.tight_layout()
    fig.savefig(output_dir / "07_exploratory_failure_map.png", dpi=180)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--raw-file",
        type=Path,
        default=Path("data/raw/Zenodo_First_Calibration.mat"),
    )
    parser.add_argument("--output-dir", type=Path, default=Path("output"))
    parser.add_argument("--splits", type=int, default=5)
    parser.add_argument("--seed", type=int, default=20260728)
    parser.add_argument("--max-k", type=int, default=128)
    parser.add_argument(
        "--devices",
        nargs="*",
        default=None,
        help="Optional device ids for a quick audit; default uses all seven.",
    )
    args = parser.parse_args()

    devices = load_first_calibration(args.raw_file)
    if args.devices:
        devices = {key: devices[key] for key in args.devices}
    y_reference = next(iter(devices.values())).y
    target_spans = np.ptp(y_reference, axis=0)
    if np.any(target_spans <= 0):
        raise ValueError("All target spans must be positive")

    prediction_frames = []
    repeatability_frames = []
    selection_frames = []
    for device, item in devices.items():
        print(f"Running raw-curve SVD CV for device {device}", flush=True)
        pred, repeat, selected = run_device_cv(
            device,
            item,
            target_spans,
            n_splits=args.splits,
            seed=args.seed,
            max_k=args.max_k,
        )
        prediction_frames.append(pred)
        repeatability_frames.append(repeat)
        selection_frames.append(selected)

    predictions = pd.concat(prediction_frames, ignore_index=True)
    repeatability = pd.concat(repeatability_frames, ignore_index=True)
    selections = pd.concat(selection_frames, ignore_index=True)
    summary = summarize_predictions(predictions)
    bootstrap = paired_ugm_bootstrap(predictions, seed=args.seed)
    bootstrap_vs_mean = paired_ugm_bootstrap(
        predictions, reference="Training-mean baseline", seed=args.seed
    )
    failure_map = build_exploratory_failure_map(predictions)

    tables = args.output_dir / "tables"
    figures = args.output_dir / "figures"
    tables.mkdir(parents=True, exist_ok=True)
    predictions.to_csv(tables / "raw_curve_predictions.csv", index=False)
    repeatability.to_csv(tables / "raw_curve_repeatability.csv", index=False)
    selections.to_csv(tables / "raw_curve_selected_k.csv", index=False)
    summary.to_csv(tables / "raw_curve_method_summary.csv", index=False)
    bootstrap.to_csv(tables / "raw_curve_paired_bootstrap.csv", index=False)
    bootstrap_vs_mean.to_csv(
        tables / "raw_curve_paired_bootstrap_vs_mean.csv", index=False
    )
    failure_map.to_csv(tables / "raw_curve_failure_map.csv", index=False)
    plot_results(summary, repeatability, failure_map, figures)

    result = {
        "source_file": str(args.raw_file),
        "source_md5": md5sum(args.raw_file),
        "devices": sorted(devices),
        "states": int(len(next(iter(devices.values())).state_ids)),
        "real_stable_cycles": int(len(next(iter(devices.values())).cycle_states)),
        "gases": list(GAS_FIELDS),
        "target_spans": {
            gas: float(span) for gas, span in zip(GAS_FIELDS, target_spans)
        },
        "splits": args.splits,
        "seed": args.seed,
        "summary": summary.to_dict(orient="records"),
        "selected_k_counts": {
            str(int(key)): int(value)
            for key, value in selections["selected_k"].value_counts().items()
        },
    }
    (args.output_dir / "raw_curve_summary.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(summary.to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
