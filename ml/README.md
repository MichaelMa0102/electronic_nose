# Electronic nose modeling

The dataset currently contains 10 recorded orange-peel trials. It includes per-trial features, historical reference parameters, and leave-one-trial-out scores. Supervised classification requires recorded dry sham and humidity controls.

## Rebuild the historical reference

Run from the repository root.

```powershell
python -m pip install -r ml/requirements.txt
python ml/historical_baseline.py
```

See the [trial report](reports/orange_baseline.md), [per-trial features and held-out scores](reports/orange_trial_features.csv), [reference parameters](reports/orange_reference.json), and [response figure](reports/orange_consistency.png). The historical reference highlights unusual orange-peel responses for review. Each held-out score uses a fit on the other nine trials. The JSON stores the reference fitted on all 10 trials. Decision thresholds require control data for calibration.

## Compare a new bench trial with the historical orange-peel response

Record a complete trial with the [serial capture tool](../prototype/README.md). From the repository root, pass the session directory containing `measurements.csv` and `trial.json`.

```powershell
python ml/historical_baseline.py score data/sessions/b01_orange_01
```

The tool uses event markers to locate the stable baseline, the full exposure, and the first 45 seconds after sample placement. It checks the original board timestamps, marker bracketing, sample counts, and coverage of each window. It calculates the largest gas-resistance drop during the full exposure and the mean drop during the first 45 seconds after placement. The root-mean-square distance of those two features from their historical medians, in interquartile-range units, gives `distance_iqr_units`. Higher scores indicate a larger difference from the response in the 10 recorded trials. The output also includes the concurrent humidity change at minimum gas resistance, the measurement windows, and the input file fingerprints for review.

New trials use the reference fitted on all 10 recorded trials. The historical report fits each leave-one-trial-out reference on the other nine trials to help compare score magnitude and prioritize review. Bench geometry, individual sensors, exposure duration, and humidity can all affect the score. The output describes response distance and measurement diagnostics. Classification and decision thresholds require validation with control data. To reproduce a specific reference version, pass `--reference PATH` and retain the original JSON.

## Collect controls and train

Use the same handling, distance, and timing for the dry sham as described in the [control protocol](../experiments/013_orange_control_protocol.md). Collect humidity-only controls separately and aim to cover the humidity changes measured in the orange-peel trials.

Each row in the training manifest represents one complete trial. Set the condition to `orange_peel`, `dry_sham`, or `humidity_only` based on what was actually presented. Use the same `day_id` for all files collected on a given day and a distinct identifier for every other day. Assign each control block a globally unique `block_id`. Keep both `day_id` and `block_id` consistent across the conditions in the same block.

| Manifest field | Value |
| --- | --- |
| `trial_id,path,label,day_id,block_id` | Unique trial ID, path to the observation CSV relative to the manifest, actual condition, collection day, and control block |
| `exposure_start_ms,recovery_start_ms` | Board timestamps for actual sample placement and removal |
| `baseline_start_ms,baseline_end_ms,end_ms` | Optional. Defaults are 50 seconds before placement, 10 seconds before placement, and the last observation. Under the experimental protocol, set the baseline boundaries to 50 and 90 seconds after recording starts and keep the actual recording end time. |
| `source,status` | The serial capture tool writes `serial,complete`. For manual imports, use actual measurements and verified timestamps. |

The observation CSV contains `elapsed_ms,temp_c,humidity_pct,pressure_hpa,gas_ohm`. The tool checks strictly increasing time, valid values, observation coverage, and duplicate manifest entries. It extracts features from the selected stable baseline, the first 60 seconds after placement, and the first 60 seconds after removal. Within each feature window, consecutive readings and the distance from either boundary to the nearest reading must be no more than 6 seconds apart.

```powershell
# Fit orange peel and dry sham after reviewing the development data
python ml/train_baseline.py data/processed/approved_development/training_manifest.csv --classes orange_peel dry_sham --output-dir ml/results

# Once all three conditions are collected, compare a fixed held-out day.
# Replace the example date with an actual collection date.
python ml/train_baseline.py data/processed/trial_manifest.csv --holdout-day 2026-12-28 --output-dir ml/results_three
```

Each condition needs at least three training days in addition to any held-out days. The output contains one feature row per trial. Cross-validation holds out an entire collection day at a time and fits scaling and logistic regression within each training fold. To help detect environmental confounding, the report compares gas resistance, temperature and humidity, all those measurements together, and the training-set majority class. The saved logistic regression uses gas-resistance features. Humidity controls are needed to assess whether changes in humidity affect gas resistance.

For historical dates with known labels, use `--holdout-day` for an exploratory grouped comparison. For formal bench validation, freeze the model and record the prediction file's hash before unblinding.

By default, the model returns the condition with the highest score. If the development data support an abstention threshold, set `--min-score` during training to a value from 0 to 1. The threshold is saved with the gas-resistance model. Scores below it are labeled `uncertain`. The evaluation reports abstentions separately and includes them in the denominator for each true class. Freeze the threshold before blind testing and use that same value when evaluating after unblinding.

