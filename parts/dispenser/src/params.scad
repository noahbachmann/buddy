// Dispenser roller (belt conveyor under the left pile): all dimensions in mm.
// Frame = Dev's Onshape model's own coordinates (ref/box.stl), so parts drop straight into that model:
//   X: left -> right. Left side open below z 70, divider at x 72..77, lift on the right.
//   Y: back wall (y 0) -> open front (y -165 as drawn, cut back by `shift`).   Z: up, box floor top at z 5.
// Cards lie with the long side along Y and travel along X: -X = take (out of the box),
// +X = feed (through the divider slot onto the lift).

$fn = 96;

// --- Dev's box (measured in Dev's Onshape model) ------------------
floor_top        = 5;
back_wall        = -5;       // inner face of the back wall
wall_t           = 3;        // case walls and floor, thinned from Dev's 5 at their outer faces
back_out         = back_wall + wall_t;   // back wall's outer face: the case prints on it (case.scad)
floor_bot        = floor_top - wall_t;   // floor's underside
divider_x        = 72;       // left face of the divider
left_wall_bottom = 70;       // left wall ends here, open below
slot_top         = 66.04;    // underside of the divider's upper block = top of the card slot
div_low          = 65;       // top of the divider's lower part (the case cuts it lower under the slot: slot_bot)
divider_t        = 3;        // thinned from Dev's 5 at its right face: shorter slot; gates and roller stay put
divider_x1_dev   = 77;       // the divider's right face as drawn
b_shift          = divider_x1_dev - (divider_x + divider_t);   // everything right of the divider (pile B, lift, right
                             // wall, pusher) moves left by what the divider lost: B's width stays Dev's
// The roller's back plate and the lift's screw sit `shift` further back than in Dev's model (4023 in the back wall,
// lift nut flange 0.9 mm from the wall).
shift            = 8.5;

thin             = 3;       // printed walls, plates, tabs: 3 max unless the part takes real load (Dev)

// --- Card ------------------------------------------------------------------------------
card    = [66.5, 91];        // X (travel) x Y, sleeved
card_x0 = 0.5;               // card's left edge on the roller: 0.5 from the left gate
card_yc = -85.9;             // card centre in Y: back edge (y -40.4) = the foot of the lift's slope, as far back as its nut allows (lib asserts)
box_front = card_yc - card[1] / 2 - 23;   // open front edge, 23 in front of the cards (pusher's strip) as drawn
slot_y    = [box_front, back_wall];       // the divider slot runs the full depth: open front .. back wall
card_t  = 0.5;               // sleeved, pressed flat (Dev: < 0.5 pressed, > 1 loose: bow and air in the sleeve). Upper
                             // bound: the gates and the pile flatten the card. ⚠️ exact value: 10 cards pressed / 10
gap     = 0.55;              // gate opening above the belt (Dev): 1 pressed card (<= 0.5) passes, 2 do not
belt_top = slot_top - gap;   // underside of the bottom card

// --- O-ring belts (NBR, bought) ---------------------------------------------------------
oring_id = 80;               // 80 x 3 mm
cord     = 3;
stretch  = 1.07;             // fitted length / free length: tension without a tensioner
cord_ys  = [for (o = [-20, 0, 20]) card_yc + o];
cord_s   = cord / sqrt(stretch);   // stretched cord gets thinner

// --- Drums (printed solid, run on 2x 685ZZ each, one fixed steel pin per bearing) --------
groove_root = 5.5;           // groove bottom radius
groove_r    = cord / 2 + 0.1;
rim_r       = groove_root + 0.6 * cord_s;   // cord sits above its centre line in the groove
cord_c      = groove_root + cord_s / 2;     // cord centre line radius
cord_out    = groove_root + cord_s;         // top of the cord on the drum
bearing     = [5, 11, 5];    // 685ZZ: id, od, width (#59; idler end wall 1.7)
press       = 0.1;           // bearing seat oversize (as arm/), tune with a test print
pin         = [5, 20];       // dowel pin ISO 8734 (RS PRO 5 x 20), bought: no cutting (#57, #60)
pin_hole    = 5.05;          // both plates (horizontal teardrops in print). Dev measured 2026-11-24: 5.2 → ~5.2, 4.95 vertical → 4.9
pin_pocket  = [5.6, 1];      // drum: pocket behind each bearing for the pin tip (d, clearance past the tip)
boss        = 1;             // plate boss on the pin: touches only the inner race (685 ~7 mm)
boss_d      = 7;

// --- Gears (printed, module 1) -------------------------------------------------------------
gear_mod      = 1;
drum_teeth    = 16;          // on the drive drum; limited by the divider
motor_teeth   = 20;
gear_w        = 7;
gear_backlash = 0.1;
gear_slack    = 0.1;         // extra centre distance for printed teeth
gear_cd       = gear_mod * (drum_teeth + motor_teeth) / 2 + gear_slack;

// --- Layout ---------------------------------------------------------------------------------
drum_z   = belt_top - cord_out;            // both drum axes
drive_x  = divider_x - 1 - gear_mod * (drum_teeth + 2) / 2;   // 1 mm from the divider
belt_c   = (stretch * PI * (oring_id + cord) - 2 * PI * cord_c) / 2;   // drum centre distance
idler_x  = drive_x - belt_c;

