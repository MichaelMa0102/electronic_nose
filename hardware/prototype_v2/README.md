# 电子鼻硬件原型 V2

这套开放式台架用 ESP32-S3 读取 BME688。传感器所在的面包板固定在底座左侧，圆杯由右侧样品托固定，ESP32-S3 放在后方托盘。样品托可以切换到不同的距离档位。做配对试验时全程使用同一档位，并记录实测位置。

![小面包板版装配渲染](assembly.png)

## 先用家里现有的面包板

| 你手上的面包板 | 对应方案 |
| --- | --- |
| 小面包板，接近 46 × 35 mm | 以小板版底座为起点，适合先做四线接通和短时读数。 |
| 半尺寸面包板，接近 55 × 83 mm | 以半尺寸版底座为起点。面包板长边朝台架后方。 |
| 全尺寸面包板，接近 55 × 165 mm | 以全尺寸版底座为起点。面包板长边朝台架后方，短边沿传感器到样品杯的方向。 |

目前模型使用示例尺寸。拿到实物后量面包板外轮廓、BME688 开孔相对板边的位置、样品杯落入限位圈处的外径。ESP32-S3 托盘靠扎带固定，可以把板子放在托盘上核对 USB 插头转弯空间。确认线缆可从电子区引出，传感器开孔及样品区域保持敞开。

## 打印件与装配

[下载整套打印文件](print_files.zip)，包含 OpenSCAD 源文件、实测尺寸导出工具和所有预设 STL。

| 零件 | 打印数量 | 说明 |
| --- | ---: | --- |
| [小板底座](base.stl)、[半尺寸板底座](base_half_breadboard.stl)或[全尺寸板底座](base_large_breadboard.stl) | 1 | 外形分别约 171.7 × 134.8、176.2 × 134.8、176.2 × 198.2 mm。按打印机有效面积与实测面包板选一个。 |
| [样品托](sample_carrier.stl) | 1 | 默认杯底外径 40 mm，限位圈标称内径 40.6 mm。 |
| [ESP32 托盘](controller_tray.stl) | 1 | 76 × 44 mm。导出的平面朝打印床，使用时翻过来，把定位脚插入底座。 |
| [定位销](position_pin.stl) | 2 | 从上方穿过样品托两耳和底座配对孔。用导出方向打印，先试插销和孔。 |

1. 将面包板从左侧开口滑入，右边靠紧限位，放置 BME688 使开孔尽量与样品杯圆心对齐。X 沿传感器到样品杯方向，Y 从底座刻字一侧往后。`chip_x_mm` 和 `chip_y_mm` 都从已装入的面包板左前角量到传感器开孔。
2. 将 ESP32-S3 放上托盘，用绝缘扎带穿槽固定。插头在托盘开口侧留出拔插空间，线缆沿台架外缘走。底座左侧长孔可用于给线缆做应力释放。
3. 选择 **65、80、95 或 110 mm** 档位，将样品托居中摆放，用两枚销插进同档的一对孔。刻度表示传感器开孔到杯中心的水平距离。建议预跑从 80 mm 开始，确认实物距离和重复放样效果后固定档位。另记录开孔到样品的水平距离与高差。

在 [OpenSCAD 源文件](bench_prototype.scad)里修改 `breadboard_x_mm`、`breadboard_y_mm`、`chip_x_mm`、`chip_y_mm`、`cup_diameter_mm`。小板默认占位为 X46/Y35，开孔从左前角算 X23/Y17.5。全尺寸示例为 X55/Y165，开孔 X27.5/Y20。半尺寸示例可从 X55/Y83 起步，开孔位置按实际插装测量。换面包板尺寸或档位时重新导出底座。换杯直径时重新导出底座和样品托。修改托盘长宽时重新导出底座及托盘。在 OpenSCAD 的 Customizer 选择 `part`，按 F6 后导出所选零件。[全尺寸版预览](assembly_large_breadboard.png) · [小板版俯视图](top_view.png)

## 按实测尺寸检查和导出

1. 按[俯视图](top_view.png)给面包板定向。X 指向样品杯，Y 指向台架后方。量面包板的 X/Y 外边尺寸，再在 BME688 插装就位后，从面包板左前角分别量到传感器金属盖的开孔中心。
2. 在杯子落入定位圈的高度量外径。若把扎带也考虑进去，可分别测 ESP32-S3 板体的 X/Y，再确认 USB 插头插入后在托盘端部有转弯余量。
3. 在切片软件核对有效打印长宽。如果需要裙边或避开床夹，把那部分空间从输入的有效面积扣除。程序允许零件在打印床内旋转 90°。
4. 拿到打印件后，把面包板推到右限位并贴住前限位，试装托盘、杯子和两枚定位销。核对杯子可取放、两枚销自然落座、USB 可插拔，然后量一次实际中心距与高度差。

