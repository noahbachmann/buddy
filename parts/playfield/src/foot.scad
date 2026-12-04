// Foot (PETG): hub on the turning servo's horn, blade out to the gripper (the grip servo on it, the bore for the
// stripper's ring, the plates' cross wall). Prints as used: its underside on the bed.
include <playfield.scad>
translate([0, 0, -pf_under]) pf_foot_at();
