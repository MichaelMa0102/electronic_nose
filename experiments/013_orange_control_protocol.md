# Experiment 013 — Orange peel and sham controls

Collect 10 independent blocks, each with one fresh orange-peel run and one dry sham run. Randomize which run comes first in each block, aim for a balanced order, and spread blocks across days. Keep the two runs in a block close in time while allowing the sensor to recover between them. Short-term responses in the historical orange trials motivate the comparison. Humidity changes during orange exposure still require a separate control.

## Setup

- Use the [BME688 CSV logger](../firmware/bme688_logger/bme688_logger.ino) and the same board, sensor, heater settings, and fixture for both runs. Fix the holder position, sensor distance, sample orientation, and airflow. Keep fans and room ventilation steady within a block.
- Use clean, dry holders of the same shape and material. Reserve an empty holder for the dry sham to avoid transferring peel residue. Match the placement, removal, and hand movements in both runs. For each orange run, prepare a fresh portion and record the peel mass or area and time since cutting. Keep the peel still during exposure.
- Open Arduino IDE Serial Monitor at **115200 baud**. Use the firmware's `elapsed_ms` column as the clock. Warm up with the holder away from the sensor and let clean air purge the previous exposure. Wait for gas resistance, humidity, and temperature to settle before starting the next run. Record actual warm-up and purge times. Pause if readings keep drifting, airflow changes, or the logger drops out or resets.

## Run timing

Use these proposed timings for both arms. Times are relative to the board reading noted at trial start. Keep the actual timestamps even when the planned times slip.

| Time from trial start | Action |
| --- | --- |
| 0 s | Start recording the run with the holder away from the sensor. |
| 50–90 s | Use this interval for the baseline summary. |
| About 100 s | Position the assigned holder at the fixed distance. |
| About 200 s | Remove the holder using the same motion in both arms. |
| Through at least 300 s | Keep recording recovery. Extend the clean-air purge as needed before the next run. |

At run start, placement, removal, and run end, write down the `elapsed_ms` value displayed immediately around the action. If the event falls between readings, record the available bracket or mark the value approximate. Board readings provide a common time reference, and these manual marks have sampling and display uncertainty. Record any movement, airflow change, missing samples, or reset when it happens.

The [serial capture prototype](../prototype/README.md) can replace the manual Serial Monitor capture. Enter `start`, `placed`, `removed`, and `end` around each physical action. It retains the raw serial output, the bracketing readouts and estimated board times, and a per-run manifest for complete trials. Review run conditions and baseline stability before training.

## Save and review each run

- Give every run a unique ID, such as `b01_orange_01` or `b01_sham_01`. Record its block ID, calendar date and day ID, run order, condition, sensor and firmware, room conditions, fixed geometry, and all board-time marks in an [experiment note](TEMPLATE.md).
- Copy the Serial Monitor capture into a uniquely named plain-text file under [`data/raw/`](../data/raw/), such as `b01_sham_01_serial.txt`. Keep the original output, including any diagnostic lines. If preparing a clean CSV for analysis, use `data/processed/` and preserve the original board timestamps. Copy each capture before clearing the monitor for the next run.
- Retain failed and interrupted runs with their raw files and a reason. Use a new run ID for a replacement. Report gas-resistance change from baseline, humidity change at the gas minimum and across exposure, and recovery for each run. Compare orange and dry sham within blocks, with one result per run.

## Humidity-only pilot

After the dry sham series, pilot a separate clean-air humidity control with the same fixture, timing, and handling and no peel. Use a room-temperature humidity source away from the sensor and keep liquid and mist off the sensing area. Record the source and verify the humidity and temperature trajectories in the actual sensor data. Aim to cover changes seen in the matched orange runs before using the pilot to assess humidity's contribution. The dry sham comparison measures the combined effect of adding peel, including its moisture.
