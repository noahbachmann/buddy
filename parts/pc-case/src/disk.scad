// Disk cap: over the 2.5" HDD lying PCB side up on the lid, 3 M3 into lid mounts, the disk screwed to its top
// through two bottom holes. Prints top down.
include <lib.scad>
rotate([180, 0, 0]) translate([0, 0, -hdd_ztop]) hdd_cap();
