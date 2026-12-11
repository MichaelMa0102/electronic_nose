# Electronic Nose Bench Sampling Guide

Set up the available breadboard and mark the positions with masking tape. Complete three replayable pilot runs, then collect ten orange-peel/dry-sham pairs in the scheduled order. Record each run for at least five minutes, with extra time for warm-up and recovery. See the [project schedule](project_ddl.md) for phase dates.

## 1. Set up the bench without a printer

1. Unplug USB before wiring. Connect `3V3 ↔ VIN`, `GND ↔ GND`, `GPIO 8 ↔ SDI`, and `GPIO 9 ↔ SCK` as shown in the [wiring diagram](../hardware/prototype_v2/wiring.png). On the first connection, run an I2C scan before uploading the logger. [Firmware and upload steps](../firmware/README.md)
2. On a level bench, mark two reference edges of the breadboard, the sensor aperture, and the location of the identical cup used in each run. Use clean, low-odor stops to place samples consistently. For the pilot, start with about 80 mm horizontally between the aperture and cup center. Record the actual distance and height difference. Allow clearance for the cup opening, the operator's hand, and cables. Keep the sensor aperture exposed. Take one top view and one side view with a ruler, or draw a dimensioned sketch. [Bench layout](../hardware/prototype_v2/README.md)
3. Prepare three identical cups for orange peel, dry sham, and humidity control. Keep the sample orientation, cup position, and ventilation consistent. Record air conditioning, fans, doors, windows, and other odor sources. Before each run, use `baseline` to check whether gas resistance has continued drifting over the last 40 seconds and review temperature and humidity. Record the elapsed time from power-on to trial start and the actual clean-air exchange time after removal.
4. Connect USB with a data cable. Close the Arduino serial monitor. Open PowerShell in the repository root, install the dependencies, identify the new port, and save a preflight record. Replace `COMx`, the fixture, and the firmware version with the actual values.

```powershell
python -m pip install -r prototype/requirements.txt
python -m pip install -r ml/requirements.txt
python prototype/capture.py ports
$port = 'COMx'
$day = Get-Date -Format 'yyyy-MM-dd'
$sensor = 'bme688_01'
$fixture = 'desktop_marks_v1'
$firmware = 'actual_uploaded_version'
$evidence = "data/bench_notes/$day"
New-Item -ItemType Directory -Path $evidence -Force | Out-Null
python prototype/capture.py probe --port $port --seconds 15 | Tee-Object "$evidence/probe.txt"
if (-not (Test-Path "$evidence/field_notes.md")) {
    Copy-Item -LiteralPath experiments/bench_run_record.md -Destination "$evidence/field_notes.md"
}
```

Start the pilots after preflight reports `status: ok`. For `review`, keep the `issues` and `board_messages` with the probe output and check the port, wiring, and upload. Reset `$day` and `$evidence` for each collection day to retain its own preflight output and bench notes. [Bench record template](../experiments/bench_run_record.md)

## 2. Mark events consistently

The times below are relative to the current run's `start` marker. The terminal prompts near 100, 200, and 300 seconds. Enter the command immediately after the action and wait for confirmation. Keep hand movements as consistent as possible.

| Time | Action |
| --- | --- |
| Before the run | Stabilize the sensor in clean air and keep the cup away from the marked position. Use `note <details>` to record warm-up, setup, and anomalies. |
| 0 s | Enter `start` while keeping the cup away from the marked position. |
| 50–90 s | Keep airflow and positioning steady for the baseline window. |
| About 100 s | Place the cup for the current condition and enter `placed`. |
| About 200 s | Remove the cup and enter `removed`. |
| At least 300 s | Keep the recovery data and enter `end`. Record longer if needed and wait for gas resistance, humidity, and temperature to stabilize before starting the next run. |

