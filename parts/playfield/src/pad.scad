// Gripper's pad slider (PLA): the gel's block and its plate up to the rocker's pin. Prints on its face (the block on
// the bed); the gel square goes on after printing.
include <playfield.scad>
translate([0, 0, -pf_gel[1]]) pf_pad_at(gel = false);
