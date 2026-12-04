// Deck dispenser (Phase 4, #94, #118): shared geometry in the hand dispenser's frame. Part files include this and turn
// their piece into print orientation. The hand's lib brings the roller (back plate, drums, motor gear, belts, pins,
// 4023), the hold's pinion and 4023 mount, the lift's TR8 nut, motor and coupling, and every fit.
include <../../dispenser/src/lib.scad>
include <deck-params.scad>

// --- Bottom roller: the hand's, with room for the lift's fingers -----------------------------------------
// Drive drum: necks under the fingers (45° shoulders: the drum prints standing). Local z = drum_y[0] - y (drum_tf).
module dk_drive_drum() difference() {
  drum(true);
  R = rim_r + 1;
  for (y = dk_lf_ys) let(zc = drum_y[0] - y, h = dk_neck_w / 2)
    rotate_extrude() polygon([[dk_neck_r, zc - h], [R, zc - h - (R - dk_neck_r)], [R, zc + h + (R - dk_neck_r)],
                              [dk_neck_r, zc + h]]);
}
// Frame: grooves in the bed's top under the fingers (they dip 1 under the belt top at the lift's lowest).
module dk_frame() difference() {
  frame();
  for (y = dk_lf_ys) box([dk_lf_x0 - dk_groove[0], frame_x[1] + 1], pm(y, dk_lf_w / 2 + dk_groove[0]),
                         [dk_low - dk_lf_t - dk_groove[1], bed_top + 1]);
  dk_front_seat(idler_x, drum_z, false);   // the idler's stub (cross drive): its front pin hole and boss go with it
}
// Pins: the hand's, without the idler's front pin (its stub turns with it instead).
module dk_pins() {
  for (x = axle_xs) hole_y(x, drum_z, pin[0], back_pin_y[0], back_pin_y[1]);
  hole_y(drive_x, drum_z, pin[0], front_pin_y[0], front_pin_y[1]);
}
// 685 seat in a front plate for a stub, from the inner face (also takes a boss there) to a lip at the outer face that
// holds the outer race. garage: teardrop to +X (it prints on its rear wall), else to -Z (the frame prints upside down).
// The frame's seat breaks 0.05 through its top (bed_top 5.5 over the axis): that face lies on the bed in print.
module dk_front_seat(x, z, garage) let(s = bearing[1] + press, y0 = front_y[0] + 1, y1 = front_y[1] + boss + 0.5) {
  if (garage) { hole_yx(x, z, s, y0, y1); hole_yx(x, z, dk_lip_d, front_y[0] - 1, y0 + eps); }
  else { hole_y(x, z, s, y0, y1, -1); hole_y(x, z, dk_lip_d, front_y[0] - 1, y0 + eps, -1); }
}
// Stub drum (cross drive): the bottom idler and the upper outer drum. The hand's idler drum (grooves, back bearing on
// the fixed back pin, its pocket) with a dowel pressed into its front end instead of the front bearing: the dowel turns
// with it in a 685 in the front plate and carries the pulley. A boss on the front end runs on that bearing's inner
// race. Prints standing, back end down (the dowel's socket opens upwards).
module dk_stub_drum() let(seat = bearing[1] + press, pd = pin_pocket[0]) difference() {
  union() {
    cylinder(r = rim_r, h = drum_len);
    translate([0, 0, drum_len - eps]) cylinder(d = boss_d, h = boss + eps);
  }
  for (y = cord_ys) translate([0, 0, drum_y[0] - y]) rotate_extrude() translate([groove_root + groove_r, 0]) teardrop2d(2 * groove_r, 1);
  translate([0, 0, -eps]) cylinder(d = seat, h = bearing[2] + eps);
  translate([0, 0, bearing[2] - eps]) cylinder(d1 = seat, d2 = pd, h = (seat - pd) / 2 + eps);
  translate([0, 0, bearing[2]]) cylinder(d = pd, h = back_pocket - bearing[2]);
  translate([0, 0, back_pocket - eps]) cylinder(d1 = pd, d2 = 0, h = pd / 2);
  translate([0, 0, drum_len + boss - dk_stub_in - 0.5]) cylinder(d = dk_stub_fit, h = dk_stub_in + 0.5 + 1);
}
// Cross drive pulley: the 80 × 3 cord half in its groove (the drums' teardrop profile). Pressed onto the stub.
// Local z 0 = the front plate's side; prints flat, that face down.
module dk_x_pulley() difference() {
  cylinder(r = dk_x_rim, h = dk_x_w);
  translate([0, 0, dk_x_w / 2]) rotate_extrude() translate([dk_x_root + groove_r, 0]) teardrop2d(2 * groove_r, 1);
  translate([0, 0, -1]) cylinder(d = dk_stub_fit, h = dk_x_w + 2);
}
dk_x_axes = [[idler_x, drum_z], [dk_up_xout, dk_up_z]];
module dk_x_pulleys() for (p = dk_x_axes) translate([p[0], dk_x_y[1], p[1]]) rotate([90, 0, 0]) dk_x_pulley();
module dk_x_stubs() for (p = dk_x_axes) hole_y(p[0], p[1], dk_stub[0], dk_stub_y[0], dk_stub_y[1]);
module dk_x_belt() translate([0, dk_x_cy + cord_s / 2, 0]) rotate([90, 0, 0]) linear_extrude(cord_s) difference() {
  hull() for (p = dk_x_axes) translate(p) circle(r = dk_x_root + cord_s);
  hull() for (p = dk_x_axes) translate(p) circle(r = dk_x_root);
}
// Left gate: the hand's, plus a lead-in on its outer face (a single card is fed in under it: put back, #99's problem).
// Square inside: it holds the second card back on a draw.
module dk_gate() difference() {
  gate();
  bz = belt_top + gate_gap;
  translate([0, back_y[0] - 0.5, 0]) rotate([90, 0, 0]) linear_extrude(back_y[0] - 0.5 - (front_y[1] + 0.5))
    polygon([[-1, bz + slit_lead[0] + tan(slit_lead[1])], [lead_l, bz], [lead_l, bz - 1], [-1, bz - 1]]);
}
module dk_gate_placed() translate([gate_xs[0], 0, 0]) dk_gate();

