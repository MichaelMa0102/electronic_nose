# 现有 ESP32-S3 与 BME688 I²C 接线

```text
BME688                    ESP32-S3
------                    --------
VIN    -----------------> 3V3
GND    -----------------> GND
SDI    -----------------> GPIO 8
SCK    -----------------> GPIO 9
```

现有转接板的 `3Vo`、`SDO`、`CS` 留空。另一款转接板可能使用不同丝印或上拉配置，按该模块引脚资料接线。 [Bosch BME688 数据手册](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme688-ds000.pdf)

原有台架扫描到的地址为 `0x77`。上电扫描后，如果换板读到 `0x76`，核对地址配置，再同步修改 logger 中的 `kBmeAddress`。目前采集默认使用 `0x77`。 [I²C 扫描草图](../../firmware/i2c_scanner/i2c_scanner.ino)
