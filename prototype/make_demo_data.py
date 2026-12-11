"""Package real orange trials for the offline browser prototype."""

import json
from pathlib import Path
import runpy

import pandas as pd


PROTOTYPE = Path(__file__).resolve().parent
ANALYSIS = PROTOTYPE.parent / "electronic_nose_10_trials_github_update" / "ml" / "analyze_orange_trials.py"


def main():
    archive = runpy.run_path(str(ANALYSIS))
    trials = []
    for name, config in archive["CONFIG"].items():
        nested = archive["RAW"] / f"{name}.csv"
        source = nested if nested.exists() else archive["REPOSITORY_RAW"] / f"{name}.csv"
        frame = pd.read_csv(source)
        summary = archive["summarize"](name, frame, config)
        if not (frame["elapsed_ms"].diff().dropna() > 0).all():
            raise ValueError(f"Board timestamps do not increase in {source}")
        samples = [
            [int(clock), float(gas), float(humidity), float(temperature)]
            for clock, gas, humidity, temperature in frame[["elapsed_ms", "gas_ohm", "humidity_pct", "temp_c"]]
            .itertuples(index=False, name=None)
        ]
        trials.append({
            "id": name,
            "baseline": [int(summary["baseline_window_start_ms"]), int(summary["baseline_window_end_ms"])],
            "exposure": list(config["exposure"]),
            "gasDrop": float(summary["gas_drop_pct"]),
            "peakHumidity": float(summary["humidity_increase_pp"]),
            "humidityAtMinimum": float(summary["humidity_at_min_gas_increase_pp"]),
            "samples": samples,
        })
    destination = PROTOTYPE / "demo-data.js"
    destination.write_text("window.ORANGE_TRIALS = " + json.dumps(trials, separators=(",", ":"), allow_nan=False) + ";\n", encoding="utf-8")
    print(f"Packaged {len(trials)} recorded trials with {sum(len(trial['samples']) for trial in trials)} readings")


if __name__ == "__main__":
    main()