// 4023 (NEMA 17 pancake, 42.3 square, 23.5 body, 22 mm boss 1.9, 5 mm D-shaft to 25.1)
motor_sq      = 42.3;
motor_body    = 23.5;
motor_boss    = [22, 1.9];
motor_holes   = 31;          // M3 square
motor_face_y  = back_wall - 0.5 - motor_body + shift;   // shaft to the front (-Y), connector down; body through
                                                        // a window in the back wall, resting on the hold below
motor_dx      = 12;          // motor axis left of the drum axis: keeps the motor off the divider
motor_x       = drive_x - motor_dx;
motor_z       = drum_z - sqrt(gear_cd * gear_cd - motor_dx * motor_dx);

// --- Frame -----------------------------------------------------------------------------------
// Closed O-rings: nothing may run through a loop that is tied to both plates. So the plates are two parts: the back
// plate (4023, gear, back pins) on its own, and the frame = front plate + flat bed (top = underside of the belts) +
// ribs along Y between the bed and the bottom run. The frame slides in from the front, the bed between the belt runs.
plate_t     = 6;
back_y      = [motor_face_y - plate_t, motor_face_y];   // back plate = motor plate
front_y     = [card_yc - card[1] / 2 - 4 - plate_t, card_yc - card[1] / 2 - 4];   // front plate (part of the frame), 4 in front of the cards
drum_y      = [back_y[0] - boss, front_y[1] + boss];      // drum length along Y
gear_y      = [drum_y[0] - gear_w, drum_y[0]];
bed_top     = belt_top - cord_s;   // belts slide on it: a strand carries ~2.5 N, a pile would sag it
bed_t       = 3;
frame_x     = [idler_x - 10.5, divider_x - 0.5];
step_x      = -0.3;          // left of this the frame stands on the table (box floor starts at x 0)
rib_xs      = [-38, 3, 48];  // ribs under the bed (left faces), along Y; the right one clears drum and belts
rib_t       = thin;
rib_tongue  = 3;             // ribs 0 and 1 reach this far into pockets in the back plate: locate the frame on it
tongue_fit  = 0.1;           // per side, rectangular pocket, horizontal in the back plate's print ⚠️ untested
bed_gap     = 0.3;           // bed's back end to the back plate
bed_lead    = 1.5;           // 45° chamfer on the bed's back top edge: lifts the belts as the bed slides under them
cam_window  = [[10, 46], [card_yc + 24, card_yc + 42]];   // keep free: camera looks up at the bottom card
open_clear  = 0.6;           // around drums and gears in the bed

// --- Gates (printed, reprint with -D gate_gap=… to tune) ---------------------------------------
gate_gap  = gap;
gate_w    = 5;               // bar thickness in X; legs over the plates, pegs into the plates
gate_top  = left_wall_bottom - 0.4;   // left gate sits under the left wall
gate_xs   = [-gate_w];        // left gate bar x0 (printed); the right gate is part of the box
gate_in   = card_x0 + card[0] + 0.5;   // right gate's inner face (box), 0.5 beside the card
// right gate only: lip under the card path between the drive drum and the divider (the card's leading edge would
// droop into that 10 mm gap and hit the divider under the slot), joined to the bar beside the card.
// Slit ends (gate + divider slot, Dev's change): one 45° funnel, card width + slit_play per side at the divider's right
// face, wider towards the gate's entry side: an offset card is led to the middle
lip_drop  = card_t + 0.2;    // lip top below belt_top: a card left lying on the lip sits below the next one's path,
                             // which slides over it, not into its edge
lip_top   = belt_top - lip_drop;
slot_bot  = lip_top - 0.06;  // the divider's lower part, cut down under the slot to just below the lip
lip_edge  = 0.8;             // thinnest the lip gets at its drum-side edge
lip_clear = open_clear;      // around the drum gear's tips: the drums slide onto their pins under the lip
slit_play = 1;               // per side, beside the card at the slit's exit
// Slit profile (x-z, right gate + divider H -> B, #99; left gate H -> out, #123). A single card has no pile on it to flatten it:
// its bowed leading edge stood over the gap and stopped at the gate's square entry. Roof: lead-in, pinch, relief.
// Floor: the lip, flat as before (a falling floor was dropped: the card's tail under pile H caps its tilt at ~5°).
slit_lead   = [1, 20];       // lead-in: height over the pinch, angle. Shallow: pushing the edge down presses the card
                             // onto the belts, so their grip grows with the push (~45° would need more than they give)
slit_pinch  = 1;             // flat at the gap: a sharp PETG edge wears and the gap grows with it
slit_relief = 1.5;           // roof over slot_top at the divider's B face (before the chamfer): no drag behind the pinch
slit_cham   = 0.8;           // 45° at the roof's B edge: a card in pile B rising past the slit is pushed out, not caught
lead_l      = slit_lead[0] / tan(slit_lead[1]);
gate_relief = 0.5;           // left gate: roof over the gap at its outer face (1.25 behind the pinch, ~22°); open beyond
screw_pilot = 2.7;           // M3 machine screw threads itself into PETG. Pilot test (Dev, 2026-11-25): 2.5 too tight
                             // by hand, hole 2 (2.7) right
