// Left gate (under the left wall), slit profile on the pile side (#123). Prints on its side so the gap step lies in the XY plane (most precise).
// Tune: parts/cad build dispenser gate-left -D gate_gap=0.4 (the right gate is part of the box)
include <lib.scad>
rotate([0, -90, 0]) gate_left();
