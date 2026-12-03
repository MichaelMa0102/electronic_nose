# 电子鼻台架采样手册

先用现有面包板和纸胶带标记搭台。做完 3 次预跑并确认可回放，再按已排定的顺序采 10 对橙皮／干空白。每轮至少记录 5 分钟，另留预热和恢复时间。阶段日期见 [DDL](project_ddl.md)。

## 1. 无打印机也能开台

1. 断开 USB 后，按 [接线图](../hardware/prototype_v2/wiring.png)连接 `3V3 ↔ VIN`、`GND ↔ GND`、`GPIO 8 ↔ SDI`、`GPIO 9 ↔ SCK`。首次接线可先做 I²C 扫描，再烧录现有 logger。[固件与烧录步骤](../firmware/README.md)
2. 在平桌上标出面包板两条参考边、传感器开孔和同规格杯的固定轮廓。用干净、低气味的定位块固定重复放样的位置。预跑可从开孔到杯中心水平约 80 mm 开始，记录实际距离和高差。杯口、手和线缆要留出空间，让传感器开孔保持敞开。拍有尺子的顶视和侧视各一张，也可画带尺寸的草图。[台架布局](../hardware/prototype_v2/README.md)
3. 准备同规格的三个杯子，分别用于橙皮、干空白和湿度对照。固定放样方向、杯子位置和台架通风条件。记录空调、风扇、门窗以及其他气味源。每轮开始前用 `baseline` 看最近约 40 秒气阻是否仍持续漂移，并核对温湿度。记录从上电到开始的实际时长，以及撤样后的实际洁净空气置换时长。
4. 插好数据 USB，关闭 Arduino 串口监视器。在 `research` 目录打开 PowerShell，安装依赖、查新增串口，再保存一次预检。`COMx`、装置和固件版本替换为现场信息。

```powershell
python -m pip install -r prototype/requirements.txt
python -m pip install -r ml/requirements.txt
python prototype/capture.py ports
$port = 'COMx'
$day = Get-Date -Format 'yyyy-MM-dd'
$sensor = 'bme688_01'
$fixture = 'desktop_marks_v1'
$firmware = '这里填实际烧录版本'
$evidence = "data/bench_notes/$day"
New-Item -ItemType Directory -Path $evidence -Force | Out-Null
python prototype/capture.py probe --port $port --seconds 15 | Tee-Object "$evidence/probe.txt"
if (-not (Test-Path "$evidence/field_notes.md")) {
    Copy-Item -LiteralPath experiments/bench_run_record.md -Destination "$evidence/field_notes.md"
}
```

预检 `status: ok` 后进入预跑。`review` 时把 `issues` 和 `board_messages` 同探针输出留存，核对端口、接线和烧录。换采集日时重新设置 `$day` 和 `$evidence`，为当天留存预检与现场记录。[现场记录模板](../experiments/bench_run_record.md)

## 2. 每轮按同一节奏打点

下方秒数从本轮 `start` 算起。终端在 100、200、300 秒附近提示。操作后立即输入命令并回车，等待确认。每次尽量用同样的手部动作。

| 时间 | 操作 |
| --- | --- |
| 开始前 | 传感器在洁净空气中稳定，杯子在固定点位外。输入 `note 内容` 补记预热、装置和异常。 |
| 0 秒 | 输入 `start`，保持杯子在点位外。 |
| 50–90 秒 | 保持气流与摆放，作为基线窗口。 |
| 约 100 秒 | 放入当轮杯子，输入 `placed`。 |
| 约 200 秒 | 移除杯子，输入 `removed`。 |
| 至少 300 秒 | 保留恢复数据并输入 `end`。必要时延长记录，等气阻和温湿度稳定后再开下一轮。 |