// --- Lift: riser + fingers + nut tab, one part. Top = the fingers' top. --------------------------------
// One side profile (x, z) across the lift's depth: fingers' layer, the riser on it, the tab right of it. Between the
// fingers one cut removes the finger layer up to the riser's left face and to the tab (it makes those faces: no
// coplanar unions). Prints as placed, finger layer down.
module dk_lift(top) let(b = top - dk_lf_t, r = dk_riser_x, h = dk_riser_h)
  difference() {
    translate([0, dk_lift_y[1], 0]) rotate([90, 0, 0]) linear_extrude(dk_lift_y[1] - dk_lift_y[0])
      polygon([[dk_lf_x0, b], [dk_tab_x1, b], [dk_tab_x1, top], [r[1], top], [r[1], top + h], [r[0], top + h], [r[0], top],
               [dk_lf_x0, top]]);
    // between and beside the fingers (the cut's top just left of the riser rises off the finger tops' plane)
    gaps = concat([[dk_lift_y[0] - 1, dk_lf_ys[0] - dk_lf_w / 2]],
                  [for (i = [0 : len(dk_lf_ys) - 2]) [dk_lf_ys[i] + dk_lf_w / 2, dk_lf_ys[i + 1] - dk_lf_w / 2]],
                  [[dk_lf_ys[len(dk_lf_ys) - 1] + dk_lf_w / 2, dk_lift_y[1] + 1]]);
    for (g = gaps) translate([0, g[1], 0]) rotate([90, 0, 0]) linear_extrude(g[1] - g[0])
      polygon([[dk_lf_x0 - 1, b - 1], [dk_tab_x0, b - 1], [dk_tab_x0, top], [r[0], top], [r[0] - 0.01, top + 1],
               [dk_lf_x0 - 1, top + 1]]);
    // finger tips: 45° on top (a card dropping onto a low lift slides off the tip, not onto its edge)
    translate([0, dk_lift_y[1] + 1, 0]) rotate([90, 0, 0]) linear_extrude(card[1] + 2)
      polygon([[dk_lf_x0 - 1, top - 2], [dk_lf_x0 + 1, top], [dk_lf_x0 - 1, top + 1]]);
    // screw through, the nut's 4 pegs pressed into the tab from below
    translate([dk_axis[0], dk_axis[1], b - 1]) cylinder(d = lift_holes[0], h = dk_lf_t + 2);
    for (o = [[-1, 0], [1, 0], [0, -1], [0, 1]] * lift_holes[1])
      translate([dk_axis[0] + o[0], dk_axis[1] + o[1], b - 1]) cylinder(d = peg_d + 2 * fit_press, h = dk_lf_t + 2);
  }
