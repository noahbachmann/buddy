// Hold garage (#115): the tray's room behind the back wall, motor bracket, servo shelf. Prints on its rear wall
// (-Y up), like the case: floor, walls, rails and shelf grow straight up.
include <lib.scad>
rotate([-90, 0, 0]) translate([0, -(gar_in_y + wall_t), 0]) garage();