## Freeze the model, run blind validation, and unblind

Formal bench validation covers binary classification of orange peel and dry sham. First, train with the development manifest only, using `--classes orange_peel dry_sham`. Choose the decision rule and assign two roles. **The sampling operator keeps the labels and original sessions. The predictor receives only the blinded packet.** Both use the same project version and Python numerical dependencies.

**1. Freeze the policy and record its hashes.** Run this step before receiving the blind-test ground truth, using a new output directory. Record the reported `policy_sha256` and `model_sha256` exactly in the validation record, or send them to the person responsible for retaining the frozen files.

```powershell
python ml/blind_validation.py freeze ml/results/model.joblib ml/frozen
```

**2. Export a blinded packet.** The sampling operator uses the capture tool to store blind trials in a separate directory. Review this batch, exclude failed recordings, and retain the reasons for exclusion. Use collection days absent from the development set, with a default minimum of two days and three matched pairs.

```powershell
python prototype/capture.py manifest --sessions data/blind_sessions --output data/processed/blind_operator_manifest.csv
python ml/blind_validation.py prepare data/processed/blind_operator_manifest.csv ml/blind_packet data/processed/blind_truth.csv
```

Send only `ml/blind_packet` to the predictor. The tool replaces the visible trial and block IDs, shuffles the manifest order, and packages the five-column measurement CSVs, dates, and event times. The sampling operator keeps `blind_truth.csv` separately with the mapping to original trials and their ground-truth labels. An existing, reviewed blind-trial manifest can go directly to `prepare`. If the manifest includes raw-data hashes, the tool checks that the files match the ones reviewed.

**3. Run the frozen model on the blind packet and return the prediction hash.** Set the variable to the recorded policy SHA-256, then run the command. Record the output `predictions_sha256` separately before releasing ground truth.

```powershell
$PolicySha256 = 'PASTE_THE_64_CHARACTER_POLICY_SHA256'
python ml/blind_validation.py predict ml/frozen ml/blind_packet/manifest.csv ml/blind_predictions.json --policy-sha256 $PolicySha256
```

**4. Score the sealed predictions after unblinding.** Use the SHA-256 recorded in the previous step. The command verifies the hash before reading the full ground-truth table.

```powershell
$PredictionSha256 = 'PASTE_THE_64_CHARACTER_PREDICTIONS_SHA256'
python ml/blind_validation.py reveal ml/frozen ml/blind_predictions.json data/processed/blind_truth.csv ml/blind_evaluation.json --predictions-sha256 $PredictionSha256
```

The report checks that development days are separate, trial contents are unique, and predictions match ground-truth rows one to one. It computes the known-class confusion matrix and the correct and total counts per class across the full blind set. By default, a pass requires at least three complete pairs, at least two new collection days, matching blocks for both known classes, and balanced accuracy of at least 80%. Exactly three pairs require at least five of six correct predictions. An abstention on a known class counts as an error. For humidity controls, the report lists the number predicted as orange peel, the total number of controls, the abstention count, and the measured range of humidity increases. The sampling operator uses the original records to verify each trial's condition, collection day, and source data. Record the file hashes separately from the result files so that the sealed files can be checked independently after unblinding.

Once labeled data for the four-class extension are available, train the additional model below. Keep using the established condition sets for the standard three-condition workflow and formal binary validation.

```powershell
python ml/train_baseline.py data/processed/trial_manifest_four.csv --classes orange_peel dry_sham coffee peppermint --output-dir ml/results_four
```

## Results and single-trial prediction

| File | Contents |
| --- | --- |
| `trial_features.csv` | Features and group assignments for each trial |
| `paired_orange_vs_dry.csv` | Orange-peel minus dry-sham feature differences within one-to-one matched blocks |
| `held_out_predictions.csv` | Per-trial held-out predictions for each comparison method and split |
| `evaluation.json` | Paired differences, balanced accuracy, macro F1, confusion matrix, per-class metrics, and fixed holdout results |
| `model.joblib` | Gas-resistance model, feature version, and training dates |

Pass the board timestamps corresponding to the event markers for a single trial. The values below illustrate a trial completed according to the planned timing. Use a trusted model file produced by this project.

```powershell
python ml/predict_trial.py ml/results/model.joblib data/sessions/b01_orange_01/measurements.csv --baseline-start-ms 50000 --baseline-end-ms 90000 --exposure-start-ms 100000 --recovery-start-ms 200000 --end-ms 300000
```

The command returns a condition prediction, its model score, and the trial features. Scores are uncalibrated as probabilities, and the scope of testing depends on the recorded conditions.

See [scikit-learn's LeaveOneGroupOut documentation](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.LeaveOneGroupOut.html) for grouped validation and its [model evaluation guide](https://scikit-learn.org/stable/modules/model_evaluation.html) for metric definitions.
