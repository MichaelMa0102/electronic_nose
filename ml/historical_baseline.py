"""Reproduce the single-condition reference from ten recorded orange-peel trials."""

import argparse
import importlib.util
import json
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd


matplotlib.use("Agg")
from matplotlib import pyplot as plt


ARCHIVE = Path(__file__).resolve().parents[1] / "electronic_nose_10_trials_github_update"
REPORT_DIR = Path(__file__).parent / "reports"
FEATURES = ["gas_drop_pct", "gas_mean_drop_first_45s_pct"]


def archive_analyzer():
    spec = importlib.util.spec_from_file_location("archive_analysis", ARCHIVE / "ml" / "analyze_orange_trials.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def extract_recorded_features() -> pd.DataFrame:
    analysis = archive_analyzer()
    rows = []
    for trial_id, settings in analysis.CONFIG.items():
        filename = f"{trial_id}.csv"
        archived = analysis.RAW / filename
        path = archived if archived.is_file() else analysis.REPOSITORY_RAW / filename
        samples = pd.read_csv(path)
        summary = analysis.summarize(trial_id, samples, settings)
        start = summary["exposure_start_ms"]
        early = samples[samples["elapsed_ms"].between(start, start + 45_000, inclusive="left")]
        if early.empty:
            raise ValueError(f"{trial_id}: first 45 seconds of exposure are unavailable")
        summary["gas_mean_drop_first_45s_pct"] = 100 * (1 - early["gas_ohm"].mean() / summary["baseline_gas_mean_ohm"])
        rows.append(summary)
    return pd.DataFrame.from_records(rows)


def fit_reference(train: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    data = train[FEATURES]
    center = data.median()
    spread = data.quantile(0.75) - data.quantile(0.25)
    if not np.isfinite(spread.to_numpy()).all() or spread.le(0).any():
        raise ValueError("reference needs positive interquartile ranges")
    return center, spread


def leave_one_trial_out(trials: pd.DataFrame) -> list[float]:
    scores = []
    for index, trial in trials.iterrows():
        center, spread = fit_reference(trials.drop(index))
        deviations = (trial[FEATURES].astype(float) - center) / spread
        scores.append(float(np.sqrt(deviations.pow(2).mean())))
    return scores


def save_plot(trials: pd.DataFrame, output: Path) -> None:
    fig, (response, reference) = plt.subplots(1, 2, figsize=(11, 4.4), layout="constrained")
    ids = trials["trial_id"].str[-3:]
    response.scatter(trials["humidity_at_min_gas_increase_pp"], trials["gas_drop_pct"], color="#176E67", s=42)
    for _, row in trials.iterrows():
        response.annotate(
            row["trial_id"][-3:],
            (row["humidity_at_min_gas_increase_pp"], row["gas_drop_pct"]),
            xytext=(5, -9) if row["trial_id"] == "orange_010" else (5, 5),
            textcoords="offset points",
            fontsize=8,
        )
    response.margins(x=0.12, y=0.13)
    response.set(xlabel="Humidity change at gas minimum (percentage points)", ylabel="Peak gas-resistance drop (%)")
    reference.bar(ids, trials["leave_one_trial_out_score"], color="#176E67")
    reference.set(xlabel="Orange trial", ylabel="Held-out distance (IQR units)")
    for axis in (response, reference):
        axis.grid(axis="y", alpha=0.22)
        axis.set_axisbelow(True)
    fig.suptitle("Recorded orange peel trials | Response and single-condition reference", x=0.02, ha="left", weight="bold")
    fig.savefig(output, dpi=170)
    plt.close(fig)


def write_report(trials: pd.DataFrame, output: Path) -> None:
    gas = trials["gas_drop_pct"]
    humidity = trials["humidity_increase_pp"]
    synchronous = trials["humidity_at_min_gas_increase_pp"]
    minimum = trials["leave_one_trial_out_score"].min()
    maximum = trials["leave_one_trial_out_score"].max()
    largest = trials.loc[trials["leave_one_trial_out_score"].idxmax(), "trial_id"]
    lines = [
        "# 10 次橙皮实测 · 响应与参照模型",
        "",
        f"已从 {len(trials)} 个原始 CSV 重新计算。{int(gas.gt(0).sum())}/{len(trials)} 次暴露期间气体电阻下降"
        f" {gas.min():.1f}%–{gas.max():.1f}%，中位数 {gas.median():.1f}%，均值 {gas.mean():.1f}%。"
        f"历史基线窗口内变异系数最大为 {trials['baseline_gas_cv_pct'].max():.3f}%。",
        "",
        f"暴露窗口峰值相对湿度上升 {humidity.min():.1f}–{humidity.max():.1f} 个百分点。"
        f"在气体电阻最低的同一采样点，相对湿度变化为 {synchronous.min():.1f}–{synchronous.max():.1f} 个百分点。",
        "",
        "## 留一轮历史参照",
        "",
        "每一轮取全暴露窗口的最大气体电阻降幅，以及暴露开始后 45 秒内的平均降幅。"
        "其余九轮各自计算这两项特征的中位数与四分位距。"
        "待评轮次在两项特征上的离中位数距离各除以四分位距，再取均方根。分数越高，气阻响应幅度与参照差别越大。",
        "",
        f"留一分数范围为 {minimum:.2f}–{maximum:.2f}，{largest} 得分最高。"
        "该分数用于复查历史波形，当前样本只覆盖橙皮，分类、未知气味误报率和决策阈值仍需对照实验。"
        "正式评估需使用实际摆放与移除标记，以及跨日的干空白和湿度对照。",
        "",
        "| 轮次 | 气阻最大降幅 | 气阻最低点的湿度变化 | 留一分数 |",
        "| --- | ---: | ---: | ---: |",
    ]
    for _, row in trials.iterrows():
        lines.append(
            f"| {row['trial_id']} | {row['gas_drop_pct']:.1f}% | {row['humidity_at_min_gas_increase_pp']:+.1f} pp | "
            f"{row['leave_one_trial_out_score']:.2f} |"
        )
    lines.extend([
        "",
        "orange_002 的摆放时间有约 9 秒不确定性，orange_003 的历史基线只有约 23 秒。"
        "orange_006 在开始时关闭空调，orange_008 湿度变化较大。"
        "详见逐轮 CSV 中的时间窗、湿度时差和实验备注。",
        "",
        "![实测轮次响应与留一分数](orange_consistency.png)",
        "",
    ])
    output.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=REPORT_DIR)
    args = parser.parse_args()
    trials = extract_recorded_features()
    trials["leave_one_trial_out_score"] = leave_one_trial_out(trials)
    center, spread = fit_reference(trials)
    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)
    trials.to_csv(output / "orange_trial_features.csv", index=False, float_format="%.8g")
    reference = {
        "kind": "single-condition historical consistency reference",
        "label": "orange_peel",
        "trials": trials["trial_id"].tolist(),
        "features": FEATURES,
        "median": center.to_dict(),
        "interquartile_range": spread.to_dict(),
        "score": "root-mean-square of feature distances from the median in IQR units",
        "decision_threshold": None,
    }
    (output / "orange_reference.json").write_text(json.dumps(reference, indent=2) + "\n", encoding="utf-8")
    save_plot(trials, output / "orange_consistency.png")
    write_report(trials, output / "orange_baseline.md")
    print(f"Recomputed {len(trials)} measured orange-peel trials. Reports: {output.resolve()}")


if __name__ == "__main__":
    main()
