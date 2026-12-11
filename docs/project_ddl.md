# Electronic Nose Project Schedule

The tentative Version 1 acceptance date is **December 23, 2026**, Beijing time. Version 1 tests whether the response to orange peel differs from the response to a dry sham under a fixed setup and procedure, then uses humidity controls to check that result. The ten existing orange-peel runs support response characterization and prototype replay. The development set begins with paired trials under a common protocol. [Historical trial summary](../electronic_nose_10_trials_github_update/experiments/012_orange_10_trial_summary.md) · [Control experiment protocol](../experiments/013_orange_control_protocol.md)

The operator handles the bench setup, sampling, ground-truth records, and in-person acceptance. Codex handles capture and demo tools, data quality review, modeling, and evaluation. Adjust the suggested dates in the [Excel tracker](electronic_nose_ddl.xlsx) as needed.

Follow the [bench sampling guide](bench_runbook.md) and gather the evidence in the [bench handoff checklist](physical_blockers.md).

## Phases, dates, and acceptance criteria

| Phase | Start | Target deadline | Dependencies | Owner | Work | Acceptance deliverables |
| --- | --- | --- | --- | --- | --- | --- |
| 01 Bench setup and pilots | 2026-12-02 | 2026-12-04 | Development board, sensor, and capture code | Operator and Codex | Fix the mount, sample position, distance, and airflow. Confirm serial detection and capture, then make three pilot runs. Use the pilots to set warm-up, clean-air exchange, and baseline quality rules. | Raw logs, measured phase markers, and experimental conditions for three replayable pilot runs. Document baseline stability and reset handling. |
| 02 Paired controls | 2026-12-05 | 2026-12-10 | Fixed setup and quality rules from phase 01 | Operator collects, Codex reviews | Make ten independent blocks, each with fresh orange peel and a dry sham. Collect over at least four days. Randomize pair order, aiming for five of each. | Twenty valid runs forming ten same-day pairs with shared block IDs. Preserve raw files, action timestamps, sample details, quality decisions, and failed runs. |
| 03 Humidity controls | 2026-12-11 | 2026-12-14 | Orange-peel humidity traces from phase 02 | Operator collects, Codex compares | Pilot three to five humidity controls with the same setup and handling. Compare relative humidity levels, increases, and time profiles against orange-peel trials before comparing gas response. | Humidity and gas traces, summaries for each run, covered humidity ranges, and gaps. Document inadequate trace overlap and flag conclusions requiring validation. |
| 04 Training and freezing | 2026-12-15 | 2026-12-17 | Valid development set from phase 02 and humidity controls from phase 03 | Codex | Compare pairs, group by day, and keep each pair intact. Compare gas-based features with an environmental-only baseline. Decide how to abstain on low scores. | Save the manifest, day-grouped results, confusion matrix, per-class recall, and model decision or evidence limitations. Freeze data, features, thresholds, and acceptance criteria before blind testing. |
| 05 Held-out blind testing | 2026-12-18 | 2026-12-21 | Frozen model and criteria from phase 04 | Operator collects and unblinds, Codex evaluates | Collect at least three new pairs on at least two days held out from development. Save predictions before unblinding. Add humidity challenges where possible. | True labels and predictions for at least six new runs, with balanced accuracy, per-class recall, and abstentions. Report humidity challenges and measured coverage separately. |
| 06 Demo and acceptance | 2026-12-22 | 2026-12-23 | Capture prototype from phase 01 and demo scope from phases 04–05 | Operator accepts, Codex documents | Replay the complete workflow using raw data. Run serial capture and event marking on site. Set the scope of the live demo from blind-test results. | Working prototype, user guide, raw records or replay examples, evaluation results, and data gaps. Demonstrate classification if it meets the criteria. Otherwise demonstrate capture, response, and quality review. |
| 07 Extension to four classes | 2026-12-24 | 2027-01-08 | Phase 06 complete, with samples and retest windows confirmed | Operator and Codex | Extend capture and training to dry sham, orange peel, coffee, and peppermint, then collect data. Aim to cover all four classes on each day and shuffle run order. | Optional milestone. Collect at least ten independent runs per class over at least four days. Train according to the day and class distribution, then evaluate on new days. |

