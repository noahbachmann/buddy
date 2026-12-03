// Lift: riser (the deck's right stop), 4 fingers between the belts, nut tab. PLA. Prints as placed, finger layer down.
include <deck.scad>
translate([0, 0, -(dk_rest - dk_lf_t)]) dk_lift(dk_rest);