`serial.txt` 保留原始串口和诊断，`trial.json` 保留板端打点、前后夹帧和备注，`measurements.csv` 保存有效测量。`complete` 表示通过时间与连续性的基本检查。每轮再用 [`demo.html`](../prototype/demo.html) 导入同目录下的 `measurements.csv` 和 `trial.json`，看基线、放样、撤样、恢复和异常。板端复位、掉线、漏标、临时换气或台架碰动时保留现有目录，记录原因。采集尚在运行可输入 `abort 原因`；恢复连接后重新预检和预热，用新 ID 重采。

## 3. 三次预跑

| 样次 | 条件 | 当轮观察 |
| --- | --- | --- |
| `pilot01` | `dry_sham`，放干净空杯 | 杯子远离时看清洁空气基线。做一遍完整动作，观察空杯和手部运动对读数的影响。 |
| `pilot02` | `orange_peel`，放新鲜橙皮 | 试定橙皮用量和摆放朝向，记录切好到放入的时间。撤样后观察气阻和湿度回落，记下恢复所需的实际时间。 |
| `pilot03` | `dry_sham`，仍用 `pilot01` 的空杯 | 等 `pilot02` 保存完成后，练习一次重连。重新打开采集并等稳定后开始，确认新会话的板端时间与打点完整，复核重连后清洁空气基线。 |

每次改 `$id` 和 `$label`，其余沿用开台变量。`--day-id` 使用实际采集日期。

```powershell
$id = 'pilot01'
$label = 'dry_sham'
python prototype/capture.py capture --port $port --trial-id $id --day-id $day --block-id $id --label $label --sensor-id $sensor --fixture-id $fixture --firmware-id $firmware --sessions data/pilot_sessions --live
python ml/review_sessions.py --sessions data/pilot_sessions --output-dir data/processed/pilot_review
```

3 次都有完整日志与可回放的四个动作才转正式采集。用回放和 `trial_review.csv` 一起核对 50–90 秒气阻趋势、温湿度和各次恢复。把实际装置、预热与恢复判断写在现场记录里。条件明显不稳时先解决原因，再用新编号补足预跑。每次复位后的稳定性按实际读数判断。

## 4. 正式采集及湿度对照

**10 对橙皮／干空白。** 按 [已排好的 10 对顺序](paired_collection_plan.csv)做。表内两种先后各 5 组，计划分四天完成。每组两轮共用实际 `day_id` 和 `block_id`，各用自己的 `trial_id`。两轮之间让传感器恢复。每次用新鲜橙皮，按预跑确定的用量（称量或面积）和朝向放置。干空白复现放杯与移杯动作。保持几何和通风条件。

```powershell
$row = Import-Csv docs/paired_collection_plan.csv | Where-Object trial_id -eq 'b01_orange_01'
python prototype/capture.py capture --port $port --trial-id $row.trial_id --label $row.label --day-id $day --block-id $row.block_id --sensor-id $sensor --fixture-id $fixture --firmware-id $firmware
```

每次换成表内下一轮 `trial_id`；日期调整时记录实际日，并在同日完成组内两轮。失败记录保留。补采使用新 `trial_id`，例如 `b01_orange_02`。若需跨日或必须改变整组条件，按原组内顺序重做，换新 `block_id`，在记录中对应原组。审查时每个入选组只选一轮橙皮和一轮干空白。

**随后做 3–5 轮纯湿度。** 先用 [质检工具](../ml/review_sessions.py)提取配对橙皮的基线相对湿度、暴露峰值相对基线的变化（单位为百分点），以及放样后每 15 秒段的平均变化。结合回放看峰值出现时间和温度走势。

```powershell
python ml/review_sessions.py --sessions data/sessions --output-dir data/processed/paired_review
```

以配对橙皮实测湿度变化的低、中、高区间指导 `hum01` 至 `hum03` 三轮，`hum04`、`hum05` 用于补覆盖缺口或复查异常。可试用同规格杯装室温清水，通过调整水面暴露面积形成不同量级。沿用台架、位置和放样动作，让液面与传感器开孔保持间距。用标签 `humidity_only`，每轮用独立 `trial_id` 和 `block_id`，输出到 `data/sessions`。最后以实测曲线核对湿度覆盖，记录未覆盖的区间及当时温度。[规程 013](../experiments/013_orange_control_protocol.md)