// bought and printed parts on the screw
module dk_lift_nut(top) translate([dk_axis[0], dk_axis[1], top - dk_lf_t - nut_len]) lift_nut_outside();
module dk_lift_tf() translate([dk_axis[0], dk_axis[1], floor_bot]) children();
module dk_lift_motor() dk_lift_tf() m44_local();
module dk_lift_coupling() dk_lift_tf() coupling_local();
module dk_lift_screw() dk_lift_tf() translate([0, 0, m44_shaft[1]]) cylinder(d = 8, h = lead_len);

// --- Comb: plate in the garage, fingers through the left wall, rack bar into a channel in the back block ---------
// c = 1: in (fingers under the deck) .. 0: out (in the garage). One outline (no coplanar faces), rack on top.
function dk_comb_dx(c) = -(1 - c) * dk_stroke;
module dk_comb(c = 1) translate([dk_comb_dx(c), 0, 0]) difference() {
  union() {
    translate([0, 0, tray_bot]) linear_extrude(tray_t) union() {
      translate([dk_plate_x0, dk_cf_front]) square([dk_plate_x1 - dk_plate_x0, dk_bar_y[1] - dk_cf_front]);
      translate([dk_plate_x0, dk_cf_front - dk_tab_w]) square([tab_len, dk_tab_w + 1]);
      for (y = dk_cf_ys) translate([dk_plate_x1 - 1, y - dk_cf_w / 2]) square([dk_comb_in - (dk_plate_x1 - 1), dk_cf_w]);
      translate([dk_plate_x1 - 1, dk_bar_y[0]]) square([dk_rack_x1 - (dk_plate_x1 - 1), dk_bar_y[1] - dk_bar_y[0]]);
    }
    let(n = ceil((dk_rack_x1 - dk_plate_x0) / (PI * gear_mod)))
      translate([(dk_plate_x0 + dk_rack_x1) / 2, rack_py, tray_top - eps]) linear_extrude(rack_up + eps)
        rack2d(mod = gear_mod, teeth = n, backing = rack_base);
  }
  // the rack's ends trimmed to the bar
  for (x = [[dk_plate_x0 - 20, dk_plate_x0 + 0.01], [dk_rack_x1 - 0.01, dk_rack_x1 + 20]]) box(x, [rack_y[0] - 2, tray_yb + 2], [tray_top - 1, tray_top + rack_up + 1]);
  // finger tips: 45° on top, they slide in under the deck's bottom card
  translate([0, dk_bar_y[0], 0]) rotate([90, 0, 0]) linear_extrude(dk_bar_y[0] - (dk_cf_front - 1))
    polygon([[dk_comb_in - 2, tray_top + 1], [dk_comb_in + 1, tray_top + 1], [dk_comb_in + 1, tray_top - 2]]);
}

