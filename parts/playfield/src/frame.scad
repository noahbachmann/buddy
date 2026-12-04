// Gripper's stripper frame (PLA): the ring round the pad, its column and tab up to the rocker's pin. Prints standing on
// the column's outer face (+Y down).
include <playfield.scad>
translate([0, 0, pf_ring_o / 2]) rotate([-90, 0, 0]) pf_frame_at();
