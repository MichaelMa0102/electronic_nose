# Early SVD experiments with electronic nose data

These July 2026 experiments used public sensor recordings to ask what a low-dimensional representation preserves. The experiments estimate gas concentrations and examine sensor responses under different calibration conditions.

## Saarland calibration study

The feature analysis used seven SGP40 devices. It summarized repeated stable cycles for each unique gas mixture (UGM), then examined principal components within each device's pooled 2023 and 2024 calibration features. The first saved feature report preceded the raw-curve rank sweep.

- Across the seven devices, PC1 explained a median of **65.6%** of feature variance. Its median association with calibration year was **R² = 0.869**, compared with **R² = 0.025** for its strongest shared-gas association. The PC1 audit was descriptive and used both years. Changes in the gas mixtures and humidity range also offer possible explanations for the observed shift.
- Training on 2023 and scoring on 2024 gave mean normalized RMSE of **119.64%** for raw-feature ridge regression and **121.35%** for ridge regression after selected-rank SVD. The alignment methods in the archived analysis estimated corrections from the entire unlabeled 2024 batch, including the inputs later scored. Those methods describe batch adaptation.
- A separate within-2023 experiment fitted PCA/SVD only on the training mixtures in each fold. A rank-8 reconstruction of the response curves retained **99.82%** of input variance. Mean held-out concentration nRMSE was **14.95%**, compared with **8.57%** from unreconstructed curves. The discarded rank-8 residual alone reached **26.00%**, compared with **29.14%** from the training-mean baseline. Low-variance directions contained concentration information in this experiment.

[Component audit](output/tables/component_audit.csv) · [Cross-year metrics](output/tables/cross_year_metrics.csv) · [Rank sweep](output/tables/raw_curve_method_summary.csv) · [Variance retained](output/tables/raw_curve_repeatability.csv)

![Component variance and associations with calibration year and gas concentrations](output/figures/01_component_audit.png)

![Within-2023 raw-curve rank sweep and residual performance](output/figures/06_raw_curve_svd_stage1.png)

### Reproduce the Saarland analysis

Download the two calibration files from the [Saarland Zenodo record](https://zenodo.org/records/15423482) and place them in this directory's local data folder.

| File | Location | Published MD5 |
| --- | --- | --- |
| First calibration | `data/raw/Zenodo_First_Calibration.mat` | `0205135ec71cf52c9b33fe1215d61cd5` |
| Second calibration | `data/raw/Zenodo_Second_Calibration.mat` | `e0b15cfb6d3fffdefd3ac76ebdec379a` |

From this directory:

```sh
python -m pip install -r requirements.txt
python run_study.py
python raw_curve_svd_study.py
python -m pip install pytest
python -m pytest -q
```

The committed figures and tables come from the July archive. A fresh run writes to the same output directories.

## UCI Jacobian exploration

A [separate Colab notebook](jacobian_exploration.ipynb) used Jordi Fonollosa's ethylene–CO data from a 16-channel metal-oxide sensor array. It held out whole concentration segments chronologically and estimated a local sensitivity matrix from a fitted forward model. In the archived run, the smallest singular value had a Spearman correlation of **−0.441** with the inverse model's standardized concentration error. This was an exploratory association within a time series. The forward model treated the response as static, and nearby test observations may be dependent. The public notebook preserves the computation with the execution outputs and Colab session metadata cleared.

## Data sources

- Dennis Arendes, Johannes Felix Amann, Andreas Schütze, and Christian Bur. (2025). [Lab Calibrations of MOS Gas Sensors: Dataset to Investigate Drift Compensation](https://doi.org/10.5281/zenodo.15423482). Zenodo. CC BY 4.0.
- Jordi Fonollosa. (2015). [Gas sensor array under dynamic gas mixtures](https://doi.org/10.24432/C5WP4C). UCI Machine Learning Repository. CC BY 4.0.
- Julian Schauer et al. (2026). [Interpretable Calibration Transfer and Drift Compensation for MOS Gas Sensors in Complex Gas Mixtures](https://doi.org/10.3390/s26144595). Sensors. The one-second mean-and-slope feature design followed this study.

The data hosts provide the original downloads. The files here include original analysis code and derived aggregate results.
