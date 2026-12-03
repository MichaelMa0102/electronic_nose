"""Fit controlled-trial baselines and evaluate on separate acquisition days."""

import argparse
from datetime import date
import hashlib
from io import BytesIO
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from trial_features import FEATURE_SETS, FEATURE_VERSION, GAS_FEATURES, TrialTiming, extract_features


CLASSES = ["orange_peel", "dry_sham", "humidity_only"]
FOUR_CLASSES = ["orange_peel", "dry_sham", "coffee", "peppermint"]
VALID_LABELS = list(dict.fromkeys(CLASSES + FOUR_CLASSES))
MINIMUM_TRAINING_DAYS = 3
MANIFEST_COLUMNS = {"trial_id", "path", "label", "day_id", "block_id", "exposure_start_ms", "recovery_start_ms"}
MODEL_NAME = "model.joblib"
UNCERTAIN = "uncertain"


def optional_int(row: dict, name: str) -> int | None:
    value = row.get(name, "")
    return int(value) if value else None


def trial_timing(row: dict) -> TrialTiming:
    return TrialTiming(
        exposure_start_ms=int(row["exposure_start_ms"]),
        recovery_start_ms=int(row["recovery_start_ms"]),
        baseline_start_ms=optional_int(row, "baseline_start_ms"),
        baseline_end_ms=optional_int(row, "baseline_end_ms"),
        end_ms=optional_int(row, "end_ms"),
    )


def validate_days(values: pd.Series) -> None:
    for day_id in values.unique():
        try:
            if date.fromisoformat(day_id).isoformat() == day_id:
                continue
        except ValueError:
            pass
        raise ValueError(f"day_id must be the acquisition date in YYYY-MM-DD format: {day_id!r}")


def read_manifest(path: Path) -> pd.DataFrame:
    manifest = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    missing = MANIFEST_COLUMNS - set(manifest.columns)
    if missing:
        raise ValueError(f"missing trial manifest columns: {', '.join(sorted(missing))}")
    manifest = manifest.apply(lambda column: column.str.strip())
    if manifest.empty or not manifest[list(MANIFEST_COLUMNS)].all(axis=None):
        raise ValueError("manifest must contain at least one trial and each required field must be populated")
    if manifest["trial_id"].duplicated().any():
        raise ValueError("manifest contains a duplicate trial_id")
    validate_days(manifest["day_id"])
    if not manifest["label"].isin(VALID_LABELS).all():
        raise ValueError(f"invalid condition label, expected one of {', '.join(VALID_LABELS)}")
    if "source" in manifest and not manifest["source"].eq("serial").all():
        raise ValueError("controlled training accepts only source=serial when the source column is present")
    if "status" in manifest and not manifest["status"].eq("complete").all():
        raise ValueError("include only status=complete rows")
    if (manifest.groupby("block_id")["day_id"].nunique() > 1).any():
        raise ValueError("a block_id spans multiple days; use a unique ID for each paired block")
    return manifest


def extract_manifest(manifest: pd.DataFrame, directory: Path) -> pd.DataFrame:
    rows = []
    file_hashes = set()
    for row in manifest.to_dict(orient="records"):
        path = directory / row["path"]
        try:
            raw = path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            if row.get("measurement_sha256") and row["measurement_sha256"] != digest:
                raise ValueError("measurement bytes changed after review")
            if digest in file_hashes:
                raise ValueError("identical measurement data already appear elsewhere in the manifest")
            file_hashes.add(digest)
            features = extract_features(BytesIO(raw), trial_timing(row))
        except (ValueError, OSError) as error:
            raise ValueError(f"{row['trial_id']} ({row['path']}): {error}") from error
        metadata = {key: row[key] for key in ("trial_id", "label", "day_id", "block_id", "path")}
        rows.append({**metadata, "measurement_sha256": digest, **features})
    return pd.DataFrame.from_records(rows)


def feature_arms() -> dict[str, list[str]]:
    return {"majority": GAS_FEATURES, **FEATURE_SETS}


def new_estimator(arm: str):
    if arm == "majority":
        return DummyClassifier(strategy="most_frequent")
    return make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1000))


