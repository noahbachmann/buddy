// Head mount (PETG): the servo hangs in it, its back plate on the arm's lower end, its side walls stop the foot's pin.
// Prints on its back plate (the arm's side, +Y, down).
include <playfield.scad>
translate([0, 0, pf_rail_face]) rotate([-90, 0, 0]) pf_mount_at();
