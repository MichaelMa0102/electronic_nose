# Electronic Nose Hardware Prototype V2

This open bench setup uses an ESP32-S3 to read the BME688. The sensor breadboard sits on the left side of the base, the round cup sits in the sample holder on the right, and the ESP32-S3 sits in the rear tray. The sample holder can move between fixed distances. Keep the same setting throughout each paired trial and record the measured position.

![Assembly render with a mini breadboard](assembly.png)

## Choosing a Breadboard

| Breadboard | Suggested base |
| --- | --- |
| Mini, approximately 46 × 35 mm | Start with the mini base for a four-wire connection and short reading sessions. |
| Half-size, approximately 55 × 83 mm | Start with the half-size base, with the breadboard's long edge pointing toward the rear of the bench. |
| Full-size, approximately 55 × 165 mm | Start with the full-size base. The long edge points toward the rear and the short edge runs in the direction from the sensor to the sample cup. |

The model uses example dimensions. Measure the breadboard's overall dimensions, the BME688 opening relative to the board edges, and the outer diameter where the sample cup seats in the locating ring. The ESP32-S3 tray uses cable ties for retention. Place the board on the tray to check clearance for the USB connector and cable bend. Route the wires out of the electronics area and keep the sensor opening and sample area unobstructed.

## Printing and Assembly

[Download all print files](print_files.zip), including the OpenSCAD source, the tool for exporting to measured dimensions, and all preset STLs.

| Part | Quantity to print | Details |
| --- | ---: | --- |
| [Mini base](base.stl), [half-size base](base_half_breadboard.stl), or [full-size base](base_large_breadboard.stl) | 1 | The respective footprints are approximately 171.7 × 134.8, 176.2 × 134.8, and 176.2 × 198.2 mm. Choose one based on the usable print area and the measured breadboard dimensions. |
| [Sample holder](sample_carrier.stl) | 1 | The default cup base has a 40 mm outer diameter. The locating ring has a nominal inner diameter of 40.6 mm. |
| [ESP32 tray](controller_tray.stl) | 1 | 76 × 44 mm. Place the flat side of the exported part against the print bed. Flip it over for assembly and insert the locating feet into the base. |
| [Locating pins](position_pin.stl) | 2 | Insert the pins from above through the two tabs on the sample holder and into the paired holes in the base. Print in the exported orientation and test the pin fit first. |

1. Slide the breadboard in from the left, seat it against the right stop, and position the BME688 so the opening aligns as closely as possible with the center of the sample cup. X runs from the sensor toward the cup. Y runs from the labeled side of the base toward the rear. Measure `chip_x_mm` and `chip_y_mm` from the front-left corner of the installed breadboard to the sensor opening.
2. Place the ESP32-S3 on the tray and secure it with insulating cable ties through the slots. Leave room at the open end of the tray to insert and remove the connector. Route wires along the outside edge of the bench. The slots on the left of the base can provide strain relief.
3. Choose the **65, 80, 95, or 110 mm** setting. Center the sample holder and insert both pins into the holes for that setting. Each marking denotes the nominal horizontal distance between the sensor opening and the cup center. Start a pilot at 80 mm, confirm the actual distance and repeatability of placement, then fix the setting. Also record the measured horizontal distance and height difference from the opening to the sample.

Adjust `breadboard_x_mm`, `breadboard_y_mm`, `chip_x_mm`, `chip_y_mm`, and `cup_diameter_mm` in the [OpenSCAD source](bench_prototype.scad). The mini default is X46/Y35, with the opening at X23/Y17.5 from the front-left corner. The full-size example is X55/Y165, with the opening at X27.5/Y20. Start the half-size example at X55/Y83 and measure the opening after fitting the board. Re-export the base when changing breadboard dimensions or distance settings. Re-export the base and holder when changing cup diameter, and the base and tray when changing tray length or width. Select `part` in the OpenSCAD Customizer, press F6, and export the selected part. [Full-size preview](assembly_large_breadboard.png) · [Mini breadboard top view](top_view.png)

## Checking and Exporting Measured Fits

1. Orient the breadboard using the [top view](top_view.png). X points toward the sample cup and Y points toward the rear of the bench. Measure the outside X/Y dimensions of the breadboard. After fitting the BME688, measure from the front-left corner to the center of the opening in its metal cap.
2. Measure the cup's outer diameter at the height where it seats in the ring. Measure the ESP32-S3 board in X/Y while accounting for its cable ties, and confirm enough room remains at the end of the tray for the USB cable to turn.
3. Check the usable print dimensions in the slicer. Deduct space from the entered print area if a skirt is required or bed clips must be avoided. The export tool allows parts to rotate 90° on the print bed.
4. When the print is ready, seat the breadboard against its right and front stops, then trial-fit the tray, cup, and both pins. Confirm that the cup can be lifted in and out, the pins seat easily, and the USB connector can be plugged and unplugged. Measure the actual center spacing and height difference.

