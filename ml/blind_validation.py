"""Freeze a binary model, seal label-free predictions, and reveal bench results."""

import argparse
import csv
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import random
import re
import secrets

import numpy as np
import pandas as pd
import sklearn

from predict_trial import load_bundle, predict_measurement
from train_baseline import CLASSES, MANIFEST_COLUMNS, MODEL_NAME, UNCERTAIN, evaluate_arm, read_manifest, trial_timing, validate_days
from trial_features import FEATURE_VERSION, GAS_FEATURES, MEASUREMENT_COLUMNS


SCHEMA_VERSION = 1
BINARY = CLASSES[:2]
PACKET_COLUMNS = (
    "trial_id", "path", "day_id", "block_id", "baseline_start_ms", "baseline_end_ms",
    "exposure_start_ms", "recovery_start_ms", "end_ms", "source", "status",
)
REQUIRED_PACKET_COLUMNS = (MANIFEST_COLUMNS - {"label"}) | {"source", "status"}
POLICY_NAME = "policy.json"


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def publish_json(path: Path, data: dict) -> str:
    raw = (json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as output:
        output.write(raw)
    return digest(raw)


def publish_csv(path: Path, columns: tuple[str, ...], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def implementation() -> dict:
    base = Path(__file__).resolve().parent
    names = ("blind_validation.py", "predict_trial.py", "train_baseline.py", "trial_features.py")
    return {
        "code_sha256": {name: digest((base / name).read_bytes()) for name in names},
        "runtime": {"scikit_learn": sklearn.__version__, "pandas": pd.__version__, "numpy": np.__version__},
    }


def freeze(model: Path, directory: Path, accuracy: float = 0.8, pairs: int = 3, days: int = 2) -> dict:
    if not (0 <= accuracy <= 1 and pairs >= 1 and days >= 1):
        raise ValueError("expected accuracy in [0, 1] and positive pair/day counts")
    model_bytes = model.read_bytes()
    bundle = load_bundle(BytesIO(model_bytes))
    if set(bundle["estimator"].classes_) != set(BINARY) or bundle["feature_names"] != GAS_FEATURES:
        raise ValueError("freeze requires the deployed two-class orange_peel/dry_sham gas model")
    if bundle.get("scikit_learn_version") != sklearn.__version__:
        raise ValueError("freeze must use the scikit-learn version recorded in the model bundle")
    development_days = bundle.get("development_days")
    used_hashes = bundle.get("development_measurement_sha256")
    if not development_days or not used_hashes:
        raise ValueError("missing development provenance; retrain from the approved development manifest before seeing blind truth")
    threshold = bundle.get("minimum_gas_score")
    policy = {
        "schema": SCHEMA_VERSION,
        "frozen_at_utc": utc_now(),
        "classes": BINARY,
        "feature_version": FEATURE_VERSION,
        "model_sha256": digest(model_bytes),
        "scoring_implementation": implementation(),
        "development_days": development_days,
        "development_measurement_sha256": used_hashes,
        "minimum_gas_score": threshold,
        "minimum_balanced_accuracy": accuracy,
        "minimum_complete_pairs": pairs,
        "minimum_paired_days": days,
        "known_class_rejections_count_as_errors": True,
        "humidity_only_is_separate_challenge": True,
    }
    directory.mkdir(parents=True, exist_ok=False)
    (directory / MODEL_NAME).write_bytes(model_bytes)
    policy_hash = publish_json(directory / POLICY_NAME, policy)
    return {"frozen_directory": str(directory.resolve()), "policy_sha256": policy_hash, "model_sha256": policy["model_sha256"]}


def verified_freeze(directory: Path) -> tuple[dict, str, bytes]:
    policy_bytes = (directory / POLICY_NAME).read_bytes()
    policy = json.loads(policy_bytes)
    if policy.get("schema") != SCHEMA_VERSION or policy.get("classes") != BINARY:
        raise ValueError("incompatible blind validation policy")
    if policy["scoring_implementation"] != implementation():
        raise ValueError("blind validation code or numerical dependencies differ from the frozen policy")
    model_bytes = (directory / MODEL_NAME).read_bytes()
    if policy["model_sha256"] != digest(model_bytes):
        raise ValueError("frozen model hash mismatch")
    return policy, digest(policy_bytes), model_bytes


def serial_measurements(path: Path) -> bytes:
    raw = path.read_bytes()
    header = next(csv.reader(StringIO(raw.decode("utf-8-sig"))), [])
    if header != MEASUREMENT_COLUMNS:
        raise ValueError(f"{path.name} must have exactly the five capture measurement columns")
    return raw


def prepare(lab_manifest: Path, packet: Path, truth: Path) -> dict:
    if truth.resolve().is_relative_to(packet.resolve()):
        raise ValueError("keep the truth CSV outside the blind packet")
    if packet.exists() or truth.exists():
        raise FileExistsError("blind packet and truth output must be new paths")
    data = read_manifest(lab_manifest)
    if not {"status", "source"}.issubset(data.columns):
        raise ValueError("use a capture manifest with status=complete and source=serial")
    if not data["label"].isin(CLASSES).all():
        raise ValueError("this protocol covers orange_peel, dry_sham and the separate humidity_only challenge")
    records = data.to_dict(orient="records")
    random.SystemRandom().shuffle(records)
    blocks = {block: f"pair_{secrets.token_hex(8)}" for block in data["block_id"].unique()}
    rows, truth_rows, measurements = [], [], {}
    hashes = set()
    for row in records:
        trial = f"blind_{secrets.token_hex(8)}"
        path = f"measurements/{trial}.csv"
        raw = serial_measurements(lab_manifest.parent / row["path"])
        content_hash = digest(raw)
        if row.get("measurement_sha256") and row["measurement_sha256"] != content_hash:
            raise ValueError("measurement bytes changed after review")
        if content_hash in hashes:
            raise ValueError("identical measurements appear more than once in the lab manifest")
        hashes.add(content_hash)
        measurements[path] = raw
        record = {name: row.get(name, "") for name in PACKET_COLUMNS}
        rows.append({**record, "trial_id": trial, "path": path, "block_id": blocks[row["block_id"]]})
        truth_rows.append({"trial_id": trial, "label": row["label"], "source_trial_id": row["trial_id"]})
    (packet / "measurements").mkdir(parents=True, exist_ok=False)
    for path, raw in measurements.items():
        (packet / path).write_bytes(raw)
    publish_csv(packet / "manifest.csv", PACKET_COLUMNS, rows)
    publish_csv(truth, ("trial_id", "label", "source_trial_id"), truth_rows)
    return {"blind_packet": str(packet.resolve()), "private_truth": str(truth.resolve()), "trials": len(rows)}


def read_blind_manifest(raw: bytes) -> pd.DataFrame:
    data = pd.read_csv(BytesIO(raw), encoding="utf-8-sig", dtype=str, keep_default_na=False).apply(lambda col: col.str.strip())
    if not REQUIRED_PACKET_COLUMNS.issubset(data.columns) or not set(data.columns).issubset(PACKET_COLUMNS):
        raise ValueError("use the label-free packet manifest produced by prepare")
    if data.empty or not data[list(REQUIRED_PACKET_COLUMNS)].all(axis=None) or data["trial_id"].duplicated().any():
        raise ValueError("blind manifest requires unique trial IDs and complete metadata")
    if not data["source"].eq("serial").all() or not data["status"].eq("complete").all():
        raise ValueError("blind manifest requires complete serial measurements")
    if not data["trial_id"].str.fullmatch(r"blind_[0-9a-f]{16}").all():
        raise ValueError("expected opaque trial IDs generated by prepare")
    if not data["block_id"].str.fullmatch(r"pair_[0-9a-f]{16}").all():
        raise ValueError("expected opaque block IDs generated by prepare")
    if (data.groupby("block_id")["day_id"].nunique() > 1).any():
        raise ValueError("a blind block spans multiple dates")
    validate_days(data["day_id"])
    return data


def predict(directory: Path, manifest: Path, output: Path, expected_policy_sha256: str | None = None) -> dict:
    policy, policy_hash, model_bytes = verified_freeze(directory)
    if expected_policy_sha256 is not None and expected_policy_sha256.lower() != policy_hash:
        raise ValueError("frozen policy differs from the SHA-256 recorded before prediction")
    raw_manifest = manifest.read_bytes()
    data = read_blind_manifest(raw_manifest)
    overlap = sorted(set(data["day_id"]) & set(policy["development_days"]))
    if overlap:
        raise ValueError(f"blind dates overlap development: {', '.join(overlap)}")
    used_hashes = set(policy["development_measurement_sha256"])
    bundle = load_bundle(BytesIO(model_bytes))
    if bundle.get("minimum_gas_score") != policy["minimum_gas_score"]:
        raise ValueError("frozen model score threshold differs from policy")
    results = []
    base = manifest.parent.resolve()
    for row in data.to_dict(orient="records"):
        expected_path = f"measurements/{row['trial_id']}.csv"
        path = (base / expected_path).resolve()
        if row["path"] != expected_path or not path.is_relative_to(base):
            raise ValueError("measurement filename does not match its opaque trial ID and packet directory")
        raw = serial_measurements(path)
        content_hash = digest(raw)
        if content_hash in used_hashes:
            raise ValueError("duplicate measurement bytes in the blind packet or development data")
        used_hashes.add(content_hash)
        result = predict_measurement(bundle, BytesIO(raw), trial_timing(row))
        metadata = {key: row[key] for key in ("trial_id", "day_id", "block_id")}
        results.append({**metadata, "measurement_sha256": content_hash, **result})
    batch = {
        "schema": SCHEMA_VERSION,
        "predicted_at_utc": utc_now(),
        "policy_sha256": policy_hash,
        "model_sha256": policy["model_sha256"],
        "manifest_sha256": digest(raw_manifest),
        "predictions": results,
    }
    predicted_hash = publish_json(output, batch)
    return {
        "predictions": str(output.resolve()), "trials": len(results),
        "policy_sha256": policy_hash, "predictions_sha256": predicted_hash,
    }


def verify_batch(policy: dict, policy_hash: str, path: Path, expected_hash: str) -> tuple[pd.DataFrame, str]:
    raw = path.read_bytes()
    actual_hash = digest(raw)
    if not re.fullmatch(r"[0-9a-fA-F]{64}", expected_hash) or actual_hash != expected_hash.lower():
        raise ValueError("prediction file differs from the SHA-256 recorded before reveal")
    batch = json.loads(raw)
    if batch.get("schema") != SCHEMA_VERSION or batch.get("policy_sha256") != policy_hash:
        raise ValueError("predictions were not produced with this frozen policy")
    if batch.get("model_sha256") != policy["model_sha256"]:
        raise ValueError("predictions do not match the frozen model")
    return pd.DataFrame(batch["predictions"]), actual_hash


def reveal(directory: Path, predictions: Path, truth: Path, output: Path, predictions_sha256: str) -> dict:
    policy, policy_hash, _ = verified_freeze(directory)
    predicted, predicted_hash = verify_batch(policy, policy_hash, predictions, predictions_sha256)
    truth_raw = truth.read_bytes()
    labels = pd.read_csv(BytesIO(truth_raw), encoding="utf-8-sig", dtype=str, keep_default_na=False)
    if not {"label", "trial_id"}.issubset(labels) or not labels["label"].isin(CLASSES).all():
        raise ValueError("truth requires trial_id and valid label for every sample")
    if labels["trial_id"].duplicated().any() or set(labels["trial_id"]) != set(predicted["trial_id"]):
        raise ValueError("truth must match all and only the frozen prediction IDs exactly once")
    joined = predicted.merge(labels[["trial_id", "label"]], on="trial_id", validate="one_to_one")
    known = joined[joined["label"].isin(BINARY)]
    blocks = known.groupby(["day_id", "block_id"])["label"].apply(list)
    pairs = [key for key, block in blocks.items() if sorted(block) == sorted(BINARY)]
    days = sorted({day for day, _ in pairs})
    unmatched = len(blocks) - len(pairs)
    metrics = evaluate_arm(joined, "predicted_condition", BINARY, BINARY + [UNCERTAIN])
    observed_accuracy = metrics.get("balanced_accuracy")
    covered = len(pairs) >= policy["minimum_complete_pairs"] and len(days) >= policy["minimum_paired_days"] and not unmatched
    result = "insufficient"
    if covered and observed_accuracy is not None:
        result = "pass" if observed_accuracy >= policy["minimum_balanced_accuracy"] else "fail"
    challenge = metrics.pop("unseen_humidity_challenge", {"orange_predictions": 0, "rejected": 0, "trials": 0})
    humidity = joined[joined["label"].eq("humidity_only")]
    challenge["false_orange_rate"] = challenge["orange_predictions"] / challenge["trials"] if challenge["trials"] else None
    challenge["humidity_peak_delta_pp_range"] = peak_humidity_range(humidity)
    challenge["orange_peel_humidity_peak_delta_pp_range"] = peak_humidity_range(known[known["label"].eq("orange_peel")])
    summary = {
        "schema": SCHEMA_VERSION,
        "revealed_at_utc": utc_now(),
        "result": result,
        "policy_sha256": policy_hash,
        "model_sha256": policy["model_sha256"],
        "predictions_sha256": predicted_hash,
        "truth_sha256": digest(truth_raw),
        "minimum_balanced_accuracy": policy["minimum_balanced_accuracy"],
        "minimum_complete_pairs": policy["minimum_complete_pairs"],
        "minimum_paired_days": policy["minimum_paired_days"],
        "complete_pairs": len(pairs),
        "paired_days": days,
        "unmatched_or_ambiguous_blocks": unmatched,
        "confusion_matrix_rows": BINARY,
        "confusion_matrix_columns": BINARY + [UNCERTAIN],
        "classification": metrics,
        "humidity_only_challenge": challenge,
        "trials": joined[["trial_id", "day_id", "block_id", "label", "predicted_condition", "class_scores"]].to_dict(orient="records"),
    }
    publish_json(output, summary)
    return summary


def peak_humidity_range(trials: pd.DataFrame) -> list[float] | None:
    if trials.empty:
        return None
    values = [row["humidity_peak_delta_pp"] for row in trials["features"]]
    return [min(values), max(values)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    freezing = commands.add_parser("freeze", help="copy exact deployed model bytes and lock validation policy")
    freezing.add_argument("model", type=Path)
    freezing.add_argument("directory", type=Path)
    freezing.add_argument("--min-balanced-accuracy", default=0.8, type=float)
    freezing.add_argument("--min-pairs", default=3, type=int)
    freezing.add_argument("--min-days", default=2, type=int)
    packaging = commands.add_parser("prepare", help="make a label-free packet and write separate private truth")
    packaging.add_argument("lab_manifest", type=Path)
    packaging.add_argument("packet", type=Path)
    packaging.add_argument("truth", type=Path)
    prediction = commands.add_parser("predict", help="run the frozen model against every trial in a label-free packet")
    prediction.add_argument("directory", type=Path)
    prediction.add_argument("manifest", type=Path)
    prediction.add_argument("output", type=Path)
    prediction.add_argument("--policy-sha256", help="verify the previously recorded frozen policy digest")
    revealing = commands.add_parser("reveal", help="verify the prediction seal, then score the saved predictions against truth")
    revealing.add_argument("directory", type=Path)
    revealing.add_argument("predictions", type=Path)
    revealing.add_argument("truth", type=Path)
    revealing.add_argument("output", type=Path)
    revealing.add_argument("--predictions-sha256", required=True)
    args = parser.parse_args()
    try:
        if args.command == "freeze":
            result = freeze(args.model, args.directory, args.min_balanced_accuracy, args.min_pairs, args.min_days)
        elif args.command == "prepare":
            result = prepare(args.lab_manifest, args.packet, args.truth)
        elif args.command == "predict":
            result = predict(args.directory, args.manifest, args.output, args.policy_sha256)
        else:
            result = reveal(args.directory, args.predictions, args.truth, args.output, args.predictions_sha256)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
