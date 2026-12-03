// Bottom roller's frame: the hand's with grooves in the bed for the lift's fingers. Print upside down, no supports.
include <deck.scad>
translate([0, 0, bed_top]) rotate([180, 0, 0]) dk_frame();
