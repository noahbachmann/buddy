// Left gate: the hand's square bar plus a 20° lead-in on its outer face (cards are fed in under it). Prints on its side:
// the gap step lies in the XY plane. Tune: parts/cad build deck-dispenser gate-left -D gate_gap=…
include <deck.scad>
rotate([0, -90, 0]) dk_gate();