pilot_cham  = 0.5;           // lead-in at the pilot's mouth: the screw starts straight
screw_clear = 3.4;
screw_head  = 6.2;           // counterbore

// --- Pusher: stack(B onto H) --------------------------------------------------------------------
// 17HS4401 on the right wall's outer face, coupling 5 -> 8, TR8x8 screw to the left wall. Carriage = the lift
// turned 90°: plate (push face) + bar along the front strip + nut tab. No rods: the plate rests on the lift (then the
// divider) by its own weight, and that weight keeps the nut from turning.
// Everything but the plate stays in the front strip (in front of the cards and the lift) or above the pile.
div_top_dev = 96.04;         // top of Dev's divider block (z 66..96, full depth)
right_wall = [145, 150] - [b_shift, b_shift];
left_wall  = [-5, 0];
riser_y    = card_yc + card[1] / 2;   // front face of the lift's back stop
pile_max   = 35;             // 30 loose cards, not pressed together
// Hold on top (#115): the tray over H takes the lift's pile from the pusher, so it sits at the push height, and a full
// pile on H must fit under it. The pusher pushes at one height only (its carriage pivots on the screw): the divider
// block is raised (case_add) and everything that follows div_top moves up with it.
tray_t      = 2.5;           // tray plate
tray_step   = 0.5;           // tray top under div_top: the pushed pile steps down onto it, never into its edge
hold_clear  = 1;             // full pile on H .. the tray's underside
div_top    = belt_top + pile_max + hold_clear + tray_t + tray_step;   // raised divider top (104.49)
push_step  = 1;              // lift plate top above the divider top while pushing: cards step down onto it
push_lift  = div_top + push_step;      // lift plate top while pushing (firmware) = the plate's lower edge
push_rest  = 0.3;            // notch floor below push_lift: the plate starts level with the lift, never above it
push_h     = pile_max;
push_t     = thin;
push_clear = 2.5;           // plate face at home this far behind the wall's inner face (was flush): its lower edge clears
                             // the lift plate's edge by 0.56 + this. The carriage leans on its screw (nut play), and at
                             // 0.56 the rising lift caught the plate (bench, 2026-12-04)
push_home  = right_wall[0] + push_clear;   // plate face at home; the notch reaches push_home + push_t, through the
                             // 3 mm wall and out of it, a skin behind it is the plate's home stop
notch_skin = 2;              // behind the notch, outside the wall; also its rim above, where the motor sits on it
notch_play = 0.5;            // notch above the plate's top
push_y     = [card_yc - card[1] / 2 - 4.5, riser_y - 1];   // 0.5 over the lift plate's front edge
push_cham  = [0.8, 1.5];     // lower edge, push side / return side: ramps over the lift's and the notch's edges
push_end   = divider_x;      // plate face at the end: plate on the divider, pile at x 9..72 over H's chute
push_stroke = push_home - push_end;

// bought: 17HS4401 (42 x 42 x 40), TR8x8 lead screw. Coupling and nut printed. Nut (pusher-nut.scad, lift-nut.scad):
// the brass nut's flange and bolt circle, flange at one end (no spigot), body 11 (brass 10.2: only 0.9 of PETG
// would be left under the thread root, 11 leaves 1.3)
m44_sq     = 42.3;
m44_body   = 40;
m44_boss   = [22, 2];
m44_shaft  = [5, 24];        // from the face
m44_holes  = 31;
nut_d      = 11;             // TR8 nut: body, length incl. flange, flange, screw circle
nut_len    = 15;             // lift nut (its weight sits on the tab, it can't rock)
pu_nut_len = 25;             // pusher nut: the carriage hangs on it alone, so it rocks on it. Threaded all 25 it rocked by
                             // the thread's radial gap (nut_flank / sin 15°: 0.39 per side; 15 long leaned 3.0 of 3.06
                             // clearance, bench 2026-12-04) but bound (Dev 2026-12-14: pitch error adds up over 25, 15
                             // turned fine). So: thread in the middle, plain bores at both ends set the rock (pu_bush)
pu_bush    = [6, 0.15];      // pusher nut's guide bores at each end: length, gap per side on the screw's crests (Ø8).
                             // Vertical hole: fit_slip (0.1) + 0.05, it turns and slides the whole stroke
pu_flank   = 0.15;           // pusher nut's thread per flank: 0.10 (nut_flank) printed too tight on the 25 nut (Dev
                             // 2026-12-14); the bores hold the lean now, so the thread may be loose (thread test ring 2)
                             // At the stroke's end its left end stays 9.5 inside the left wall
nut_flange = [22, 3.5];
nut_pcd    = 16;
nut_starts = 4;              // TR8x8: pitch 2, 4 starts = 8 per turn
nut_flank  = 0.10;           // gap per flank, PETG on the steel screw. Flanks carry, not the crests: at TR's 15° half angle a
                             // radial gap r opens each flank only r·sin 15° (old nut_slop 0.2 radial = 0.05 flank: bound).
                             // Thread test 2026-11-17: ring 1 (0.10) turns by hand without rocking
