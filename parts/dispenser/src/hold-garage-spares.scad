// Hold garage spares: hold-garage.scad with less filament (lib: garage_spares). Same print: on its rear wall, no
// supports. Windows in the roof, the side walls (diamonds) and the rear wall (on the bed).
include <lib.scad>
rotate([0, -90, 0]) translate([-(gar_x[0] - wall_t), 0, 0]) garage_spares();
