/* [Export] */
part = "assembly"; // [assembly,base,sample_carrier,controller_tray,position_pin]
assembly_station = 1; // 0 selects the nearest station.
show_reference_geometry = true;

/* [Measured dimensions in millimeters] */
breadboard_x_mm = 46;
breadboard_y_mm = 35;
chip_x_mm = 23;
chip_y_mm = 17.5;
cup_diameter_mm = 40;
station_distances_mm = [65, 80, 95, 110];

/* [Print dimensions in millimeters] */
base_thickness_mm = 4.2;
carrier_floor_mm = 2.8;
guide_height_mm = 3;
guide_wall_mm = 2.4;
fit_clearance_mm = 0.6;
controller_tray_x_mm = 76;
controller_tray_y_mm = 44;

/* [Hidden] */
$fn = 72;
overlap = 0.08;
edge_margin = 8;
pin_diameter = 4.8;
pin_head_diameter = 10.6;
pin_head_height = 3;
pin_ear_radius = 5.4;
pin_stem_height = carrier_floor_mm + base_thickness_mm - 0.5;
pin_hole_diameter = pin_diameter + fit_clearance_mm;
cup_inner_radius = (cup_diameter_mm + fit_clearance_mm) / 2;
cup_outer_radius = cup_inner_radius + guide_wall_mm;
pin_offset_y = max(28, cup_outer_radius + 5.5);

board_x = edge_margin;
sample_y = max(chip_y_mm + edge_margin, pin_offset_y + 14);
board_y = sample_y - chip_y_mm;
board_end_x = board_x + breadboard_x_mm;
board_end_y = board_y + breadboard_y_mm;
sensor_x = board_x + chip_x_mm;
station_x = [for (distance = station_distances_mm) sensor_x + distance];

tray_x = board_end_x + guide_wall_mm + 7;
tray_y = sample_y + pin_offset_y + pin_ear_radius + 7;
tray_floor = 3;
tray_standoff = 4.5;
tray_key_length = 3.2;
tray_key_diameter = 6;
tray_key_x = [5, controller_tray_x_mm - 5];
tray_key_y = controller_tray_y_mm / 2;
strap_x = [16, controller_tray_x_mm / 2, controller_tray_x_mm - 16];

base_x = max(station_x[len(station_x) - 1] + cup_outer_radius,
    tray_x + controller_tray_x_mm) + edge_margin;
base_y = max(board_end_y + fit_clearance_mm + guide_wall_mm,
    tray_y + controller_tray_y_mm) + edge_margin;

assert(breadboard_x_mm > 0 && breadboard_y_mm > 0 && cup_diameter_mm >= 20,
    "Enter the measured board and cup dimensions.");
assert(chip_x_mm >= 0 && chip_x_mm <= breadboard_x_mm && chip_y_mm >= 0 &&
    chip_y_mm <= breadboard_y_mm, "The sensor aperture must be within the board footprint.");
assert(len(station_x) >= 2 && min([for (i = [1 : len(station_x) - 1])
    station_x[i] - station_x[i - 1]]) >= 13, "Use increasing stations at least 13 mm apart.");
assert(station_x[0] - cup_outer_radius > board_end_x + guide_wall_mm + 2,
    "Rotate the breadboard or increase the nearest station distance to clear it.");
assert(fit_clearance_mm >= 0 && pin_ear_radius - pin_hole_diameter / 2 >= 1.4 &&
    base_thickness_mm > tray_key_length && carrier_floor_mm >= 2 &&
    controller_tray_x_mm >= 64 && controller_tray_y_mm >= 34 &&
    guide_height_mm >= 1 && guide_wall_mm >= 1, "Check wall thickness, clearances and tray dimensions.");
assert(assembly_station >= 0 && assembly_station < len(station_x) &&
    floor(assembly_station) == assembly_station, "Select a valid station index.");

module rounded_plate(length, width, thickness, radius) {
    linear_extrude(height = thickness)
        hull() {
            for (x = [radius, length - radius], y = [radius, width - radius])
                translate([x, y]) circle(r = radius);
        }
}

module base_pocket_guides() {
    bay_width = breadboard_y_mm + fit_clearance_mm;
    z = base_thickness_mm - overlap;
    wall_size = [breadboard_x_mm + guide_wall_mm, guide_wall_mm, guide_height_mm + overlap];
    for (y = [board_y - guide_wall_mm, board_y + bay_width])
        translate([board_x, y, z]) cube(wall_size);
    translate([board_end_x, board_y - guide_wall_mm, z])
        cube([guide_wall_mm, bay_width + 2 * guide_wall_mm, guide_height_mm + overlap]);
}

module station_labels(z, height) {
    for (i = [0 : len(station_x) - 1])
        translate([station_x[i], 5.5, z])
            linear_extrude(height = height)
                text(str(station_distances_mm[i]), size = 4, halign = "center", valign = "center",
                    font = "Liberation Sans:style=Bold");
}