lead       = 8;
plug_cpl   = [16, 25];       // plug coupling (plug-coupling.scad): diameter, length (half on the shaft, half on the
                             // screw). Rigid: the lift's screw has no top support, the motor's bearings hold it
                             // straight. No bolts: press-fit D-bore on the shaft, the screw turned into a TR8 thread
                             // until it jams on the shaft's tip
plug_bore  = 0.10;           // D-bore per side: press (Fits table: the 0.10 ring was too tight for the slip gear)
plug_flank = nut_flank;      // thread per flank: 0.10 turns by hand without rocking

// layout: screw axis in the front strip; the motor sits on the notch's skin, above the plate
pu_y       = box_front + 8.5;
pu_screw_z = push_lift + (push_h + notch_play) + notch_skin + m44_sq / 2;   // motor sits on the notch's skin
m44_face   = right_wall[0] + wall_t;   // on the thinned wall's outer face
shaft_tip  = m44_face - m44_shaft[1];
coup_x     = [shaft_tip - plug_cpl[1] / 2, shaft_tip + plug_cpl[1] / 2];
bar_h      = 10;
tab_t      = thin;           // nut tabs (pusher and lift); pushing / the lift's weight press the flange onto them
nut_x      = [coup_x[0] - 1.5 - pu_nut_len, coup_x[0] - 1.5];   // at home; flange on the right
tab_x      = [nut_x[1] - nut_flange[1] - tab_t, nut_x[1] - nut_flange[1]];
bar_x      = [tab_x[0], push_home + push_t];
lead_len   = 200;            // both screws: stock length, not cut (Dev can't cut metal), end in the coupling at the shaft tip
screw_x    = [shaft_tip - lead_len, shaft_tip];   // turns in the left wall's hole, sticks out of the box's left side

// Guide against turning: a ridge along X on the front strip's tops (border H, divider, border B) runs in a groove in the
// bar's underside. Turning the plate's far end up moves the bar (57 below the screw) back (+Y): the ridge's front face
// stops it. Free in Z: the plate still rests on the lift by its weight.
guide_yf    = pu_y - 4.5;    // ridge's front face (the contact face)
guide_h     = 3;             // above div_top: 2 into the groove with the bar on the lift
guide_top   = 1;             // flat top; back face 45° (the case prints on its back, -Y up)
guide_taper = [0.6, 2];      // front face set back at each segment's ends (depth, length): the groove passes the
                             // borders' 0.2 play at the joints
groove_play = [0.1, 0.8];    // front (contact), back: stepping onto the divider tilts the bar ~0.6 forward.
                             // Was [0.2, 1.2]: the printed bar sat too loose on the ridge (Dev, 2026-11-27)
groove_d    = guide_h + 0.5; // the bar still clears the ridge if it sits 1 lower (on the divider)
bar_y      = [guide_yf - groove_play[0] - thin, push_y[0]];   // front leg `thin` in front of the groove

// Dev's changes to the box: notch for the carriage at home (open to the front, through the wall), the wall extended forward
// around the motor face, the screw's hole in the left wall
notch_lo = [[box_front - 1, riser_y], [push_lift - push_rest, push_lift + (bar_h + 0.5)]];
notch_hi = [[push_y[0] - 0.5, riser_y], [push_lift - push_rest, push_lift + (push_h + notch_play)]];
ext_y    = [pu_y - m44_sq / 2 - 2, box_front];
ext_z    = [pu_screw_z - m44_sq / 2 - 1.5, pu_screw_z + m44_sq / 2 + 2];   // 1.5 under: 2 would land on the notch top (slivers)
box_top  = ext_z[1];         // Dev's box (z 200) cut down to the pusher motor's wall extension: nothing above it
screw_hole = 8.6;

// --- Lift (printed, replaces Dev's) ----------------------------------------------------------------
// Motor under the floor, face against its underside: coupling z 11.5..36.5. Side view: the nut tab around the screw at
// the top, from its front edge one slope (leaning ~10°) down to the plate; the front border (box) leans the same way, so
// a card dropping onto a low lift slides into place. Seen from the front the slope narrows upwards along straight
// sides. The nut connection is Dev's as drawn but 3 thick (his: 5): tab with a round end, Ø10.2 for the screw, the
// printed nut's flange under it with 4 pegs up into the tab on a 16 mm square (#63). The plate's edges against the divider and the right wall keep it from
// turning.
lift_axis  = [111.8 - b_shift, -25.4 + shift];   // Dev's nut and tab centre (his screw was drawn 0.6 off)
lift_face  = floor_bot;      // motor face against the floor's underside
lift_screw_top = lift_face + m44_shaft[1] + lead_len;   // sticks out above the box top
lift_x     = [divider_x + divider_t + 0.44, right_wall[0] - 0.56];   // plate: 0.44 to the divider, 0.56 to the right wall (as Dev's)
lift_t     = thin;           // plate thickness
lift_front = card_yc - card[1] / 2 - 4;   // plate's front edge: plate top 92 long to the slope's foot (Dev's)
stop_t     = thin;           // slope wall, measured along Y, leaning like its front face
stop_h     = 47;             // plate top .. tab top (Dev's)
stop_lean  = 8;              // the slope's front face leans back this much over stop_h (~10°)
stop_w     = 28;             // at the top (Dev's tab width), centred on the screw
lift_tab_r = 10.5;           // Dev's tab: round end around the nut
lift_holes = [10.2, 8];      // Dev's tab: centre hole (screw passes), the nut's 4 peg holes at ±8 in X and Y
lift_min   = (belt_top - lip_drop) - pile_max - 0.5;   // lowest plate top: a full pile under the slot
lift_tab_y = lift_axis[1] + lift_tab_r;   // tab's back edge (Dev's), 1.4 to the back wall

