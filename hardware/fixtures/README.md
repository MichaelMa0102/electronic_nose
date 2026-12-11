# Sample Positioning Jig

The jig holds the sensor and round sample container in repeatable positions. On the left, three edges locate the breadboard, with one side open for insertion and cable routing. On the right, a segmented ring locates the container, with two gaps for lifting it out. Keep the sensor opening facing upward and exposed to airflow. Keep both the container and the sample physically separated from the sensor.

- [Editable OpenSCAD model](sample_positioning_jig.scad)
- [STL at default dimensions](sample_positioning_jig.stl)
- [Render at default dimensions](sample_positioning_jig.png)

## Measuring and Printing

The defaults are adjustable modeling examples. The base is approximately `122.7 × 57.4 × 6 mm`. The example breadboard is `46 × 35 mm`, and the outer diameter where the round container seats in the ring is `40 mm`. The horizontal center-to-center distance from the sensor opening to the container is `65 mm`. The actual distance to the sample surface depends on the container and the sample's placement and height. Measure it on the assembled bench with a ruler.

| Parameter | How to measure |
| --- | --- |
| `breadboard_length_mm`, `breadboard_width_mm` | Measure the breadboard holding the sensor. The long edge runs along the insertion direction, with the right and front edges against their corresponding stops. |
| `chip_x_from_board_left_mm`, `chip_y_from_board_front_mm` | With the breadboard opening on the left and the front stop facing the operator, measure from the left and front edges of the breadboard to the center of the BME688 opening. |
| `holder_outside_diameter_mm` | For two containers of the same type, measure the outer diameter where each contacts the locating ring. |
| `center_spacing_mm` | Choose the horizontal center-to-center distance from pilot data. If the desired spacing cannot fit the measured breadboard and container, adjust their placement before updating the dimensions. |
| `clearance_mm` | Clearance across the breadboard and allowance on the container diameter. Adjust after a test print. |

After changing parameters in OpenSCAD, press F6 to render, then export the STL. You can also run the following command in this directory, replacing the example container diameter with your measurement. [OpenSCAD command-line documentation](https://files.openscad.org/documentation/manual/Using_OpenSCAD_in_a_command_line_environment.html)

```powershell
openscad.com --hardwarnings -D 'holder_outside_diameter_mm=42' -o sample_positioning_jig_custom.stl sample_positioning_jig.scad
```

## Trial Assembly and an Alternative to Printing

1. After inserting the breadboard, route the USB cable and jumper wires outside the jig. Confirm that changing the sample does not move the sensor board. Use clean, matching containers dedicated separately to orange peel, the dry sham, and humidity checks.
2. Place the sample on the same side of the container and in the same spot every time. Record the horizontal distance and height difference from the center of the sensor opening to the center of the sample. Check that the container, its walls, and your hands do not obstruct the opening. Use unloaded readings to evaluate how the jig and container affect the baseline.
3. If a printer is unavailable, use a ruler to mark two breadboard edges, the container outline, and a reference point for the center of the sensor opening on a flat work surface. Reproduce the placement with clean, rigid, low-odor blocks. Take one top-view and one side-view photo and record the measurements in the trial log.
