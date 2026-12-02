# 样品定位夹具

夹具用于复现同一传感器和圆形样品容器的摆放位置。左侧三边限位面包板，保留一边让板子滑入和让线缆离开。右侧分段圆环定位样品容器，沿两侧缺口取放。传感器开孔朝上，周围空气可流通，容器和样本都与传感器保持物理间距。

- [可编辑 OpenSCAD 模型](sample_positioning_jig.scad)
- [默认尺寸 STL](sample_positioning_jig.stl)
- [默认尺寸渲染图](sample_positioning_jig.png)

## 测量和打印

默认值是可调整的建模示例。底板约 `122.7 × 57.4 × 6 mm`，面包板示例为 `46 × 35 mm`，圆容器落入限位圈的位置外径为 `40 mm`。传感器开孔中心和容器中心的水平投影间距为 `65 mm`。样品表面实际距离还取决于容器、放样位置和高度，上台架后用直尺测量。

| 参数 | 测量方式 |
| --- | --- |
| `breadboard_length_mm`、`breadboard_width_mm` | 测量装传感器的面包板长宽。长边沿插入方向，右边和前边贴住对应限位。 |
| `chip_x_from_board_left_mm`、`chip_y_from_board_front_mm` | 面包板插入口朝左，前限位朝向操作者。从面包板左边、前边分别量到 BME688 开孔中心。 |
| `holder_outside_diameter_mm` | 测量两只同规格容器实际贴合限位圈那一圈的外径。 |
| `center_spacing_mm` | 根据试采确定水平中心距。需要的间距若放不下实测面包板和容器，先调整摆放再更新尺寸。 |
| `clearance_mm` | 面包板宽向间隙和容器直径余量。根据试打尺寸调整。 |

在 OpenSCAD 修改参数后按 F6 渲染，再导出 STL。也可在本目录运行下列命令，把示例里的容器尺寸换成实测值后导出新件。 [OpenSCAD 命令行说明](https://files.openscad.org/documentation/manual/Using_OpenSCAD_in_a_command_line_environment.html)

```powershell
openscad.com --hardwarnings -D 'holder_outside_diameter_mm=42' -o sample_positioning_jig_custom.stl sample_positioning_jig.scad
```

## 台架试装与无打印方案

1. 装入面包板后把 USB 线和杜邦线布在夹具外侧，手动换样时确认传感器板不随之晃动。使用同规格干净容器，分别保留给橙皮、干假样和湿度验证。
2. 每次把样本摆到容器同一侧和位置，记录开孔中心到样本中心的水平距离及相对高度。确认容器、边墙和手的动作不会遮挡开孔。用未放样时的空载读数检查夹具和容器对基线的影响。
3. 暂无打印机时，在平整工作台上用直尺标记面包板的两条边、容器轮廓和开孔中心参考点，用低气味、已清洁的硬质定位块复现摆放位置。拍一张顶视图和一张侧视图，把尺寸写进试验记录。
