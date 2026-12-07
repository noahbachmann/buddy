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
pf_garage   = [gar_x[0] - wall_t, dk_gar_x[0] - wall_t];   // garages' outer ends (x): hand (-89), deck (-107.5)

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
// A foot from the arm's axis to a gripper at its tip, turned about the axis by an MG90S against hard stops at 0° (foot
// along +X: docking) and 90° (+Y: exhaust). Under a garage only the foot's tip goes in.
// Gripper (Dev 2026-12-04, instead of suction): a sticky gel pad inside a stripper frame, both on one servo. A second
// MG90S lies on the foot, shaft along +X; a rocker on its horn carries two pins on opposite sides, each in a slot of a
// slider: turned one way the pad comes out under the frame (pick, carry), the other way the frame comes out past the
// pad and peels the card off (release, idle: the pad stays clean). The card's top stays at the contact plane (z 0)
// either way.
pf_reach    = 54;            // axis .. pad centre: the grip servo (28.2 long with its gear boss) behind the ring, 2 off the hub
pf_gel      = [15, 2];       // gel pad: square side, thickness ⚠️ the sheet (washable PU "nano" gel tape)
pf_pad_b    = 2;             // pad slider's block over the gel
pf_ring     = [3.5, 5];      // stripper frame round the pad: ring width (the rocker stays over its window), height (its guide in the foot's bore)
pf_slide    = 0.15;          // sliding fits, per side (PLA in PETG): block in the ring, ring in the bore ⚠️
pf_sl_t     = 3;             // the sliders' plates (in one YZ plane, the rocker's pins in their slots)
pf_rk       = [4.5, 32];     // rocker: pins' radius, turn each way (°): stroke 2 · r · sin = 4.8 between the faces
pf_rk_pin   = [3, 0.2];      // its pins (printed on it): d, play per side in the slots
pf_rk_t     = 3.5;           // rocker thickness (the horn's arm in a 1.8 pocket in its back)
pf_horn_l   = 5;             // the horn's arm cut to this (hole centre .. tip circle): it sweeps over the pad ⚠️
pf_sl_wall  = 1.2;           // round a slot
pf_gwall    = 2;             // the foot's walls round the bore
pf_under    = 2;             // the foot's underside over the contact plane (a card under it bows down, not up)
pf_press    = 0.5;           // pad pressed into the card on a pick (the gel gives; the model's pad is rigid and stops
                             // at contact)
pf_lift     = 3;             // card lifted this much before the head moves
pf_hub_d    = 24;            // hub round the axis: the turning servo's horn in a pocket in its top
pf_horn_cb  = [4.5, 4];      // horn screw (M2 × 8) from below: counterbore d, hub left over it
pf_srv_clr  = 0.3;           // servo body in its mount, per side
pf_mount_t  = 3;             // mount's back plate (screwed to the arm's lower end)
pf_turns    = [0, 90];       // the hard stops (°, about +Z)
// Gripper, derived (head frame: x from the axis along the foot at 0°, y across, z from the contact plane = the pad's
// face in pick = the frame's face in release)
pf_rk_a     = pf_rk[0] * sin(pf_rk[1]);       // each slider's travel either way from the middle
pf_win      = pf_gel[0] + 2 * pf_slide;       // ring's window (the pad's block slides in it)
pf_ring_o   = pf_win + 2 * pf_ring[0];        // ring's outer side
pf_bore     = pf_ring_o + 2 * pf_slide;       // the foot's bore (the ring slides in it)
pf_tip      = pf_bore / 2 + pf_gwall;         // foot past the pad's centre
pf_slot_h   = pf_rk_pin[0] / 2 + pf_rk_pin[1] + pf_sl_wall;   // a slot's centre .. its plate's edge
pf_tab_bot  = 2 * pf_rk_a + pf_gel[1] + pf_pad_b + 0.5;   // frame's tab over its face: clear of the pad's block (release)
pf_hs       = pf_tab_bot + pf_slot_h;         // slot centres over each slider's face
pf_zc       = pf_hs + pf_rk_a;                // the grip servo's shaft
pf_gsrv_x   = pf_reach - pf_bore / 2 - 0.5;   // its top face (x): behind the ring
pf_rk_x     = [pf_gsrv_x + servo_top, pf_gsrv_x + servo_top + pf_rk_t];   // rocker: the horn's face .. front
pf_px       = pf_rk_x[1] + 0.5 + pf_sl_t / 2; // the plates' plane (x): 0.5 off the rocker (keeps it on the spline)
pf_ring_top = 2 * pf_rk_a + pf_ring[1];       // ring's top at its highest (pick)
pf_plate_top = 2 * pf_rk_a + pf_hs + pf_slot_h;   // plates' top at their highest
pf_gwall_top = pf_plate_top + 0.5;
pf_blade_top = pf_zc - servo_body[1] / 2;     // the grip servo lies on it, body to +Y
pf_gsrv_y   = [-servo_shaft, servo_body[0] - servo_shaft];
pf_rk_top   = pf_zc + max(pf_horn_l * sin(pf_rk[1]) + 3, pf_rk_a + pf_slot_h, 4.75);   // its highest point, turned
pf_foot_top = max(pf_zc + servo_body[1] / 2, pf_rk_top, pf_gwall_top);   // the head's top under a garage (the hub's top)