// --- Garage + upper roller frame: one part on the left wall's outer face ----------------------------------
// Garage: floor, front and back walls, rear wall, roof, the rail over the comb's tabs; the comb's 4023 on a mount
// under the floor (the hold's: same pinion, same place). Upper frame on the roof: front and back plates for the two
// upper drums (pins pressed in from outside; the outer drum's front stub in a 685: cross drive), shelves over
// the drums that keep a card on the belts to ± 0.5. Ears front and back, M3 through the left wall. Prints on its rear
// wall (+X up): walls, plates and rail grow straight up; ears and the motor mount get 45° backs.
dk_shelf_t = thin;           // back shelf's wall
dk_pin_fit = pin_hole - 0.1;   // upper frame: pins pressed (nothing else holds them) ⚠️ horizontal 4.95, untested
module dk_up_tf(x) translate([x, drum_y[0], dk_up_z]) rotate([90, 0, 0]) children();
module dk_garage() difference() {
  x0 = dk_gar_x[0] - wall_t; x1 = lw_out; i = 0.01;   // plates inset 0.01: no face in the garage's outer planes
  rf = dk_gar_top + wall_t;
  pz = dk_top + 1;
  union() {
    box([x0, x1], dk_gar_out, [slide_z - wall_t, rf]);
    for (yr = [[dk_gar_out[0] + i, front_y[1]], [back_y[0], back_y[1]]]) box([x0 + i, x1 - i], yr, [rf - 0.5, pz]);
    // shelves over the drums: the card's sides, ± 0.5 (front: the plate's step; back: a block to the plate)
    box([x0 + i, x1 - i], [front_y[1] - 0.5, dk_front_y], [dk_slot_z[0], pz]);
    box([x0 + i, x1 - i], [dk_back_y, dk_back_y + dk_shelf_t], [dk_slot_z[0], pz]);
    box([x0 + i, x1 - i], [dk_back_y + dk_shelf_t - 0.5, back_y[0] + 0.5], [pz - dk_shelf_t, pz]);
    for (s = [0, 1]) let(yw = dk_gar_out[s], d = s == 0 ? -1 : 1, e = dk_ear[0], t = dk_ear[1])
      translate([0, 0, dk_ear_z[0] - 6]) linear_extrude(dk_ear_z[1] - dk_ear_z[0] + 12)
        polygon([[x1, yw - d], [x1, yw + d * e], [x1 - t, yw + d * e], [x1 - t - e - 1, yw - d]]);
    hull() {   // comb motor's mount under the floor, 45° towards the rear
      box(mount_x, mount_y, [m23_face, slide_z - 1]);
      box([mount_x[0] - 9, mount_x[0] - 8.99], [mount_y[0], dk_gar_out[1] - eps], [slide_z - wall_t, slide_z - 1]);
    }
  }
  // inside: the rail over the tabs left standing at the front
  box([dk_gar_x[0], x1 + 1], dk_gar_y, [slide_z, dk_rail_z]);
  box([dk_gar_x[0], x1 + 1], [dk_cf_front - 0.5, dk_gar_y[1]], [slide_z, dk_gar_top]);
  box([dk_gar_x[0], x1 + 1], dk_gar_y, [dk_rail_z + rail[0], dk_gar_top]);
  // shelves: 45° lead-in on their inner top edges (a card dropped by the hand slides between them)
  for (s = [0, 1]) let(y = s == 0 ? dk_front_y : dk_back_y, d = s == 0 ? -1 : 1)
    translate([x0 - 1, 0, 0]) rotate([90, 0, 90]) linear_extrude(x1 - x0 + 2)
      polygon([[y - d, pz - 3], [y + d * 3, pz + 1], [y - d, pz + 1]]);
  // comb 4023: boss pocket, shaft, 4 M3 with their heads sunk (from inside; holes in the roof over the front two)
  hole_zx(pin_x, pin_y, motor_boss[0] + 0.6, m23_face - 1, m23_face + motor_boss[1] + 0.2);
  hole_zx(pin_x, pin_y, 7, m23_face - 1, slide_z + 1);
  for (o = motor_hole_offs4()) let(x = pin_x + o[0], y = pin_y + o[1]) {
    hole_zx(x, y, screw_clear, m23_face - 1, slide_z + 1);
    hole_zx(x, y, 6.5, slide_z - 3.3, slide_z + 1);
    if (y < dk_gar_y[1]) hole_zx(x, y, 7, dk_gar_top - 1, rf + 1);
  }
  // pinion: its hub (up to the shaft's tip) through the roof and the back plate's foot; the set screw from behind
  hole_zx(pin_x, pin_y, pin_hub + 1, dk_gar_top - 1, m23_tip + 1);
  // upper drums: pins pressed through the plates (outer drum: back only, its stub turns in a 685 in the front plate)
  hole_yx(dk_up_xin, dk_up_z, dk_pin_fit, dk_gar_out[0] - 1, front_y[1] + 1);
  for (x = [dk_up_xin, dk_up_xout]) hole_yx(x, dk_up_z, dk_pin_fit, back_y[0] - 1, back_y[1] + 1);
  dk_front_seat(dk_up_xout, dk_up_z, true);
  // bolts through the ears (vertical in print)
  for (y = dk_ear_y, z = dk_ear_z) translate([x1 - dk_ear[1] - 1, y, z]) rotate([0, 90, 0]) cylinder(d = screw_clear, h = dk_ear[1] + 2);
}
// bosses on the plates' inner faces: touch only the bearings' inner races (not at the outer drum's front: it turns)
module dk_up_bosses() {
  translate([dk_up_xin, front_y[1] - eps, dk_up_z]) rotate([-90, 0, 0]) cylinder(d = boss_d, h = boss + eps);
  for (x = [dk_up_xin, dk_up_xout]) translate([x, back_y[0] + eps, dk_up_z]) rotate([90, 0, 0]) cylinder(d = boss_d, h = boss + eps);
}
module dk_garage_part() union() { dk_garage(); difference() { dk_up_bosses();
  for (x = [dk_up_xin, dk_up_xout]) hole_yx(x, dk_up_z, dk_pin_fit, front_y[0], back_y[1] + 1); } }