module base() {
    difference() {
        union() {
            rounded_plate(base_x, base_y, base_thickness_mm, 4);
            base_pocket_guides();
            station_labels(base_thickness_mm - overlap, 0.6 + overlap);
        }
        for (x = station_x, y = [sample_y - pin_offset_y, sample_y + pin_offset_y])
            translate([x, y, -overlap])
                cylinder(d = pin_hole_diameter, h = base_thickness_mm + 2 * overlap);
        for (x = tray_key_x)
            translate([tray_x + x, tray_y + tray_key_y, -overlap])
                cylinder(d = tray_key_diameter + fit_clearance_mm, h = base_thickness_mm + 2 * overlap);
        // These slots take a cable tie by the open end of the breadboard guides.
        for (y = [board_y + 3, board_y + 16])
            translate([2.5, y, -overlap]) cube([3, 8, base_thickness_mm + 2 * overlap]);
    }
}

module sample_carrier() {
    difference() {
        union() {
            cylinder(r = cup_outer_radius, h = carrier_floor_mm);
            for (side = [-1, 1])
                hull() {
                    for (y = [cup_outer_radius - 4, pin_offset_y])
                        translate([0, side * y, 0]) cylinder(r = pin_ear_radius, h = carrier_floor_mm);
                }
            translate([0, 0, carrier_floor_mm - overlap])
                difference() {
                    cylinder(r = cup_outer_radius, h = guide_height_mm + overlap);
                    translate([0, 0, -overlap])
                        cylinder(r = cup_inner_radius, h = guide_height_mm + 3 * overlap);
                    translate([-cup_outer_radius - overlap, -7, -overlap])
                        cube([2 * cup_outer_radius + 2 * overlap, 14, guide_height_mm + 3 * overlap]);
                }
        }
        for (y = [-pin_offset_y, pin_offset_y])
            translate([0, y, -overlap])
                cylinder(d = pin_hole_diameter, h = carrier_floor_mm + 2 * overlap);
    }
}

// Assembled orientation. The export is flipped so the flat electronics deck prints on the bed.
module controller_tray_assembled() {
    difference() {
        union() {
            rounded_plate(controller_tray_x_mm, controller_tray_y_mm, tray_floor, 3);
            for (x = [0, controller_tray_x_mm - 10])
                translate([x, 9, -tray_standoff])
                    cube([10, controller_tray_y_mm - 18, tray_standoff + overlap]);
            for (x = tray_key_x)
                translate([x, tray_key_y, -tray_standoff - tray_key_length])
                    cylinder(d = tray_key_diameter, h = tray_key_length + overlap);
        }
        for (x = strap_x, y = [5, controller_tray_y_mm - 5])
            translate([x - 6, y - 1.9, -overlap]) cube([12, 3.8, tray_floor + 2 * overlap]);
    }
}

module position_pin() {
    cylinder(d = pin_head_diameter, h = pin_head_height);
    translate([0, 0, pin_head_height - overlap])
        cylinder(d = pin_diameter, h = pin_stem_height - 0.6 + overlap);
    translate([0, 0, pin_head_height + pin_stem_height - 0.6 - overlap])
        cylinder(d1 = pin_diameter, d2 = pin_diameter - 1, h = 0.6 + overlap);
}

// Schematic components appear only in the assembled visualization.
module reference_breadboard() {
    board_height = 4.5;
    sensor_pcb_x = min(22, breadboard_x_mm - 1);
    sensor_pcb_y = min(15, breadboard_y_mm - 1);
    sensor_pcb_origin_x = min(max(chip_x_mm - sensor_pcb_x / 2, 0), breadboard_x_mm - sensor_pcb_x);
    sensor_pcb_origin_y = min(max(chip_y_mm - sensor_pcb_y / 2, 0), breadboard_y_mm - sensor_pcb_y);
    translate([board_x, board_y, base_thickness_mm]) {
        color("#E9EBE8") rounded_plate(breadboard_x_mm, breadboard_y_mm, board_height, 2);
        for (x = [3 : 4 : breadboard_x_mm - 3], y = [3 : 4 : breadboard_y_mm - 3])
            color("#A6ADAB") translate([x, y, board_height]) cylinder(d = 1, h = 0.1);
        color("#1E6370") translate([sensor_pcb_origin_x, sensor_pcb_origin_y, board_height])
            rounded_plate(sensor_pcb_x, sensor_pcb_y, 1.4, 1.1);
        color("#C1C9CE") translate([chip_x_mm - 1.5, chip_y_mm - 1.5, board_height + 1.4])
            cube([3, 3, 1]);
        color("#58616A") translate([chip_x_mm, chip_y_mm, board_height + 2.4]) cylinder(d = 0.65, h = 0.15);
    }
}

