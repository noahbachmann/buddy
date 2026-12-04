// Garage (comb, its servo under the floor) + upper roller frame on its roof, one part on the left wall's outer face.
// PETG. Prints on its rear wall (+X up).
include <deck.scad>
rotate([0, -90, 0]) translate([-(dk_gar_x[0] - wall_t), 0, 0]) dk_garage_part();