// Lift home switch (#100): Dev's endstop board flat on the right wall's inner face, back corner of pile B, lever edge up,
// switch end to the front. The plate's underside presses the lever at the lift's lowest. Needles in a pocket, the PCB
// on a ledge along its lever edge flush with the wall face, 2 border pins from outside through wall, ledge and PCB. The wall is 3: a pad
// outside behind the pocket keeps 2 mm there.
sw_board  = [40, 16, 1.6];   // length (Y), height (Z), PCB thickness
sw_depth  = 8;               // PCB + switch, off the wall
sw_lever  = [23, 20];        // lever tip above the board's lower edge: free, pressed to its stop (Dev measured)
sw_at_min = 20.5;            // lever at lift_min: 0.5 before its stop, so it clicks just above lift_min
sw_holes  = [2.5, 3, 19];    // Ø3 holes: centre from the lever edge, first from the switch end, spacing (Dev; the 3 from the photo ⚠️)
sw_needle = 2.5;             // solder pins behind the PCB
sw_pocket = [0.3, sw_needle + 0.5];   // play around the board, depth into the wall
sw_back   = 2;               // wall left behind the pocket (outside pad)
sw_boss   = 6;               // ledge along the lever edge around both holes, flush with the wall face: the PCB rests on it
sw_y0     = -52;             // switch end; lever tip ~1.5 behind it, 11 in front of the plate's back edge (y -40.4)
sw_z0     = lift_min - lift_t - sw_at_min;   // board's lower edge
sw_cable  = [7, 14];         // slot through the back wall (x, z) in line with the connector: passes a 4-pin XH plug
border_t   = 4;              // front border of pile B (box) at the top, floor .. div_low
h_bord_drop = 0.4;           // pile H's borders: bottom this far under the belt top, so the bottom card hits them

// --- Holds: the motors rest on the case, not only on their screws ------------------------------------------
m23_conn   = [16, 4, 7.6];   // 4023 connector: width, out of the body, along the axis from the back end
m23_window = 0.3;            // clearance around the 4023 in the back wall's window
cable_slot = [20, 2];        // channel under the connector down through the floor: width, clearance in Y
hold_gap   = 0.3;            // between the roller hold and the frame's back plate
pu_hold    = [16, 3];        // pusher motor hold: width (Y), top thickness; 45° underside

// --- Hold on top (#115): tray, garage, stop ---------------------------------------------------------------------
// One pile waits on a tray in a garage on the left wall's outer face (Dev, 2026-12-03: on the left, not behind). Out
// (over H, at the push height) the tray takes the lift's pile from the pusher or drops its own onto H: the stop, a bar
// along the cards' left edges, holds the pile while the tray pulls back left from under it. The stop turns in its own
// plane (axis along X), like a car-park barrier: a pile is only ever left or right of that plane, never in it, so the
// stop can open and close with a pile on either side. Its fingers reach into slots in the tray (a comb open at its
// right edge): no gap a card slips under.
tray_top    = div_top - tray_step;
tray_bot    = tray_top - tray_t;
tray_play   = 0.2;            // tray's underside over what it slides on (H's borders, the garage floor)
slide_z     = tray_bot - tray_play;   // H's borders are cut down to this where the tray rides; the garage floor's top
lw_out      = left_wall[1] - wall_t;  // left wall's outer face: the garage sits on it
stop_x      = [divider_x - card[0] - 0.5 - thin, divider_x - card[0] - 0.5];   // the stop's plane, 0.5 left of the
                              // pile the pusher leaves (x 5.5..72)