项目根目录下用 Python 3.10 或以上版本运行[导出工具](export_measured_fit.py)。需要可执行的 OpenSCAD。若程序找不到它，用 `--openscad` 指定路径，Windows 使用 `openscad.com`。[OpenSCAD 命令行说明](https://files.openscad.org/documentation/manual/Using_OpenSCAD_in_a_command_line_environment.html)

先以小板示例检查有效打印面积。也可用 `--preset half` 或 `--preset full` 查看另两种预设。

```powershell
python hardware/prototype_v2/export_measured_fit.py --preset small --printer-x-mm 180 --printer-y-mm 150 --check-only
```

拿到尺寸后，把下面五个测量值换成你手上的实物尺寸。`--output-dir` 指向一个新目录，成功后生成四种 STL 和 `measured_fit.json`。程序先检查近档位是否会碰到面包板、档位间距和托盘规格，再按传入的打印尺寸检查 STL 外形。自定义档位用 `--station-distances-mm` 传入按从近到远排列的整数毫米值。

```powershell
python hardware/prototype_v2/export_measured_fit.py `
  --breadboard-x-mm 56.4 --breadboard-y-mm 86.2 `
  --chip-x-mm 27.8 --chip-y-mm 21.4 --cup-diameter-mm 42.1 `
  --printer-x-mm 200 --printer-y-mm 165 --output-dir ./measured-v2
```

如已量好 ESP32-S3 外形，可加 `--controller-x-mm` 和 `--controller-y-mm`，用 `--tray-x-mm` 和 `--tray-y-mm` 调整托盘净空。将生成的 `measured_fit.json` 和这批打印件放在一起，首次采集时记录装置版本与实测中心距。

## 接线与首次上电

![ESP32-S3、BME688 和电脑的逻辑接线](wiring.png)

现有版本使用 BME688 转接板、ESP32-S3-N16R8、1 块面包板、4 根杜邦线和 1 根 USB 数据线。机械部件另用打印件、同规格样品杯和绝缘扎带。桌面试搭也可以用尺子与定位块先复现同样的平面布局。

1. 在断电状态插好 BME688。按现有转接板丝印接 `VIN → 3V3`、`GND → GND`、`SDI → GPIO 8`、`SCK → GPIO 9`。如果面包板已经接了其他电源，先移除外部电源。接好后逐根检查，确保供电和地没有接在同一导通排。[现有接线图](../wiring/current_wiring.md)
2. 用 USB 数据线接电脑，对比插拔前后的端口号。首次接线用 I²C 扫描确认传感器地址，现有模块曾识别为 `0x77`。然后烧录 `bme688_logger`。使用板载 USB 转串口或原生 USB 时，按各自的 Arduino IDE 选项操作。[烧录说明](../../firmware/README.md) · [Espressif 的 USB CDC 指南](https://docs.espressif.com/projects/arduino-esp32/en/latest/tutorials/cdc_dfu_flash.html)
3. 关闭 Arduino 串口监视器。在项目根目录运行以下命令，把 `COMx` 换成插拔时新增的串口。检查会取一段读数并输出 JSON，方便把诊断发回来。打开端口时部分板卡可能复位，检查完成后待基线稳定再开正式采集。[pySerial 串口控制线说明](https://pyserial.readthedocs.io/en/latest/pyserial_api.html#serial.Serial.open)

```powershell
python -m pip install -r prototype/requirements.txt
python prototype/capture.py ports
python prototype/capture.py probe --port COMx --seconds 15
```

`status` 为 `ok` 时，检查窗口内收到至少 3 条有效读数，板上时钟递增。`review` 时优先查看 `issues`、`board_messages` 和最近读数。预检通过后跑一轮 5 分钟空载试验，再导入原型回放核对打点和稳定性。记录编号可使用 `pilot01`，将装置版本放进 `--fixture-id`，并用 `note` 记录所用距离档位、实际距离和杯子。[采集步骤](../../prototype/README.md) · [橙皮与空白对照协议](../../experiments/013_orange_control_protocol.md)

## 气阻响应建模

[历史参照报告](../../ml/reports/orange_baseline.md)使用 10 次真实橙皮实验。台架新采集的单轮响应可与历史特征比较。当前参照分数反映气阻变化与历史橙皮的接近程度。要评估是否可分辨橙皮和干空白，安排真实配对与湿度对照，再运行 [分组训练与跨日验证](../../ml/README.md)。

```powershell
python -m pip install -r ml/requirements.txt
python ml/historical_baseline.py score data/pilot_sessions/pilot01
```

把示例路径换成收集完毕的单轮目录。程序读取同一轮的 `measurements.csv` 和 `trial.json`，输出可比较的气阻特征与参照距离。
