// Playfield + gantry + head (Phase 5, #95, #125): every dimension. Built in the hand dispenser's frame (its lib is
// included through deck.scad): x towards the dispensers, the hand dispenser's card lane at y card_yc, its belt top at
// z belt_top, the table at table_z. Only pf_* names here: reassigning a dispenser name fails `cad build`.

// --- Layout -------------------------------------------------------------------------------------------------------
// The deck stands behind the hand dispenser. #113 put the Pi bay between them (bay_y); the proposal (#125) moves the
// Pi under the field, so the deck stands right behind the hand dispenser and both lanes fit in the field's 260.
pf_pi_bay   = false;          // true: the deck behind the Pi bay as built (#113)
pf_gap      = 2;              // hand dispenser's back (the 4023, 5 out) .. the deck's front ears
pf_deck_dy  = pf_pi_bay ? bay_y[1] - dk_front : back_out + 5 + pf_gap - (dk_front - 1.4);   // deck frame -> this one
pf_lanes    = [card_yc, card_yc + pf_deck_dy];   // card lanes' centres (y): hand dispenser, deck dispenser
pf_garage   = [gar_x[0] - wall_t, dk_gar_x[0] - wall_t];   // garages' outer ends (x): hand (-112), deck (-107.5)

// --- Field --------------------------------------------------------------------------------------------------------
// Raised to the belts: a card leaving a dispenser drops 0.5 onto it. The mat (Dev: 240 × 260) lies left of the
// garages; per lane an apron runs on under the garage to the roller frame, where the card comes out.
pf_top      = belt_top - 0.5;          // field's top face
pf_t        = 4;                       // tile thickness
pf_mat      = [240, 260];              // X (towards the dispensers) × Y
pf_mat_x    = [min(pf_garage) - 2 - pf_mat[0], min(pf_garage) - 2];
pf_mat_y    = pm((pf_lanes[0] + pf_lanes[1]) / 2, pf_mat[1] / 2);
pf_apron_x1 = frame_x[0] - 0.5;        // apron's end: 0.5 off the roller frame (its belts reach x -64.1)
pf_lane_clr = 0.5;                     // card .. lane guide, per side
pf_guide    = [3, 3];                  // lane guides: width, height (45° lead-in on the inner top edge)
pf_lane_x0  = pf_mat_x[1] - 20;        // guides start this far out on the mat
pf_apron_w  = card[1] + 2 * (pf_lane_clr + pf_guide[0]) + 2;   // apron per lane (y)

// --- Head (the tool on the arm: Dev's "hand", the C) --------------------------------------------------------------
// A thin foot from the arm's axis to a suction cup at its tip, turned about the axis by an MG90S against hard stops at
// 0° (foot along +X: docking) and 90° (+Y: exhaust). Under a garage only the foot and the cup go in.
pf_reach    = 50;            // axis .. cup centre
pf_cup      = [16, 16];      // bellows cup: diameter, tip .. foot's underside ⚠️ buy and measure
pf_press    = 2;             // tip pressed under the card's top on a pick (the bellows give; the model's cup is rigid
                             // and stops at contact)
pf_lift     = 3;             // card lifted this much before the head moves
pf_foot_t   = 8;             // blade thickness (the air channel inside it)
pf_foot_w   = 18;            // blade width
pf_tip      = 12;            // blade past the cup's centre
pf_hub_d    = 24;            // hub round the axis: the horn in a pocket in its top, the tube's socket in its side
pf_hub_z0   = 8;             // hub's underside over the cup tip (deeper than the blade: room for the socket)
pf_stud     = [5, 6.5, 5];   // the cup's stud under the blade: shaft d, head d, length ⚠️ the cup's neck
pf_chan     = 2.5;           // air channel: stud -> blade -> socket
pf_sock     = [3.9, 8];      // tube socket (silicone 4 × 2, pressed in, a drop of silicone): d, depth ⚠️
pf_sock_y   = 5;             // socket and channel off the axis (the horn screw's counterbore on it)
pf_horn_cb  = [4.5, 12];     // horn screw (M2 × 8) from below: counterbore d, depth from the hub's underside
pf_srv_clr  = 0.3;           // servo body in its mount, per side
pf_mount_t  = 3;             // mount's back plate (screwed to the arm's lower end)
pf_turns    = [0, 90];       // the hard stops (°, about +Z)
// Stops: an M3 × 6 cap screw in the hub's top is the pin; it swings through the front, between the mount's two side
// walls, and their front faces stop it at 0° and 90°. The servo is set 3° past each (it presses the pin on the face).
pf_pin      = [10.5, 225, 5.5, 3];   // pin: radius, angle at 0°, head d, head height
pf_wall_x   = [servo_body[1] / 2 + pf_srv_clr, 13.5];   // side walls (x, each side): beside the servo .. outside
pf_rail_z   = [15, 35];      // the arm's M3 holes over its lower end (MGN9: 20 apart; cut it 15 before a hole) ⚠️