// Stops: an M3 × 6 cap screw in the hub's top is the pin; it swings through the front, between the mount's two side
// walls, and their front faces stop it at 0° and 90°. The servo is set 3° past each (it presses the pin on the face).
pf_pin      = [10.5, 225, 5.5, 3];   // pin: radius, angle at 0°, head d, head height
pf_wall_x   = [servo_body[1] / 2 + pf_srv_clr, 13.5];   // side walls (x, each side): beside the servo .. outside
pf_rail_z   = [15, 35];      // the arm's M3 holes over its lower end (MGN9: 20 apart; cut it 15 before a hole) ⚠️

// --- Z: the arm ---------------------------------------------------------------------------------------------------
// The arm is an MGN9 rail that moves with the head; its block sits on the X carriage, above everything the head
// passes over. Driven by a TR8 lead 2 (self-locking: the head stays put when the drivers time out).
pf_card_top = pf_top + card_t;                    // a card's top on the field (and on the belts)
pf_hz_low   = pf_card_top;                        // contact plane, lowest: on a card on the field (then pf_press further)
pf_obst     = dk_top + 1;     // highest dispenser part under the head's travel: the deck's upper frame (z 166)
pf_travel   = 4;              // a carried card's underside over it
pf_hz_high  = pf_obst + pf_travel + card_t;       // contact plane at travel height (the card under it)
pf_stroke   = pf_hz_high - pf_hz_low;
pf_mgn9     = [9, 6.5, 20, 10, 39.9];   // rail width, rail height, block width, rail + block height, block length
pf_arm_z0   = pf_foot_top + 2;                    // rail's lower end over the contact plane
pf_arm_l    = pf_stroke + pf_mgn9[4] + 5;         // rail length
pf_zblk_z   = pf_hz_high + pf_arm_z0 + 1;         // Z block's lower end: the rail's lower end passes under it

// --- Gantry -------------------------------------------------------------------------------------------------------
// Fixed rails on 4 corner posts (2020), two Y rails (MGN12) on top, the bridge (2020 + MGN12) on their blocks, the X
// carriage on the bridge's front face, the arm in front of it. Everything fixed to the frame stays above pf_obst.
pf_ext      = 20;            // 2020 extrusion
pf_mgn12    = [12, 8, 27, 13, 45.4];   // rail width, rail height, block width, rail + block height, block length
pf_ybeam_z  = pf_hz_high + pf_foot_top + 2;       // Y beams' underside: over the foot at travel height (the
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
pf_put_x    = pf_garage[1] - 2 - pf_head_px + pf_reach;       // put back: pad as far in as the head clears the deck's garage
pf_recyc_x  = (dk_up_xout + dk_up_xin) / 2;                   // recycle: the card's centre between the upper drums
pf_bury_off = 2;                                              // bury (#127): set down this far left of the box's left wall,
pf_bury_x   = gar_x[1] - pf_bury_off - card[0] / 2;           //   onto the held pile in its pocket (the head's hub over
pf_bury_dx  = divider_x - tray_stroke - (gar_x[1] - pf_bury_off);   // the garage's tunnel, #133), then slid +X through
                                                              //   the wall's window onto the pile's footprint (right edge x 1.5)
pf_bury_z   = tray_top + post[2] + 0.5;   // the card's underside at the bury, lowest: over the pocket's posts (#133); on
                                          // an empty tray it drops the last 3 when let go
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