```powershell
python ml/review_sessions.py --sessions data/sessions --output-dir data/processed/development_review
```

把现场记录、`trial_review.csv` 和 `humidity_coverage.json` 交给 Codex。根据运行状态、基线和现场备注，在 `review_decisions_template.csv` 的副本填写 `include`／`exclude` 与原因。成对记录同时核对，原始会话保留供追溯。将已填写的副本保存为 `data/processed/development_decisions.csv`，再生成审核通过的训练清单。

```powershell
python ml/review_sessions.py --sessions data/sessions --output-dir data/processed/approved_development --decisions data/processed/development_decisions.csv
python ml/train_baseline.py data/processed/approved_development/training_manifest.csv --classes orange_peel dry_sham --output-dir ml/results
```

至少确认 10 个合格配对来自 4 个采集日，再用最后一条命令训练正式开发模型。检查 `summary.json` 的配对计数和逐日分布，以及 `humidity_coverage.json` 中未覆盖的湿度区间。湿度范围重叠只表示多轮的范围覆盖，实际比较继续看回放中的湿度时序和温度。

## 5. 盲测采集与交接

训练完成后，用 [盲测工具](../ml/blind_validation.py)冻结模型和拒识规则，记下输出的 `policy_sha256`。

```powershell
python ml/blind_validation.py freeze ml/results/model.joblib ml/frozen
```

操作者在至少两个开发集未用过的日期，采至少 3 个完整新配对。每对的两轮用同一实际日和唯一组 ID。随机决定每对先后，采用 `blind01_a`、`blind01_b` 等中性编号。真实条件仍通过 `--label` 录入，会话放入 `--sessions data/blind_sessions`，可另采湿度挑战。现场记录留在操作者侧，含试验名称的原图和原日志在预测锁定后交给复核方。

采完生成操作者清单，按盲测前冻结的规则核对基线和现场异常。若有标记完整但因现场异常需排除的记录，保存原始会话，并在同目录的清单副本筛出审核合格记录。补齐受影响的配对后才交给预测侧。准备盲包时传入审核过的清单文件名。

```powershell
python prototype/capture.py manifest --sessions data/blind_sessions --output data/processed/blind_operator_manifest.csv
python ml/blind_validation.py prepare data/processed/blind_operator_manifest.csv ml/blind_packet data/processed/blind_truth.csv
```

预测侧只收到 `ml/blind_packet`、冻结的模型目录和冻结时留存的策略摘要。程序给每个样次和对照组分配中性别名。操作者保管 `blind_truth.csv`（含 `trial_id,label,source_trial_id`）。用冻结时记录的摘要校验策略，预测完成后将预测文件摘要独立留存，再解盲。同一人操作时，照这个顺序锁定预测再打开真值清单。

```powershell
$PolicySha256 = '这里粘贴冻结时留存的策略摘要'
python ml/blind_validation.py predict ml/frozen ml/blind_packet/manifest.csv ml/blind_predictions.json --policy-sha256 $PolicySha256
$PredictionSha256 = '这里粘贴解盲前留存的 64 个十六进制字符'
python ml/blind_validation.py reveal ml/frozen ml/blind_predictions.json data/processed/blind_truth.csv ml/blind_evaluation.json --predictions-sha256 $PredictionSha256
```

## 先交回的资料

- **第一次上台架后**交回 `data/bench_notes/<日期>` 的预检与现场记录、带尺寸的顶视／侧视图片或草图，以及三个预跑会话目录。遇到问题，连同中断轮和重复编号关系交回。
- **正式采集后**交回 `data/sessions` 与相应的现场记录、复核决定和湿度覆盖报告。把供电、换气、距离、样品量和意外动作写在实测发生的当轮。
- **盲测时**先交盲包和冻结模型。预测文件与摘要留存后，再交真值与原始盲测会话供复核。
