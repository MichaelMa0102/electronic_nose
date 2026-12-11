# Electronic Nose Capture and Replay

The bench setup tests whether the same procedure can record, review, and replay the full responses to orange peel and dry blanks at a fixed sample position. The prototype aligns board readings and manual actions on one timeline and gives the modeling tools a reviewable record.

## Replay recorded trials

Open [demo.html](demo.html) locally for offline replay. Choose a recorded trial from the menu or select it in the comparison chart. Select **Play** for accelerated playback, or move the time slider to inspect gas resistance and relative humidity together. The baseline and exposure windows come from the original trial records. To inspect the markers and response metrics for a new trial, import `measurements.csv` and `trial.json` from the same session. You can also import the CSV alone to view the raw curves.

After changing the historical analysis windows, run `python prototype/make_demo_data.py` from the repository root to regenerate the replay data. The generator reuses the raw CSVs and baseline and exposure settings from the [historical analysis script](../electronic_nose_10_trials_github_update/ml/analyze_orange_trials.py).

## Capture a hardware trial

Use the current [ESP32-S3 firmware](../firmware/README.md) and [positioning fixture](../hardware/fixtures/README.md). Connect a USB data cable and close the Arduino Serial Monitor or any other program using the same port. Run these commands from the repository root. Replace `COMx`, the date, and the identifiers with your trial details. Use a separate session directory for pilot runs.

```powershell
python -m pip install -r prototype/requirements.txt
python prototype/capture.py ports
python prototype/capture.py probe --port COMx --seconds 15
python prototype/capture.py capture --port COMx --trial-id pilot01 --label dry_sham --day-id 2026-12-04 --block-id pilot01 --sessions data/pilot_sessions --live
```

The `probe` command performs a brief serial check and reports JSON. It verifies that correctly formatted CSV readings arrive, that board timestamps increase, and whether capture warnings were reported. Use it after wiring and flashing the firmware. It creates no trial directory. [See the V2 hardware prototype](../hardware/prototype_v2/README.md).

| Action | Command to enter in the capture terminal |
| --- | --- |
| Let the sensor warm up, flush with clean air, and confirm that the baseline is stable. The baseline window runs from 50 to 90 seconds after starting. | `start` |
| At about 100 seconds, insert the prepared sample carrier and press Enter promptly to mark the action. | `placed` |
| At about 200 seconds, remove the sample carrier and mark the action. | `removed` |
| End at or after 300 seconds once you have enough recovery data. | `end` |
| Check the latest reading, record details such as the room, ventilation, or sample distance, or abort the trial. | `status`, `note TEXT`, or `abort REASON` |
| Check the coefficient of variation of gas resistance, the change between the first and second halves of the window, and the temperature and humidity ranges over the last approximately 40 seconds. | `baseline` |

The tool estimates each action's board timestamp from the readings immediately before and after the operator presses Enter. The `trial.json` file records the estimate and both surrounding board timestamps. Allow for the delay between the action and the key press. The `serial.txt` file keeps the raw bytes and diagnostics received from the moment the serial port opened. The `measurements.csv` file keeps valid readings from one reading before the start marker through one reading after the end marker. Use a unique ID for each trial. If the board resets or disconnects, keep the interrupted record and repeat the capture with a new ID.

Use the default `data/sessions` directory for the main paired trials. Give the two trials the same `day_id` and `block_id` but different `trial_id` values. Record the sample amount, the time between cutting and placing the sample, the sensor-to-carrier distance, and the actual warm-up and recovery durations with the `note` command or on the trial sheet. The serial tool checks event order and data continuity. Review the baseline, irregular actions, and trial conditions before training. [Trial record template](../experiments/TEMPLATE.md) · [Paired-trial and humidity-control protocol](../experiments/013_orange_control_protocol.md)

With `--live`, the terminal reports gas resistance, temperature, and relative humidity about every five seconds. Use `baseline` during warm-up or the clean-air flush to check the time covered and the longest sample gap. Use the pilot run and on-site records to assess stability. [See the bench sampling runbook](../docs/bench_runbook.md).

## Build a manifest for modeling

```powershell
python prototype/capture.py manifest --sessions data/sessions --output data/processed/trial_manifest.csv
```

The manifest includes hardware trials recorded over serial that passed the basic checks. Sessions marked `review_required`, `interrupted`, or `aborted` retain their raw records and the reason. Keep blinded trials in `data/blind_sessions`. After unblinding, repeat `--sessions` to merge manifests from multiple directories, then use `--holdout-day` to pass the blinded trial date to the [training tool](../ml/README.md).