def check_coverage(training: pd.DataFrame, classes: list[str]) -> None:
    by_class = training.groupby("label")["day_id"].nunique()
    gaps = [f"{label}={int(by_class.get(label, 0))} day(s)"
            for label in classes if by_class.get(label, 0) < MINIMUM_TRAINING_DAYS]
    if gaps:
        raise ValueError(f"need {MINIMUM_TRAINING_DAYS} training days per condition after holdout: {', '.join(gaps)}")


def decide(class_names: np.ndarray, scores: np.ndarray, min_score: float | None) -> np.ndarray:
    winners = class_names[scores.argmax(axis=1)]
    if min_score is None:
        return winners
    return np.where(scores.max(axis=1) >= min_score, winners, UNCERTAIN)


def fit_predict(train: pd.DataFrame, test: pd.DataFrame, min_score: float | None) -> tuple[pd.DataFrame, dict]:
    predictions = test[["trial_id", "label", "day_id", "block_id"]].copy()
    estimators = {}
    for arm, features in feature_arms().items():
        estimator = new_estimator(arm).fit(train[features], train["label"])
        estimators[arm] = estimator
        if not test.empty:
            scores = estimator.predict_proba(test[features])
            predictions[arm] = decide(estimator.classes_, scores, min_score if arm == "gas" else None)
    return predictions, estimators


def evaluate_arm(predictions: pd.DataFrame, arm: str, classes: list[str], matrix_columns: list[str]) -> dict:
    result = {}
    known = predictions[predictions["label"].isin(classes)]
    if not known.empty:
        true, predicted = known["label"], known[arm]
        precision, recall, f1, support = precision_recall_fscore_support(
            true, predicted, labels=classes, zero_division=0
        )
        complete = all(support > 0)
        result = {
            "confusion_matrix": confusion_matrix(true, predicted, labels=matrix_columns)[: len(classes)].tolist(),
            "balanced_accuracy": float(recall.mean()) if complete else None,
            "macro_f1": float(f1.mean()) if complete else None,
            "rejected": int(predicted.eq(UNCERTAIN).sum()),
            "class_metrics": {
                label: {"precision": float(precision[i]), "recall": float(recall[i]) if support[i] else None,
                        "f1": float(f1[i]) if support[i] else None, "support": int(support[i]),
                        "correct": int((true.eq(label) & predicted.eq(label)).sum())}
                for i, label in enumerate(classes)
            },
        }
    humidity_challenge = predictions[predictions["label"].eq("humidity_only")]
    if "humidity_only" not in classes and not humidity_challenge.empty:
        result["unseen_humidity_challenge"] = {
            "orange_predictions": int(humidity_challenge[arm].eq("orange_peel").sum()),
            "rejected": int(humidity_challenge[arm].eq(UNCERTAIN).sum()),
            "trials": len(humidity_challenge),
        }
    return result


def evaluate(predictions: pd.DataFrame, classes: list[str], matrix_columns: list[str]) -> dict:
    return {arm: evaluate_arm(predictions, arm, classes, matrix_columns) for arm in feature_arms()}


