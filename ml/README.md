# 电子鼻建模

当前有 10 次橙皮实测。已生成逐轮特征、历史参照参数与留一轮分数。监督分类等干空白和湿度对照采齐后运行。

## 重算历史实测

在 `research` 目录运行。

```powershell
python -m pip install -r ml/requirements.txt
python ml/historical_baseline.py
```

查看 [中文实测报告](reports/orange_baseline.md)、[逐轮特征和留一分数](reports/orange_trial_features.csv)、[参照参数](reports/orange_reference.json)和[图表](reports/orange_consistency.png)。历史参照用于识别值得复查的橙皮响应，每轮都只用其余九轮拟合。全量拟合的 JSON 用于保存当前参照版本，决策阈值等待对照数据校准。

## 比较台架新试验与历史橙皮响应

用[串口采集工具](../prototype/README.md)完整记录一轮后，在 `research` 下传入包含 `measurements.csv` 和 `trial.json` 的会话目录。

```powershell
python ml/historical_baseline.py score data/sessions/b01_orange_01
```

程序用动作标记定位稳定基线、完整暴露和放样后最初 45 秒，并检查原始板端时间、标记夹点、样本数和窗口覆盖。计算全暴露的最大气阻降幅及放样后最初 45 秒的平均降幅，以两项特征距历史中位数的均方根给出四分位距单位的 `distance_iqr_units`。分数越大，响应幅度越偏离这 10 轮实测参照。输出同时保留气阻最低点的同步湿度变化、窗口和输入文件指纹，便于复查。

新试验使用全 10 轮拟合的参照。历史报告中的留一分数每次以其余 9 轮拟合，适合看量级和复查顺序。台架几何、传感器个体、暴露时长及湿度均可能改变分数。输出限于响应距离与测量诊断，分类和阈值需另行用对照数据验证。复算采用指定版本时，传入 `--reference 路径` 并保留原 JSON。

## 采集真实对照并训练

干空白沿用[对照实验协议](../experiments/013_orange_control_protocol.md)中的同一操作、距离和时序。单独采纯湿度对照，尽量覆盖橙皮试验中实际观测到的湿度变化范围。

训练清单一行对应一轮完整实验。条件用 `orange_peel`、`dry_sham` 或 `humidity_only`，根据实际放入物判定。相同采集日的所有文件使用同一个 `day_id`，由日期区分不同采集日。每个对照块使用全局唯一 `block_id`，同一块的各条件保留相同的 `day_id` 和 `block_id`。

| 清单字段 | 取值 |
| --- | --- |
| `trial_id,path,label,day_id,block_id` | 唯一轮次 ID、相对清单的观测 CSV 路径、实际条件、采集日、对照块 |
| `exposure_start_ms,recovery_start_ms` | 实际摆放与移除动作使用的板端时间戳 |
| `baseline_start_ms,baseline_end_ms,end_ms` | 可选。默认分别取摆放前 50 秒、摆放前 10 秒和最后一个观测时刻。按实验协议设为开始后 50 秒和 90 秒，并保留实际记录结束时间 |
| `source,status` | 串口工具自动生成 `serial,complete`。手工导入使用真实实验数据与已核对的时间戳 |

观测 CSV 包含 `elapsed_ms,temp_c,humidity_pct,pressure_hpa,gas_ohm`。程序检查时间单调递增、数据有效、观测覆盖和清单去重。特征窗口为选定的稳定基线、放入后前 60 秒、移除后前 60 秒。每个特征窗口内相邻读数及边界到最近读数的间隔最多 6 秒。

```powershell
# 完成开发集质检后拟合橙皮与干空白
python ml/train_baseline.py data/processed/approved_development/training_manifest.csv --classes orange_peel dry_sham --output-dir ml/results

# 三类采齐后用固定日期做留出比较。日期换成实际使用的采集日
python ml/train_baseline.py data/processed/trial_manifest.csv --holdout-day 2026-12-28 --output-dir ml/results_three
```

每个条件至少有 3 个训练日，预留日另计。每轮输出一行特征。交叉验证每次留出整个采集日，缩放和逻辑回归在训练折内拟合。报告同时包含气阻、温湿度、气阻加温湿度、训练多数类的对比，以便识别环境混杂，最终保存的逻辑回归使用气阻特征。气阻随湿度变化的可能性仍需湿度对照评估。

已经具备真值的历史日期可用 `--holdout-day` 做探索性分组比较。正式现场验收使用下方冻结流程，在揭盲前保存预测并保留预测摘要。

默认按最高模型分数输出条件。如开发数据支持冻结拒识门槛，可在训练时指定 `--min-score`（0 至 1）。该门槛随气阻模型保存，分数低于门槛时预测为 `uncertain`。评估单列拒识并保留在真实类别的分母中。盲测前冻结门槛，解盲后重跑评估时复用同一值。

