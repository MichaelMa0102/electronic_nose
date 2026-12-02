/* [Bench measurements in millimeters] */
breadboard_length_mm = 46;
breadboard_width_mm = 35;
chip_x_from_board_left_mm = 23;
chip_y_from_board_front_mm = 17.5;
holder_outside_diameter_mm = 40;
center_spacing_mm = 65;

/* [Print dimensions in millimeters] */
clearance_mm = 0.6;
base_thickness_mm = 3;
guide_height_mm = 3;
wall_thickness_mm = 2.4;
finger_notch_width_mm = 14;
edge_margin_mm = 6;

/* [Hidden] */
overlap = 0.1;
$fn = 128;

holder_inner_radius = (holder_outside_diameter_mm + clearance_mm) / 2;
holder_outer_radius = holder_inner_radius + wall_thickness_mm;
board_x = edge_margin_mm;
board_y = max(edge_margin_mm + wall_thickness_mm,
    edge_margin_mm + holder_outer_radius - chip_y_from_board_front_mm);
end_stop_x = board_x + breadboard_length_mm;
holder_x = board_x + chip_x_from_board_left_mm + center_spacing_mm;
holder_y = board_y + chip_y_from_board_front_mm;
base_x = holder_x + holder_outer_radius + edge_margin_mm;
base_y = max(board_y + breadboard_width_mm + clearance_mm + wall_thickness_mm,
    holder_y + holder_outer_radius) + edge_margin_mm;

assert(breadboard_length_mm > 0 && breadboard_width_mm > 0 &&
    holder_outside_diameter_mm > 0, "Measure the breadboard and holder dimensions.");
assert(chip_x_from_board_left_mm >= 0 && chip_x_from_board_left_mm <= breadboard_length_mm &&
    chip_y_from_board_front_mm >= 0 && chip_y_from_board_front_mm <= breadboard_width_mm,
    "The sensor center must be inside the breadboard footprint.");
assert(holder_x - holder_outer_radius > end_stop_x + wall_thickness_mm,
    "Increase center spacing to clear the board end stop.");
assert(clearance_mm >= 0 && base_thickness_mm > overlap && guide_height_mm > 0 &&
    wall_thickness_mm > 0 && edge_margin_mm > 0 && finger_notch_width_mm > 0 &&
    finger_notch_width_mm < 2 * holder_inner_radius,
    "Check the clearance, wall, base and notch dimensions.");

module guide(x, y, length, width) {
    translate([x, y, base_thickness_mm - overlap])
        cube([length, width, guide_height_mm + overlap]);
}

module breadboard_guides() {
    side_length = end_stop_x - board_x + wall_thickness_mm;
    guide(board_x, board_y - wall_thickness_mm, side_length, wall_thickness_mm);
    guide(board_x, board_y + breadboard_width_mm + clearance_mm,
        side_length, wall_thickness_mm);
    guide(end_stop_x, board_y - wall_thickness_mm, wall_thickness_mm,
        breadboard_width_mm + clearance_mm + 2 * wall_thickness_mm);
}

module holder_guide() {
    translate([holder_x, holder_y, base_thickness_mm - overlap])
        difference() {
            cylinder(h = guide_height_mm + overlap, r = holder_outer_radius);
            translate([0, 0, -overlap])
                cylinder(h = guide_height_mm + 3 * overlap, r = holder_inner_radius);
            translate([-finger_notch_width_mm / 2, -holder_outer_radius - overlap, -overlap])
                cube([finger_notch_width_mm, 2 * (holder_outer_radius + overlap),
                    guide_height_mm + 3 * overlap]);
        }
}

union() {
    cube([base_x, base_y, base_thickness_mm]);
    breadboard_guides();
    holder_guide();
}
