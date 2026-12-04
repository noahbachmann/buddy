// Hold garage (#115): the tray's room on the left wall's outer face, the tray servo's mount under its floor. Prints on its
// rear wall (+X up): floor, walls, roof and rail grow straight up.
include <lib.scad>
rotate([0, -90, 0]) translate([-(gar_x[0] - wall_t), 0, 0]) garage();