// --- Z: the arm ---------------------------------------------------------------------------------------------------
// The arm is an MGN9 rail that moves with the head; its block sits on the X carriage, above everything the head
// passes over. Driven by a TR8 lead 2 (self-locking: the head stays put when the drivers time out).
pf_card_top = pf_top + card_t;                    // a card's top on the field (and on the belts)
pf_hz_low   = pf_card_top;                        // cup tip, lowest: on a card on the field (then pf_press further)
pf_obst     = dk_top + 1;     // highest dispenser part under the head's travel: the deck's upper frame (z 166)
pf_travel   = 4;              // a carried card's underside over it
pf_hz_high  = pf_obst + pf_travel + card_t;       // cup tip at travel height (the card under it)
pf_stroke   = pf_hz_high - pf_hz_low;
pf_mgn9     = [9, 6.5, 20, 10, 39.9];   // rail width, rail height, block width, rail + block height, block length
pf_arm_z0   = pf_cup[1] + pf_foot_t + 2;          // rail's lower end over the cup tip
pf_arm_l    = pf_stroke + pf_mgn9[4] + 5;         // rail length
pf_zblk_z   = pf_hz_high + pf_arm_z0 + 1;         // Z block's lower end: the rail's lower end passes under it

// --- Gantry -------------------------------------------------------------------------------------------------------
// Fixed rails on 4 corner posts (2020), two Y rails (MGN12) on top, the bridge (2020 + MGN12) on their blocks, the X
// carriage on the bridge's front face, the arm in front of it. Everything fixed to the frame stays above pf_obst.
pf_ext      = 20;            // 2020 extrusion
pf_mgn12    = [12, 8, 27, 13, 45.4];   // rail width, rail height, block width, rail + block height, block length
pf_ybeam_z  = pf_hz_high + pf_cup[1] + pf_foot_t + 2;   // Y beams' underside: over the foot at travel height (the
                                                     // foot reaches +X past the right beam)
pf_bridge_z = pf_ybeam_z + pf_ext + pf_mgn12[3];  // bridge beam's underside: on the Y blocks
pf_plate_t  = 5;             // X carriage plate
// The servo's long side along Y, shaft at its front end (-Y): its body runs back from the axis, its back tab 0.5 off
// the mount's back plate on the arm's front face. Narrow in X (what goes towards a garage).
pf_rail_face = servo_body[0] - servo_shaft + (servo_tabs[0] - servo_body[0]) / 2 + 0.5 + pf_mount_t;   // arm's front face (y)
pf_arm_dy   = pf_rail_face + pf_mgn9[3] + pf_plate_t + pf_mgn12[3];   // axis .. bridge's front face
pf_cplate_x = [-60, 15];     // carriage plate, relative to the axis (the Z motor on its -X side)
pf_zmotor   = [42.3, 40];    // 17HS4401: square, body length
pf_zmotor_x = -38;           // its axis, relative to the head's (clear of the mount)
pf_post_clr = 10;            // right posts .. the dispensers

// Head positions (axis, x and y) the jobs need, from the cards' places:
pf_take_x   = idler_x - card[0] / 2;                          // a taken card's centre: pushed out until it leaves the belts
pf_head_px  = pf_wall_x[1];  // head's +X extent from the axis over a garage's floor (the hub, under it, is narrower)
pf_put_x    = pf_garage[1] - 2 - pf_head_px + pf_reach;       // put back: cup as far in as the head clears the deck's garage
pf_recyc_x  = (dk_up_xout + dk_up_xin) / 2;                   // recycle: the card's centre between the upper drums
pf_bury_x   = gar_x[1] - 0.5 - card[0] / 2;                   // bury (proposal): set down 0.5 left of the wall, then slid
pf_bury_dx  = 3.5;                                            //   +X through the wall's window into line with the pile
// Card centres the head must reach: upright (foot at 0°) on the mat and at every dock; exhausted (90°) on the mat.
pf_cx       = [[pf_mat_x[0] + card[0] / 2, pf_bury_x], [pf_mat_x[0] + card[1] / 2, pf_mat_x[1] - card[1] / 2]];
pf_cy       = [[min(pf_mat_y[0] + card[1] / 2, pf_lanes[0]), max(pf_mat_y[1] - card[1] / 2, pf_lanes[1])],
               [pf_mat_y[0] + card[0] / 2, pf_mat_y[1] - card[0] / 2]];
pf_ax       = [min(pf_cx[0][0] - pf_reach, pf_cx[1][0]), max(pf_cx[0][1] - pf_reach, pf_cx[1][1])];   // axis x range
pf_ay       = [min(pf_cy[0][0], pf_cy[1][0] - pf_reach), max(pf_cy[0][1], pf_cy[1][1] - pf_reach)];   // axis y range
pf_ybeam_x  = [pf_ax[0] + pf_cplate_x[0] - pf_ext, pf_ax[1] + pf_bury_dx + pf_cplate_x[1] + pf_ext];   // Y beams' centres
pf_yblock_y = [pf_ay[0] + pf_arm_dy + pf_ext / 2, pf_ay[1] + pf_arm_dy + pf_ext / 2];       // Y blocks' centre range
pf_hand_y   = [-169.1, 81];   // hand dispenser's footprint in y, from its model (with the Pi bay); check_reach checks
pf_deck_y   = [dk_front - 1.4 + pf_deck_dy, back_out + 5 + pf_deck_dy];   // deck's (its ears .. its 4023)
pf_rail_y   = [min(pf_yblock_y[0] - pf_mgn12[4] / 2 - 2, pf_hand_y[0] - pf_post_clr - pf_ext),
               max(pf_yblock_y[1] + pf_mgn12[4] / 2 + 2, pf_deck_y[1] + pf_post_clr + pf_ext)];   // Y beams' ends