From the project root, run the [export tool](export_measured_fit.py) with Python 3.10 or later. It requires an OpenSCAD executable. If the tool cannot find it, pass its path with `--openscad`. Use `openscad.com` on Windows. [OpenSCAD command-line documentation](https://files.openscad.org/documentation/manual/Using_OpenSCAD_in_a_command_line_environment.html)

Check the usable print area first with the mini example. Use `--preset half` or `--preset full` for the other two presets.

```powershell
python hardware/prototype_v2/export_measured_fit.py --preset small --printer-x-mm 180 --printer-y-mm 150 --check-only
```

Replace the five example measurements below with your own. Point `--output-dir` to a new directory. On success, the tool generates four STL parts and `measured_fit.json`. It first checks whether the closest setting would hit the breadboard, whether the settings are sufficiently spaced, and whether the tray dimensions fit. It then checks the STL footprints against the print dimensions. To set custom distances, pass integer millimeter values from closest to farthest with `--station-distances-mm`.

```powershell
python hardware/prototype_v2/export_measured_fit.py `
  --breadboard-x-mm 56.4 --breadboard-y-mm 86.2 `
  --chip-x-mm 27.8 --chip-y-mm 21.4 --cup-diameter-mm 42.1 `
  --printer-x-mm 200 --printer-y-mm 165 --output-dir ./measured-v2
```

If the ESP32-S3 has been measured, add `--controller-x-mm` and `--controller-y-mm`, and use `--tray-x-mm` and `--tray-y-mm` to adjust clearance. Keep `measured_fit.json` with the print batch. Record the fixture version and measured center spacing at the first capture.

## Wiring and First Power-up

![Logical wiring between the host computer, ESP32-S3, and BME688](wiring.png)

This version uses a BME688 breakout, an ESP32-S3-N16R8, one breadboard, four jumper wires, and one USB data cable. The mechanical assembly also uses printed parts, matching sample cups, and insulating cable ties. For an initial desktop setup, use a ruler and blocks to reproduce the same layout before printing.

1. With power disconnected, install the BME688. Follow the labels printed on this breakout board and connect `VIN → 3V3`, `GND → GND`, `SDI → GPIO 8`, and `SCK → GPIO 9`. If the breadboard is connected to another power source, disconnect it first. Check each wire and confirm that power and ground are on separate connected rows. [Wiring diagram](../wiring/current_wiring.md)
2. Connect the board to the computer via its USB data cable and compare the ports before and after plugging it in. On the first connection, run an I²C scan to confirm the address. The current module has responded at `0x77`. Then upload `bme688_logger`. Use the Arduino IDE settings for either the onboard USB-to-serial interface or the native USB port, depending on the connector in use. [Firmware upload instructions](../../firmware/README.md) · [Espressif USB CDC guide](https://docs.espressif.com/projects/arduino-esp32/en/latest/tutorials/cdc_dfu_flash.html)
3. Close the Arduino Serial Monitor. From the project root, run the commands below, replacing `COMx` with the serial port that appeared when the board was plugged in. The probe captures a short sequence and emits JSON for troubleshooting. Opening the port can reset some boards. After probing, let the baseline settle before starting a formal capture. [pySerial serial control-line notes](https://pyserial.readthedocs.io/en/latest/pyserial_api.html#serial.Serial.open)

```powershell
python -m pip install -r prototype/requirements.txt
python prototype/capture.py ports
python prototype/capture.py probe --port COMx --seconds 15
```

When `status` is `ok`, the probe received at least three valid readings and the board clock advanced. For `review`, check `issues`, `board_messages`, and the most recent readings first. After the probe passes, record a five-minute unloaded trial and import it into the prototype's playback interface to check event markers and stability. You can use `pilot01` as the trial ID. Set `--fixture-id` to the fixture version and record the distance setting, measured distance, and cup in `note`. [Capture instructions](../../prototype/README.md) · [Orange-peel and blank control protocol](../../experiments/013_orange_control_protocol.md)

## Gas-Resistance Response Modeling

The [historical reference report](../../ml/reports/orange_baseline.md) uses ten recorded orange-peel trials. Features from a new bench trial can be compared with this historical reference. The current score measures how closely its gas-resistance change resembles the historical orange-peel response. To evaluate whether the setup can distinguish orange peel from a dry blank, record paired trials and humidity controls, then run [grouped training and validation across days](../../ml/README.md).

```powershell
python -m pip install -r ml/requirements.txt
python ml/historical_baseline.py score data/pilot_sessions/pilot01
```

Replace the example path with the directory for one completed trial. The scorer reads `measurements.csv` and `trial.json` from that same trial and outputs comparable gas-resistance features and the distance from the reference.
