// Foot (PETG): hub on the servo's horn, blade out to the suction cup's stud, the air channel inside. Prints upside
// down: its top (horn pocket, the stop pin's pilot) on the bed.
include <playfield.scad>
translate([0, 0, pf_foot_top]) rotate([180, 0, 0]) pf_foot_at();
