// Playfield + gantry + head (Phase 5, #95, #125): shared geometry in the hand dispenser's frame. Part files include
// this and turn their piece into print orientation; assembly.scad places everything.
include <../../deck-dispenser/src/deck.scad>
include <pf-params.scad>

// --- Derived ------------------------------------------------------------------------------------------------------
// The turning servo and its mount, heights over the contact plane, y from the axis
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
pf_zblk_face = pf_rail_face + pf_mgn9[3];        // Z block's top face = carriage plate's front face
pf_by        = pf_arm_dy;                        // bridge beam's front face (y from the axis)
// The grip servo (x along the foot): body, tabs, the posts behind the tabs (2 M2 through the tabs into them)
pf_gsrv_tab  = [pf_gsrv_x - servo_tabs[2] - servo_tabs[1], pf_gsrv_x - servo_tabs[2]];
pf_gpost_x   = [pf_gsrv_tab[0] - 3, pf_gsrv_tab[0]];
pf_gtab_y    = pm((pf_gsrv_y[0] + pf_gsrv_y[1]) / 2, servo_tabs[0] / 2);
pf_gtab_holes = [for (s = [-1, 1]) (pf_gsrv_y[0] + pf_gsrv_y[1]) / 2 + s * servo_tabs[3] / 2];
pf_grip_pick = pf_rk[1];                         // rocker's turn (° about +X): pick (pad out) .. release (frame out)
pf_grip_rel  = -pf_rk[1];

assert(pf_hz_low + pf_foot_top + pf_lift + 2 <= gar_floor[0], "foot doesn't fit the hand's tunnel with a card lifted");
assert(pf_arm_z0 > pf_foot_top, "the foot at 90° runs under the arm's lower end");
assert(pf_zblk_z > pf_obst, "Z block must stay above the dispensers");
assert(pf_foot_top + pf_pin[3] < pf_srv_face, "stop pin under the servo");
assert(pf_tab_y[1] + 0.5 <= pf_rail_face - pf_mount_t, "back tab clear of the back plate");
assert(pf_arm_z0 + pf_rail_z[0] > pf_tab_z[1] + 2, "the arm's lower screw goes into the block over the tabs");
assert(pf_pin_c[0] > -pf_wall_x[1] && pf_pin_c[0] < -pf_wall_x[0], "the pin's top point must meet the left wall's face");
assert(pf_gsrv_x - servo_body[2] >= pf_hub_d / 2 + 2, "grip servo on the hub");
assert(pf_rk_x[0] >= pf_reach - pf_win / 2 + 0.2, "rocker over the ring's back side (it sinks to the ring's top in pick)");
assert(abs(pf_px - pf_reach) + pf_sl_t / 2 <= pf_gel[0] / 2 - 1, "the pad's plate stands on its block");
assert(pf_rk[0] + pf_slot_h <= pf_win / 2 - 0.2, "the pad's plate passes the ring's window");
assert(pf_zc - pf_rk_a - pf_rk_pin[0] / 2 - pf_sl_wall >= 2 * pf_rk_a + pf_gel[1] + pf_pad_b + 0.3,
       "rocker's pin bosses over the pad's block (check_reach sweeps the rest)");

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

// --- Head (moves in z too: hz = the contact plane; t = the foot's turn; g = the rocker's) -----------------------------------------------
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

