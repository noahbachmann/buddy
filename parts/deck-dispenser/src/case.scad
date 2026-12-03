// Case: printed in one piece on its back (back wall's outer face down, -Y up), like the hand's: walls, back block and
// slots grow straight up, the comb's channel and the slots are short bridges. No supports.
include <deck.scad>
rotate([-90, 0, 0]) translate([0, -back_out, 0]) dk_case();