tray_x1     = divider_x - 1;  // right edge out: 0.5 off the right gate's wedge at the tray's underside
tray_stroke = tray_x1 - (stop_x[0] - 1.5);   // in: right edge 1.5 left of the stop, the pile (1 over it) 0.5
tray_yf     = card_yc - card[1] / 2 - 8.1;   // front edge: rides on border H's front part, cut down to slide_z
slot_ys     = [for (o = [-30, 0, 30]) card_yc + o];   // comb slots (centres): along X, open at the right edge
slot_w      = 5;
finger_w    = 3;              // the stop's fingers in the slots: 1 to each side
finger_drop = 1.5;            // fingers' tips under the tray top
stop_gap    = 1.5;            // the stop's bar over the tray top (the fingers stop the cards)
stop_bar_h  = 6.5;
// Drive (#124, Dev 2026-12-04: a servo, not a whole 4023): an MG90S under the garage floor, shaft up, a lever on its
// horn. The lever's pin runs up through an arc slot in the floor into a slot along Y in the tray's back-left corner:
// pin in slot, only X reaches the tray. ±57° for the stroke (any servo's range); 1° ≈ 0.4 mm at the ends, which are
// calibrated in µs: no homing. A gear for 70 mm in 180° (Ø48) doesn't fit: over the plate it sticks 15 mm out the
// back, standing on the rack it cuts the deck's upper roller.
gar_back    = -14.9;          // garage inside .. its back wall: the ears and the case's bolt holes stay where #115 put them
lev_l       = 42;             // lever: shaft .. pin
lev_t       = 4;              // arm: the horn's pocket 1.8 in its underside
lev_w       = 8;              // arm width
lev_hub     = 11;             // round end over the horn's hub
lev_pin     = 4;              // pin d, printed on the arm
lev_gap     = 0.5;            // arm .. floor's underside: keeps the horn on the spline (no centre screw, as the stop's)
lev_play    = [0.3, 0.5];     // per side: pin in the tray's slot, in the floor's arc slot
lev_tongue  = 11;             // the tray's corner round its slot (X); 3 behind the slot
servo_clr   = 0.3;            // servo body in its mount's ring, per side
ring_t      = 3;              // the mount's ring over the servo's tabs (M2 up into it), on a back wall to the floor
tab_w       = 5;              // hold-down tabs at the tray's left end, out to the front
tab_len     = 10;
// The tray is the floor of every stack (#133, Dev 2026-12-07: a pile pushed off the divider into H lands sloped): the
// held pile stays in a pocket in the garage while the tray slides out under it (the stop closed holds it) and back in
// (two posts at its left edge hold it). Only the bottom card feels the tray, so posts as high as the stop's fingers
// are deep do: no wall, which would cut the bury's card (set down 2 left of the box wall, over the pocket's left end)
hold_on     = 0.55;           // Dev: at least this much of the held pile's length stays on the tray out
hold_x      = [stop_x[0] - 0.5 - card[0], stop_x[0] - 0.5];   // the held pile in the pocket (as on the tray in)
tray_x0     = hold_x[1] - card[0] * hold_on - 1;   // tray's left end, out (-36.1): 56 % of the pile on it. In, it
                              // sticks out 41 left of the pocket, under the garage's floor-level tunnel
post        = [3, 3, 2.5];    // posts: x, y, over the tray top; their left face 45° (prints as a 45° underside)
post_x      = [hold_x[0] - 0.5 - post[0], hold_x[0] - 0.5];
post_ys     = [card_yc - 39.5, card_yc + 15];   // near the cards' front, and between the stop's slots clear of the lever's
                              // slot (the tray's back-left corner): 54.5 apart, the pile can't turn about one
rail        = [3, 0.2];       // rail over the tabs (garage front wall): height, play over the tab
// garage: walls 3, its open end on the left wall's outer face, bolted through it (nuts inside the box)
gar_top     = tray_top + pile_max + 1.5;   // inside: over a full pile
gar_rear    = 0.5;            // tray in .. the rear wall
gar_ear     = [6, 3];         // bolt ears: out from the walls, thickness (on the left wall)
gar_head    = 5.9;           // M3 socket head (5.5) seat through the ears' 45° backs: < gar_ear[0], the bolt is 3 off the wall
// Bury (#127): the playfield's head comes down into the open garage to set a card onto the held pile. Since the tray
// got longer (#133) its hub sits over the garage's tunnel, clear of the rear wall: the rear wall's slot is gone
gar_bolt_z  = [112, 136];     // 2 front and 2 back: inside the box clear of the cards, borders and the pusher's bar
// MG90S on the stop's axis inside the box, behind the cards, shaft to the left (-X), body hanging down; held by two
// arms from the back wall (case). Sizes from Dev's model (ws90mgs_real.stl, 2026-12-07; Dev's caliper agrees: 32 × 12 ×
// 32, box 22 + boss 6 + spline 4). "Top face" = the gear boss's top (the horn sits on it); the boss (14.75 long from the
// shaft's end, 5.4 high) is drawn as the full box: an envelope, never smaller than the servo
servo_body  = [22.75, 12, 28.2];   // length (Z), width (Y), top face .. bottom (X): box 22.8 + boss 5.4
servo_tabs  = [32.3, 2.7, 7.4, 27.5];   // span, thickness, top face .. tabs' top face, hole spacing (Ø2, a slit to the end)
servo_shaft = 6.0;            // shaft centre from the body's near end
servo_top   = 4.5;            // the stop's hub face .. the servo's top face (horn and spline)
// MG90S single-arm horn, pressed into a pocket in the part on it (stop, lever, the head's foot and rocker). Dev's prints:
// 20 × 7 was 1 short and 1 too wide, 21 × 6.5 a touch small (2026-12-08); the horn test (2026-12-17) picked 21 × 6.5
// grown 0.2 per side across and 0.4 per end along. Press fit, no extra clearance
horn_l      = 21.8;           // pocket length: the hub's back .. the arm's tip
horn_hub    = 6.9;            // hub end width (centred on the shaft)
horn_tip    = 4.4;            // arm tip width
horn_depth  = 1.8;            // pocket depth
horn_arm    = horn_l - horn_hub / 2 - horn_tip / 2;   // shaft .. tip circle's centre
stop_axis   = [-25, gar_top - 12];   // (y, z): open, everything over the cards' y range clears a full pile (lib asserts)
stop_arm_end = 19.75;        // shaft .. the plate's end along the horn's arm (open: 0.25 off the case's back wall); the hub 0.1 short
stop_open   = -90;            // rotation about X, open: the bar stands up in front of the axis
// Its cables to the SKR Pico under the floor: the servo's plug out through a slot in the back wall (dropped into H's
// back border), the tray servo's lead from under the garage to the back; both down the back, under the floor.
servo_slot  = [20, 5, 9];     // x, width, height (the plug passes on edge: JR ~7.6 × 3.5) ⚠️
servo_slot_d = 4;             // its floor this far under slide_z, the back border notched that deep from the wall