// Foot (PETG): the hub on the turning servo's horn (screw from below), a blade out to the gripper. The grip servo lies
// on the blade (2 M2 through its tabs into two posts); the bore at the tip guides the stripper's ring; a cross wall over
// the ring guides the sliders' plates (the rocker holds them from behind). Prints as used, its underside on the bed:
// the cross wall bridges between the side walls. The walls' inner and outer faces sit 0.01 inside the blade's: no
// coplanar overlap (parts/CLAUDE.md, gotchas).
module pf_foot_at() let(b = pf_bore / 2, o = b + pf_gwall, gy = [pf_gtab_y[0] - 0.5, pf_gtab_y[1] + 0.5]) difference() {
  union() {
    translate([0, 0, pf_under]) linear_extrude(pf_blade_top - pf_under) difference() {
      union() {
        hull() {
          circle(d = pf_hub_d + 1);
          translate([pf_gpost_x[0] - 0.5, gy[0]]) square([pf_reach - b - 0.3 - (pf_gpost_x[0] - 0.5), gy[1] - gy[0]]);
        }
        translate([pf_reach - o, -o]) square(2 * o);
      }
      translate([pf_reach - b, -b]) square(2 * b);
    }
    // the side and front walls over the blade (its back is the blade's end, under the grip servo)
    translate([0, 0, pf_blade_top - 1]) linear_extrude(pf_gwall_top - pf_blade_top + 1) difference() {
      translate([pf_reach - b, -(o - 0.01)]) square([b + o - 0.01, 2 * (o - 0.01)]);
      translate([pf_reach - b - 1, -(b + 0.01)]) square([2 * b + 1.01, 2 * (b + 0.01)]);
    }
    // cross wall over the ring: the plates slide on its back face
    box([pf_px + pf_sl_t / 2 + pf_slide, pf_px + pf_sl_t / 2 + pf_slide + 2], pm(0, b + pf_gwall / 2),
        [pf_ring_top + 0.5, pf_gwall_top - 0.3]);
    translate([0, 0, pf_blade_top - 1]) cylinder(d = pf_hub_d, h = pf_foot_top - pf_blade_top + 1);
    for (yr = [[pf_gtab_y[0], pf_gsrv_y[0] - pf_srv_clr], [pf_gsrv_y[1] + pf_srv_clr, pf_gtab_y[1]]])
      box(pf_gpost_x, yr, [pf_blade_top - 1, pf_zc + servo_body[1] / 2]);
  }
  // the turning servo's horn: its arm pressed into a pocket in the top (as the hold's lever), its screw from below
  translate([0, 0, pf_foot_top - 1.8]) linear_extrude(1.8 + eps) hull() { circle(d = 7.5); translate([0, -15]) circle(d = 4); }
  translate([0, 0, pf_under - 1]) cylinder(d = 2.5, h = pf_foot_top - pf_under + 2);
  translate([0, 0, pf_under - 1]) cylinder(d = pf_horn_cb[0], h = pf_foot_top - pf_horn_cb[1] - pf_under + 1);
  // the stop pin's pilot (M3 × 6 cap screw from the top)
  translate([pf_pin_c[0], pf_pin_c[1], pf_foot_top - 6]) cylinder(d = screw_pilot, h = 6 + eps);
  // the grip servo's tab screws (M2 × 5 from the tabs' front, -X, into the posts)
  for (y = pf_gtab_holes) hole_x(y, pf_zc, m2_pilot, pf_gpost_x[0] - 1, pf_gpost_x[1] + 1);
}
module pf_foot(ax, ay, hz, t) translate([ax, ay, hz]) rotate(t) pf_foot_at();
// the pin: M3 × 6 cap screw's head on the hub's top
module pf_pin(ax, ay, hz, t) translate([ax, ay, hz]) rotate(t) translate([pf_pin_c[0], pf_pin_c[1], pf_foot_top])
  cylinder(d = pf_pin[2], h = pf_pin[3]);

// Grip servo (MG90S) on the blade, shaft along +X: body, tabs, spline + the horn's hub up to the rocker
module pf_gservo_at() {
  box([pf_gsrv_x - servo_body[2], pf_gsrv_x], pf_gsrv_y, pm(pf_zc, servo_body[1] / 2));
  box(pf_gsrv_tab, pf_gtab_y, pm(pf_zc, servo_body[1] / 2));
  translate([pf_gsrv_x - eps, 0, pf_zc]) rotate([0, 90, 0]) cylinder(d = 7, h = servo_top - 0.5 + eps);
}
module pf_gservo(ax, ay, hz, t) translate([ax, ay, hz]) rotate(t) pf_gservo_at();

// Rocker (PLA), local: flat, z 0 = the horn's face (its back), the pins along x (world Y), the horn's arm towards the
// pad's pin (-x): turned towards release, it swings up, over the ring. The horn's arm cut to pf_horn_l; no centre
// screw: the sliders' plates, 0.5 in front, keep it on the spline. Prints as it lies (the pocket on the bed).
module pf_rocker_at() let(r = pf_rk[0], d = pf_rk_pin[0]) difference() {
  union() {
    linear_extrude(pf_rk_t) hull() {
      circle(d = 9.5);
      translate([-pf_horn_l, 0]) circle(d = 6);
      for (s = [-1, 1]) translate([s * r, 0]) circle(r = pf_rk_pin[0] / 2 + pf_sl_wall);
    }
    for (s = [-1, 1]) translate([s * r, 0, pf_rk_t - eps]) cylinder(d = d, h = 0.5 + pf_sl_t - 0.1 + eps);
  }
  translate([0, 0, -eps]) linear_extrude(1.8 + eps) hull() { circle(d = 7.5); translate([-pf_horn_l, 0]) circle(d = 4); }
}
// placed: local z -> X, x -> Y, y -> Z; turned g about X (g > 0: the pad's pin down = pick)
module pf_rocker_in(g) translate([pf_rk_x[0], 0, pf_zc]) rotate([g, 0, 0]) rotate([90, 0, 90]) pf_rocker_at();
module pf_rocker(ax, ay, hz, t, g) translate([ax, ay, hz]) rotate(t) pf_rocker_in(g);

