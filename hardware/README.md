# Electronic Nose Hardware Prototype

The bench setup uses an ESP32-S3-N16R8, a BME688 breakout board, a breadboard, four jumper wires, and a USB data cable. [Bill of materials](bom/bom.csv)

The [V2 adjustable-distance prototype](prototype_v2/README.md) includes bases for mini, half-size, and full-size breadboards, a sample cup holder, an ESP32-S3 tray, and a serial preflight procedure.

1. Connect power, ground, and I²C using the labels printed on your board. [Wiring diagram](wiring/current_wiring.md)
2. Confirm the I²C address is `0x77`, then run the CSV logger and record an unloaded baseline to check the setup. [Firmware setup and checks](../firmware/README.md)
3. Keep the sensor breadboard, sample container, and wires in fixed positions for the orange-peel, dry sham, and humidity-control trials. You can start with a ruler and position marks before printing parts to measured dimensions. [Sample positioning jig](fixtures/README.md)