## 冻结模型、批量盲测和揭盲

现场验收评估橙皮与干空白二分类。先只用开发清单训练 `--classes orange_peel dry_sham`，选定判定方式，准备两个角色。**验收采样者保管标签和原始会话，预测者只收到去标签数据包。** 两端使用同一版本的项目文件与 Python 数值依赖。

**1. 冻结策略与发布指纹。** 在接收盲测真值前运行。目录需要是一个新路径。将输出的 `policy_sha256` 和 `model_sha256` 原样记录在验收单或发送给负责封存的人。

```powershell
python ml/blind_validation.py freeze ml/results/model.joblib ml/frozen
```

**2. 采样者导出去标签数据包。** 用现有采集工具把盲测保存在单独目录。确认本批完成实际质检，排除失败文件并保留失败原因。用不同于开发集的日期，默认至少 2 个日期、3 个匹配配对。

```powershell
python prototype/capture.py manifest --sessions data/blind_sessions --output data/processed/blind_operator_manifest.csv
python ml/blind_validation.py prepare data/processed/blind_operator_manifest.csv ml/blind_packet data/processed/blind_truth.csv
```

交给预测者的只有 `ml/blind_packet`。工具替换可见的样次和区组编号，打乱清单顺序，移交五列测量 CSV、日期和事件时间。采样者单独保管 `blind_truth.csv` 的原始样次映射与真值。若已有经审核的盲测清单，可直接传给 `prepare`。有原始数据哈希的清单会检查文件内容与质检时相符。

**3. 预测者批量运行冻结模型并交回指纹。** 复制预先记录的策略 SHA-256 到变量，再运行。输出的 `predictions_sha256` 在交付真值前单独记录。

```powershell
$PolicySha256 = '粘贴冻结时记录的 64 位 SHA-256'
python ml/blind_validation.py predict ml/frozen ml/blind_packet/manifest.csv ml/blind_predictions.json --policy-sha256 $PolicySha256
```

**4. 揭盲者用已封存的预测直接计分。** 使用前一步记录的 SHA-256，命令核对摘要后才读取完整真值表。

```powershell
$PredictionSha256 = '粘贴揭盲前记录的 64 位 SHA-256'
python ml/blind_validation.py reveal ml/frozen ml/blind_predictions.json data/processed/blind_truth.csv ml/blind_evaluation.json --predictions-sha256 $PredictionSha256
```

报告核对开发日期隔离、样次内容去重和真值一一匹配，按全盲测组计算已知两类的混淆矩阵、各类正确数与总数。默认在至少 3 个完整配对、至少 2 个新采集日且每个已知类区组匹配的前提下，平衡准确率达到 80% 为通过。恰好 3 对时至少需要 5/6 正确，已知类拒识算错误。湿度对照给出橙皮误判数、总数、拒识数及实测湿度升幅范围。采样者需通过实际记录保证类别、日期和原始数据归属。文件指纹用于核验封存文件；把记录留在结果文件之外，才能在揭盲后独立复核。

四类扩展准备好实际标注数据后，可追加如下模型。默认三条件流程和正式二分类验收指令继续使用各自约定的条件。

```powershell
python ml/train_baseline.py data/processed/trial_manifest_four.csv --classes orange_peel dry_sham coffee peppermint --output-dir ml/results_four
```

## 结果与单次推断

| 文件 | 内容 |
| --- | --- |
| `trial_features.csv` | 每轮特征和所属分组 |
| `paired_orange_vs_dry.csv` | 每个一对一匹配区组的橙皮减干空白特征差值 |
| `held_out_predictions.csv` | 每轮留出预测，含各对比方法和分割方式 |
| `evaluation.json` | 配对差值摘要、平衡准确率、宏 F1、混淆矩阵、逐类指标与固定留出结果 |
| `model.joblib` | 使用气阻特征的模型、特征版本与训练日期 |

单轮输入使用标记对应的板端毫秒数，下方数值对应一轮按计划完成的示例。使用本工程生成的可信模型文件。

```powershell
python ml/predict_trial.py ml/results/model.joblib data/sessions/b01_orange_01/measurements.csv --baseline-start-ms 50000 --baseline-end-ms 90000 --exposure-start-ms 100000 --recovery-start-ms 200000 --end-ms 300000
```

输出条件预测、模型分数和该轮特征。分数未经概率校准，测试范围由实际采集条件决定。

分组验证的实现参考 [scikit-learn LeaveOneGroupOut](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.LeaveOneGroupOut.html)，指标定义参考 [scikit-learn 指标说明](https://scikit-learn.org/stable/modules/model_evaluation.html)。
