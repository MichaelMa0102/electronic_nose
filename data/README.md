# Dataset

- `raw/`: original captured measurements; never edit manually
- `processed/`: cleaned or transformed data
- `examples/`: small example files safe to commit
- `sessions/`: regular experiment captures. The [serial prototype](../prototype/README.md) creates one folder per run and aggregates completed real sessions into `processed/trial_manifest.csv`. Store shakedown and blinded runs in separate session directories.

Suggested columns:

```text
elapsed_ms,temp_c,humidity_pct,pressure_hpa,gas_ohm,label,trial_id,phase
```

Suggested phases: `purge`, `baseline`, `exposure`, `recovery`.

## Critical ML rule

Training, validation, and test splits should happen at the **trial level**, not by randomly mixing rows from the same trial.