module dk_up_belts() for (y = cord_ys) translate([0, y + cord_s / 2, 0]) rotate([90, 0, 0])
  linear_extrude(cord_s) difference() {
    hull() for (x = [dk_up_xin, dk_up_xout]) translate([x, dk_up_z]) circle(r = cord_out);
    hull() for (x = [dk_up_xin, dk_up_xout]) translate([x, dk_up_z]) circle(r = groove_root);
  }
module dk_up_pins() {
  hole_y(dk_up_xin, dk_up_z, pin[0], front_pin_y[0], front_pin_y[1]);
  for (x = [dk_up_xin, dk_up_xout]) hole_y(x, dk_up_z, pin[0], back_y[1] - pin[1], back_y[1]);
}

// --- Case: printed in one piece, on its back like the hand's. Built past its outer faces and the top, then one cut
// makes them (no coplanar unions). ----------------------------------------------------------------------------
dk_out = [[lw_out, dk_wall_x[1]], [dk_front, back_out], [dk_table, dk_top]];   // outer bounds
module dk_case_raw() {
  big = 5;
  xs = [lw_out - big, dk_wall_x[1] + big];
  ys = [dk_front - big, back_out + big];
  box([left_wall[1], xs[1]], ys, [floor_bot, floor_top]);                          // floor (the frame's foot left of it)
  box([xs[0], left_wall[1]], ys, [left_wall_bottom, dk_top + big]);               // left wall, open under it
  box([dk_wall_x[0], xs[1]], ys, [floor_bot + 0.5, dk_top + big]);                // right wall
  box(xs, [back_wall, ys[1]], [floor_bot + 0.5, dk_top + big]);                   // back wall
  // back block, deck part: behind the cards from just under the belt top (from x 0.2 below the left wall: the gate)
  translate([0, back_wall + 0.5, 0]) rotate([90, 0, 0]) linear_extrude(back_wall + 0.5 - dk_back_y)
    polygon([[0.2, dk_bord_z0], [dk_block_x + 0.3, dk_bord_z0], [dk_block_x + 0.3, dk_top + big], [-0.5, dk_top + big],
             [-0.5, left_wall_bottom + 0.5], [0.2, left_wall_bottom + 0.5]]);
  box([dk_block_x, dk_wall_x[0] + 0.5], [dk_back_y, back_wall + 0.5], [floor_top - 0.5, dk_top + big]);   // lift tab's side
  box(m23_box[0], [m23_box[1][0] + hold_gap, back_wall + 0.5], [floor_top - 0.5, m23_box[2][0]]);   // 4023's hold
  for (r = dk_feet) box(r, ys, [dk_table, floor_bot + 0.5]);
  dk_skr_standoffs();
}
module dk_case() difference() {
  union() {
    difference() {
      dk_case_raw();
      difference() { box(dk_out[0] + [-20, 20], dk_out[1] + [-20, 20], dk_out[2] + [-20, 20]); box(dk_out[0], dk_out[1], dk_out[2]); }
    }
    dk_switch_pad();
  }
  // 4023 of the bottom roller: window through the back wall, cable channel down through the floor (the hand's)
  box([m23_box[0][0] - m23_window, m23_box[0][1] + m23_window], [back_wall - 1, back_out + 1], [m23_box[2][0] - 1, m23_box[2][1] + m23_window]);
  box([motor_x - cable_slot[0] / 2, motor_x + cable_slot[0] / 2], [m23_box[1][1] - m23_conn[2] - cable_slot[1], back_out + 1],
      [-1, m23_box[2][0] + 1]);
  // the drive drum's gear runs under the back block
  translate([drive_x, drum_y[0] + 2, drum_z]) rotate([90, 0, 0]) cylinder(r = lip_r, h = drum_y[0] + 2 - (dk_back_y - 1));
  // comb: finger slots and the rack bar's slot through the left wall, the bar's channel in the back block
  for (y = dk_cf_ys) box([lw_out - 1, 1], pm(y, dk_cf_w / 2 + dk_slot_clr), [slide_z, tray_top + dk_slot_clr]);
  box([lw_out - 1, dk_rack_x1 + 0.5], dk_chan_y, dk_chan_z);
  // upper slot
  box([lw_out - 1, 1], [dk_slot_y[0], dk_back_y - 0.1], dk_slot_z);
  // front border's grooves (left: in the wall from its bottom; right: from 0.5 into the floor)
  gy = [dk_front_y - dk_border_t - insert_fit, dk_front_y + insert_fit];
  box([-dk_groove_w, 1], gy, [left_wall_bottom - 1, dk_top + 1]);
  box([dk_wall_r - 1, dk_wall_r + dk_groove_w], gy, [floor_top - 0.5, dk_top + 1]);
  // frame to the floor (the hand's screws), lift motor: boss and 4 screws from inside
  for (p = floor_screws) hole_z(p[0], p[1], screw_clear, -1, floor_top + 1);
  hole_z(dk_axis[0], dk_axis[1], m44_boss[0] + 0.6, floor_bot - 1, floor_top + 1);
  for (o = m44_hole_offs) hole_z(dk_axis[0] + o[0], dk_axis[1] + o[1], screw_clear, floor_bot - 1, floor_top + 1);
  // garage ears: front bolts through (nuts inside, in front of the border), back ones into pilots in the back block
  for (z = dk_ear_z) {
    hole_x(dk_ear_y[0], z, screw_clear, lw_out - 1, 1, front = true);
    hole_x(dk_ear_y[1], z, screw_clear, lw_out - 1, left_wall[1] + 0.01, front = true);
    hole_x(dk_ear_y[1], z, screw_pilot, left_wall[1] - 0.5, left_wall[1] + 10, front = true);
  }
  dk_switch_cuts();
}

