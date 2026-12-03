# Electronic Nose

A beginner-friendly experimental electronic nose based on an ESP32-S3 and Bosch BME688.

## 电子鼻项目入口

- [离线回放原型](prototype/demo.html)可播放 10 次实测，交互核对气阻、湿度和阶段窗口。[串口采集与原型使用说明](prototype/README.md)
- [硬件接线](hardware/wiring/current_wiring.md)、[固件烧录](firmware/README.md)和[样品定位夹具](hardware/fixtures/README.md)用于实机搭建。夹具提供可编辑参数、STL 和预览。
- [硬件原型 V2](hardware/prototype_v2/README.md)提供可调样品距离的台架、三种面包板底座、CAD 打印件和串口预检。
- [10 轮实测建模报告](ml/reports/orange_baseline.md)给出历史响应分布和留一轮一致性评分。[对照试验分组训练与预测说明](ml/README.md)
- [阶段 DDL](docs/project_ddl.md)列出 2026 年 12 月 23 日前的工作与验收条件。[可编辑 Excel 跟踪表](docs/electronic_nose_ddl.xlsx)
- [现场待办和证据清单](docs/physical_blockers.md)按依赖给出实际开工步骤。[台架采样手册](docs/bench_runbook.md)
- [采集质检](ml/review_sessions.py)整理有效样次及湿度覆盖。[冻结、批量盲测和揭盲](ml/README.md#冻结模型批量盲测和揭盲)
- [橙皮分析快照](archive/orange-analysis/README.md)和[早期 Arduino 草图](firmware/legacy/README.md)保留了工作区中的历史导出与原始草图。

第一轮现场工作是确认 USB 串口、固定装置并预跑，然后采橙皮与干空白配对数据。历史资料目前只有橙皮实测，已可验证响应重复性，分类性能仍需真实对照及未见日期验证。

## Orange-peel trials

All ten recorded orange-peel trials showed a gas-resistance decrease during exposure, with a median drop of 65.6%. In these runs, peak humidity followed the gas-resistance minimum by 8.2–90.4 seconds. The regenerated summary includes the humidity of the actual sample at the gas minimum. [Ten-trial experiment notes](electronic_nose_10_trials_github_update/experiments/012_orange_10_trial_summary.md)

Recompute the historical series from the repository root using the dependencies in `ml/requirements.txt`.

```bash
python electronic_nose_10_trials_github_update/ml/analyze_orange_trials.py --output-dir ../orange-analysis
```

The command writes the summary and figures to `orange-analysis` next to the checkout. The next collection uses paired orange and dry sham runs, followed by a separate humidity-control pilot. [Control experiment protocol](experiments/013_orange_control_protocol.md)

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

> Version 2 is a much harder research problem. This repository currently focuses on Version 1.

## Early research

[July 2026 SVD and sensor-shift experiments](research/svd-sensor-shift/README.md) contains two public-data studies, with analysis code, aggregate results, and the exploratory Jacobian notebook.

## Current Hardware

- ESP32-S3-N16R8
- BME688 breakout
- I2C connection
- SDA: GPIO 8
- SCL: GPIO 9
- BME688 I2C address observed: `0x77`

## Wiring

| BME688 | ESP32-S3 | Purpose |
|---|---|---|
| VIN | 3V3 | Power |
| GND | GND | Ground |
| SDI | GPIO 8 | I2C SDA |
| SCK | GPIO 9 | I2C SCL |

Leave `3Vo`, `SDO`, and `CS` unconnected for the current I2C setup.

## Current Status

- [x] Select ESP32-S3 and BME688
- [x] Solder BME688 header
- [x] Verify no obvious VIN-GND short
- [x] Connect BME688 to ESP32-S3
- [x] Upload code to ESP32
- [x] Detect BME688 over I2C at `0x77`
- [x] Read temperature, humidity, pressure, gas resistance
- [x] Output structured CSV from the BME688 firmware
- [x] Record and visualize ten orange-peel trials
- [ ] Establish stable clean-air baseline
- [ ] Run the paired orange and dry sham protocol
- [ ] Run a humidity-control pilot
- [ ] Collect a multi-odor dataset
- [ ] Train first classifier
- [ ] Evaluate classifier on unseen trials
- [ ] Build real-time Version 1 demo

## Important ML Rule

Do **not** randomly split individual time samples from the same trial into both training and test data.

The model must be tested on entire trials it has never seen before. Otherwise accuracy can look much better than real-world performance.

## Safety

Avoid exposing the sensor to flammable solvent vapors, unknown chemicals, corrosive gases, toxic substances, or very high VOC concentrations. Do not touch or contaminate the BME688 sensing area.

## License

No license has been selected yet. Add one before publishing if you want others to reuse the project.