module reference_controller() {
    board_length = min(58, controller_tray_x_mm - 4);
    board_width = min(27, controller_tray_y_mm - 15);
    translate([tray_x + (controller_tray_x_mm - board_length) / 2,
        tray_y + (controller_tray_y_mm - board_width) / 2,
        base_thickness_mm + tray_standoff + tray_floor + 0.5]) {
        color("#214144") rounded_plate(board_length, board_width, 1.9, 1);
        color("#BCC8D1") translate([board_length - 8, board_width / 2 - 4.2, 1.9]) cube([8, 8.4, 3]);
        color("#B1BCC5") translate([5, board_width / 2 - 8, 1.9]) cube([19, 16, 2.7]);
        for (y = [2, board_width - 2], x = [7 : 3 : board_length - 10])
            color("#D7B86E") translate([x, y, 1.9]) cylinder(d = 1.2, h = 0.5);
    }
}

module reference_cup() {
    bowl_radius = cup_diameter_mm / 2;
    color("#DADFE5") difference() {
        cylinder(r = bowl_radius, h = 9);
        translate([0, 0, 1.2]) cylinder(r = bowl_radius - 1.2, h = 9);
    }
    color("#E8A342") {
        translate([-5, -2, 1.2]) rotate([0, 0, 15]) rounded_plate(14, 7, 2.6, 2.4);
        translate([3, 4, 1.2]) rotate([0, 0, 160]) rounded_plate(13, 5, 2.3, 2.4);
    }
}

module reference_wiring() {
    board_length = min(58, controller_tray_x_mm - 4);
    board_width = min(27, controller_tray_y_mm - 15);
    first_controller_x = tray_x + (controller_tray_x_mm - board_length) / 2 + 7;
    controller_y = tray_y + (controller_tray_y_mm - board_width) / 2 + 2;
    controller_z = base_thickness_mm + tray_standoff + tray_floor + 2.9;
    sensor_wire_x = max(board_x + 1, sensor_x - 8);
    sensor_wire_z = base_thickness_mm + 6.5;
    colors = ["#B74843", "#3F4855", "#2B9D80", "#D7A544"];

    for (i = [0 : 3]) {
        sensor_wire_y = sample_y + (i - 1.5) * 2;
        outside_x = board_x + 2 - i * 1.6;
        rear_y = tray_y + 1 + i * 2;
        controller_wire_x = first_controller_x + i * 3;
        path = [[sensor_wire_x, sensor_wire_y, sensor_wire_z],
            [outside_x + 3, sensor_wire_y, sensor_wire_z + 2],
            [outside_x, sensor_wire_y + 5, sensor_wire_z + 2],
            [outside_x, rear_y - 5, controller_z + 0.8],
            [outside_x + 5, rear_y, controller_z + 0.8],
            [controller_wire_x - 6, rear_y, controller_z + 0.8],
            [controller_wire_x, controller_y, controller_z]];
        color(colors[i])
            for (j = [1 : len(path) - 1]) hull() {
                translate(path[j - 1]) sphere(d = 1, $fn = 10);
                translate(path[j]) sphere(d = 1, $fn = 10);
            }
    }
}

module assembly() {
    cup_x = station_x[assembly_station];
    color("#AAB8C3") base();
    color("#334955") station_labels(base_thickness_mm + 0.59, 0.02);
    color("#117C79") translate([cup_x, sample_y, base_thickness_mm]) sample_carrier();
    color("#496980") translate([tray_x, tray_y, base_thickness_mm + tray_standoff]) controller_tray_assembled();
    for (y = [sample_y - pin_offset_y, sample_y + pin_offset_y])
        color("#214456") translate([cup_x, y, base_thickness_mm + carrier_floor_mm + pin_head_height])
            rotate([180, 0, 0]) position_pin();
    if (show_reference_geometry) {
        reference_breadboard();
        reference_controller();
        reference_wiring();
        translate([cup_x, sample_y, base_thickness_mm + carrier_floor_mm]) reference_cup();
    }
}

echo(str("Base footprint ", base_x, " x ", base_y, " mm"));
echo("KIT_BOUNDS_MM", [base_x, base_y, base_thickness_mm + guide_height_mm],
    [2 * cup_outer_radius, 2 * (pin_offset_y + pin_ear_radius), carrier_floor_mm + guide_height_mm],
    [controller_tray_x_mm, controller_tray_y_mm, tray_floor + tray_standoff + tray_key_length],
    [pin_head_diameter, pin_head_diameter, pin_head_height + pin_stem_height]);

if (part == "assembly") assembly();
else if (part == "base") base();
else if (part == "sample_carrier") sample_carrier();
else if (part == "controller_tray")
    translate([0, controller_tray_y_mm, tray_floor]) rotate([180, 0, 0]) controller_tray_assembled();
else if (part == "position_pin") position_pin();
else assert(false, str("Unknown part: ", part));