// --- Case print (case.scad): one piece on its back, borders in front of the piles as slide-in parts ---------------
feet_h     = m44_body + 2;   // rails under the floor, left and right edge: the lift motor hangs 40 below it
feet_t     = thin;
insert_fit = 0.2;            // per side, border inserts against walls, divider and gate
insert_screws_h = [[-146, 78], [-146, 89]];   // border H: (y, z), printed pin through the left wall
insert_screws_b = [[95 - b_shift, -146], [127 - b_shift, -146]];  // border B: (x, y), printed pin from below through the floor
insert_pins_br = [[-148, 20], [-148, 50], [-148, 80]];   // border B: (y, z), printed pins through the right wall

// --- Case spares (case-spares.scad): the case minus material nothing needs, still no supports ---------------------
spare_top   = notch_hi[1][1] + wall_t;     // behind the pusher motor the walls end here: 3 over the notch, above any card
spare_y     = pu_y + m44_sq / 2 + wall_t;  // full height in front of this (pusher motor face + 3), 45° down behind it
spare_lw    = gar_top + 12;  // left wall over the hold window (case-spares): a 12 × 3 strip over it, prints as a fin
spare_rim   = 6;             // frame left around each window
spare_tab   = 3;             // back wall kept solid this far around the lift tab's path (tab 1.4 off the wall)
spare_strut = 3;             // X-braces beside the post behind the lift tab
spare_dia   = 10;            // garage spares: diamond windows' half diagonal (struts spare_strut, rim spare_rim)
foot_chords = [4, 3];        // feet truss: bottom chord, top chord under the floor (+ half a strut each)
foot_strut  = 5;             // feet truss: diagonal width

// --- Printed joints instead of screws (#63) ------------------------------------------------------------------
// Fits per side, hole vs. a printed Ø peg_d peg. "vertical" / "horizontal" = the hole's axis in its own part's print.
// From the fit test (fit-test.scad, plate 0, PETG 0.2 mm, 2026-11-09). Vertical holes print smaller than horizontal.
peg_d       = 3;             // every printed peg and pin shank
fit_steps   = [-0.05, 0, 0.05, 0.1, 0.15, 0.2];   // fit test: hole 1..6 (per side), from the chamfered end
pin_steps   = [4.85, 4.9, 4.95, 5.0, 5.05, 5.1];  // fit test: holes for the Ø5 steel pin (diameters)
fit_slip    = 0.1;           // vertical hole: peg slides in without play (fit test: hole 4)
fit_press   = 0.05;          // vertical hole: peg pushed in by hand, holds (hole 3)
fit_slip_h  = 0.05;          // horizontal (teardrop) hole: slip (hole 3)
fit_press_h = 0;             // horizontal hole: press (hole 2)
bpin_up_fit = -0.025;        // border B's pins up through the floor: pin hangs, gravity pulls it out. fit_press_h
                             // very slightly loose there (plate 2c, Dev 2026-11-26) → tighter, between holes 1 and 2
bore_gap    = 0.125;         // 4023 D-shaft in the motor gear (5, flat at 2.0), per side. Thread test 2026-11-17: 0.10 too
                             // tight, 0.15 very slightly loose → between ⚠️ untested value
nut_flank_steps = [0.10, 0.15, 0.20, 0.25];   // thread test: nut rings 1..4
bore_steps  = [0.10, 0.15, 0.20];             // thread test: D-bore rings 1..3 (per side)
pilot_steps = [2.6, 2.7, 2.8, 2.9, 3.0];      // pilot test: M3 pilot holes 1..5 (diameters), from the chamfered end
peg_cham    = 0.4;           // lead-in at every peg tip
nut_peg_h   = tab_t - 0.3;   // nut pegs: into the tab, not through it
bpin_head   = [6, 1.2];      // border pin: head d, h
bpin_depth  = 6;             // shank in the border (beyond the case's wall or floor)

// Border H at the divider end (Dev, 2026-11-27): 2 border pins from pile B's side through the divider into H's end. Head
// sunk in a counterbore (divider face stays flat; border B, in after H, covers the heads), shank through. A push away
// from the divider pulls the head against the counterbore's step. Border B: nothing at the divider.
hplug_yz = [[-148, 73], [-148, 87]];    // (y, z): in front of the right gate's front face, in the divider block (z 66..96)
hplug_cb = [bpin_head[0] + 2 * 0.2, bpin_head[1] + 0.2];   // counterbore: d, depth (head 0.2 under the face)

