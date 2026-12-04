// Playfield + gantry + head (Phase 5, #95, #125): shared geometry in the hand dispenser's frame. Part files include
// this and turn their piece into print orientation; assembly.scad places everything.
include <../../deck-dispenser/src/deck.scad>
include <pf-params.scad>

// --- Derived ------------------------------------------------------------------------------------------------------
pf_cup_top   = pf_cup[1];                        // heights over the cup tip
pf_foot_top  = pf_cup_top + pf_foot_t;
pf_srv_face  = pf_foot_top + servo_top;          // servo's shaft face (down): the horn between it and the hub
pf_srv_back  = pf_srv_face + servo_body[2];      // its other end (up)
pf_rail_face = servo_body[0] - servo_shaft + pf_srv_clr + pf_mount_t;   // arm rail's mounting face (y from the axis)
pf_zblk_face = pf_rail_face + pf_mgn9[3];        // Z block's top face = carriage plate's front face
pf_by        = pf_arm_dy;                        // bridge beam's front face (y from the axis)
pf_hub_h     = pf_foot_t;

assert(pf_hz_low + pf_foot_top + pf_lift + 2 <= gar_floor[0], "foot doesn't fit the hand's tunnel with a card lifted");
assert(pf_arm_z0 > pf_foot_top, "the foot at 90° runs under the arm's lower end");
assert(pf_zblk_z > pf_obst, "Z block must stay above the dispensers");

function pf_turned(t, p) = [p[0] * cos(t) - p[1] * sin(t), p[0] * sin(t) + p[1] * cos(t)];

// --- Ghosts: the two dispensers as built (their make_model.py) ----------------------------------------------------
module pf_hand_ghost() import("../../dispenser/src/hand-dispenser.stl");
module pf_deck_ghost() translate([0, pf_deck_dy, 0]) import("../../deck-dispenser/src/deck-dispenser.stl");

// --- Field --------------------------------------------------------------------------------------------------------
module pf_field() {
  box(pf_mat_x, pf_mat_y, [pf_top - pf_t, pf_top]);
  for (y = pf_lanes) box([pf_mat_x[1] - 1, pf_apron_x1], pm(y, pf_apron_w / 2), [pf_top - pf_t, pf_top]);
}

// Lane guides: a rib along each card edge, its inner top edge chamfered 45° (the lead-in).
module pf_guides() for (y = pf_lanes, s = [-1, 1]) {
  y0 = y + s * (card[1] / 2 + pf_lane_clr);
  translate([pf_lane_x0, 0, pf_top]) rotate([90, 0, 90]) linear_extrude(pf_apron_x1 - pf_lane_x0)
    polygon(s > 0 ? [[y0, 0], [y0 + pf_guide[0], 0], [y0 + pf_guide[0], pf_guide[1]], [y0 + pf_guide[1], pf_guide[1]]]
                  : [[y0 - pf_guide[0], 0], [y0, 0], [y0 - pf_guide[1], pf_guide[1]], [y0 - pf_guide[0], pf_guide[1]]]);
}

// --- Frame (fixed) ------------------------------------------------------------------------------------------------
module pf_posts() for (x = pf_ybeam_x, y = [pf_rail_y[0], pf_rail_y[1] - pf_ext])
  box(pm(x, pf_ext / 2), [y, y + pf_ext], [table_z, pf_ybeam_z]);
module pf_ybeams() for (x = pf_ybeam_x) box(pm(x, pf_ext / 2), pf_rail_y, [pf_ybeam_z, pf_ybeam_z + pf_ext]);
module pf_yrails() for (x = pf_ybeam_x)
  box(pm(x, pf_mgn12[0] / 2), pf_rail_y, [pf_ybeam_z + pf_ext, pf_ybeam_z + pf_ext + pf_mgn12[1]]);

// --- Gantry (moves with the head: ax, ay = the head's axis) -------------------------------------------------------
module pf_yblocks(ay) for (x = pf_ybeam_x)
  box(pm(x, pf_mgn12[2] / 2), pm(ay + pf_by + pf_ext / 2, pf_mgn12[4] / 2), [pf_ybeam_z + pf_ext + 2, pf_bridge_z]);
module pf_bridge(ay) box([pf_ybeam_x[0] - pf_ext / 2, pf_ybeam_x[1] + pf_ext / 2], [ay + pf_by, ay + pf_by + pf_ext],
                         [pf_bridge_z, pf_bridge_z + pf_ext]);