def compare_paired(features: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    keys = ["day_id", "block_id", "split"]
    observed_features = FEATURE_SETS["combined"]
    difference_columns = [f"orange_minus_sham_{feature}" for feature in observed_features]
    eligible = features.loc[features["label"].isin(CLASSES[:2])]
    differences = []
    unmatched = 0
    for group_key, block in eligible.groupby(keys):
        if sorted(block["label"]) != sorted(CLASSES[:2]):
            unmatched += 1
            continue
        by_label = block.set_index("label")
        delta = by_label.loc["orange_peel", observed_features] - by_label.loc["dry_sham", observed_features]
        differences.append([*group_key, by_label.loc["orange_peel", "trial_id"],
                            by_label.loc["dry_sham", "trial_id"], *delta.to_list()])
    columns = keys + ["orange_trial_id", "dry_sham_trial_id"] + difference_columns
    paired = pd.DataFrame(differences, columns=columns)
    summary = {"unmatched_or_ambiguous_blocks": unmatched}
    for split in ("training", "fixed_holdout"):
        group = paired[paired["split"].eq(split)]
        column = "orange_minus_sham_gas_peak_drop_pct"
        summary[split] = {
            "complete_pairs": len(group),
            "median_peak_drop_difference_pp": float(group[column].median()) if not group.empty else None,
            "pairs_with_larger_peak_drop_for_orange": int(group[column].gt(0).sum()),
        }
    return paired, summary


def train(
    manifest_path: Path, output_dir: Path, classes: list[str], holdout_days: list[str], min_score: float | None = None
) -> dict:
    if min_score is not None and not 0 <= min_score <= 1:
        raise ValueError("--min-score must lie between 0 and 1")
    manifest = read_manifest(manifest_path)
    unknown_days = set(holdout_days) - set(manifest["day_id"])
    if unknown_days:
        raise ValueError(f"holdout days not present in manifest: {', '.join(sorted(unknown_days))}")
    holdout_mask = manifest["day_id"].isin(holdout_days)
    relevant = manifest[manifest["label"].isin(classes) | (holdout_mask & manifest["label"].eq("humidity_only"))]
    check_coverage(relevant[~relevant["day_id"].isin(holdout_days)], classes)
    features = extract_manifest(relevant, manifest_path.parent)
    holdout_mask = features["day_id"].isin(holdout_days)
    training, holdout = features[~holdout_mask], features[holdout_mask]
    groups = training["day_id"]
    folds = []
    for train_idx, test_idx in LeaveOneGroupOut().split(training, groups=groups):
        fold, _ = fit_predict(training.iloc[train_idx], training.iloc[test_idx], min_score)
        folds.append(fold)
    cross_validated = pd.concat(folds, ignore_index=True)
    blind, estimators = fit_predict(training, holdout, min_score)
    features["split"] = holdout_mask.map({True: "fixed_holdout", False: "training"})
    paired, paired_summary = compare_paired(features)
    matrix_columns = classes if min_score is None else classes + [UNCERTAIN]

    evaluation = {
        "feature_version": FEATURE_VERSION,
        "classes": classes,
        "primary_model": "gas",
        "minimum_gas_score": min_score,
        "confusion_matrix_row_order": classes,
        "confusion_matrix_column_order": matrix_columns,
        "split": "leave one complete acquisition day out",
        "training_days": sorted(groups.unique().tolist()),
        "training_trials": len(training),
        "paired_orange_vs_dry": paired_summary,
        "cross_validation": evaluate(cross_validated, classes, matrix_columns),
        "holdout_days": sorted(set(holdout_days)),
        "holdout_trials": len(holdout),
        "holdout": evaluate(blind, classes, matrix_columns) if not blind.empty else None,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    features.to_csv(output_dir / "trial_features.csv", index=False)
    paired.to_csv(output_dir / "paired_orange_vs_dry.csv", index=False)
    prediction_frames = [cross_validated.assign(split="leave_one_day_out")]
    if not blind.empty:
        prediction_frames.append(blind.assign(split="fixed_holdout"))
    pd.concat(prediction_frames, ignore_index=True).to_csv(output_dir / "held_out_predictions.csv", index=False)
    (output_dir / "evaluation.json").write_text(json.dumps(evaluation, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    joblib.dump({
        "estimator": estimators["gas"],
        "feature_names": GAS_FEATURES,
        "feature_version": FEATURE_VERSION,
        "minimum_gas_score": min_score,
        "scikit_learn_version": sklearn.__version__,
        "training_days": evaluation["training_days"],
        "development_days": sorted(manifest["day_id"].unique().tolist()),
        "development_measurement_sha256": sorted(features["measurement_sha256"].tolist()),
    }, output_dir / MODEL_NAME)
    return evaluation


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="one row per independently collected run")
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).parent / "results")
    parser.add_argument("--classes", nargs="+", choices=VALID_LABELS, default=CLASSES)
    parser.add_argument("--holdout-day", action="append", default=[], help="reserve this entire day, repeat for multiple days")
    parser.add_argument("--min-score", type=float, help="optionally reject gas predictions below this uncalibrated score")
    args = parser.parse_args()
    requested = set(args.classes)
    if len(args.classes) != len(requested) or requested not in (set(CLASSES), set(CLASSES[:2]), set(FOUR_CLASSES)):
        parser.error("--classes must include orange_peel dry_sham, optionally with humidity_only or coffee peppermint")
    classes = [label for label in VALID_LABELS if label in requested]
    try:
        evaluation = train(args.manifest.resolve(), args.output_dir, classes, args.holdout_day, args.min_score)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(evaluation, indent=2))


if __name__ == "__main__":
    main()
