# ESP32-S3 采样固件

| 草图 | 用途 |
| --- | --- |
| [`i2c_scanner`](i2c_scanner/i2c_scanner.ino) | 检查 I²C 总线，现有模块曾读到 `0x77` |
| [`bme688_readout`](bme688_readout/bme688_readout.ino) | 上电时手动确认温度、相对湿度、气压和气敏电阻 |
| [`bme688_logger`](bme688_logger/bme688_logger.ino) | 连续记录可供上位机保存的 CSV |

## 编译和上板

1. 按[接线表](../hardware/wiring/current_wiring.md)连接现有 ESP32-S3-N16R8 和 BME688。
2. Arduino IDE 安装 Espressif 的 `esp32` 板卡核心及 `Adafruit BME680 Library`，同时安装库管理器提示的依赖。当前项目的本地环境使用 esp32 `3.3.11` 和 Adafruit BME680 `2.0.6`。
3. 选开发板对应的型号。通用 `ESP32S3 Dev Module` 对 N16R8 可核对 `Flash Size` 为 `16MB`、`PSRAM` 为 `OPI PSRAM`。直连 ESP32-S3 原生 USB 口时把 `USB CDC On Boot` 设为 `Enabled`。使用板载 USB 转 UART 口时把它设为 `Disabled`。以插拔对照找到该连接器对应的 COM 口。 [Espressif USB CDC 指南](https://docs.espressif.com/projects/arduino-esp32/en/latest/tutorials/cdc_dfu_flash.html) · [Espressif 串口排查](https://docs.espressif.com/projects/arduino-esp32/en/latest/troubleshooting.html)
4. 首次接线时先烧录 `i2c_scanner` 检查地址，再烧录 `bme688_logger`。以 `115200` 打开 Arduino 串口监视器查看输出。改用项目采集程序前，先关闭串口监视器。

使用 Arduino CLI 复现编译时，从 `research` 目录运行以下命令。使用 USB 转 UART 时去掉 `CDCOnBoot=cdc` 对应的选项。

```powershell
arduino-cli compile --fqbn 'esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,CDCOnBoot=cdc' firmware/bme688_logger
```

## 串口格式和验收

```text
# START bme688_logger_v1
elapsed_ms,temp_c,humidity_pct,pressure_hpa,gas_ohm
369,25.575,60.747,1019.640,424984
```

- 数值例取自历史数据。`elapsed_ms` 是板卡初始化成功后的读数时间，气敏电阻单位为 Ω。以板载时间差计算实际间隔和试验时长。
- 加热为 `320 °C / 150 ms`，每次单点测量后留 `1000 ms` 间隔。历史配置下约每 `1.37 s` 一行，供电、串口和库版本变化都应记录。
- `#` 开头为诊断信息。初始化失败时每秒尝试一次。读数无效时只发送含时间的 `# WARNING`，相邻有效行保留实际时间差。固件通过 Adafruit 接口检查零值和未更新读数，硬件状态在台架上确认。 [Adafruit 读数实现](https://github.com/adafruit/Adafruit_BME680/blob/master/Adafruit_BME680.cpp)
- 上板后跑一轮至少 5 分钟的空载连读，核对 `elapsed_ms` 持续增加、气敏电阻为正、温湿压可读，同时回看警告与数据间断。在单独的连通性检查中按一次复位，确认采集端识别新启动并中止当次记录。真实对照试验按[协议 013](../experiments/013_orange_control_protocol.md)记录预热、恢复和放置动作。