// --- Cables (#113): SKR Pico on a sled under the floor, pulled out through the right rail; ribbon along the left rail;
// Pi 5 in a bay between this dispenser's back and the deck dispenser (Dev, 2026-12-03: the deck stands behind). Table at table_z, the rails stand on it.
table_z    = lift_face - feet_h;   // -40
board      = [85, 56, 1.6];   // SKR Pico V1.0 and Pi 5: same outline (BTT: 85 x 56, holes as a Pi) ⚠️ BTT's SIZE pdf
board_hole = [3.5, [58, 49], 2.7];   // first hole's centre from the corner, pattern, hole d (Pi 4/5 mechanical drawing)
m25_pilot  = 2.2;             // M2.5 threads itself into PETG: the M3 pilot test's 2.7/3.0, scaled ⚠️ untested
standoff   = [6, 5];          // d, height under the board
skr_parts  = 13;              // tallest part with its plug in, above the PCB ⚠️ Dev measures
cable_bend = 10;              // a cable leaving a plug upward bends this much more
sled_t     = 2.5;
sled_xy    = [[30, right_wall[0] - 0.5], [-130, -62]];   // plate; right end catches behind the rail's bottom chord
sled_board = [55, -128];      // board's corner (x, y) on the sled: motor sockets to the back, terminals to the right
sled_tab   = [2, 12, 3];      // finger tab: wall t, height above the PCB top, lip thickness
sled_tooth = 2;               // outside the rail, standing on the table: chord between it and the plate's end
win_play   = 1;               // rail window around the sled, per side (Y)
win_chord  = [3, 4];          // rail kept under (table) and over the window (floor) in the window's length
win_strut  = [-61, -92];      // print-only struts: their top ends (y) on the upper chord, 45° down to the lower one
dc_socket  = [14, 32, 12];    // DC socket with screw terminals (x, y, z), plug end to the back (+Y, the bay) ⚠️ measure
dc_xy      = [34, -128];      // its corner on the sled
tie_slot   = [4.2, 1.8];      // zip tie (≤ 3.6 × 1.2) through the sled plate
lane_ties  = [-10, -45];      // zip tie pairs through the left rail: the camera ribbon on edge against its inner face
tie_z      = [table_z + 6, table_z + 24];   // the pair's holes; the ribbon stands between them on edge
tie_hole   = 4;
pu_ties    = [[-112, 20], [-112, 60]];   // (y, z): zip tie blocks on the right wall's outer face, pusher cable
tie_block  = [5, 10, 6];      // out of the wall, along Y (45° on the +Y side: prints on its back), along Z
bay_gap    = 75;              // Pi bay: between this dispenser's back rail ends and the deck's (Pi 56 + power plug) ⚠️
bay_t      = 2.5;
bay_slot   = [3 + 2 * 0.3, 8, 12];   // rail end pockets: width (rail + play), depth under the dispenser, height
bay_pi     = [58, 9.5];       // Pi corner in the bay (x; y from this dispenser's rail ends): USB ports to +X, power
                              // edge towards this dispenser, left of the lift motor (which sticks out 6.25 at the back)

// Camera (#113): Camera Module 3 Wide (focus 5 cm..inf) under the floor, lens up through a hole in it, centred under
// the bed's window. On the case floor its lens would be ~48 mm from the card: too close. Sizes from Raspberry Pi's
// CM3 Wide mechanical drawing (RP-008155-DS-1, 2026-12-08; NopSCADlib's rpi_camera_v2 agrees on board, holes, lens):
// the lens sits level with the inner hole row, the cable connector on the back at the far edge
cam_board  = [25, 23.862, 1.12];   // u along the 25 side, v along the 23.862 side (from the edge opposite the connector)
cam_holes  = [[2, 2], [23, 2], [2, 14.5], [23, 14.5]];   // Ø2.2, from the top-left corner (connector edge at the bottom)
cam_lens_at = [12.5, 14.4];   // lens centre, same frame (9.46 from the connector edge)
cam_housing = [10.8, 4.07];   // square lens housing: side, height over the PCB's top: stays under the floor
cam_barrel = [6.95, 7.2];     // round lens barrel on it: Ø, its front over the PCB's top: up into the floor's hole
cam_conn   = [19.61, 5.71, 2.75];   // cable connector on the back: along u, along v from the bottom edge, depth
cam_focus  = 50;              // closest focus (Wide)
cam_pcb_z  = -5;              // PCB's underside: lens front at z 3.3, ~62 mm from the card
cam_back   = 2;               // standoffs: room for the parts on the board's back (the plate stops short of the connector)
m2_pilot   = 1.7;             // M2 threads itself into PETG, scaled from the M3 pilot test ⚠️ untested
cam_hole   = 13;              // lens hole through the floor: the barrel + 3 per side
cam_plate  = 3;
cam_posts  = [[24, -70], [24, -36]];   // posts up to the floor, M3 from inside the box into their pilots
cam_post   = 7;               // post side