// The sliders' slots (along X through a plate in the YZ plane): the pin's path relative to the plate, y = s·r·cos(g)
module pf_slot(s) let(r = pf_rk[0], d = pf_rk_pin[0] + 2 * pf_rk_pin[1])
  translate([pf_px - pf_sl_t / 2 - 1, 0, pf_hs]) rotate([0, 90, 0]) linear_extrude(pf_sl_t + 2)
    hull() for (y = [r, r * cos(pf_rk[1])]) translate([0, s * y]) circle(d = d);   // rotate: local x = -z

// Pad slider (PLA), local: its face (the gel's) at z 0; the gel's square on a block, a plate up to the pad's pin (-Y).
// Prints on its face (the block on the bed). gel = the bought gel square (0.2 smaller per side), for the model.
module pf_pad_at(gel = true) let(r = pf_rk[0], g = pf_gel[1]) {
  if (gel) box(pm(pf_reach, pf_gel[0] / 2 - 0.2), pm(0, pf_gel[0] / 2 - 0.2), [0, g]);
  difference() {
    union() {
      box(pm(pf_reach, pf_gel[0] / 2), pm(0, pf_gel[0] / 2), [g, g + pf_pad_b]);
      box(pm(pf_px, pf_sl_t / 2), [-(r + pf_slot_h), -(r * cos(pf_rk[1]) - pf_slot_h)], [g + pf_pad_b - 1, pf_hs + pf_slot_h]);
    }
    pf_slot(-1);
  }
}
// Stripper frame (PLA), local: its face at z 0; the ring round the pad, a column up from its +Y side, a tab over the
// pad's block to the frame's pin (+Y). Prints standing on the column's outer face (+Y down): no overhang but the
// window's top (a 15 bridge).
module pf_frame_at() let(r = pf_rk[0], c0 = pf_win / 2 + 0.3, c1 = pf_ring_o / 2 - 0.01, t0 = r * cos(pf_rk[1]) - pf_slot_h,
                         top = pf_hs + pf_slot_h) difference() {
  union() {
    linear_extrude(pf_ring[1]) difference() {
      translate([pf_reach - pf_ring_o / 2, -pf_ring_o / 2]) square(pf_ring_o);
      translate([pf_reach - pf_win / 2, -pf_win / 2]) square(pf_win);
    }
    translate([pf_px - pf_sl_t / 2, 0, 0]) rotate([90, 0, 90]) linear_extrude(pf_sl_t)
      polygon([[c0, pf_ring[1] - 1], [c1, pf_ring[1] - 1], [c1, top], [t0, top], [t0, pf_tab_bot], [c0, pf_tab_bot]]);
  }
  pf_slot(1);
}
// placed at a rocker turn g: each face at a -/+ r·sin(g)
module pf_pad_in(g) translate([0, 0, pf_rk_a - pf_rk[0] * sin(g)]) pf_pad_at();
module pf_frame_in(g) translate([0, 0, pf_rk_a + pf_rk[0] * sin(g)]) pf_frame_at();
module pf_pad(ax, ay, hz, t, g) translate([ax, ay, hz]) rotate(t) pf_pad_in(g);
module pf_frame(ax, ay, hz, t, g) translate([ax, ay, hz]) rotate(t) pf_frame_in(g);
// The card under the pad (its top at the contact plane), turned with the foot.
module pf_card(ax, ay, hz, t) let(c = pf_turned(t, [pf_reach, 0]))
  translate([ax + c[0], ay + c[1], hz - card_t]) rotate(t) translate([-card[0] / 2, -card[1] / 2, 0])
    cube([card[0], card[1], card_t]);