// Front border: slides down into the side walls' grooves, stands on the floor right of the roller; its card face
// would be a roof with the case on its back. Outline (x, z) extruded along Y; prints flat.
module dk_border() let(f = insert_fit, y0 = dk_front_y - dk_border_t, zt = dk_top, xb = dk_block_x)
  translate([0, dk_front_y, 0]) rotate([90, 0, 0]) linear_extrude(dk_border_t)
    polygon([[0.2, dk_bord_z0], [xb, dk_bord_z0], [xb, floor_top], [dk_wall_r + dk_groove_w - f, floor_top],
             [dk_wall_r + dk_groove_w - f, zt], [-dk_groove_w + f, zt], [-dk_groove_w + f, left_wall_bottom + 0.7],
             [0.2, left_wall_bottom + 0.7]]);

// --- Lift home switch (#100's board), as the hand's: flat on the right wall's inner face, lever edge up, switch end to
// the front; the tab's underside presses the lever at the lift's lowest. Needles in a pocket through the 3 mm wall,
// a pad outside behind it, the PCB on a ledge, 2 border pins from outside; the cable out through the right wall. ----
dk_sw_hole_z = dk_sw_z0 + sw_board[1] - sw_holes[0];
dk_sw_hole_y = [dk_sw_y0 + sw_holes[1], dk_sw_y0 + sw_holes[1] + sw_holes[2]];
dk_sw_conn   = [dk_sw_x - sw_board[2] - 3.5, dk_sw_z0 + sw_board[1] / 2];
module dk_switch_cuts() {
  x0 = dk_sw_x; d = sw_pocket[1]; p = sw_pocket[0];
  y = [dk_sw_y0 - p, dk_sw_y0 + sw_board[0] + p];
  difference() {
    translate([0, 0, floor_top - 0.5]) linear_extrude(dk_sw_z0 + sw_board[1] + p - (floor_top - 0.5))
      polygon([[x0 - 1, y[0]], [x0, y[0]], [x0 + d, y[0] + d], [x0 + d, y[1]], [x0 - 1, y[1]]]);
    translate([x0 - 1, 0, dk_sw_hole_z]) rotate([0, 90, 0]) linear_extrude(d + 2) hull() for (hy = dk_sw_hole_y) translate([0, hy]) {
      teardrop2d(sw_boss, 1, flat = true);
      translate([-(sw_holes[0] + p + 1), -sw_boss / 2]) square([sw_holes[0] + p + 1, sw_boss]);
    }
  }
  for (hy = dk_sw_hole_y) hole_x(hy, dk_sw_hole_z, peg_d + 2 * fit_press_h, x0 - 1, dk_wall_x[1] + sw_back + 1, front = true);
  // cable: out through the wall beside the plug (connector end, to the back)
  box([x0 - 1, dk_wall_x[1] + sw_back + 1], [y[1] + 1, y[1] + 1 + sw_cable[0]], pm(dk_sw_conn[1], sw_cable[1] / 2));
}
module dk_switch_pad() let(x0 = dk_wall_x[1] - 1, x1 = dk_sw_x + sw_pocket[1] + sw_back, t = x1 - dk_wall_x[1],
                          y = [dk_sw_y0 - sw_pocket[0] - 3, dk_sw_y0 + sw_board[0] + sw_pocket[0] + 3])
  translate([0, 0, floor_bot + 0.5]) linear_extrude(dk_sw_z0 + sw_board[1] + sw_pocket[0] + 3 - (floor_bot + 0.5))
    polygon([[x0, y[0]], [x1, y[0]], [x1, y[1] - t], [x1 - t, y[1]], [x0, y[1]]]);
