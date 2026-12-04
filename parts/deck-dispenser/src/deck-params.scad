// Deck dispenser (Phase 4, #94, #118): every dimension in mm. Included by deck.scad after the hand dispenser's lib.scad,
// so the card, the belts, the drums, the gears, the fits and the hold's servo lever are the hand's (same frame:
// card x 0.5..67, y -131.4..-40.4, belt top z 65.49, left wall x -3..0). Only new names here (`dk_`): assigning a
// hand name again is an OpenSCAD warning, and `cad build` fails on warnings.
//
// One pile, the deck. Draw = the bottom card out to the left over the bottom roller (game top = physical bottom); put
// back = a card fed in on the bottom roller under the deck; recycle = a card through the upper roller onto the deck's
// top (game bottom). The deck rests on two interleaved combs: the comb (fingers from a garage on the left wall) and the
// lift (fingers from a riser on the right, down between the belts).

// --- Deck --------------------------------------------------------------------------------------------
dk_cards    = 40;                         // Riftbound main deck
dk_deck_max = pile_max / 30 * dk_cards;   // loose, as the hand's 35 for 30 ⚠️ measure
dk_front    = -148;                       // case front (walls, floor): room for the garage's front ears
dk_top      = 165;                        // case top: over the upper slot

// --- Lift: riser (right of the cards, their stop) + fingers between the belts + nut tab -------------------
// Fingers between the belts (card_yc ± 10, ± 30), comb fingers over the belt columns and at the edges: they interleave.
dk_lf_ys    = [for (o = [-30, -10, 10, 30]) card_yc + o];
dk_lf_w     = 5;
dk_lf_t     = thin;
dk_lf_x0    = 3;                          // finger tips: 3 right of the left wall (the gate's inner face)
dk_rest     = tray_top;                   // deck at rest: comb top = lift top (the hold tray's height: the garage
                                          // floor 35.8 over the belts, the hand reaches a drawn card under it)
dk_low      = belt_top - 1;               // lift top at its lowest: the deck sits on the belts
dk_pass     = dk_rest + 0.5;              // the comb slides in under a deck lifted this far
dk_card_up  = 1;                          // a card on the lift (put back): thickness allowed ⚠️
dk_under    = dk_rest - tray_t - 0.5 - dk_card_up;   // lift top with a put-back card just under the comb
dk_riser_x  = [card_x0 + card[0] + 0.5, card_x0 + card[0] + 0.5 + thin];   // its left face stops the cards
dk_riser_h  = dk_deck_max + 8;            // over a full deck and the upper slot's card
dk_lift_y   = [card_yc - card[1] / 2, card_yc + card[1] / 2];   // riser and tab: the card's depth, 0.5 to the walls
dk_neck_clr = 0.6;                        // drive drum's necks under the fingers at their lowest
dk_neck_r   = (dk_low - dk_lf_t) - dk_neck_clr - drum_z;
dk_neck_w   = dk_lf_w + 2 * 0.8;          // neck length along the axis (finger + 0.8 per side)
dk_groove   = [0.6, 0.5];                 // bed grooves under the fingers: play per side, depth under the lowest finger
// riser and belts: at its lowest the riser's bottom (= finger top) clears the belt wrapping the drive drum
dk_belt_at  = function(x) drum_z + sqrt(max(0, cord_out ^ 2 - (x - drive_x) ^ 2));   // belt's top over the drum at x
dk_tab_x0   = 70;                         // tab (nut) from here: clear of the belt below the fingers
dk_axis     = [dk_riser_x[1] + nut_flange[0] / 2 + 0.5, card_yc];   // TR8 screw: flange right of the riser
dk_tab_x1   = dk_axis[0] + 21.5;          // tab out to the switch lever
dk_wall_r   = dk_tab_x1 + 0.5;            // right wall's inner face: the lift motor fits between the rails

