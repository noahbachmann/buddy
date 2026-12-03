// Front border: slides down into the side walls' grooves in front of the deck. Prints flat, front face down.
include <deck.scad>
translate([0, 0, -(dk_front_y - dk_border_t)]) rotate([90, 0, 0]) dk_border();
