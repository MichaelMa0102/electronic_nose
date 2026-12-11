# ESP32-S3 Sampling Firmware

| Sketch | Purpose |
| --- | --- |
| [`i2c_scanner`](i2c_scanner/i2c_scanner.ino) | Check the I²C bus. The current module has responded at `0x77`. |
| [`bme688_readout`](bme688_readout/bme688_readout.ino) | Manually verify temperature, relative humidity, pressure, and gas resistance after powering up. |
| [`bme688_logger`](bme688_logger/bme688_logger.ino) | Stream CSV readings for recording on the host computer. |

## Compiling and Uploading

1. Connect the ESP32-S3-N16R8 and BME688 as shown in the [wiring table](../hardware/wiring/current_wiring.md).
2. In the Arduino IDE, install Espressif's `esp32` board core and the `Adafruit BME680 Library`, along with any dependencies requested by the Library Manager. The project's local environment uses esp32 `3.3.11` and Adafruit BME680 `2.0.6`.
3. Select the board model that matches your hardware. For the N16R8 with the generic `ESP32S3 Dev Module` selected, check that `Flash Size` is `16MB` and `PSRAM` is `OPI PSRAM`. Set `USB CDC On Boot` to `Enabled` when using the ESP32-S3's native USB port. Set it to `Disabled` when using the board's USB-to-UART port. Compare the COM port list before and after plugging in the board to identify the port for the chosen connector. [Espressif USB CDC guide](https://docs.espressif.com/projects/arduino-esp32/en/latest/tutorials/cdc_dfu_flash.html) · [Espressif serial troubleshooting](https://docs.espressif.com/projects/arduino-esp32/en/latest/troubleshooting.html)
4. On the first wiring check, upload `i2c_scanner` to confirm the address, then upload `bme688_logger`. Open the Arduino Serial Monitor at `115200` to inspect its output. Close the monitor before switching to the project's capture program.

To reproduce the build with the Arduino CLI, run the following command from the `research` directory. Omit the `CDCOnBoot=cdc` option when using USB-to-UART.

```powershell
arduino-cli compile --fqbn 'esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,CDCOnBoot=cdc' firmware/bme688_logger
```

## Serial Format and Checks

```text
# START bme688_logger_v1
elapsed_ms,temp_c,humidity_pct,pressure_hpa,gas_ohm
369,25.575,60.747,1019.640,424984
```

- The example is from historical data. `elapsed_ms` is the reading time since successful board initialization. Gas resistance is in Ω. Use differences in the board timestamps to calculate observed intervals and trial duration.
- The heater runs at `320 °C / 150 ms`, with a `1000 ms` pause after each measurement. The historical configuration produced one line about every `1.37 s`. Record any changes to power, the serial connection, or library versions.
- Lines beginning with `#` carry diagnostics. If initialization fails, the firmware retries every second. If a reading is invalid, it sends only a timestamped `# WARNING`, so the time difference between successive valid rows remains accurate. The firmware uses the Adafruit interface to check for zero or stale readings. Confirm the hardware state on the bench. [Adafruit readout implementation](https://github.com/adafruit/Adafruit_BME680/blob/master/Adafruit_BME680.cpp)
- After uploading, run an unloaded reading session for at least five minutes. Verify that `elapsed_ms` increases, gas resistance is positive, and temperature, humidity, and pressure are readable. Review warnings and data gaps. In a separate connectivity check, press Reset once and confirm that the capture program detects a fresh boot and stops the active recording. For control trials, log warm-up, recovery, and placement events following [protocol 013](../experiments/013_orange_control_protocol.md).