`serial.txt` holds raw serial output and diagnostics. `trial.json` holds board-time markers, the readings bracketing each event, and notes. `measurements.csv` holds valid readings. A status of `complete` indicates that the trial passes basic timing and continuity checks. Import `measurements.csv` and `trial.json` from the same directory into [the replay prototype](../prototype/demo.html) to inspect the baseline, placement, removal, recovery, and anomalies for each run. If the board resets, the connection drops, a marker is missed, airflow changes, or the bench moves, preserve the directory and record the reason. If capture is still running, enter `abort <reason>`. Reconnect, repeat preflight and warm-up, and collect the replacement under a new ID.

## 3. Run three pilots

| Trial | Condition | Observations |
| --- | --- | --- |
| `pilot01` | `dry_sham`, clean empty cup | Inspect the clean-air baseline with the cup away from the fixture. Rehearse the complete sequence and check for effects from the empty cup and hand movement. |
| `pilot02` | `orange_peel`, fresh orange peel | Select the amount and orientation and record the time from preparation to placement. After removal, observe the return of gas resistance and humidity and record the actual recovery time. |
| `pilot03` | `dry_sham`, same empty cup as `pilot01` | After saving `pilot02`, practice reconnecting. Resume capture and wait for stabilization. Confirm that the new session has valid board times and markers, then review the clean-air baseline after reconnecting. |

Set `$id` and `$label` for each run and reuse the bench setup values for the other options. Use the actual date for `--day-id`.

```powershell
$id = 'pilot01'
$label = 'dry_sham'
python prototype/capture.py capture --port $port --trial-id $id --day-id $day --block-id $id --label $label --sensor-id $sensor --fixture-id $fixture --firmware-id $firmware --sessions data/pilot_sessions --live
python ml/review_sessions.py --sessions data/pilot_sessions --output-dir data/processed/pilot_review
```

Start formal collection once all three pilots have complete logs and all four replayable action markers. Use the replay and `trial_review.csv` together to check the 50–90 second gas-resistance trend, temperature, humidity, and recovery. Record the actual setup and the warm-up and recovery criteria in the bench notes. Resolve obvious instability before repeating a pilot with a new ID. Check stability from the measured values after each reset.

## 4. Paired collection and humidity controls

**Ten orange-peel/dry-sham pairs.** Follow the [scheduled order](paired_collection_plan.csv), with five pairs in each order over four planned collection days. Both trials in a block share an actual `day_id` and `block_id` and have separate `trial_id` values. Allow recovery between trials. Use fresh orange peel each time with the amount by mass or area and the orientation chosen in the pilots. For the dry sham, repeat the cup placement and removal motions. Keep the geometry and ventilation fixed.

```powershell
$row = Import-Csv docs/paired_collection_plan.csv | Where-Object trial_id -eq 'b01_orange_01'
python prototype/capture.py capture --port $port --trial-id $row.trial_id --label $row.label --day-id $day --block-id $row.block_id --sensor-id $sensor --fixture-id $fixture --firmware-id $firmware
```

Select the next scheduled `trial_id` for each run. If the date changes, record the actual date and complete both runs of the block on that day. Keep failed records and use a new ID for a repeat, such as `b01_orange_02`. If the runs must be moved to a different day or the entire block must change conditions, repeat the pair in its original order under a new block ID and link it to the original in the notes. During review, select one orange-peel run and one dry-sham run per accepted block.

**Then collect three to five humidity-only runs.** Use the [quality review tool](../ml/review_sessions.py) to extract orange-peel baseline relative humidity, peak change from baseline in percentage points, and mean changes in 15-second intervals after placement. Use the replay to check when humidity peaks and how temperature changes.

```powershell
python ml/review_sessions.py --sessions data/sessions --output-dir data/processed/paired_review
```

Use the low, middle, and high ranges of measured orange-peel humidity changes to set `hum01` through `hum03`. Reserve `hum04` and `hum05` for coverage gaps or anomalies. Try room-temperature water in an identical cup and adjust the exposed surface area for different levels. Keep the fixture, position, and placement sequence the same, with clearance between the liquid surface and the aperture. Use the `humidity_only` label, with a unique `trial_id` and `block_id` per run, and write sessions to `data/sessions`. Check humidity coverage against the measured traces and record the uncovered ranges and the temperature. [Protocol 013](../experiments/013_orange_control_protocol.md)

