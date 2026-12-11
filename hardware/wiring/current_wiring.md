# ESP32-S3 and BME688 I²C Wiring

```text
BME688                    ESP32-S3
------                    --------
VIN    -----------------> 3V3
GND    -----------------> GND
SDI    -----------------> GPIO 8
SCK    -----------------> GPIO 9
```

Leave `3Vo`, `SDO`, and `CS` unconnected on this breakout board. Other breakout boards may use different pin labels or pull-up configurations. Follow the pin documentation for your module. [Bosch BME688 datasheet](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme688-ds000.pdf)

The original setup returned an address of `0x77`. If replacing the board and a scan after powering up returns `0x76`, check the address configuration and update `kBmeAddress` in the logger to match. The logger currently defaults to `0x77`. [I²C scanner sketch](../../firmware/i2c_scanner/i2c_scanner.ino)