module pf_xrail(ay) box([pf_ybeam_x[0] + pf_ext / 2, pf_ybeam_x[1] - pf_ext / 2], [ay + pf_by - pf_mgn12[1], ay + pf_by],
                        pm(pf_bridge_z + pf_ext / 2, pf_mgn12[0] / 2));
module pf_xblock(ax, ay) box(pm(ax + (pf_cplate_x[0] + pf_cplate_x[1]) / 2, pf_mgn12[4] / 2),
                             [ay + pf_zblk_face + pf_plate_t, ay + pf_by - 2], pm(pf_bridge_z + pf_ext / 2, pf_mgn12[2] / 2));
module pf_cplate(ax, ay) box([ax + pf_cplate_x[0], ax + pf_cplate_x[1]], [ay + pf_zblk_face, ay + pf_zblk_face + pf_plate_t],
                             [pf_zblk_z, pf_bridge_z + pf_ext]);
module pf_zblock(ax, ay) box(pm(ax, pf_mgn9[2] / 2), [ay + pf_rail_face + 1.5, ay + pf_zblk_face],
                             [pf_zblk_z, pf_zblk_z + pf_mgn9[4]]);
module pf_zmotor(ax, ay) box(pm(ax + pf_zmotor_x, pf_zmotor[0] / 2), [ay + pf_zblk_face - pf_zmotor[0], ay + pf_zblk_face],
                             [pf_zblk_z, pf_zblk_z + pf_zmotor[1]]);
module pf_zscrew(ax, ay) translate([ax + pf_zmotor_x, ay + pf_zblk_face - pf_zmotor[0] / 2, pf_zblk_z + pf_zmotor[1]])
  cylinder(d = 8, h = pf_arm_l + pf_stroke - pf_zmotor[1]);

// --- Head (moves in z too: hz = the cup's tip; t = the foot's turn) -----------------------------------------------
module pf_arm(ax, ay, hz) box(pm(ax, pf_mgn9[0] / 2), [ay + pf_rail_face, ay + pf_rail_face + pf_mgn9[1]],
                              [hz + pf_arm_z0, hz + pf_arm_z0 + pf_arm_l]);
module pf_servo(ax, ay, hz) {
  sy = [ay - servo_shaft, ay - servo_shaft + servo_body[0]];
  box(pm(ax, servo_body[1] / 2), sy, [hz + pf_srv_face, hz + pf_srv_back]);
  tz = hz + pf_srv_face + servo_tabs[2];
  box(pm(ax, servo_body[1] / 2), pm((sy[0] + sy[1]) / 2, servo_tabs[0] / 2), [tz, tz + servo_tabs[1]]);
  translate([ax, ay, hz + pf_foot_top]) cylinder(d = 7, h = servo_top);   // horn's hub and spline
}
// Mount ⚠️ stand-in: walls round the servo from its tabs up, its back wall on the arm.
module pf_mount(ax, ay, hz) {
  sy = [ay - servo_shaft, ay - servo_shaft + servo_body[0]];
  difference() {
    box(pm(ax, servo_body[1] / 2 + pf_srv_clr + pf_mount_t), [(sy[0] + sy[1]) / 2 - servo_tabs[0] / 2, ay + pf_rail_face],
        [hz + pf_srv_face + servo_tabs[2] + servo_tabs[1], hz + pf_srv_back + pf_mount_t]);
    box(pm(ax, servo_body[1] / 2 + pf_srv_clr), [sy[0] - pf_srv_clr, sy[1] + pf_srv_clr], [hz, hz + pf_srv_back + pf_srv_clr]);
  }
}
module pf_foot(ax, ay, hz, t) translate([ax, ay, hz + pf_cup_top]) rotate(t) {
  cylinder(d = pf_hub_d, h = pf_hub_h);
  translate([0, -pf_foot_w / 2, 0]) cube([pf_reach + pf_tip, pf_foot_w, pf_foot_t]);
}
module pf_cup(ax, ay, hz, t) let(c = pf_turned(t, [pf_reach, 0])) translate([ax + c[0], ay + c[1], hz])
  cylinder(d = pf_cup[0], h = pf_cup[1]);
// The card on the cup (its top at the tip), turned with the foot.
module pf_card(ax, ay, hz, t) let(c = pf_turned(t, [pf_reach, 0]))
  translate([ax + c[0], ay + c[1], hz - card_t]) rotate(t) translate([-card[0] / 2, -card[1] / 2, 0])
    cube([card[0], card[1], card_t]);