```powershell
python ml/review_sessions.py --sessions data/sessions --output-dir data/processed/development_review
```

Share the bench notes, `trial_review.csv`, and `humidity_coverage.json` with Codex. Review status, baseline, and bench notes, then record `include` or `exclude` and the reason in a copy of `review_decisions_template.csv`. Review both runs in each pair together and retain raw sessions for traceability. Save the completed copy as `data/processed/development_decisions.csv`, then generate the approved training manifest.

```powershell
python ml/review_sessions.py --sessions data/sessions --output-dir data/processed/approved_development --decisions data/processed/development_decisions.csv
python ml/train_baseline.py data/processed/approved_development/training_manifest.csv --classes orange_peel dry_sham --output-dir ml/results
```

Confirm at least ten approved pairs over four collection days before training the development model. Check pair counts and day distributions in `summary.json` and any gaps in `humidity_coverage.json`. Overlap in the humidity ranges shows coverage across runs. Use the replay to compare humidity timing and temperature directly.

## 5. Blind collection and handoff

After training, use the [blind validation tool](../ml/blind_validation.py) to freeze the model and abstention policy. Record the resulting `policy_sha256`.

```powershell
python ml/blind_validation.py freeze ml/results/model.joblib ml/frozen
```

The operator collects at least three complete new pairs on at least two dates held out from development. Use one actual date and a unique block ID for each pair. Randomize within-pair order and use neutral IDs like `blind01_a` and `blind01_b`. Set the true condition with `--label` and store sessions in `--sessions data/blind_sessions`. Additional humidity challenges are optional. The operator keeps the bench notes and shares labeled photos and raw logs after predictions are locked.

Generate an operator manifest after collection and review baseline and bench anomalies using the pre-frozen rules. If a session has complete markers but a bench issue requires exclusion, retain it and filter the manifest copy in the same directory to reviewed runs. Fill any affected pairs before sending the data to the predictor. Pass the reviewed manifest filename when preparing the blind packet.

```powershell
python prototype/capture.py manifest --sessions data/blind_sessions --output data/processed/blind_operator_manifest.csv
python ml/blind_validation.py prepare data/processed/blind_operator_manifest.csv ml/blind_packet data/processed/blind_truth.csv
```

Give the prediction side only `ml/blind_packet`, the frozen model directory, and the digest recorded when the policy was frozen. The tool assigns neutral aliases to trials and blocks. The operator retains `blind_truth.csv` with `trial_id,label,source_trial_id`. Verify the policy using the recorded digest and independently save the prediction file digest before unblinding. If one person handles both roles, lock predictions in this order before opening the ground-truth manifest.

```powershell
$PolicySha256 = 'paste_the_frozen_policy_digest'
python ml/blind_validation.py predict ml/frozen ml/blind_packet/manifest.csv ml/blind_predictions.json --policy-sha256 $PolicySha256
$PredictionSha256 = 'paste_the_64_hex_characters_saved_before_unblinding'
python ml/blind_validation.py reveal ml/frozen ml/blind_predictions.json data/processed/blind_truth.csv ml/blind_evaluation.json --predictions-sha256 $PredictionSha256
```

## Evidence to share

- **After the first bench session**, share preflight results and bench notes in `data/bench_notes/<date>`, dimensioned top and side photos or sketches, and the three pilot session directories. Include interrupted runs and the mappings to replacement IDs if there were issues.
- **After formal collection**, share `data/sessions`, the associated bench notes and review decisions, and the humidity coverage report. Record power, air exchange, distance, sample amount, and unexpected actions with the affected trial.
- **During blind validation**, share the blind packet and frozen model first. After saving predictions and their digest, share the true labels and original blind sessions for review.
