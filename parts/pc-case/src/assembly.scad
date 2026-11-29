// Whole case in use orientation, ghosts for the tray walls, the silver plate and the cooler. -D explode=20 lifts the parts.
include <lib.scad>
explode = 0;
color("silver", 0.35) tray_ghost();
color("orange", 0.35) cooler_ghost();
color("steelblue") translate([0, 0, explode]) lid();
color("dimgray") cover_bottom();
color("seagreen") translate([0, 0, explode * 1.5]) cover();
color("dimgray") translate([0, 0, explode]) power_button();
color("black", 0.5) translate([0, 0, explode]) pb_board_ghost();
color("dimgray") translate([0, 0, explode]) hdd_cap();
color("black", 0.4) translate([0, 0, explode]) hdd_ghost();
