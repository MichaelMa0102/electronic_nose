# Electronic Nose

An experimental electronic nose based on an ESP32-S3 and a Bosch BME688 gas sensor.

## V2 Hardware Design

The open bench fixture holds the sensor on the left, the ESP32-S3 on the rear tray, and the sample cup on an adjustable carrier on the right. The two views show the same small-breadboard configuration.

**Hardware CAD layout (top view)**

![Top-down CAD layout showing the BME688, ESP32-S3, and adjustable sample carrier](hardware/prototype_v2/top_view.png)

**Expected bench assembly (CAD render)**

![Isometric CAD render of the expected V2 bench assembly](hardware/prototype_v2/assembly.png)

[Hardware drawings, assembly instructions, and print files](hardware/prototype_v2/README.md)

## Project Guide

- [Offline replay prototype](prototype/demo.html) replays ten recorded trials and lets you inspect gas resistance, humidity, and trial phases. See the [serial capture and replay guide](prototype/README.md).
- [Wiring](hardware/wiring/current_wiring.md), [firmware upload](firmware/README.md), and the [sample positioning fixture](hardware/fixtures/README.md) cover physical setup. The fixture includes editable parameters, an STL file, and a preview.
- [V2 bench prototype](hardware/prototype_v2/README.md) includes an adjustable sample distance, three breadboard base options, printable CAD parts, and a serial preflight check.
- The [ten-trial modeling report](ml/reports/orange_baseline.md) summarizes historical responses and leave-one-trial-out consistency scores. See the [guide to grouped control-trial training and prediction](ml/README.md).
- The [project schedule](docs/project_ddl.md) covers the work and acceptance criteria through December 23, 2026. An [editable Excel tracker](docs/electronic_nose_ddl.xlsx) is also available.
- The [bench handoff checklist](docs/physical_blockers.md) lists setup steps and evidence in dependency order. See the [bench sampling guide](docs/bench_runbook.md).
- [Capture quality review](ml/review_sessions.py) summarizes valid trials and humidity coverage. See [model freezing, blind validation, and unblinding](ml/README.md#freeze-the-model-run-blind-validation-and-unblind).
- The [orange-peel analysis archive](archive/orange-analysis/README.md) and [early Arduino sketches](firmware/legacy/README.md) preserve historical exports and original sketches.

## Orange-peel trials

All ten recorded orange-peel trials showed a gas-resistance decrease during exposure, with a median drop of 65.6%. In these runs, peak humidity followed the gas-resistance minimum by 8.2–90.4 seconds. The regenerated summary includes the humidity of the actual sample at the gas minimum. [Ten-trial experiment notes](electronic_nose_10_trials_github_update/experiments/012_orange_10_trial_summary.md)

Recompute the historical series from the repository root using the dependencies in `ml/requirements.txt`.

```bash
python electronic_nose_10_trials_github_update/ml/analyze_orange_trials.py --output-dir ../orange-analysis
```

The command writes the summary and figures to `orange-analysis` next to the checkout. The control protocol pairs orange-peel runs with dry shams and includes a separate humidity-control pilot. These experiments are needed to evaluate classification on previously unseen collection days. [Control experiment protocol](experiments/013_orange_control_protocol.md)

## Goal

### Version 1

Recognize a small set of known odors from BME688 response patterns using machine learning.

Initial target classes:

- Clean air
- Coffee
- Orange
- Peppermint

### Version 2 — Long-term research direction

Analyze an odor at one location, transmit a digital odor representation, and reconstruct a perceptually similar smell at another location using a controlled scent generator.

This repository focuses on Version 1.

## Early research

[July 2026 SVD and sensor-shift experiments](research/svd-sensor-shift/README.md) contains two public-data studies, with analysis code, aggregate results, and the exploratory Jacobian notebook.

## Hardware components

- ESP32-S3-N16R8
- BME688 breakout
- I2C connection
- SDA: GPIO 8
- SCL: GPIO 9
- BME688 I2C address observed: `0x77`

## Wiring

| BME688 | ESP32-S3 | Purpose |
| --- | --- | --- |
| VIN | 3V3 | Power |
| GND | GND | Ground |
| SDI | GPIO 8 | I2C SDA |
| SCK | GPIO 9 | I2C SCL |

Leave `3Vo`, `SDO`, and `CS` unconnected for this I2C setup.

## Important ML Rule

Keep the samples from each trial together when splitting training and test data. Test on entire trials held out from training to obtain a realistic estimate of performance.

## Safety

Avoid exposing the sensor to flammable solvent vapors, unknown chemicals, corrosive gases, toxic substances, or very high VOC concentrations. Keep the BME688 sensing area clean and avoid touching it.

## License

No license has been selected yet. Add one before publishing if you want others to reuse the project.