One plan places two, three, two, and three pairs on December 5, 7, 8, and 10, with December 9 available for repeats. One blind-test pair can run on December 18 and two on December 21. Record each trial for at least five minutes and allow additional warm-up and recovery time.

The [paired-trial schedule](paired_collection_plan.csv) lists the first ten pair IDs and their within-pair order. Five use each order. If a date changes, run both trials in the block on the same new day and record the actual date. Allow the sensor to recover between runs.

## Initial bench setup

- [ ] Verify existing ESP32-S3 and BME688 I2C wiring. Before formal sampling, use an empty holder to verify serial communication and capture files. [Wiring record](../hardware/wiring/current_wiring.md) · [Replay prototype](../prototype/demo.html)
- [ ] Mount the sensor and sample holder. Record distance, orientation, room and ventilation, sensor, and firmware version. For orange peel, record the amount and time since cutting. For dry sham, use a separate identical holder. [Experiment record template](../experiments/TEMPLATE.md)
- [ ] Record start, placement, removal, and end using board time. Use 50–90 seconds as baseline, place the sample near 100 seconds, remove it near 200 seconds, and record through at least 300 seconds. If actions are delayed, keep the actual event times and deviations. [Capture script](../prototype/capture.py) · [Control experiment protocol](../experiments/013_orange_control_protocol.md)
- [ ] Record a unique `trial_id` and the actual `day_id` and `block_id`. Use the same block ID for both runs in a pair. The label values are `orange_peel`, `dry_sham`, and `humidity_only`. Preserve raw data, diagnostics, and failure reasons. Use a new ID for repeat trials.

## Commands by phase

Run from the repository root. Identify the serial port during phase 01. Use the quality review tool after each batch in phases 02–03. In phase 04, export the manually approved trials and train the orange-peel/dry-sham baseline. See the [sampling guide](bench_runbook.md#4-paired-collection-and-humidity-controls) for the decisions CSV.

```powershell
python -m pip install -r prototype/requirements.txt
python -m pip install -r ml/requirements.txt
python prototype/capture.py ports
python ml/review_sessions.py --sessions data/sessions --output-dir data/processed/development_review
python ml/review_sessions.py --sessions data/sessions --output-dir data/processed/approved_development --decisions data/processed/development_decisions.csv
python ml/train_baseline.py data/processed/approved_development/training_manifest.csv --output-dir ml/results --classes orange_peel dry_sham
```

Use `data/sessions` for formal development, `--sessions data/pilot_sessions` for pilots, and `--sessions data/blind_sessions` for blind collection. Before training, verify that the development manifest contains only runs collected under the fixed protocol and approved in quality review.

## Blind-test criteria and delays

- Use IDs without class labels, such as `blind01_a`. The operator keeps the ground-truth manifest and gives the predictor only `measurements.csv` and the measured phase times. Run [single-trial prediction](../ml/predict_trial.py) using the frozen phase 04 model. Save each prediction and score before checking the true labels. To rerun the full evaluation after unblinding, combine manifests and specify each blind date with `--holdout-day`.
- If using score-based abstention, choose `--min-score` on the development set during phase 04 and freeze it with the model. If there is too little development data for calibration, record the scope and use the default highest-score decision. Model scores are uncalibrated.
- Freeze demo criteria in phase 04. Suggested acceptance for orange peel versus matched dry sham is blind balanced accuracy of at least 80%. Report counts and totals per class and the number of abstentions. Count abstentions on a known class as errors. With exactly three balanced pairs, at least five of six trials must be correct. Use the result to judge whether the small-sample prototype meets its demonstration goal.
- Report humidity challenges separately. Check whether the model predicts orange peel in response to humidity alone and disclose the measured humidity range. If coverage is inadequate or confusion is evident, limit the demo conclusions to the orange-peel and dry-sham procedure with the current setup while collecting matching humidity controls.
- If the serial connection drops, the board resets, phase markers are missing, or baseline drift continues, retain the original files and reason. Repeat after stabilization using a new ID. Count only valid paired blocks. For batches of anomalous runs, recheck airflow direction, sample position, warm-up, and clean-air exchange before rerunning pilots.
- If there are too few pairs by December 10, use the December 22–23 buffer to retest and shift the affected training, blind testing, and classification acceptance together. Bench setup and replay can be accepted on the original schedule. After reviewing blind-test results, hold out fresh collection dates before the next round of tuning.
