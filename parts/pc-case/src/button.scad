// Power button housing: over the AIO's button board on the lid's left edge, held by the board's screw into the lid
// mount (20, 60); a paddle in its outer wall flexes in onto the switch. Prints top down.
include <lib.scad>
rotate([180, 0, 0]) translate([0, 0, -pb_ztop]) power_button();
