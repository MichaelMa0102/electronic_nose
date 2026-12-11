# Ten recorded orange-peel trials: response and reference model

Results were recalculated from 10 original CSV files. Gas resistance fell in 10 of 10 trials during exposure. Drops ranged from 47.9% to 94.5%, with a median of 65.6% and a mean of 68.3%. The largest coefficient of variation in a historical baseline window was 0.748%.

Peak relative humidity during exposure rose by 2.1 to 30.7 percentage points. Relative humidity at the sample with minimum gas resistance changed by 0.8 to 17.2 percentage points.

## Leave-one-trial-out historical reference

Two features describe each trial: the largest gas-resistance drop across the full exposure window and the mean drop in the first 45 seconds after exposure begins. For each feature, the other nine trials provide a median and interquartile range. The score is the root-mean-square distance of the held-out trial's two features from those medians, after scaling each distance by its interquartile range. A higher score indicates that the gas-resistance response differs more from the historical reference.

Leave-one-trial-out scores ranged from 0.08 to 2.46. orange_003 had the highest score. The score helps prioritize historical waveforms for review. The current sample covers orange peel only. Classification, false-positive rates for unknown odors, and decision thresholds require control experiments. Formal evaluation needs actual sample-placement and removal markers and dry-sham and humidity controls collected across multiple days.

| Trial | Largest gas-resistance drop | Humidity change at minimum gas resistance | Held-out score |
| --- | ---: | ---: | ---: |
| orange_001 | 51.3% | +1.6 pp | 0.56 |
| orange_002 | 61.1% | +3.7 pp | 0.20 |
| orange_003 | 94.5% | +0.8 pp | 2.46 |
| orange_004 | 64.8% | +7.6 pp | 0.08 |
| orange_005 | 73.8% | +0.8 pp | 1.16 |
| orange_006 | 82.9% | +2.3 pp | 1.06 |
| orange_007 | 66.4% | +4.8 pp | 0.45 |
| orange_008 | 60.2% | +17.2 pp | 0.64 |
| orange_009 | 47.9% | +9.0 pp | 0.73 |
| orange_010 | 80.4% | +2.0 pp | 1.69 |

Sample placement in orange_002 is uncertain by about 9 seconds, and the historical baseline in orange_003 spans just 23 seconds. The air conditioner was turned off at the start of orange_006, and humidity changed substantially during orange_008. The per-trial CSV lists time windows, humidity timing differences, and experiment notes.

![Recorded trial responses and held-out reference scores](orange_consistency.png)
