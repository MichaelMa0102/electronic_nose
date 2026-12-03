# 电子鼻采集与回放原型

台架要回答一个工程问题：固定样品位置后，能否用同一套操作记录、核对并复放橙皮与干空白的完整响应。原型把板上读数和人工动作统一到同一时间轴，并将可审核的记录交给建模模块。

## 回放已有试验

双击 [demo.html](demo.html) 即可离线打开。下拉选择一轮实测，或点击右侧条形图切换试验。点击「播放」加速回放，拖动时间滑条可以同步查看气阻和湿度读数。基线与暴露窗口来自历史实验记录。导入新的试验时，选中同一会话的 `measurements.csv` 和 `trial.json`，即可显示打点与统计。只选 CSV 时显示原始曲线。

改动历史分析窗口后，在 `research` 下运行 `python prototype/make_demo_data.py` 来刷新回放数据。生成过程沿用历史分析脚本的真实原始 CSV、基线与暴露配置。[历史分析脚本](../electronic_nose_10_trials_github_update/ml/analyze_orange_trials.py)

## 采集一轮实机试验

用当前 [ESP32-S3 固件](../firmware/README.md) 和 [固定台架](../hardware/fixtures/README.md)。插好数据 USB 线，关闭可能占用同一串口的 Arduino Serial Monitor。在 `research` 下运行以下命令，将 `COMx`、日期和编号换成实测信息。预跑使用单独的会话目录。

```powershell
python -m pip install -r prototype/requirements.txt
python prototype/capture.py ports
python prototype/capture.py probe --port COMx --seconds 15
python prototype/capture.py capture --port COMx --trial-id pilot01 --label dry_sham --day-id 2026-12-04 --block-id pilot01 --sessions data/pilot_sessions --live
```

`probe` 在短时间内检查是否收到有效 CSV、板上时钟是否递增及是否有采集警告，并输出 JSON。它用于接线和烧录后的连通性检查，不会创建试验目录。[硬件原型 V2](../hardware/prototype_v2/README.md)

| 动作 | 在正在运行的终端输入 |
| --- | --- |
| 预热、洁净空气置换并确认基线稳定后开始。基线窗口为开始后 50–90 秒 | `start` |
| 约第 100 秒，放入准备好的样品座并尽快按回车打点 | `placed` |
| 约第 200 秒，移除样品座并打点 | `removed` |
| 到第 300 秒且取得足够的恢复数据 | `end` |
| 查看最新读数、记下房间／通风／样品距离等，或中止本轮 | `status`、`note 观察`、`abort 原因` |
| 查看最近约 40 秒基线的气阻 CV、前后变化及温湿度范围 | `baseline` |

动作时刻是键盘确认附近的板上时间估计。`trial.json` 保留估计值及其前后两条读数的板上时间，另外还需考虑操作和按键之间的延迟。`serial.txt` 保留从打开串口开始接收到的原始字节与诊断。`measurements.csv` 保留开始动作前一帧到结束动作后一帧的有效读数。每轮使用唯一编号，出现复位或断开时保留中断记录并换编号补采。

正式配对改用默认的 `data/sessions` 目录。两轮使用同一 `day_id` 和 `block_id`，各自有唯一 `trial_id`。样品量、切好到放入的时间、传感器与样品座的距离、实际预热和恢复时间可写入 `note` 或实验表。串口工具完成的是时间顺序与数据连续性的基本检查，进训练前还要审核基线、异常操作与实验条件。[实验记录模板](../experiments/TEMPLATE.md) · [配对与湿度对照规程](../experiments/013_orange_control_protocol.md)

加上 `--live` 后，终端约每 5 秒刷新一次气阻、温度和相对湿度。`baseline` 可以在预热或洁净空气置换时使用，显示实际覆盖时长和最长采样间隔。稳定性的判断根据预跑与现场记录确定。完整操作见 [台架采样手册](../docs/bench_runbook.md)。

## 汇总供建模使用

```powershell
python prototype/capture.py manifest --sessions data/sessions --output data/processed/trial_manifest.csv
```

汇总只读取通过基本检查的真实串口记录。`review_required`、`interrupted` 和 `aborted` 会话只保留原始记录和原因。盲测在 `data/blind_sessions` 留存，揭盲后可重复指定 `--sessions` 合并多处清单，再把盲测日期作为 `--holdout-day` 交给 [训练入口](../ml/README.md)。