// --- Comb: plate in the garage + fingers through the left wall; the hold's servo lever under the garage floor -----
// 3 fingers, 9 wide (Dev, 2026-12-04: fewer, thicker), at the centre and ± 20 (over the belt columns), 3 to the lift's
// fingers (± 10, ± 30: they go down between the belts and can't move). The comb alone holds the deck to ± 24.5 of the card's 91.
dk_cf_ys    = [for (o = [-20, 0, 20]) card_yc + o];
dk_cf_w     = 9;
dk_comb_in  = card_x0 + card[0] - 0.5;    // finger tips in: 1 short of the riser
dk_comb_out = left_wall[1] - 0.5;         // out: inside the wall's slots, off the deck
dk_stroke   = dk_comb_in - dk_comb_out;
dk_plate_x1 = lw_out - 0.5;               // plate's right edge in: 0.5 off the wall's outer face
dk_plate_x0 = -37;                        // plate's left end (in): the garage's length
dk_plate_yb = tray_yb;                    // plate's back edge (the hold tray's)
dk_cf_front = card_yc - card[1] / 2 + 3;  // plate's front edge
dk_px       = dk_plate_x0 + lev_tongue / 2;   // the lever's pin in the plate (in)
dk_lx       = dk_px - dk_stroke / 2;      // comb servo's shaft (x)
dk_tyb      = lev_slot(dk_stroke)[1] + wall_t;   // the slot's corner, back edge
dk_tab_w    = 9.5;                        // hold-down tabs at the plate's front-left, under the garage's front rail
dk_slot_clr = 0.3;                        // fingers in the left wall's slots, per side
dk_rear     = 0.5;                        // plate (out) .. the garage's rear wall

// --- Upper roller: O-ring belts over two drums on the garage's roof, card through a slot in the left wall ---------
dk_up_oring = 50;                         // 50 × 3 NBR (the bottom roller's 80 × 3 would put the outer drum 118 out) ⚠️ buy
dk_up_c     = (stretch * PI * (dk_up_oring + cord) - 2 * PI * cord_c) / 2;   // drum centre distance
dk_up_belt  = dk_rest + dk_deck_max + 1.5;   // belt top = the card's underside entering: over a full deck at rest
dk_up_z     = dk_up_belt - cord_out;      // drum axes
dk_up_xin   = lw_out - 0.5 - cord_out;    // inner drum: its belt 0.5 off the wall
dk_up_xout  = dk_up_xin - dk_up_c;        // outer drum: driven from the bottom idler (cross drive)
dk_slot_z   = [dk_up_belt - 0.5, dk_up_belt + 4];   // slot through the left wall: floor 0.5 under the card
dk_slot_y   = [card_yc - card[1] / 2 - 1, card_yc + card[1] / 2 + 1];
dk_lift_top = dk_up_belt - 1;             // lift's highest: a single card on it lands 1 under the belt top
dk_funnel   = 8;                          // card guides over the inner drum: card ± 4 (the plates) -> ± 0.5 at the wall

// --- Cross drive: the bottom roller's 4023 turns the upper roller too (#120) ----------------------------------
// The rollers never both carry a card, so one motor does: an O-ring on the front, outside the front plates, from the
// bottom idler drum to the upper outer drum, 1 : 1. Each of the two drums has a dowel pressed into its front end (it
// turns with the drum) through a 685ZZ in the front plate; the pulley is pressed on outside. The inner drum's side
// is blocked (front: case corner, garage ears; back: the comb's drive, a 4023 when #120 was drawn), the outer drum's back grazed it.
dk_x_c      = norm([idler_x - dk_up_xout, dk_up_z - drum_z]);   // pulley centre distance
dk_x_rc     = (stretch * PI * (oring_id + cord) - 2 * dk_x_c) / (2 * PI);   // cord centre radius: the bottom belts' O-ring
dk_x_root   = dk_x_rc - cord_s / 2;       // groove bottom
dk_x_rim    = dk_x_root + groove_r;       // rims at the groove circle's widest: the cord sits half in (drums: 0.6); higher, the
                                          // teardrop's outer flank would leave the rim's edge hanging in mid-air
