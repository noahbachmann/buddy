// Playfield + gantry + head (Phase 5, #95, #125): shared geometry in the hand dispenser's frame. Part files include
// this and turn their piece into print orientation; assembly.scad places everything.
include <../../deck-dispenser/src/deck.scad>
include <pf-params.scad>

// --- Derived ------------------------------------------------------------------------------------------------------
// Head heights over the cup's tip (z 0), y from the axis
pf_cup_top   = pf_cup[1];                        // blade's underside
pf_foot_top  = pf_cup_top + pf_foot_t;
pf_srv_face  = pf_foot_top + servo_top;          // servo's shaft face (down): the horn between it and the hub
pf_srv_back  = pf_srv_face + servo_body[2];      // its other end (up)
pf_srv_y     = [-servo_shaft, servo_body[0] - servo_shaft];   // body
pf_tab_z     = [pf_srv_face + servo_tabs[2], pf_srv_face + servo_tabs[2] + servo_tabs[1]];
pf_tab_y     = pm((pf_srv_y[0] + pf_srv_y[1]) / 2, servo_tabs[0] / 2);
pf_tab_holes = [for (s = [-1, 1]) (pf_srv_y[0] + pf_srv_y[1]) / 2 + s * servo_tabs[3] / 2];
pf_pin_c     = pf_pin[0] * [cos(pf_pin[1]), sin(pf_pin[1])];   // the pin at 0°
pf_stop_y    = pf_pin_c[1] + pf_pin[2] / 2;      // side walls' front faces: they stop the pin at 0° (left) and 90° (right)
pf_wall_z0   = pf_foot_top + 0.5;                // walls' lower ends: over the hub
pf_mount_y0  = pf_tab_y[0] - 1.5;                // mount's front: over the front tab
pf_mount_top = pf_arm_z0 + pf_rail_z[1] + 5;
pf_boss_d    = pf_hub_d - 2;                     // the hub's lower part (the socket in it)
pf_sock_z    = pf_hub_z0 + 4;                    // socket's axis
pf_sock_x    = -pf_boss_d / 2 + pf_sock[1];      // socket's inner end (the channel comes down there)
pf_zblk_face = pf_rail_face + pf_mgn9[3];        // Z block's top face = carriage plate's front face
pf_by        = pf_arm_dy;                        // bridge beam's front face (y from the axis)

assert(pf_hz_low + pf_foot_top + pf_lift + 2 <= gar_floor[0], "foot doesn't fit the hand's tunnel with a card lifted");
assert(pf_arm_z0 > pf_foot_top, "the foot at 90° runs under the arm's lower end");
assert(pf_zblk_z > pf_obst, "Z block must stay above the dispensers");
assert(pf_foot_top + pf_pin[3] < pf_srv_face, "stop pin under the servo");
assert(pf_tab_y[1] + 0.5 <= pf_rail_face - pf_mount_t, "back tab clear of the back plate");
assert(norm([pf_sock_x, pf_sock_y]) - pf_chan / 2 - pf_horn_cb[0] / 2 >= 1.5, "air channel too close to the horn screw");
assert(pf_arm_z0 + pf_rail_z[0] > pf_tab_z[1] + 2, "the arm's lower screw goes into the block over the tabs");
assert(pf_pin_c[0] > -pf_wall_x[1] && pf_pin_c[0] < -pf_wall_x[0], "the pin's top point must meet the left wall's face");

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
// MG90S, shaft down at the axis: body, tabs, horn (its hub on the spline, its arm in the foot's pocket)
module pf_servo_at() {
  box(pm(0, servo_body[1] / 2), pf_srv_y, [pf_srv_face, pf_srv_back]);
  box(pm(0, servo_body[1] / 2), pf_tab_y, pf_tab_z);
  translate([0, 0, pf_foot_top]) cylinder(d = 7, h = servo_top);
}
module pf_servo(ax, ay, hz) translate([ax, ay, hz]) pf_servo_at();

// Mount (PETG): a block over the servo's tabs (2 M2 up into it), the back plate on the arm's lower end (2 M3 through
// the rail into it), two side walls down to the hub whose front faces are the stops. The servo goes in from below.
module pf_mount_at() difference() {
  union() {
    box(pm(0, pf_wall_x[1]), [pf_mount_y0, pf_rail_face], [pf_tab_z[1], pf_mount_top]);
    box(pm(0, pf_wall_x[1]), [pf_rail_face - pf_mount_t, pf_rail_face], [pf_wall_z0, pf_mount_top]);
    for (xr = [pf_wall_x, -[pf_wall_x[1], pf_wall_x[0]]])
      box(xr, [pf_stop_y, pf_rail_face - pf_mount_t + eps], [pf_wall_z0, pf_tab_z[1] + eps]);
  }
  box(pm(0, servo_body[1] / 2 + pf_srv_clr), [pf_srv_y[0] - pf_srv_clr, pf_srv_y[1] + pf_srv_clr],
      [pf_wall_z0 - 1, pf_srv_back + pf_srv_clr]);
  box(pm(0, servo_body[1] / 2 + pf_srv_clr), [pf_tab_y[0] - pf_srv_clr, pf_tab_y[1] + pf_srv_clr], [pf_wall_z0 - 1, pf_tab_z[1]]);
  for (y = pf_tab_holes) hole_z(0, y, m2_pilot, pf_tab_z[1] - 1, pf_tab_z[1] + 7);
  for (z = pf_rail_z) translate([0, pf_rail_face + 1, pf_arm_z0 + z]) rotate([90, 0, 0])
    cylinder(d = screw_pilot, h = pf_rail_face + 1 - (pf_srv_y[1] + pf_srv_clr + 1));
  // the servo's lead: out of the pocket's top at the back, up along the arm
  box(pm(0, 2), [pf_srv_y[1] - 4, pf_rail_face - pf_mount_t + eps], [pf_srv_back - 1, pf_mount_top + 1]);
}
module pf_mount(ax, ay, hz) translate([ax, ay, hz]) pf_mount_at();