module dk_lift_switch(lever = true) {
  x0 = dk_sw_x;
  color("firebrick") translate([x0 - sw_board[2], dk_sw_y0, dk_sw_z0]) cube([sw_board[2], sw_board[0], sw_board[1]]);
  color("dimgray") translate([x0 - sw_depth, dk_sw_y0 + 5.3, dk_sw_z0 + sw_board[1] - 6.5]) cube([sw_depth - sw_board[2], 13.2, 6.5]);
  if (lever) color("silver") hull() {
    translate([x0 - 5, dk_sw_y0 + 16, dk_sw_z0 + sw_board[1] - 0.5]) cube([1, 0.5, 0.5]);
    translate([x0 - 5, dk_sw_y0 + 1.5, dk_sw_z0 + sw_lever[0] - 0.5]) cube([1, 0.5, 0.5]);
  }
}

// --- SKR Pico under the floor: 4 standoffs hanging from it (teardrops pointing to the back: down in the case's print),
// M2.5 into pilots. Board 85 along Y, parts down. ----------------------------------------------------------------
function dk_skr_holes() = [for (i = [0, 1], j = [0, 1]) [dk_skr[0] + board_hole[0] + j * board_hole[1][1],
                                                         dk_skr[1] + board_hole[0] + i * board_hole[1][0]]];
module dk_skr_standoffs() for (p = dk_skr_holes()) difference() {
  translate([p[0], p[1], floor_bot - standoff[1]]) linear_extrude(standoff[1] + 0.5) teardrop2d(standoff[0], 1);
  hole_z(p[0], p[1], m25_pilot, floor_bot - standoff[1] - 1, floor_top - 0.6);
}
module dk_skr_dummy() translate([dk_skr[0], dk_skr[1], floor_bot - standoff[1] - board[2]]) {
  cube([board[1], board[0], board[2]]);
  translate([2, 2, -skr_parts]) cube([board[1] - 4, board[0] - 4, skr_parts]);
}