dk_x_gap    = 1;                          // front plate's outer face .. pulley
dk_x_w      = 7;                          // pulley width (groove + rims)
dk_x_y      = [front_y[0] - dk_x_gap - dk_x_w, front_y[0] - dk_x_gap];
dk_x_cy     = (dk_x_y[0] + dk_x_y[1]) / 2;   // the cord's plane
dk_stub     = [5, 25];                    // dowel ISO 8734 5 × 25 (bought): drum front .. pulley
dk_stub_fit = pin[0] - 0.05;              // pressed, vertical in print (4.95 → ~4.9, Dev's measurement): drum, pulley
dk_stub_y   = [dk_x_y[0] + 0.5, dk_x_y[0] + 0.5 + dk_stub[1]];   // tip 0.5 inside the pulley's outer face
dk_stub_in  = dk_stub_y[1] - front_y[1];  // into the drum past its boss's face (front_y[1])
dk_lip_d    = 8.5;                        // front plate's lip in front of the bearing: on the outer race only
assert(dk_x_root >= groove_root, "cross pulley: tighter than the drums' grooves");
assert(dk_stub_in >= 8 && dk_stub_in + 1 < drum_len / 2, "stub: socket depth");

// --- Garage (comb) + upper frame: one printed part on the left wall's outer face ---------------------------
dk_gar_x    = [dk_plate_x0 - dk_stroke - dk_rear, lw_out];   // inside, rear wall .. the wall
dk_gar_y    = [dk_cf_front - dk_tab_w - 0.5, gar_back];   // inside: tabs .. as the hold's
dk_gar_top  = tray_top + 7;               // inside: over the plate (the upper frame stands on the roof)
assert(dk_plate_x0 + lev_tongue <= dk_plate_x1 && dk_tyb <= dk_gar_y[1] - 0.5, "comb: the lever's slot corner");
assert(dk_lx - dk_stroke / 2 - lev_w / 2 >= dk_gar_x[0] && dk_lx + dk_stroke / 2 + lev_w / 2 <= lw_out - 1
       && lev_ring_x(dk_lx)[0] - (lev_back[0] - lev_y) * 2 >= dk_gar_x[0] - wall_t, "comb lever: out of the garage");
dk_gar_out  = [dk_gar_y[0] - wall_t, dk_gar_y[1] + wall_t];
dk_rail_z   = tray_top + rail[1];         // the front rail's underside over the tabs
dk_ear      = [6, 3];                     // bolt ears front and back: width, thickness (on the wall)
dk_ear_y    = [dk_gar_out[0] - dk_ear[0] / 2, dk_gar_out[1] + dk_ear[0] / 2];
dk_ear_z    = [slide_z + 4, dk_top - 8];  // M3 at both ends of each ear
dk_up_plate = [[dk_gar_x[0] - wall_t, lw_out], [front_y, back_y]];   // upper frame plates: x range, (front, back) y
dk_up_ztop  = dk_slot_z[1];               // plates up to the slot's top: they guide the card's sides

// --- Case ----------------------------------------------------------------------------------------------
dk_wall_x   = [dk_wall_r, dk_wall_r + wall_t];
dk_back_y   = card_yc + card[1] / 2 + 0.5;   // back block's face (deck and lift tab side)
dk_front_y  = card_yc - card[1] / 2 - 0.5;   // front border's inner face
dk_border_t = thin;
dk_groove_w = 1.5;                        // border grooves in the side walls (depth), play per side insert_fit
dk_bord_z0  = belt_top - h_bord_drop;     // deck's walls from just under the belt top: no bottom card slides out
dk_block_x  = dk_riser_x[1] + 1.2;        // back block: the right part (to the floor) from here; the roller's back plate ends at 71.5
dk_feet     = [[left_wall[1] + 0.5, left_wall[1] + 0.5 + feet_t], [dk_wall_x[0], dk_wall_x[1]]];   // rails under the floor (x)
dk_rail_h   = m44_body + 2;
dk_table    = floor_bot - dk_rail_h;

// --- Lift home switch (#100's board): flat on the right wall, pressed by the tab at the lift's lowest ---------------
dk_sw_y0    = -128;                       // switch end, to the front; board to y -88
dk_sw_z0    = dk_low - dk_lf_t - sw_at_min;
dk_sw_x     = dk_wall_r;

// --- SKR Pico under the floor, hanging on 4 standoffs (parts down), between the left rail and the lift motor -------
dk_skr      = [left_wall[1] + feet_t + 1, -130];   // board corner (x, y): 56 along X, 85 along Y