// Foot (PETG): hub on the horn (screw from below), a boss under it, a blade out to the cup's stud. Air: stud -> up into
// the blade -> along it -> across -> back along the socket's line -> down into the boss -> the tube's socket in its
// side (away from the blade).
// Prints upside down (its top on the bed): horizontal channels are teardrops pointing down in use.
module pf_foot_at() difference() {
  ch = pf_cup_top + pf_foot_t / 2;               // channel's height
  union() {
    translate([0, 0, pf_hub_z0]) cylinder(d = pf_boss_d, h = pf_cup_top - pf_hub_z0 + 1);   // narrower: no shared side face
    translate([0, 0, pf_cup_top]) linear_extrude(pf_foot_t) union() {   // one top face: no coplanar union
      circle(d = pf_hub_d);
      hull() { circle(d = pf_foot_w); translate([pf_reach + pf_tip - pf_foot_w / 2, 0]) circle(d = pf_foot_w); }
    }
    // the stud: a head with 45° chamfers (the cup's neck snaps over it), the shaft into the blade
    translate([pf_reach, 0, pf_cup_top - pf_stud[2]]) let(r = pf_stud[0] / 2, R = pf_stud[1] / 2)
      rotate_extrude() polygon([[0, 0], [R - 0.5, 0], [R, 0.5], [r, 0.5 + R - r], [r, pf_stud[2] + 1], [0, pf_stud[2] + 1]]);
  }
  // horn: its arm pressed into a pocket in the top (as the hold's lever), its screw from below
  translate([0, 0, pf_foot_top - 1.8]) linear_extrude(1.8 + eps) hull() { circle(d = 7.5); translate([0, -15]) circle(d = 4); }
  translate([0, 0, pf_hub_z0 - 1]) cylinder(d = 2.5, h = pf_foot_top - pf_hub_z0 + 2);
  translate([0, 0, pf_hub_z0 - 1]) cylinder(d = pf_horn_cb[0], h = pf_horn_cb[1] + 1);
  // the stop pin's pilot (M3 × 6 cap screw from the top)
  translate([pf_pin_c[0], pf_pin_c[1], pf_foot_top - 6]) cylinder(d = screw_pilot, h = 6 + eps);
  // air
  // where two bores meet, one is 0.4 wider and the other runs 0.3 past its axis: equal bores crossing, or an end on
  // an axis plane, touch along edges and pinch the mesh
  translate([pf_reach, 0, pf_cup_top - pf_stud[2] - 1]) cylinder(d = pf_chan + 0.4, h = ch - pf_cup_top + pf_stud[2] + 1);
  o = pf_chan / 2 + 0.3;
  hole_x(0, ch, pf_chan, pf_sock_y + pf_chan - o, pf_reach, tip = -1);
  hole_y(pf_sock_y + pf_chan, ch, pf_chan + 0.4, -o, pf_sock_y + o);   // wider (and round): the X channels end inside it
  hole_x(pf_sock_y, ch, pf_chan, pf_sock_x - o, pf_sock_y + pf_chan + o, tip = -1);
  translate([pf_sock_x, pf_sock_y, pf_sock_z]) cylinder(d = pf_chan + 0.4, h = ch + o - pf_sock_z);
  hole_x(pf_sock_y, pf_sock_z, pf_sock[0], -pf_boss_d / 2 - 1, pf_sock_x + pf_chan / 2, tip = -1);
}
module pf_foot(ax, ay, hz, t) translate([ax, ay, hz]) rotate(t) pf_foot_at();
// the pin: M3 × 6 cap screw's head on the hub's top
module pf_pin(ax, ay, hz, t) translate([ax, ay, hz]) rotate(t) translate([pf_pin_c[0], pf_pin_c[1], pf_foot_top])
  cylinder(d = pf_pin[2], h = pf_pin[3]);
module pf_cup(ax, ay, hz, t) let(c = pf_turned(t, [pf_reach, 0])) translate([ax + c[0], ay + c[1], hz])
  cylinder(d = pf_cup[0], h = pf_cup[1] - pf_stud[2]);
// The card on the cup (its top at the tip), turned with the foot.
module pf_card(ax, ay, hz, t) let(c = pf_turned(t, [pf_reach, 0]))
  translate([ax + c[0], ay + c[1], hz - card_t]) rotate(t) translate([-card[0] / 2, -card[1] / 2, 0])
    cube([card[0], card[1], card_t]);
