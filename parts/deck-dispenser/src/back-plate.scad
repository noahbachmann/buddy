// Back plate of the bottom roller: the hand's (4023, back pins, rib pockets). Print upside down, top edge on the plate.
include <deck.scad>
translate([0, 0, bed_top]) rotate([180, 0, 0]) back_plate();
