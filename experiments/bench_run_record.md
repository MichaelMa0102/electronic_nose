# Bench Record Template

Copy this template for each collection day. Record measured values and observations. The capture tool stores board timestamps, readings bracketing each event, and phase windows in `trial.json`. This sheet records physical actions and conditions.

## Daily setup

| Item | Measurement or notes |
| --- | --- |
| Date (`YYYY-MM-DD`) and operator |  |
| Room, bench, doors and windows, fan or air conditioning, and possible background odors |  |
| Fixture ID (`fixture_id`), sensor ID (`sensor_id`), and uploaded firmware version (`firmware_id`) |  |
| Serial port, changes after connecting USB, and path to the preflight JSON |  |
| Horizontal distance from sensor aperture to cup center (mm) and height difference from aperture to the sample surface (mm) |  |
| Sensor aperture and sample orientation, and cup dimensions and material |  |
| Paths to top and side photos or a dimensioned sketch |  |
| Startup or reset time, warm-up duration, and observed stability |  |
| Criteria for starting and recovery, and whether they carry over from the previous session |  |

## Trial log

Add rows in collection order. For a dry sham, record “empty cup” in the amount and preparation-time field. For a humidity control, record the water source, temperature, and exposed surface area. Log unexpected changes during the trial and copy the status and any issues from the capture log afterward.

| Trial ID, block ID, and order within block | Actual condition and container | Amount (g or cm²) and time from preparation to placement | Actual warm-up and air exchange time | Actions and anomalies such as missing markers, movement, resets, or airflow changes | End status and replacement trial ID |
| --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  |

## Air baseline, recovery, and humidity review

| Trial ID | Baseline median gas resistance and trend | Baseline relative humidity and temperature | Gas resistance, humidity, and temperature recovery after removal | Start the next trial? Why? |
| --- | --- | --- | --- | --- |
|  |  |  |  |  |

## Humidity control notes

| Trial ID | Target range | Baseline relative humidity (%) | Peak minus baseline (percentage points) | Change from baseline at the gas-resistance minimum (percentage points) | Placement to peak humidity (seconds) | Temperature change (°C), overlap, and coverage gaps |
| --- | --- | --- | --- | --- | --- | --- |
| `hum01` | Lower end of the measured orange-peel humidity changes |  |  |  |  |  |
| `hum02` | Middle of the measured orange-peel humidity changes |  |  |  |  |  |
| `hum03` | Upper end of the measured orange-peel humidity changes |  |  |  |  |  |
| `hum04` / `hum05` | Optional, record the range to cover |  |  |  |  |  |

The operator keeps this record on the collection side. During blind validation, give the prediction side the packet with labels removed. Share the bench record and true labels together after preserving the predictions.
