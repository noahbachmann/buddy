// Dispenser roller: shared geometry, built in the frame of Dev's model (params.scad).
// Part files include this and turn their piece into print orientation.
include <BOSL2/std.scad>
include <BOSL2/gears.scad>
include <BOSL2/threading.scad>
include <params.scad>

eps = 0.01;
bed_bot = bed_top - bed_t;
axle_xs = [idler_x, drive_x];
drum_len = drum_y[0] - drum_y[1];
// pins (#57): back one in the plate's blind hole, front one through the front plate from outside
back_pin_y  = [back_y[0] + plate_t - 1 - pin[1], back_y[0] + plate_t - 1];
front_pin_y = [front_y[0], front_y[0] + pin[1]];
// pin tips in the drum's frame (z = drum_y[0] - y, as drum_tf), and the pockets for them
back_tip  = drum_y[0] - back_pin_y[0];
front_tip = drum_y[0] - front_pin_y[1];
back_pocket  = back_tip + pin_pocket[1];
front_pocket = front_tip - pin_pocket[1];
assert(back_tip > bearing[2] && front_tip < drum_len - bearing[2], "pins must reach through the bearings");
assert(back_pocket + pin_pocket[0] / 2 < front_pocket, "pin pockets meet: drum not solid");
// motor hole skipped: it would cut into the drive pin's blind hole
motor_hole_offs = [[-1, -1], [1, -1], [-1, 1]] * motor_holes / 2;
plate_cy = [(back_y[0] + back_y[1]) / 2, (front_y[0] + front_y[1]) / 2];
floor_screws = [for (x = [20, 60], y = plate_cy) [x, y]];   // from below through the box floor into the plates
rib_bot = drum_z - cord_c + cord_s / 2 + 1.5;              // 1.5 above the belts' bottom run

// --- Helpers --------------------------------------------------------------------------
// Teardrop for a horizontal hole: point towards +Z (tip = 1) or -Z (tip = -1).
// flat: tip cut off at the circle's top (short bridge), where something sits right above the hole
module teardrop2d(d, tip = 0, flat = false) {
  if (tip == 0) circle(d = d);
  else rotate(tip < 0 ? 180 : 0) intersection() {
    hull() { circle(d = d); rotate(45) square(d / 2); }
    if (flat) translate([-d, -d]) square([2 * d, 1.5 * d]);
  }
}
// Hole along Z from z0 to z1 at (x, y), teardrop towards -Y: up when the case prints on its back.
module hole_z(x, y, d, z0, z1) translate([x, y, z0]) linear_extrude(z1 - z0) rotate(180) teardrop2d(d, 1);
// Hole along Y from y1 down to y0, centre (x, z).
module hole_y(x, z, d, y0, y1, tip = 0)
  translate([x, y1, z]) rotate([90, 0, 0]) linear_extrude(y1 - y0) teardrop2d(d, tip);
// Box from corner ranges.
module box(xr, yr, zr) translate([xr[0], yr[0], zr[0]]) cube([xr[1] - xr[0], yr[1] - yr[0], zr[1] - zr[0]]);
// Printed peg along +Z from z 0, chamfered tip (prints upward).
module peg_z(h, d = peg_d) {
  cylinder(d = d, h = h - peg_cham);
  translate([0, 0, h - peg_cham - eps]) cylinder(d1 = d, d2 = d - 2 * peg_cham, h = peg_cham + eps);
}

// --- Placement --------------------------------------------------------------------------
// Drum local frame: axis +Z, z 0 = back end (gear end of the drive drum).
module drum_tf(x) translate([x, drum_y[0], drum_z]) rotate([90, 0, 0]) children();
// Motor local frame: face at z 0, shaft +Z, D-flat on +X, connector on -Y (as in Dev's model, ref/m4023.stl,
// with the axis moved to the origin). Placed: shaft to the front, connector to the left.
module motor_tf() translate([motor_x, motor_face_y, motor_z]) rotate([90, 0, 0]) children();   // connector down

// --- Drums -------------------------------------------------------------------------------------
module drum(gear) {
  difference() {
    union() {
      if (gear)
        spur_gear(mod = gear_mod, teeth = drum_teeth, thickness = gear_w, profile_shift = 0,
                  backlash = gear_backlash, anchor = BOTTOM);
      translate([0, 0, gear ? gear_w - eps : 0]) cylinder(r = rim_r, h = drum_len - (gear ? gear_w - eps : 0));
    }
    // grooves: teardrop profile, the drum prints standing (+Z up)
    for (y = cord_ys) translate([0, 0, drum_y[0] - y])
      rotate_extrude() translate([groove_root + groove_r, 0]) teardrop2d(2 * groove_r, 1);
    seat = bearing[1] + press;
    pd = pin_pocket[0];
    for (z = [-eps, drum_len - bearing[2]])
      translate([0, 0, z]) cylinder(d = seat, h = bearing[2] + eps);
    // solid between the pins (#57). Lower end: 45° cone from the seat into the pin pocket, pointed roof
    translate([0, 0, bearing[2] - eps]) cylinder(d1 = seat, d2 = pd, h = (seat - pd) / 2 + eps);
    translate([0, 0, bearing[2]]) cylinder(d = pd, h = back_pocket - bearing[2]);
    translate([0, 0, back_pocket - eps]) cylinder(d1 = pd, d2 = 0, h = pd / 2);
    // upper end: pocket below the seat
    translate([0, 0, front_pocket]) cylinder(d = pd, h = drum_len - bearing[2] - front_pocket + eps);
  }
}

// --- Motor gear: on the 4023's D-shaft, M3 set screw onto the flat, nut slot from the top ----------
gear_z0 = motor_face_y - gear_y[1];       // motor local z of the gear's back face
hub = [14, 6];                            // diameter, length
module motor_gear() {
  hz = gear_z0 + gear_w + hub[1] / 2;
  difference() {
    union() {
      translate([0, 0, gear_z0])
        spur_gear(mod = gear_mod, teeth = motor_teeth, thickness = gear_w, profile_shift = 0,
                  backlash = gear_backlash, anchor = BOTTOM, gear_spin = 180 / motor_teeth);
      translate([0, 0, gear_z0 + gear_w - eps]) cylinder(d = hub[0], h = hub[1] + eps);
    }
    translate([0, 0, gear_z0]) d_bore(gear_w + hub[1]);
    // set screw onto the flat (+X) and its nut slot, open to the hub's end face
    translate([0, 0, hz]) rotate([0, 90, 0]) cylinder(d = screw_clear - 0.2, h = hub[0]);
    translate([3.2, -5.8 / 2, hz - 5.8 / 2]) cube([2.6, 5.8, hub[1]]);
  }
}

// --- Gate: bar over the belt with one card's gap, standing on the bed over both plates ---------------
// Local: bar at x 0..gate_w (outer face x 0). Square pegs into sockets: no screws, swapping a gate
// to tune the gap takes seconds (the left one sits under the left wall, no tool reaches there).
peg = [gate_w, 3, 4];             // full bar width: prints on the bed
peg_fit = 0.15;
module gate() {
  bar_z = belt_top + gate_gap;
  box([0, gate_w], [front_y[0], back_y[1]], [bar_z, gate_top]);
  for (yr = [back_y, front_y]) box([0, gate_w], yr, [bed_top, gate_top]);
  for (y = plate_cy) translate([0, y - peg[1] / 2, bed_top - peg[2]]) cube(peg + [0, 0, eps]);
}
// Left gate (#123): the slit profile on the pile side, mirrored (take runs -X): lead-in from the inner face (x gate_w)
// down to the pinch, relief to the outer face. Cut between the legs only. The deck's gate stays square inside (dk_gate).
assert(gate_w - lead_l - slit_pinch > 0.5, "left gate: lead-in + pinch must leave a relief in the bar");
module gate_left() let(bz = belt_top + gate_gap, e = 0.01, xp = gate_w - lead_l, m = 0.5) difference() {
  gate();
  translate([0, back_y[0] - m, 0]) rotate([90, 0, 0]) linear_extrude(back_y[0] - m - (front_y[1] + m))
    polygon([[-1, bz + gate_relief * (1 + 1 / (xp - slit_pinch))], [0, bz + gate_relief], [xp - slit_pinch, bz - e],
             [xp, bz - e], [gate_w, bz + slit_lead[0]], [gate_w + 1, bz + slit_lead[0]], [gate_w + 1, bz - 1],
             [-1, bz - 1]]);
}
module gate_placed() translate([gate_xs[0], 0, 0]) gate_left();

// Right gate, part of the box (Dev's change), x gate_in .. the divider: bar (underside = the divider block's underside,
// gate_gap above the belts) with pile H's wedge on it (inner face from the bar's top up to the divider's top edge),
// legs over the frame plates, the lip under the card path between the drive drum and the divider, and the slit's ends.
// Lip profile (x-z): flat top, drum side = clearance arc, then the arc's 45° tangent down to the divider.
lip_r   = gear_mod * (drum_teeth + 2) / 2 + lip_clear;   // the drum gear's tips (they reach 0.6 above the belts)
lip_y   = [front_y[1] - 1, back_y[0] + 1];   // into both legs by 1
// the slot's bottom follows the lip down (the case cuts the divider); thinner cards would need the divider higher
assert(slot_bot <= div_low, str("slot bottom ", slot_bot, " above the divider's lower part (", div_low, "): card_t too small"));
// x-y region outside the slit's funnel on side s (0 front, 1 back), wide enough for gate and divider
slit_x1 = divider_x + divider_t;
// Slit profile (x-z, #99): roof lead-in -> pinch -> relief -> 45° chamfer at the B face; the floor stays (lip, and the
// divider's lower part cut to slot_bot). The case cuts it inside the funnel, between the right gate's legs.
pinch_x  = [gate_in + lead_l, gate_in + lead_l + slit_pinch];
relief_a = atan(slit_relief / (slit_x1 - slit_cham - pinch_x[1]));
assert(pinch_x[1] < divider_x, "slit profile: the pinch must sit in the gate bar");
function slit_profile(e = 0.01) = let(bz = slot_top, x0 = gate_in - 1, xe = slit_x1 + 1,
                                     rt = slot_top + slit_relief + slit_cham)
  [[x0, bz + slit_lead[0]], [gate_in, bz + slit_lead[0]], [pinch_x[0], bz - e], [pinch_x[1], bz - e],
   [slit_x1 - slit_cham, slot_top + slit_relief], [slit_x1, rt], [xe, rt + 1],
   [xe, lip_top + e], [x0, lip_top + e]];
module slit_cut() let(x0 = gate_in - 1, xe = slit_x1 + 1, m = 0.5) intersection() {
  translate([0, 0, lip_top - 10]) linear_extrude(20)
    polygon([[x0, slit_edge(0, x0)], [xe, slit_edge(0, xe)], [xe, slit_edge(1, xe)], [x0, slit_edge(1, x0)]]);
  // 0.5 off the legs' faces: the cut never notches them (the card runs 4 mm inside)
  translate([0, back_y[0] - m, 0]) rotate([90, 0, 0]) linear_extrude(back_y[0] - m - (front_y[1] - 0.2 + m)) polygon(slit_profile());
}
function slit_edge(s, x) = s == 0 ? card_yc - card[1] / 2 - slit_play - (slit_x1 - x)
                                  : card_yc + card[1] / 2 + slit_play + (slit_x1 - x);
module slit_end(s) let(x0 = gate_in - 1, far = s == 0 ? slot_y[0] - 10 : slot_y[1] + 10)
  polygon([[x0, slit_edge(s, x0)], [slit_x1, slit_edge(s, slit_x1)], [slit_x1, far], [x0, far]]);
// Dev's change: the divider slot filled outside the funnel (its upper block was held only by the back wall)
module slot_ends() for (s = [0, 1]) intersection() {
  translate([0, 0, slot_bot - 0.5]) linear_extrude(slot_top - slot_bot + 1) slit_end(s);
  box([divider_x, slit_x1], [slot_y[0], slot_y[1] + 0.5], [slot_bot - 1, slot_top + 1]);
}

module right_gate() {
  a0 = atan2(lip_top - lip_edge - drum_z, sqrt(lip_r ^ 2 - (lip_top - lip_edge - drum_z) ^ 2));
  x45 = drive_x + lip_r * cos(45);
  z45 = drum_z + lip_r * sin(45);
  arc = [for (a = [45 : (a0 - 45) / 16 : a0]) [drive_x + lip_r * cos(a), drum_z + lip_r * sin(a)]];
  edge = arc[16][0];
  bar_z = belt_top + gate_gap;
  dx = divider_x;
  leg_z = bed_top + 0.5;   // over the frame plates (they slide in under the legs; room to raise the belts 0.4 when tuning)
  difference() {
    union() {
      // bar + wedge, 1 into the divider block above its underside, from the front leg into the back wall (the case
      // prints on its back: a free back end would overhang)
      translate([0, back_wall + 0.5, 0]) rotate([90, 0, 0]) linear_extrude(back_wall + 0.5 - front_y[0])
        polygon([[gate_in, bar_z], [dx, bar_z], [dx, bar_z + 0.3], [dx + 1, bar_z + 0.3], [dx + 1, div_top - 0.5],
                 [dx - 0.2, div_top - 0.5], [gate_in, gate_top]]);
      // front leg 0.2 short of the plate's back face: with slit_play + divider_t = 4 the funnel's edge would pass
      // exactly through its corner at the divider (non-manifold)
      for (yr = [back_y, [front_y[0], front_y[1] - 0.2]]) box([gate_in, dx], yr, [leg_z, bar_z + 1.5]);
      difference() {   // lip, into both legs above the plates
        translate([0, lip_y[1], 0]) rotate([90, 0, 0]) linear_extrude(lip_y[1] - lip_y[0])
          // 0.5 into the divider (the slot cut trims it there): its end face would meet the divider's on x = dx
          polygon(concat([[edge, lip_top], [dx + 0.5, lip_top], [dx + 0.5, z45 - (dx + 0.5 - x45)]], arc));
        // below the legs' underside: over the front plate, and over the bed behind the drum and the back plate
        for (y = [[lip_y[0] - 1, front_y[1]], [drum_y[0], lip_y[1] + 1]]) box([gate_in - 1, dx + 1], y, [0, leg_z]);
      }
      // slit ends: fill lip..bar outside the funnel
      for (s = [0, 1]) intersection() {
        translate([0, 0, lip_top - 0.5]) linear_extrude(bar_z - lip_top + 1) slit_end(s);
        box([gate_in, dx], [lip_y[0], lip_y[1]], [0, gate_top]);
      }
    }
    // the drums slide on from the front: clearance for the gear's tips along the whole way
    translate([drive_x, lip_y[1], drum_z]) rotate([90, 0, 0]) cylinder(r = lip_r - 0.02, h = lip_y[1] - (front_y[0] - 1));
  }
}
function gate_x() = gate_xs[0] + gate_w / 2;   // left gate's peg centre

// M3 pilot from a foot's underside z0 up: 10 deep, 45° lead-in at the mouth (top of the print: the plates print upside down)
module pilot_hole(x, y, z0, d) translate([x, y, z0]) {
  translate([0, 0, -eps]) cylinder(d = d, h = 10);
  translate([0, 0, -1]) cylinder(d1 = d + 2 * (pilot_cham + 1), d2 = d, h = pilot_cham + 1);
}

// --- Roller: frame (front plate + bed + ribs) and back plate (holds the 4023), two parts. Both print upside down:
// plate top on the build plate. The back plate goes in first (motor and gear screwed on with nothing over them), the
// frame slides in from the front, its bed between the belt runs, ribs 0 and 1 into the back plate's pockets. ---
module plate_profile(top)   // left of step_x it stands on the table, right of it on the box floor
  polygon([[frame_x[0], 0], [step_x, 0], [step_x, floor_top], [frame_x[1], floor_top], [frame_x[1], top], [frame_x[0], top]]);
module xz_plate(yr, top = bed_top)
  translate([0, yr[1], 0]) rotate([90, 0, 0]) linear_extrude(yr[1] - yr[0]) plate_profile(top);
// gate peg sockets in a plate's top
module peg_sockets(y)
  translate([gate_x(), y, bed_top - peg[2] - 0.5]) linear_extrude(peg[2] + 1.5)
    square([peg[0] + 2 * peg_fit, peg[1] + 2 * peg_fit], center = true);
// rib i, y range: the right rib stops short of the gear pair, the others reach into the back plate
bed_end = back_y[0] - bed_gap;
tongue_end = back_y[0] + rib_tongue;
// tongues past the bed's end: full height down to bed_top (in print: from the build plate up, else they float),
// 0.01 wider than the rib each side so no cut face lies in a rib face
tongue_xs = [for (i = [0 : 1]) [rib_xs[i] - 0.01, rib_xs[i] + rib_t + 0.01]];
function rib_y(i) = [front_y[1] - 1, i == 2 ? gear_y[0] - 0.5 : tongue_end - 0.5];   // short of the tongue's end face
// x ranges between and beside the tongues, widened by m
function off_tongues(m) = [[frame_x[0] - 1, tongue_xs[0][0] - m], [tongue_xs[0][1] + m, tongue_xs[1][0] - m],
                           [tongue_xs[1][1] + m, frame_x[1] + 1]];
// the left gate's front peg: slot open to the back, through the bed: the frame slides in under the gate (pegged into
// the back plate), the peg runs in the slot and ends in the front plate's socket
module gate_slot() let(w = peg[0] + 2 * peg_fit)
  box([gate_x() - w / 2, gate_x() + w / 2], [plate_cy[1] - peg[1] / 2 - peg_fit, back_y[0]], [bed_top - peg[2] - 0.5, bed_top + 1]);

// Front plate + bed: one L profile (y-z) extruded along X, then cut. Unioning them leaves coplanar faces, and those
// pinch vertices in the float32 STL. Nothing of the bed over the drums and the drum gear along the whole way: the
// drums sit on the back pins while the frame slides in.
// 45° chamfer on the top edge at y over x range r: lifts the belts as the frame slides under them
module lead_in(r, y) translate([r[0], 0, 0]) rotate([90, 0, 90]) linear_extrude(r[1] - r[0])
  polygon([[y - bed_lead - 1, bed_top + 1], [y + 1, bed_top + 1], [y + 1, bed_top - bed_lead - 1]]);

module frame() {
  w = rim_r + open_clear;
  gr = gear_mod * (drum_teeth + 2) / 2 + open_clear;
  cz = [bed_bot - 1, bed_top + 1];
  cy = front_y[1] - 0.01;   // 0.01 into the plate: a cut flush with its back face pinches vertices too
  difference() {
    union() {
      translate([frame_x[0], 0, 0]) rotate([90, 0, 90]) linear_extrude(frame_x[1] - frame_x[0])
        polygon([[front_y[0], 0], [front_y[1], 0], [front_y[1], bed_bot], [tongue_end, bed_bot], [tongue_end, bed_top],
                 [front_y[0], bed_top]]);
      for (i = [0 : 2]) box([rib_xs[i], rib_xs[i] + rib_t], rib_y(i), [rib_bot, bed_bot + 1]);
      // bosses: touch only the bearings' inner races
      for (x = axle_xs) translate([x, front_y[1] - eps, drum_z]) rotate([-90, 0, 0]) cylinder(d = boss_d, h = boss + eps);
    }
    // the plate's foot right of step_x stands on the box floor
    box([step_x, frame_x[1] + 1], [front_y[0] - 1, front_y[1] + 1], [-1, floor_top]);
    box([drive_x - w, frame_x[1] + 1], [cy, bed_end + 1], cz);
    box([drive_x - gr, frame_x[1] + 1], [gear_y[0] - 0.5, bed_end + 1], cz);
    box([frame_x[0] - 1, idler_x + w], [cy, bed_end + 1], cz);
    box(cam_window[0], cam_window[1], cz);
    // the bed ends at bed_end, only the tongues go on
    for (r = off_tongues(0)) box(r, [bed_end, tongue_end + 1], cz);
    // lead-ins under the belts: the bed's back edge beside the tongues, the tongues' tips
    for (r = off_tongues(0.02)) lead_in(r, bed_end);
    lead_in([frame_x[0] - 1, frame_x[1] + 1], tongue_end);
    // front pins: through, pushed in from the front into the bearings
    for (x = axle_xs) hole_y(x, drum_z, pin_hole, front_y[0] - eps, front_y[1] + boss + eps, -1);
    // screwdriver access to the motor screws
    for (o = motor_hole_offs) hole_y(motor_x + o[0], motor_z + o[1], 7, front_y[0] - eps, front_y[1] + eps, -1);
    gate_slot();
    for (p = floor_screws) if (p[1] < -90) pilot_hole(p[0], p[1], floor_top, screw_pilot);
  }
}

module back_plate() {
  difference() {
    union() {
      xz_plate(back_y);
      for (x = axle_xs) translate([x, back_y[0] + eps, drum_z]) rotate([90, 0, 0]) cylinder(d = boss_d, h = boss + eps);
    }
    // pins: blind
    for (x = axle_xs) hole_y(x, drum_z, pin_hole, back_y[0] - boss - eps, back_pin_y[1], -1);
    // 4023: boss recess and shaft hole, 3 screws from the front with heads sunk (the drum gear runs there)
    translate([motor_x, 0, motor_z]) {
      hole_y(0, 0, motor_boss[0] + 0.6, back_y[1] - motor_boss[1] - 0.3, back_y[1] + eps, -1);
      hole_y(0, 0, 9, back_y[0] - eps, back_y[1] + eps, -1);
      for (o = motor_hole_offs) {
        hole_y(o[0], o[1], screw_clear, back_y[0] - eps, back_y[1] + eps, -1);
        hole_y(o[0], o[1], screw_head, back_y[0] - eps, back_y[0] + 3.2, -1);
      }
    }
    peg_sockets(plate_cy[0]);
    // pockets for the rib tongues
    for (t = tongue_xs) box([t[0] - tongue_fit, t[1] + tongue_fit], [back_y[0] - eps, back_y[0] + rib_tongue + 0.3],
                          [rib_bot - tongue_fit, bed_top + 1]);   // open at the top: the tongues run full height
    for (p = floor_screws) if (p[1] > -90) pilot_hole(p[0], p[1], floor_top, screw_pilot);
  }
}

// --- Bought parts (assembly and the combined STL only) -------------------------------------------
module pins() {
  for (x = axle_xs, r = [back_pin_y, front_pin_y]) hole_y(x, drum_z, pin[0], r[0], r[1]);
}
module belts() for (y = cord_ys) translate([0, y + cord_s / 2, 0]) rotate([90, 0, 0])
  linear_extrude(cord_s) difference() {
    hull() for (x = axle_xs) translate([x, drum_z]) circle(r = cord_out);
    hull() for (x = axle_xs) translate([x, drum_z]) circle(r = groove_root);
  }
module motor_4023() motor_tf() translate([-35, 25, -28.4]) import("ref/m4023.stl");

// === Pusher ======================================================================================
// Hole along X from x0 to x1, centre (y, z); tip = 1: teardrop pointing up (+Z), front: to -Y instead (the case's
// print direction).
module hole_x(y, z, d, x0, x1, tip = 0, front = false, flat = false)
  translate([x0, y, z]) rotate([0, 90, 0]) linear_extrude(x1 - x0) rotate(front ? 180 : 90) teardrop2d(d, front ? 1 : tip, flat);

// Plate side profile (x, z): chamfered lower edge, sharp-ish on the push side to catch the bottom card
function pu_profile(h = push_h) = let(b = push_lift, t = push_lift + h, x0 = push_home, x1 = push_home + push_t,
                            c = push_cham)
  [[x0, b + c[0]], [x0 + c[0], b], [x1 - c[1], b], [x1, b + c[1]], [x1, t], [x0, t]];

// Guide ridge from x0 to x1 on a top at div_top (base 0.5 inside it): front face vertical (contact), flat top, back
// 45°; the front face set back at both ends over `taper`, so the groove slides over the step at a joint.
function guide_yb() = guide_yf + guide_top + guide_h;   // back face's foot at div_top
module guide_ridge(x0, x1, taper = guide_taper[1]) let(yf = guide_yf, z0 = div_top - 0.5, zt = div_top + guide_h,
                                                       yb = guide_yb() + 0.5, d = guide_taper[0])
  intersection() {
    translate([x0, 0, 0]) rotate([90, 0, 90]) linear_extrude(x1 - x0)
      polygon([[yf, z0], [yf, zt], [yf + guide_top, zt], [yb, z0]]);
    translate([0, 0, z0 - 1]) linear_extrude(zt - z0 + 2)
      polygon([[x0, yf + d], [x0 + taper, yf], [x1 - taper, yf], [x1, yf + d], [x1, yb + 1], [x0, yb + 1]]);
  }

// Carriage at home (push = 0) .. end of stroke (push = 1): plate + bar + nut tab, like the lift turned 90°.
// Print: as placed, bottom down.
module pusher(push = 0) translate([-push * push_stroke, 0, 0]) difference() {
  b = push_lift;
  c = push_cham[1];
  // front strip: bar, tab and gusset as one side profile (x, z), so no coplanar faces meet in the union
  front = [[tab_x[0], b], [bar_x[1] - c, b], [bar_x[1], b + c], [bar_x[1], b + bar_h], [tab_x[1] + 15, b + bar_h],
           [tab_x[1], b + (bar_h + 15)], [tab_x[1], pu_screw_z + (nut_flange[0] / 2 + 1)],
           [tab_x[0], pu_screw_z + (nut_flange[0] / 2 + 1)]];
  union() {
    for (r = [[push_y[0], push_y[1], pu_profile()], [bar_y[0], bar_y[1], front]])
      translate([0, r[0], 0]) mirror([0, 1, 0]) rotate([90, 0, 0]) linear_extrude(r[1] - r[0]) polygon(r[2]);
    // round tab like the flange: the bar's width leaves no room for the nut's side pegs
    hole_x(pu_y, pu_screw_z, nut_flange[0], tab_x[0], tab_x[1]);
    box([push_home + 1, push_home + (push_t - 1)], [push_y[0] - 1, push_y[0] + 1], [b + 2, b + (bar_h - 1)]);  // joint
  }
  // hollow between `thin` legs (front leg = the groove's contact face), from the tab to a `thin` end wall at the plate:
  // under a `thin` deck (the guide ridge runs in it, the roof prints as a bridge), open above it in the gusset
  hy = [guide_yf - groove_play[0], push_y[0] - thin];
  assert(hy[1] - guide_yb() >= groove_play[1], "bar's back leg on the guide ridge");
  box([tab_x[1], push_home], hy, [b - 1, b + (bar_h - thin)]);
  box([bar_x[0] - 1, bar_x[1] + 1], [hy[0], guide_yb() + groove_play[1]], [b - 1, b + groove_d]);   // groove under tab, end
  box([tab_x[1], tab_x[1] + 16], hy, [b + (bar_h - eps), b + (bar_h + 16)]);   // eps: b + bar_h misses the deck's top by an ulp
  // nut through the tab, flange on its right face (pushing presses the flange onto the tab), its 4 pegs pressed into
  // the tab like the lift's (they also carry the light return stroke and hold the nut square)
  hole_x(pu_y, pu_screw_z, nut_d + 0.4, tab_x[0] - eps, tab_x[1] + eps, 1, flat = true);   // full tip would cut into the upper peg hole
  ph = peg_d + 2 * fit_press_h;
  assert(nut_pcd / 2 - ph / 2 - (nut_d + 0.4) / 2 >= 0.7, "pusher tab: too little between the nut hole and a peg hole");
  assert(nut_flange[0] / 2 - nut_pcd / 2 - ph / 2 >= 1.2, "pusher tab: too little outside a peg hole");
  for (o = [[-1, 0], [1, 0], [0, -1], [0, 1]] * nut_pcd / 2)
    hole_x(pu_y + o[0], pu_screw_z + o[1], ph, tab_x[0] - eps, tab_x[1] + eps, 1, flat = true);
}

// Dev's change to the box: the right wall extended forward around the motor face (45° underneath, prints upright),
// the boss's hole and the motor's 4 screw holes through it.
m44_hole_offs = [for (a = [-1, 1], b = [-1, 1]) [a, b] * m44_holes / 2];
module case_add() difference() {   // additions to Dev's box: wall extension, slot ends, motor holds, borders, right gate, feet,
                                   // guide ridge on the divider
  dy = ext_y[1] - ext_y[0];
  union() {
    hull() {
      box([right_wall[0], m44_face], [ext_y[0], ext_y[1] + 1], ext_z);
      box([right_wall[0], m44_face], [ext_y[1], ext_y[1] + 1], [ext_z[0] - dy, ext_z[0]]);
    }
    slot_ends();
    roller_hold();
    pusher_hold();
    h_back_border();
    hold_case_add();
    right_gate();
    feet();
    for (t = pu_ties) pu_tie_block(t[0], t[1]);
    // divider raised to the hold's push height (#115), full depth, 0.5 into Dev's block and the back wall
    box([divider_x, slit_x1], [box_front, back_wall + 0.5], [div_top_dev - 0.5, div_top]);
    guide_ridge(divider_x + 0.1, slit_x1 - 0.1, 1.2);   // on the divider's top, between the borders' ridges
  }
  wall_holes();
}
module wall_holes() {
  hole_x(pu_y, pu_screw_z, m44_boss[0] + 0.6, right_wall[0] - 1, right_wall[1] + 1, front = true);
  for (o = m44_hole_offs)
    hole_x(pu_y + o[0], pu_screw_z + o[1], screw_clear, right_wall[0] - 1, right_wall[1] + 1, front = true);
}
// Rails under the floor along the left and right edges, back wall to front edge: the box stands on them, the lift
// motor hangs between them. Open front and back: cables, and the motor reaches past the back wall.
module feet() for (x = [0, right_wall[0]]) box([x, x + feet_t], [box_front, back_out], [lift_face - feet_h, floor_bot + 0.5]);

// Dev's cuts in the box (Onshape), here for the preview and the combined STL.
// 4023: the hold carries the motor from below, from the frame's back plate through the wall to the motor's back end
m23_box = [[motor_x - motor_sq / 2, motor_x + motor_sq / 2], [motor_face_y, motor_face_y + motor_body],
           [motor_z - motor_sq / 2, motor_z + motor_sq / 2]];
// It ends at the wall's outer face (the case prints on it): the motor's last 3 mm overhang.
module roller_hold() box(m23_box[0], [m23_box[1][0] + hold_gap, min(m23_box[1][1], back_out)], [floor_bot, m23_box[2][0]]);
// 17HS4401 on the right wall: a wedge under its body, 45° underside, and 45° along the wall towards the back (the case
// prints on its back, -Y up: a flat back face would overhang)
module pusher_hold() {
  top = pu_screw_z - m44_sq / 2;
  x0 = m44_face - 1;   // into the wall
  x1 = m44_face + m44_body;
  y1 = pu_y + pu_hold[0] / 2;
  hull() {
    translate([0, y1, 0]) rotate([90, 0, 0]) linear_extrude(pu_hold[0])
      polygon([[x0, top - (x1 - x0) - pu_hold[1]], [x0, top], [x1, top], [x1, top - pu_hold[1]]]);
    box([x0, x0 + 0.01], [y1, y1 + (x1 - x0)], [top - (x1 - x0) - pu_hold[1], top]);
  }
}
// Pile H's borders: left wall .. divider, from just under the belt top to the divider top: no card leaves H to the
// front or back. Inner faces 0.5 off the cards at the bottom, leaning out like the lift's slope.
h_bord_z = [belt_top - h_bord_drop, div_top];
h_lean   = (h_bord_z[1] - h_bord_z[0]) * stop_lean / stop_h;
// what passes under them: the frame's bed (slides in from the left), the drive drum's rim (slides in from the front;
// its gear gets a channel), the 4023's top (in from behind, through the back wall's window)
assert(h_bord_z[0] - (drum_z + rim_r) >= 0.3 && h_bord_z[0] - (motor_z + motor_sq / 2) >= 0.3
       && h_bord_z[0] - bed_top >= 0.5, "pile H's borders: too low over drum, 4023 or bed");
h_wall_z = left_wall_bottom + 0.5;   // above it the back border reaches into the left wall and through the right gate
// Back: part of the case, solid back to the wall: the case prints on its back, a free outer face would overhang.
// Below h_wall_z only between the gates: the left gate (x < 0) sits there, and right of gate_in is the funnel's mouth.
module h_back_border() let(zb = h_bord_z[0], zt = h_bord_z[1], y1 = card_yc + card[1] / 2 + 0.5)
  difference() {
    // 1.5 into the raised divider block: its face at divider_x would touch the border's end along the top (not watertight)
    translate([left_wall[1] - 1, 0, 0]) rotate([90, 0, 90]) linear_extrude(divider_x + 1.5 - (left_wall[1] - 1))
      polygon([[y1, zb], [y1 + h_lean, zt - eps], [back_wall + 0.5, zt - eps], [back_wall + 0.5, zb]]);   // eps: not in the block's top
    for (x = [[left_wall[1] - 2, left_wall[1] + insert_fit], [gate_in, divider_x + 1]])
      box(x, [y1 - 1, back_wall + 1], [zb - 1, h_wall_z]);
    // the drive drum's gear slides in from the front and runs under it (as the right gate's lip)
    translate([drive_x, drum_y[0] + 2, drum_z]) rotate([90, 0, 0]) cylinder(r = lip_r, h = drum_y[0] + 2 - (y1 - 1));
    // hold (#115): cut down to the tray's slide, its back edge rides on it
    box([left_wall[1] - 2, divider_x + 2], [y1 - 1, back_wall + 1], [slide_z, zt + 1]);
  }

// Front borders of both piles: slide-in parts (their card faces would overhang with the case on its back). Each fills
// the front strip in front of its pile, flush with the box front. Profiles (y, z), extruded along X.
// H: left wall .. the right gate's wedge; the step beside the gate's front face is its stop, 2 printed pins through
// the left wall.
function h_insert_profile() = let(zb = h_bord_z[0], zt = h_bord_z[1], y1 = card_yc - card[1] / 2 - 0.5)
  [[box_front, zb], [y1, zb], [y1 - h_lean, zt], [box_front, zt]];
module h_insert() {
  f = insert_fit;
  difference() {
    union() {
      translate([left_wall[1] + f, 0, 0]) rotate([90, 0, 90]) linear_extrude(divider_x - f - (left_wall[1] + f))
        polygon(h_insert_profile());
      guide_ridge(left_wall[1] + f, divider_x - f);
    }
    // the right gate's bar and wedge (inner face from (gate_in, gate_top) to (divider_x - 0.2, div_top - 0.5)), + fit
    translate([0, back_wall, 0]) rotate([90, 0, 0]) linear_extrude(back_wall - (front_y[0] - f))
      polygon([[gate_in - f, h_bord_z[0] - 1], [gate_in - f, gate_top], [divider_x - 0.2 - f, div_top - 0.5],
               [divider_x - 0.2 - f, div_top + 1], [divider_x + 1, div_top + 1], [divider_x + 1, h_bord_z[0] - 1]]);
    // hold (#115): cut down to the tray's slide in front of the cards, the tray's front edge rides on it
    box([left_wall[1], divider_x + 1], [tray_yf - 1, card_yc - card[1] / 2], [slide_z, h_bord_z[1] + 1]);
    // border pins through the left wall (vertical in print: the border stands on its left end)
    for (s = insert_screws_h) hole_x(s[0], s[1], peg_d + 2 * fit_press, left_wall[1], left_wall[1] + bpin_depth + 1);
    // border pins through the divider (vertical in print), shank tip + 1
    for (s = hplug_yz) hole_x(s[0], s[1], peg_d + 2 * fit_press, hplug_tip - 1, divider_x + 1);
  }
}
// B: divider .. right wall, on the floor; a lip over the floor's front edge is its stop, 2 printed pins from below.
// Inner face vertical 0.5 in front of the lift plate up to its lowest top, then leaning forward like the slope up to
// div_low, then vertical up to the divider's top: it carries the pusher's guide ridge like border H.
function b_insert_profile() = let(y1 = lift_front - 0.5, lean = (div_low - lift_min) * stop_lean / stop_h,
                                  bf = box_front)
  [[bf - 2, floor_bot + 0.5], [bf, floor_bot + 0.5], [bf, floor_top], [y1, floor_top], [y1, lift_min], [y1 - lean, div_low], [y1 - lean, div_top], [bf, div_top],
   [bf, floor_top + 5], [bf - 2, floor_top + 5]];
module b_insert() {
  f = insert_fit;
  difference() {
    union() {
      translate([slit_x1 + f, 0, 0]) rotate([90, 0, 90]) linear_extrude(right_wall[0] - f - (slit_x1 + f))
        polygon(b_insert_profile());
      guide_ridge(slit_x1 + f, right_wall[0] - f);
    }
    // border pins from below (horizontal in print: the border stands on its divider end, +X up)
    for (s = insert_screws_b) translate([s[0], s[1], floor_top - eps]) linear_extrude(bpin_depth + 1)
      rotate(-90) teardrop2d(peg_d + 2 * bpin_up_fit, 1, flat = true);
    // border pins through the right wall (vertical in print)
    for (s = insert_pins_br) hole_x(s[0], s[1], peg_d + 2 * fit_press, right_wall[0] - bpin_depth - 1, right_wall[0]);
  }
}
// Border pin from pile B's side, head seated in the divider's counterbore: where its shank tip lands in border H
hplug_tip = slit_x1 - hplug_cb[1] - (wall_t + bpin_depth - 0.5);
assert(divider_x - insert_fit - hplug_tip >= 6, "border H: too little of the divider's pins in it");
// Dev's box as drawn, its front and top cut back, walls and floor thinned to wall_t, divider to divider_t
// Divider: the part right of it moves left by b_shift. The right piece starts 0.5 inside the divider: the two overlap
// by 0.5 with the same section (floor, back wall, divider), no touching faces.
module box_dev() {
  intersection() { import("ref/box.stl"); box([left_wall[0] - 1, slit_x1], [-200, 10], [-1, 201]); }
  translate([-b_shift, 0, 0]) intersection() {
    import("ref/box.stl");
    box([divider_x1_dev - 0.5, 160], [-200, 10], [-1, 201]);
  }
}
// The notch's skin joins before the front cut: one cut makes its front face and the wall's (added later, flush, the
// two faces miss by an ulp and the STL isn't watertight).
module box_trimmed() difference() {
  union() {
    difference() { box_dev(); wall_thinning(); }
    notch_skin();
  }
  box([left_wall[0] - 1, right_wall[1] + 1], [box_front - 20, box_front], [-1, 201]);
  box([left_wall[0] - 1, right_wall[1] + 1], [box_front - 1, 1], [box_top, 201]);
}
// From the outside: floor from below, back wall from behind, the side walls from their outer faces: all 3 thick, no pads
// (the pusher's notch gets its own skin: notch_skin)
module wall_thinning() {
  xs = [left_wall[0] - 1, right_wall[1] + 1];
  ys = [box_front - 1, back_out + 1];
  box(xs, [box_front - 1, back_out + 2], [-1, floor_bot]);
  box(xs, [back_out, back_out + 3], [-1, 201]);
  box([left_wall[0] - 1, left_wall[1] - wall_t], ys, [-1, 201]);
  box([right_wall[0] + wall_t, right_wall[1] + 1], ys, [-1, 201]);
}
// Skin behind the pusher's notch, which goes through the 3 mm right wall and push_clear out of it: notch_skin behind
// it and around it, the pusher motor sitting on its top (same z as the hold's top). Back end 45° (the case prints on its
// back, -Y up).
module notch_skin() let(x0 = m44_face - 1, x1 = push_home + push_t + notch_skin, y1 = riser_y + notch_skin,
                        z0 = notch_lo[1][0] - notch_skin, z1 = pu_screw_z - m44_sq / 2 - eps)   // eps: off the hold's top
  translate([0, 0, z0]) linear_extrude(z1 - z0)
    polygon([[x0, box_front - 1], [x1, box_front - 1], [x1, y1], [m44_face, y1 + (x1 - m44_face)],
             [x0, y1 + (x1 - m44_face)]]);

module box_cuts() {
  // 4023: window through the back wall, its floor = the hold's top; channel for the connector and cable, out below
  box([m23_box[0][0] - m23_window, m23_box[0][1] + m23_window], [back_wall - 1, 1],
      [m23_box[2][0], m23_box[2][1] + m23_window]);
  box([motor_x - cable_slot[0] / 2, motor_x + cable_slot[0] / 2],
      [m23_box[1][1] - m23_conn[2] - cable_slot[1], m23_box[1][1] + 1], [-1, m23_box[2][0] + 1]);
  for (n = [notch_lo, notch_hi]) box([right_wall[0] - 1, push_home + push_t], n[0], n[1]);
  wall_holes();
  hole_x(pu_y, pu_screw_z, screw_hole, left_wall[0] - 1, left_wall[1] + 1, front = true);
  // divider's lower part down to slot_bot inside the slit's funnel (its ends stay filled: slot_ends)
  translate([0, 0, slot_bot]) linear_extrude(div_low + 0.5 - slot_bot)
    polygon([for (s = [0, 1], x = s == 0 ? [divider_x, slit_x1 + 1] : [slit_x1 + 1, divider_x]) [x, slit_edge(s, x)]]);
  // the slit's roof through gate bar and divider, inside the funnel
  slit_cut();
  // lift motor under the floor: boss hole + the 2 front screw holes (the back 2 are under the wall)
  hole_z(lift_axis[0], lift_axis[1], m44_boss[0] + 0.6, -1, floor_top + 1);
  for (o = m44_hole_offs) if (o[1] < 0) hole_z(lift_axis[0] + o[0], lift_axis[1] + o[1], screw_clear, -1, floor_top + 1);
  // frame to the floor, border inserts
  for (p = floor_screws) hole_z(p[0], p[1], screw_clear, -1, floor_top + 1);
  for (s = insert_screws_b) hole_z(s[0], s[1], screw_clear, -1, floor_top + 1);
  for (s = insert_screws_h) hole_x(s[0], s[1], screw_clear, left_wall[0] - 1, left_wall[1] + 1, front = true);
  for (s = insert_pins_br) hole_x(s[0], s[1], screw_clear, right_wall[0] - 1, right_wall[1] + 1, front = true);
  for (s = hplug_yz) {   // border H's pins through the divider, head sunk from pile B's side
    hole_x(s[0], s[1], screw_clear, divider_x - 1, slit_x1 + 1, front = true);
    hole_x(s[0], s[1], hplug_cb[0], slit_x1 - hplug_cb[1], slit_x1 + 1, front = true);
  }
  switch_cuts();
  rail_window();
  cam_floor_holes();
  hold_case_cuts();
}

// --- Lift home switch (#100) -------------------------------------------------------------------------------------
sw_hole_z = sw_z0 + sw_board[1] - sw_holes[0];
sw_hole_y = [sw_y0 + sw_holes[1], sw_y0 + sw_holes[1] + sw_holes[2]];
sw_conn   = [right_wall[0] - sw_board[2] - 3.5, sw_z0 + sw_board[1] / 2];   // (x, z) of the plug, ~3.5 off the PCB ⚠️
assert(sw_z0 - sw_pocket[0] > floor_top, "switch board below the floor");
assert(sw_y0 + sw_holes[1] < card_yc + card[1] / 2 - 5, "lever not under the lift plate");
assert(back_wall - (sw_y0 + sw_board[0]) >= 5, "no room for the plug at the back wall");
assert(sw_z0 + sw_board[1] < lift_min - lift_t - 4, "board reaches the plate");
// Pocket for the needles (45° at its front end: a roof on the case's back), minus the bosses the PCB rests on; pin
// holes through bosses and wall; slot through the back wall in line with the plug.
module switch_cuts() {
  x0 = right_wall[0]; d = sw_pocket[1]; p = sw_pocket[0];
  y = [sw_y0 - p, sw_y0 + sw_board[0] + p];
  difference() {
    translate([0, 0, floor_top - 0.5]) linear_extrude(sw_z0 + sw_board[1] + p - (floor_top - 0.5))
      polygon([[x0 - 1, y[0]], [x0, y[0]], [x0 + d, y[0] + d], [x0 + d, y[1]], [x0 - 1, y[1]]]);
    // one ledge along the lever edge from boss to boss (Dev): local u = -Z, v = Y
    translate([x0 - 1, 0, sw_hole_z]) rotate([0, 90, 0]) linear_extrude(d + 2) hull() for (hy = sw_hole_y) translate([0, hy]) {
      teardrop2d(sw_boss, 1, flat = true);   // tip to +Y: down on the case's back
      translate([-(sw_holes[0] + p + 1), -sw_boss / 2]) square([sw_holes[0] + p + 1, sw_boss]);   // up into the wall above the pocket: no sliver
    }
  }
  for (hy = sw_hole_y) hole_x(hy, sw_hole_z, peg_d + 2 * fit_press_h, x0 - 1, right_wall[1] + 1, front = true);
  box([-1, 1] * sw_cable[0] / 2 + [1, 1] * sw_conn[0], [back_wall - 1, back_out + 1], [-1, 1] * sw_cable[1] / 2 + [1, 1] * sw_conn[1]);
}
// Outside the 3 mm right wall behind the pocket, 45° at its back end (a roof on the case's back)
module switch_pad() let(x0 = right_wall[0] + 1, x1 = right_wall[0] + sw_pocket[1] + sw_back, t = x1 - (right_wall[0] + wall_t),
                        y = [sw_y0 - sw_pocket[0] - 3, sw_y0 + sw_board[0] + sw_pocket[0] + 3])
  translate([0, 0, floor_bot + 0.5]) linear_extrude(sw_z0 + sw_board[1] + sw_pocket[0] + 3 - (floor_bot + 0.5))
    polygon([[x0, y[0]], [x1, y[0]], [x1, y[1] - t], [x1 - t, y[1]], [x0, y[1]]]);
// Board, switch body and lever (released) for the assembly and check_pusher
module lift_switch(lever = true) {
  x0 = right_wall[0];
  color("firebrick") translate([x0 - sw_board[2], sw_y0, sw_z0]) cube([sw_board[2], sw_board[0], sw_board[1]]);
  color("dimgray") translate([x0 - sw_depth, sw_y0 + 5.3, sw_z0 + sw_board[1] - 6.5]) cube([sw_depth - sw_board[2], 13.2, 6.5]);
  if (lever) color("silver") hull() {
    translate([x0 - 5, sw_y0 + 16, sw_z0 + sw_board[1] - 0.5]) cube([1, 0.5, 0.5]);
    translate([x0 - 5, sw_y0 + 1.5, sw_z0 + sw_lever[0] - 0.5]) cube([1, 0.5, 0.5]);
  }
}
// The printed case: Dev's box with every change, as it sits (case.scad turns it onto its back)
// ties: the lane's tie holes through the left rail. case-spares leaves them out: its truss windows take the ties.
module case(ties = true, struts = true) {
  difference() {
    union() { box_trimmed(); case_add(); switch_pad(); }
    box_cuts();
    if (ties) lane_tie_holes();
  }
  if (struts) window_struts();
}

// Case spares: the same case minus what carries nothing (case-spares.scad). Still on its back, still no supports:
// back-wall windows lie on the bed; every other cut's roof (its -Y side) is 45° or vertical in print.
module case_spares() difference() {
  case(ties = false);
  spare_cuts();
}
module spare_cuts() {
  // rear top: behind the pusher motor nothing needs the walls above spare_top (cards end at push_lift + pile_max)
  translate([0.5, 0, 0]) rotate([90, 0, 90]) linear_extrude(m44_face + 2 - 0.5)
    polygon([[spare_y - 1, box_top + 1], [spare_y + box_top - spare_top, spare_top], [back_out + 1, spare_top],
             [back_out + 1, box_top + 1]]);
  // left wall: the same, but kept spare_lw high over the hold window, 45° down to spare_top behind it. Cut to spare_top
  // the strip over the window was 3.5 × 3: in print a free post 72 tall, it failed (2026-12-14); cut away entirely the
  // slope above it starts in mid-air
  translate([left_wall[0] - 1, 0, 0]) rotate([90, 0, 90]) linear_extrude(1.5 - left_wall[0])
    let(yb = hold_open[0][1])
      polygon([[spare_y - 1, box_top + 1], [spare_y + box_top - spare_lw, spare_lw], [yb, spare_lw],
               [yb + spare_lw - spare_top, spare_top], [back_out + 1, spare_top], [back_out + 1, box_top + 1]]);
  // back wall windows (on the bed): pile H above its back border; pile B around a post behind the lift tab's path
  r = spare_rim;
  tab_x = [lift_axis[0] - lift_tab_r - spare_tab, lift_axis[0] + lift_tab_r + spare_tab];
  tab_z = lift_min + stop_h - tab_t - spare_tab;   // tab's underside at the lift's lowest
  b_x = [divider_x + divider_t + wall_t, right_wall[0] - r];
  // pile B: open below a crossbar under the post; beside the post X-braced slots
  translate([0, back_out + 1, 0]) rotate([90, 0, 0]) linear_extrude(back_out - back_wall + 2) {
    for (hx = [[r, arm_x[0] - wall_t], [arm_x[1] + wall_t, divider_x - wall_t]])   // a post behind the servo's arms
      translate([hx[0], div_top + r]) square([hx[1] - hx[0], spare_top - r - (div_top + r)]);
    translate([b_x[0], floor_top + r]) square([b_x[1] - b_x[0], tab_z - r - (floor_top + r)]);
    for (sx = [[b_x[0], tab_x[0]], [tab_x[1], b_x[1]]]) difference() {
      translate([sx[0], tab_z]) square([sx[1] - sx[0], spare_top - r - tab_z]);
      x_lattice(sx, [tab_z, spare_top - r], spare_strut);
    }
  }
  // floor under the lift: pointed to the front (roof in print), flat at the back short of the lift motor's face
  fy = [lift_front + r, lift_axis[1] - m44_sq / 2 - wall_t];
  fx = [divider_x + divider_t + r, right_wall[0] - r];
  w2 = (fx[1] - fx[0]) / 2;
  translate([0, 0, floor_bot - 1]) linear_extrude(wall_t + 2)
    polygon([[fx[0], fy[1]], [fx[0], fy[0] + w2], [fx[0] + w2, fy[0]], [fx[1], fy[0] + w2], [fx[1], fy[1]]]);
  // feet: Warren truss, 45° diagonals, whole triangles only, centred
  // feet: left rail only, the right one has the sled's window (#113)
  translate([-1, 0, 0]) rotate([90, 0, 90]) linear_extrude(feet_t + 2) foot_windows();
}
// 2D: stacked X-braces over the rectangle xr × zr, cells about square, ties between them, struts s wide
module x_lattice(xr, zr, s) let(w = xr[1] - xr[0], n = max(1, round((zr[1] - zr[0]) / w)), h = (zr[1] - zr[0]) / n)
  for (i = [0:n - 1]) let(z0 = zr[0] + i * h) {
    for (d = [[[xr[0], z0], [xr[1], z0 + h]], [[xr[1], z0], [xr[0], z0 + h]]])
      hull() for (p = d) translate(p) square(s, center = true);
    if (i > 0) translate([xr[0], z0 - s / 2]) square([w, s]);
  }
module foot_windows() let(za = lift_face - feet_h + foot_chords[0], zb = floor_bot - foot_chords[1], h = zb - za,
                          ya = box_front + spare_rim, yb = back_out - spare_rim, n = floor((yb - ya) / h),
                          y0 = (ya + yb - n * h) / 2, p = [for (k = [0:n]) [y0 + k * h, k % 2 == 0 ? za : zb]])
  for (k = [0:n - 2]) offset(delta = -foot_strut / 2) polygon([p[k], p[k + 1], p[k + 2]]);

// Bought parts. 17HS4401 in its own frame: face at z 0, body below, shaft up; coupling on the shaft.
module m44_local() {
  translate([0, 0, -m44_body]) linear_extrude(m44_body) offset(r = 3) offset(delta = -3) square(m44_sq, center = true);
  translate([0, 0, -eps]) cylinder(d = m44_boss[0], h = m44_boss[1] + eps);
  cylinder(d = m44_shaft[0], h = m44_shaft[1]);
}
module coupling_local() translate([0, 0, m44_shaft[1] - plug_cpl[1] / 2]) plug_coupling();

// Plug coupling, local: axis Z, z 0 = motor end. Lower half: D-bore pressed onto the 17HS4401's shaft (flat at +X).
// Upper half: TR8x8 internal thread; the screw turns in until its end jams on the step / the shaft tip in the middle.
// Prints standing, motor end down (thread standing, as the nuts). The jam holds the screw only while the torque on it
// stays below the tightening torque: tighten hard by hand (pliers on the screw, motor held).
module plug_coupling() let(h = plug_cpl[1]) difference() {
  cylinder(d = plug_cpl[0], h = h, $fn = 96);
  d_bore(h / 2, plug_bore);
  translate([0, 0, h / 2]) tr8_thread(h / 2, plug_flank, bevel1 = false);
  translate([0, 0, -eps]) difference() {   // 0.5 chamfer on the outer bed edge: elephant foot
    cylinder(d = plug_cpl[0] + 1, h = 0.5 + eps, $fn = 96);
    cylinder(d1 = plug_cpl[0] - 1, d2 = plug_cpl[0], h = 0.5 + eps, $fn = 96);
  }
}

module pu_tf() translate([m44_face, pu_y, pu_screw_z]) rotate([0, -90, 0]) children();
module lift_tf() translate([lift_axis[0], lift_axis[1], lift_face]) children();

module m4401() pu_tf() m44_local();
module pu_coupling() pu_tf() coupling_local();
module pu_screw() hole_x(pu_y, pu_screw_z, 8, screw_x[0], screw_x[1]);
module pu_nut(push = 0) translate([-push * push_stroke, 0, 0]) {
  hole_x(pu_y, pu_screw_z, nut_d, nut_x[0], nut_x[1] - nut_flange[1] + eps);
  hole_x(pu_y, pu_screw_z, nut_flange[0], nut_x[1] - nut_flange[1], nut_x[1]);
}
module lift_motor() lift_tf() m44_local();
module lift_coupling() lift_tf() coupling_local();
module lift_screw() lift_tf() translate([0, 0, m44_shaft[1]]) cylinder(d = 8, h = lift_screw_top - lift_face - m44_shaft[1]);

// --- Lift (printed): plate + slope + Dev's nut tab. Plate top at `top`. Print: as placed, plate down; the tab (Dev's
// design) needs support: Bambu Studio's auto supports. One intersection, no unions: side profile (along X) ∩ front
// profile (along Y: straight sides from the plate's corners to the tab's) ∩ plan (along Z: everything up to just
// under the tab, the tab's outline above).
assert(card_yc + card[1] / 2 <= gear_y[0] - 1, "cards reach the drum gear");
assert(lift_axis[1] - nut_flange[0] / 2 - (riser_y + stop_t + stop_lean * (stop_h - tab_t) / stop_h) >= 0.5 - 1e-9,
       "nut flange hits the slope");
module lift_part(top) {
  b = top - lift_t;
  st = top + stop_h;
  zt = st - tab_t;                       // tab underside = nut flange top
  yb = function(z) riser_y + stop_t + stop_lean * (z - top) / stop_h;   // slope wall's back face, parallel to its front
  ax = lift_axis;
  sx = [ax[0] - stop_w / 2, ax[0] + stop_w / 2];
  // front profile: straight sides from just outside the plate's top corners (0.3, so they don't meet its edges) to
  // 0.2 outside the tab 1 mm under it; above that vertical, the plan's 28 mm outline makes the tab's sides (from
  // zt - 0.5: no edge of one profile may lie on another's face)
  zs = zt - 1;
  xo = [lift_x[0] - 1, lift_x[1] + 1];
  side = function(i, z) let(x0 = i == 0 ? lift_x[0] - 0.3 : lift_x[1] + 0.3, x1 = i == 0 ? sx[0] - 0.2 : sx[1] + 0.2)
    x0 + (x1 - x0) * (z - top) / (zs - top);
  zx = function(i) top + (zs - top) * (xo[i] - (i == 0 ? lift_x[0] - 0.3 : lift_x[1] + 0.3))
                                     / ((i == 0 ? sx[0] - 0.2 : sx[1] + 0.2) - (i == 0 ? lift_x[0] - 0.3 : lift_x[1] + 0.3));
  difference() {
    intersection() {
      translate([lift_x[0], 0, 0]) rotate([90, 0, 90]) linear_extrude(lift_x[1] - lift_x[0])
        polygon([[lift_front, b], [yb(b), b], [yb(zt), zt], [lift_tab_y + 1, zt], [lift_tab_y + 1, st], [riser_y + stop_lean, st],
                 [riser_y, top], [lift_front, top]]);
      translate([0, lift_tab_y + 2, 0]) rotate([90, 0, 0]) linear_extrude(lift_tab_y + 2 - (lift_front - 1))
        polygon([[xo[0], b - 1], [xo[1], b - 1], [xo[1], zx(1)], [side(1, zs), zs], [side(1, zs), st + 1],
                 [side(0, zs), st + 1], [side(0, zs), zs], [xo[0], zx(0)]]);
      union() {   // plan: Dev's tab outline (round end, tapering to full width at the slope) above zt - 1
        box([xo[0], xo[1]], [lift_front - 1, lift_tab_y + 2], [b - 1, zt - 0.5]);
        translate([0, 0, zt - 1]) linear_extrude(st - zt + 2) hull() {
          translate([ax[0], ax[1]]) circle(r = lift_tab_r);
          translate([sx[0], riser_y - 1]) square([stop_w, stop_lean + 2]);   // 1 past the slope's top edge
        }
      }
    }
    translate([ax[0], ax[1], zt - 1]) cylinder(d = lift_holes[0], h = tab_t + 2);
    for (o = [[-1, 0], [1, 0], [0, -1], [0, 1]] * lift_holes[1])   // the nut's pegs, pressed in
      translate([ax[0] + o[0], ax[1] + o[1], zt - 1]) cylinder(d = peg_d + 2 * fit_press, h = tab_t + 2);
  }
}
// flange against the tab's underside, body hanging below (the tab's Ø10.2 hole stays empty: the screw centres the nut)
// Lift nut in place: flange top against the tab's underside, pegs up in the tab, body down (the screw pushes it up into
// the tab, the lift's weight keeps it there)
module lift_nut(top) translate([lift_axis[0], lift_axis[1], top + stop_h - tab_t - nut_len]) lift_nut_outside();

// --- TR8x8 nuts, printed (#63: pegs instead of screws, a pair per nut type) -----------------------------------
// Pusher nut: flange at z 0..nut_flange[1] on the bed, body up; 4 pegs on the flange's top face go into the tab.
// Lift nut: body on the bed, 45° cone up to the flange at the top, 4 pegs up into the tab. Axis = Z for both.
// Outside only (stand-ins for the checks: no thread, no pegs)
module nut_outside() {
  cylinder(d = nut_flange[0], h = nut_flange[1]);
  cylinder(d = nut_d, h = pu_nut_len);
}
lift_cone = (nut_flange[0] - nut_d) / 2;   // 45°: prints without support
module lift_nut_outside() {
  cylinder(d = nut_d, h = nut_len);
  translate([0, 0, nut_len - nut_flange[1] - lift_cone]) cylinder(d1 = nut_d, d2 = nut_flange[0], h = lift_cone + eps);
  translate([0, 0, nut_len - nut_flange[1]]) cylinder(d = nut_flange[0], h = nut_flange[1]);
}
// internal thread: BOSL2 adds 2 $slop to the radius. Radial gap = flank gap / sin 15°; bevel = lead-in
module tr8_thread(len = nut_len, flank = nut_flank, bevel1 = true) translate([0, 0, len / 2]) let($slop = flank / sin(15) / 2)
  trapezoidal_threaded_rod(d = 8, l = len + 2 * eps, pitch = lead / nut_starts, thread_angle = 30,
                           starts = nut_starts, internal = true, bevel1 = bevel1, bevel2 = true, $fn = 64);
// D-bore for the 4023's 5 mm shaft (flat 2.0 from the axis), bore_gap per side, from z 0 up; 0.4 chamfer at z 0
// against elephant foot (bed side)
module d_bore(h, gap = bore_gap) {
  module d(o) intersection() { circle(d = 5 + 2 * gap + 2 * o); translate([-5, -5]) square([5 + 2 + gap + o, 10]); }
  translate([0, 0, -eps]) linear_extrude(h + 2 * eps) d(0);
  translate([0, 0, -eps]) hull() { linear_extrude(eps) d(0.4); translate([0, 0, 0.4]) linear_extrude(eps) d(0); }
}
// Pusher nut: thread pu_thread long in the middle, a guide bore pu_bush at each end (0.4 chamfer on the bed side).
// The bores' contact points ~(pu_nut_len - pu_bush[0]) apart set the carriage's rock (check_pusher: pu_rock).
pu_thread = pu_nut_len - 2 * pu_bush[0];
pu_rock   = 2 * pu_bush[1] / (pu_nut_len - pu_bush[0]);   // rad
assert(pu_bush[1] < pu_flank / sin(15), "pusher nut: thread rocks before the guide bores");
assert(pu_thread >= 12 && pu_thread <= nut_len, "pusher nut: thread longer than the 15 that turned, or too short");
module pusher_nut() let(d = 8 + 2 * pu_bush[1]) difference() {
  union() {
    nut_outside();
    for (a = [0 : 90 : 270]) rotate(a) translate([nut_pcd / 2, 0, nut_flange[1] - eps]) peg_z(nut_peg_h + eps);
  }
  translate([0, 0, pu_bush[0]]) tr8_thread(pu_thread, pu_flank);
  for (z = [-eps, pu_nut_len - pu_bush[0]]) translate([0, 0, z]) cylinder(d = d, h = pu_bush[0] + 2 * eps, $fn = 64);
  translate([0, 0, -eps]) cylinder(d1 = d + 0.8, d2 = d, h = 0.4 + eps, $fn = 64);
}
module lift_nut_part() difference() {
  union() {
    lift_nut_outside();
    for (a = [0 : 90 : 270]) rotate(a) translate([nut_pcd / 2, 0, nut_len - eps]) peg_z(nut_peg_h + eps);
  }
  tr8_thread();
}

// --- Border pin: replaces an M3 screw; through the case's Ø3.4 hole into the border, pressed. Head down. ---------
module border_pin() {
  cylinder(d = bpin_head[0], h = bpin_head[1]);
  translate([0, 0, bpin_head[1] - eps]) peg_z(wall_t + bpin_depth - 0.5 + eps);
}

// --- Fit test (plate 0): the hole steps every printed joint uses ------------------------------------------------
// Base 3 thick (the tabs): row of vertical peg holes; block 6 thick (the front plate): holes for the Ø5 steel pin;
// standing 3 mm wall: horizontal teardrop peg holes. Step 1 at the chamfered corner (x 0). Test with a border pin.
module fit_test() {
  n = len(fit_steps);
  p = 9;
  w = n * p + 2;
  difference() {
    union() {
      box([0, w], [0, 9], [0, 3]);              // vertical peg holes
      box([0, w], [9, 19], [0, plate_t]);       // steel pin holes
      box([0, w], [19, 22], [0, 12]);           // horizontal peg holes (wall)
    }
    for (i = [0 : n - 1]) {
      x = 1 + p / 2 + i * p;
      translate([x, 4.5, -1]) cylinder(d = peg_d + 2 * fit_steps[i], h = 5);
      translate([x, 14, -1]) cylinder(d = pin_steps[i], h = plate_t + 2);
      translate([x, 18, 9]) rotate([-90, 0, 0]) linear_extrude(5) rotate(180) teardrop2d(peg_d + 2 * fit_steps[i], 1, flat = true);   // tip up
    }
    // marker: chamfered corner at step 1
    translate([0, 0, -1]) linear_extrude(14) polygon([[-1, -1], [4, -1], [-1, 4]]);
  }
}

// --- Pilot test (plate 0): M3 pilot holes at pilot_steps in a 6 mm wall like the roller plates' feet ----------
// Printed as the feet are: mouth at the top (feet print last, the plates are upside down), 10 deep, same lead-in.
// Hole 1 at the chamfered corner.
module pilot_test() {
  n = len(pilot_steps);
  p = 8;
  h = 13;
  difference() {
    box([0, n * p + 2], [0, plate_t], [0, h]);
    for (i = [0 : n - 1]) translate([1 + p / 2 + i * p, plate_t / 2, h]) mirror([0, 0, 1]) pilot_hole(0, 0, 0, pilot_steps[i]);
    translate([0, 0, -1]) linear_extrude(h + 2) polygon([[-1, -1], [3, -1], [-1, 3]]);
  }
}

// --- Thread test (stl/thread-test.stl, no plate): TR8 nut rings at nut_flank_steps, D-bore rings at bore_steps
// Ring i has i ribs on its outside. Print at 0.12 like plate 1.
module thread_test() {
  ring_h = 8;
  module ribs(n, r, h) for (k = [0 : n - 1]) rotate(k * 25) translate([r - 0.5, -0.6, 0]) cube([1.5, 1.2, h]);
  for (i = [0 : len(nut_flank_steps) - 1]) translate([i * 18, 0, 0]) difference() {
    union() { cylinder(d = 14, h = ring_h, $fn = 64); ribs(i + 1, 7, ring_h); }
    tr8_thread(ring_h, nut_flank_steps[i]);
  }
  for (i = [0 : len(bore_steps) - 1]) translate([i * 16, 20, 0]) difference() {
    union() { cylinder(d = 11, h = 6, $fn = 48); ribs(i + 1, 5.5, 6); }
    d_bore(6, bore_steps[i]);
  }
}

// === Cables (#113) ===============================================================================================
// SKR Pico on a sled in the tunnel under the floor, pulled out to the right through a window in the right rail. The
// window keeps a low chord (the sled's plate catches behind it, its tooth outside: lift the tab to pull) and its front
// edge is a 45° point (the case prints on its back, -Y up: a square front edge would be a 36 mm bridge).
win_y = [sled_xy[1][0] - win_play, sled_xy[1][1] + win_play];
win_z = [table_z + win_chord[0], floor_bot - win_chord[1]];
assert(win_y[0] - (win_z[1] - win_z[0]) / 2 - box_front >= 4, "rail window: front post too thin");
assert(win_y[1] < lift_axis[1] - m44_sq / 2 - 10, "rail window reaches the lift motor");
module rail_window() let(h = win_z[1] - win_z[0])
  translate([right_wall[0] - 1, 0, 0]) rotate([90, 0, 90]) linear_extrude(feet_t + 2)
    polygon([[win_y[1], win_z[0]], [win_y[1], win_z[1]], [win_y[0], win_z[1]], [win_y[0] - h / 2, win_z[0] + h / 2],
             [win_y[0], win_z[0]]]);
// The lower chord stands 70 tall in print (a free post: the case-spares print's wobbled): 2 struts tie it to the upper
// chord at 45° while it prints, snipped off after (flush cutters). Not in the assembly: the sled passes there.
module window_struts() let(zt = win_z[1] + 1, zb = win_z[0] - 1, d = zt - zb, s = 2, t = 1.6)
  for (y = win_strut) translate([right_wall[0] + (feet_t - t) / 2, 0, 0]) rotate([90, 0, 90]) linear_extrude(t)
    polygon([[y, zt], [y - s, zt], [y - s - d, zb], [y - d, zb]]);
// Lane: zip tie pairs through the left rail hold the camera ribbon (on edge) against its inner face, out of the back.
module lane_tie_holes() for (y = lane_ties, z = tie_z) hole_x(y, z, tie_hole, -1, feet_t + 1, front = true);
// Pusher cable down the right wall's outer face: blocks with a tie slot along Y (vertical in print), 45° on +Y.
module pu_tie_block(y, z) let(x0 = right_wall[0] + wall_t, o = tie_block[0], w = tie_block[1] / 2)
  difference() {
    translate([0, 0, z - tie_block[2] / 2]) linear_extrude(tie_block[2])
      polygon([[x0 - 0.5, y - w], [x0 + o, y - w], [x0 + o, y + w - o], [x0, y + w], [x0 - 0.5, y + w]]);
    box([x0 + 1.5, x0 + 1.5 + tie_slot[1]], [y - w - 1, y + w + 1], [z - tie_slot[0] / 2, z + tie_slot[0] / 2]);
  }

// Board (SKR Pico or Pi 5) on 4 standoffs, its corner at (x, y), plate top at z: holes, standoffs, dummy.
function board_holes(x, y) = [for (i = [0, 1], j = [0, 1]) [x + board_hole[0] + i * board_hole[1][0],
                                                          y + board_hole[0] + j * board_hole[1][1]]];
module standoffs(x, y, z, t) for (p = board_holes(x, y)) translate([p[0], p[1], z - eps]) difference() {
  cylinder(d = standoff[0], h = standoff[1] + eps);
  translate([0, 0, -t + 0.6]) cylinder(d = m25_pilot, h = standoff[1] + t);   // blind: 0.6 left under it
}
module board_dummy(x, y, z, parts) translate([x, y, z + standoff[1]]) {
  color("seagreen") cube(board);
  color("gray", 0.35) translate([0, 0, board[2]]) cube([board[0], board[1], parts]);
}

// --- Sled: prints flat, plate down ----------------------------------------------------------------------------------
sled_top  = table_z + sled_t;
pcb_top   = sled_top + standoff[1] + board[2];
tab_y     = [-100, -80];                     // finger tab: beside the board's heater terminals (unused) ⚠️
tab_top   = pcb_top + sled_tab[1];
tooth_x   = right_wall[0] + feet_t + 0.3;    // tooth's inner face: 0.3 off the rail's outer face
sled_lift = win_chord[0] + 0.5;              // lift to pull the sled out over the window's lower chord
assert(pcb_top + sled_lift + skr_parts + cable_bend <= win_z[1] - 2, "board, plugs and cables don't pass the rail window");
assert(sled_board[0] + board[0] <= sled_xy[0][1] - sled_tab[0] - 0.5, "board runs into the finger tab");
assert(sled_board[1] >= sled_xy[1][0] && sled_board[1] + board[1] <= sled_xy[1][1] - 6, "board off the sled");
assert(tab_y[0] >= win_y[0] && tab_y[1] <= win_y[1], "tab outside the rail window");
module sled() {
  x1 = sled_xy[0][1];
  difference() {
    union() {
      box(sled_xy[0], sled_xy[1], [table_z, sled_top]);
      standoffs(sled_board[0], sled_board[1], sled_top, sled_t);
      // DC socket cradle: 2 side walls, a low stop at the terminal end (front; wires over it), plug from the back
      for (x = [dc_xy[0] - 2, dc_xy[0] + dc_socket[0]]) box([x, x + 2], [dc_xy[1], dc_xy[1] + dc_socket[1]], [sled_top - eps, sled_top + 8]);
      box([dc_xy[0] - 2, dc_xy[0] + dc_socket[0] + 2], [dc_xy[1] - 2, dc_xy[1]], [sled_top - eps, sled_top + 3]);
      // finger tab: wall, lip over the rail's chord, tooth outside standing on the table
      box([x1 - sled_tab[0], x1], tab_y, [sled_top - eps, tab_top]);
      box([x1 - sled_tab[0], tooth_x + sled_tooth], tab_y, [tab_top - sled_tab[2], tab_top]);
      box([tooth_x, tooth_x + sled_tooth], tab_y, [table_z, tab_top]);
    }
    // tie slots: a row along the back strip (USB strain relief, cable loops), 2 straps over the DC socket
    for (x = [36 : 11 : x1 - 6]) box([x, x + tie_slot[1]], [-1, 1] * tie_slot[0] / 2 + [1, 1] * (sled_xy[1][1] - 4), [table_z - 1, sled_top + 1]);
    for (x = [dc_xy[0] - 2 - 1.5 - tie_slot[1], dc_xy[0] + dc_socket[0] + 2 + 1.5], y = [8, 24] + [1, 1] * dc_xy[1])
      box([x, x + tie_slot[1]], [y - tie_slot[0] / 2, y + tie_slot[0] / 2], [table_z - 1, sled_top + 1]);
  }
}

// --- Pi bay: between this dispenser's back and the deck dispenser, prints flat -------------------------------------
// Plate on the table between the two; prongs either side of each rail end (no floor under a rail: the dispensers stand
// on the table) fix both in X and the gap in Y. The deck's rails assumed where this one's are ⚠️ (Phase 4).
bay_y = [back_out, back_out + bay_gap];
bay_rails = [0, right_wall[0]];
pi_xy = [bay_pi[0], back_out + bay_pi[1]];
bay_lm = [pm(lift_axis[0], m44_sq / 2 + 1), [back_out - 1, lift_axis[1] + m44_sq / 2 + 1]];   // plate cut under the lift motor
assert(pi_xy[1] >= bay_lm[1][1] + 2 || pi_xy[0] + board[0] <= bay_lm[0][0], "Pi: against the lift motor");
assert(pi_xy[1] + board[1] <= bay_y[1] - 9, "Pi: no room for the deck side");
module pi_bay() difference() {
  union() {
    box([-feet_t, right_wall[0] + 2 * feet_t], bay_y, [table_z, table_z + bay_t]);
    for (x = bay_rails, end = [0, 1]) let(y = end == 0 ? [bay_y[1] - eps, bay_y[1] + bay_slot[1]] : [bay_y[0] - bay_slot[1], bay_y[0] + eps],
                                          w = (bay_slot[0] - feet_t) / 2)
      for (px = [x - w - 3, x + feet_t + w]) box([px, px + 3], y, [table_z, table_z + bay_slot[2]]);
    standoffs(pi_xy[0], pi_xy[1], table_z + bay_t, bay_t);
  }
  // the lift motor hangs 2 over the table and 6.25 past the back
  box(bay_lm[0], bay_lm[1], [table_z - 1, table_z + bay_t + 1]);
  // tie slots at both ends of the lane's side (ribbons, USB, 12 V come in there)
  for (y = [bay_y[1] - 6, bay_y[0] + 6], x = [8, 20, 32])
    box([x, x + tie_slot[1]], [y - tie_slot[0] / 2, y + tie_slot[0] / 2], [table_z - 1, table_z + bay_t + 1]);
}

// --- Camera mount: plate under the floor, the camera on standoffs lens up, 2 posts up to the floor. Prints plate down.
// Lens centre under the bed window's centre; the cable connector faces the left rail (the lane).
cam_c = [(cam_window[0][0] + cam_window[0][1]) / 2, (cam_window[1][0] + cam_window[1][1]) / 2];
// board frame (u along the 25 side, v from the top edge) -> box: v runs -X from the top edge, u runs +Y
cam_top_x = cam_c[0] + cam_lens_at[1];
cam_y0    = cam_c[1] - cam_lens_at[0];
function cam_pt(p) = [cam_top_x - p[1], cam_y0 + p[0]];
cam_pcb_top  = cam_pcb_z + cam_board[2];
cam_lens_top = cam_pcb_top + cam_barrel[1];
cam_plate_z  = cam_pcb_z - cam_back - cam_plate;
assert(belt_top - cam_lens_top >= cam_focus + 5, "camera: card closer than its focus range + 5 mm");
assert(cam_pcb_top + cam_housing[1] <= floor_bot - 1, "camera: lens housing doesn't fit under the floor");
assert(cam_barrel[0] + 4 <= cam_hole, "camera: lens barrel without 2 mm play per side in the floor hole");
assert(cam_lens_top <= floor_top, "camera: lens front above the floor: the card's light path is the bed window's job");
module cam_floor_holes() {
  hole_z(cam_c[0], cam_c[1], cam_hole, floor_bot - 1, floor_top + 1);
  for (p = cam_posts) hole_z(p[0], p[1], screw_clear, floor_bot - 1, floor_top + 1);
}
module camera_mount() let(bx = [cam_top_x - cam_board[1], cam_top_x], by = [cam_y0, cam_y0 + cam_board[0]],
                          px = [for (p = cam_posts) p[0]], py = [for (p = cam_posts) p[1]], h = cam_post / 2)
  difference() {
    union() {
      // plate under the board and the posts; open under the connector (on the back at the bx[0] edge, cable out there)
      box([bx[0] + cam_conn[1] + 0.5, max(bx[1], max(px) + h) + 1], [min(py) - h, max(py) + h], [cam_plate_z, cam_plate_z + cam_plate]);
      for (p = cam_posts) box([p[0] - h, p[0] + h], [p[1] - h, p[1] + h], [cam_plate_z, floor_bot]);
      for (p = cam_holes) let(q = cam_pt(p)) translate([q[0], q[1], cam_plate_z + cam_plate - eps])
        cylinder(d = 4.5, h = cam_back + eps);
    }
    for (p = cam_holes) let(q = cam_pt(p)) translate([q[0], q[1], cam_plate_z + 0.6]) cylinder(d = m2_pilot, h = 20);
    for (p = cam_posts) translate([p[0], p[1], floor_bot - 9]) cylinder(d = screw_pilot, h = 10);
  }
module camera_dummy() {
  color("darkgreen") translate([cam_top_x - cam_board[1], cam_y0, cam_pcb_z]) cube([cam_board[1], cam_board[0], cam_board[2]]);
  color("black") translate([cam_c[0] - cam_housing[0] / 2, cam_c[1] - cam_housing[0] / 2, cam_pcb_top - eps])
    cube([cam_housing[0], cam_housing[0], cam_housing[1] + eps]);
  color("black") translate([cam_c[0], cam_c[1], cam_pcb_top]) cylinder(d = cam_barrel[0], h = cam_barrel[1]);
  color("dimgray") translate([cam_top_x - cam_board[1], cam_c[1] - cam_conn[0] / 2, cam_pcb_z - cam_conn[2]])
    cube([cam_conn[1], cam_conn[0], cam_conn[2] + eps]);
}

// --- Hold on top (#115): tray, stop, garage; the tray's servo lever (#124) ------------------------------------------
// Poses: t = 0 tray in (garage) .. 1 out (over H); a = 0 stop closed .. 1 open.
function pm(c, h) = [c - h, c + h];               // range c ± h

// Servo lever (#124), the hold's tray and the deck's comb: MG90S under a garage floor (top slide_z), shaft up at
// (lx, lev_y), body to +X; the lever's pin runs lx - s/2 .. lx + s/2 along X as the plate goes in .. out (stroke s),
// turning the lever ±lev_phi(s) about -Y. The pin sits in a slot along Y in the plate.
lev_y      = back_out - 0.5 - wall_t - servo_clr - servo_body[1] / 2;   // the mount's back wall 0.5 inside the box's back
lev_z      = [slide_z - wall_t - lev_gap - lev_t, slide_z - wall_t - lev_gap];   // arm: horn face .. top
lev_stop   = lev_z[0] - servo_top;                 // servo's top face
lev_tabz   = [lev_stop - servo_tabs[2] - servo_tabs[1], lev_stop - servo_tabs[2]];
lev_ring   = [lev_tabz[1], lev_tabz[1] + ring_t];  // ring on the tabs' top faces
lev_back   = [lev_y + servo_body[1] / 2 + servo_clr, lev_y + servo_body[1] / 2 + servo_clr + wall_t];   // mount's back wall
lev_pin_h  = tray_top - 0.5 - lev_z[1];            // pin over the arm: its tip 0.5 under the plate's top
function lev_phi(s) = asin(s / 2 / lev_l);
function lev_a(t, s) = asin((t - 0.5) * s / lev_l);   // t = 0 (in) .. 1 (out)
function lev_bc(lx) = lx - servo_shaft + servo_body[0] / 2;   // body centre (x)
function lev_slot(s) = [lev_y - lev_l - lev_pin / 2 - lev_play[0],   // the pin's y: mid stroke (furthest out) .. the ends
                        lev_y - lev_l * cos(lev_phi(s)) + lev_pin / 2 + lev_play[0]];
function lev_ring_x(lx) = pm(lev_bc(lx), servo_tabs[0] / 2 + 1);

tray_x     = [tray_x0, tray_x1];                    // out
tray_yb    = card_yc + card[1] / 2 + 8.4;           // back edge: rides on H's back border (cut to slide_z)
tray_px    = tray_x[0] + lev_tongue / 2;            // the lever's pin in the tray (out)
tray_lx    = tray_px - tray_stroke / 2;             // servo shaft (x)
tray_tyb   = lev_slot(tray_stroke)[1] + wall_t;     // the slot's corner, back edge
gar_x      = [tray_x[0] - tray_stroke - gar_rear, lw_out];   // inside
gar_y      = [tray_yf - tab_w - 0.5, gar_back];     // inside
gar_floor  = [slide_z - wall_t, slide_z];
gar_roof   = [gar_top, gar_top + wall_t];
gar_out_y  = [gar_y[0] - wall_t, gar_y[1] + wall_t];
gar_bolt_y = [gar_out_y[0] - gar_ear[0] / 2, gar_out_y[1] + gar_ear[0] / 2];
hold_open  = [[tray_yf - 0.5, tray_yb + 0.5], [slide_z, gar_top]];   // window in the left wall (y, z)
// stop and servo
stop_hub   = [16, 2];                                // hub d, right of the stop's plate
stop_strut = [-45, -38];                             // strut (y) from the bar up to the axis
servo_x    = stop_x[1] + stop_hub[1] + servo_top;    // servo's top face (x)
servo_zc   = stop_axis[1] + servo_shaft - servo_body[0] / 2;   // body centre (z), hanging down from the shaft
servo_tab_x = servo_x + servo_tabs[2];               // tabs' face towards the stop
arm_x      = [servo_tab_x - wall_t, servo_tab_x];    // arms between stop and tabs: the servo goes in from the right
arm_y      = [stop_axis[0] - servo_body[1] / 2, back_wall + 0.5];
arm_zs     = [[servo_zc - servo_tabs[0] / 2 - 1.5, servo_zc - servo_body[0] / 2 - 0.3],
              [servo_zc + servo_body[0] / 2 + 0.3, servo_zc + servo_tabs[0] / 2 + 1.5]];
// border H's faces at the tray's slide (they lean out): the tray's front and back edges ride on them
h_face_front = card_yc - card[1] / 2 - 0.5 - (slide_z - h_bord_z[0]) * stop_lean / stop_h;
h_face_back  = card_yc + card[1] / 2 + 0.5 + (slide_z - h_bord_z[0]) * stop_lean / stop_h;

assert(h_face_front - tray_yf >= 1 && tray_yb - h_face_back >= 1, "tray: its edges don't ride on H's borders");
assert(tray_x[0] + max(tab_len, lev_tongue) <= lw_out - 1, "tray: tabs or the lever's slot leave the garage");
assert(hold_x[1] - tray_x[0] >= card[0] * hold_on, "tray out: less than hold_on of the held pile on it");
assert(min([for (a = post_ys, b = slot_ys) abs(a - b)]) >= slot_w + 2, "tray: post slot and comb slot too close");
assert(min(post_ys) - slot_w / 2 >= tray_yf + 3 && max(post_ys) + slot_w / 2 <= lev_slot(tray_stroke)[0] - 2,
       "tray: post slots into the front edge or the lever's slot");
assert(post_x[0] - (tray_top + post[2] - slide_z) - 1 >= gar_x[0] + 1, "posts: foot past the garage's rear wall");
assert(tray_x[0] - tray_stroke + tab_len < gar_x[0] + tab_len + gar_rear + eps, "garage too short");
assert(lev_back[1] <= back_out - 0.5 + eps && tray_tyb <= gar_y[1] - 0.5, "lever: mount behind the box, or the slot's corner");
assert(tray_lx - tray_stroke / 2 - lev_w / 2 >= gar_x[0] && lev_ring_x(tray_lx)[0] - (lev_back[0] - lev_y) * 2 >= gar_x[0] - wall_t
       && tray_lx + tray_stroke / 2 + lev_w / 2 <= lw_out - 1 && lev_ring_x(tray_lx)[1] <= lw_out - 1, "lever: out of the garage");
assert(gar_bolt_y[0] - gar_ear[0] / 2 >= box_front, "garage: front ear past the box front");
assert(gar_bolt_y[1] + 5.5 / 2 <= back_wall - 0.5, "garage: back nuts in the back wall");
assert(gar_ear[0] / 2 - gar_head / 2 > 0, "garage: head seat cuts into the garage's wall");
assert(arm_y[0] - tray_yb >= 0.5 && arm_zs[0][0] > slide_z, "servo arms: in the tray's way");
assert(stop_strut[0] < stop_strut[1] && stop_strut[1] < tray_yb - 5, "stop: strut");
servo_slot_x = [servo_slot[0], servo_slot[0] + servo_slot[1]];
servo_slot_z = [slide_z - servo_slot_d, slide_z - servo_slot_d + servo_slot[2]];
assert(servo_slot_x[0] >= arm_x[1] + 1 && servo_slot_x[1] <= motor_x - motor_sq / 2 - 2, "servo slot: arm or roller 4023");
assert(servo_slot_z[1] <= div_top + spare_rim - 3, "servo slot: into case-spares' back window");

// Tray: one plate, comb at its right end (slots along X, open at the right edge), hold-down tabs at its left end out
// to the front, the lever's slot (along Y) in its back-left corner.
function tray_dx(t) = -(1 - t) * tray_stroke;
module tray(t = 0) translate([tray_dx(t), 0, 0]) difference() {
  translate([0, 0, tray_bot]) linear_extrude(tray_t) union() {   // one outline: no coplanar faces
    translate([tray_x[0], tray_yf]) square([tray_x[1] - tray_x[0], tray_yb - tray_yf]);
    translate([tray_x[0], tray_yf - tab_w]) square([tab_len, tab_w + 1]);
    translate([tray_x[0], tray_yb - 1]) square([lev_tongue, tray_tyb - (tray_yb - 1)]);
  }
  box(pm(tray_px, lev_pin / 2 + lev_play[0]), lev_slot(tray_stroke), [tray_bot - 1, tray_top + 1]);
  // slots: right edge .. 2 left of the stop when out
  for (y = slot_ys) box([stop_x[0] - 2, tray_x[1] + 1], pm(y, slot_w / 2), [tray_bot - 1, tray_top + 1]);
  // the garage's posts (#133): slots open at the left end, to 1 past the posts with the tray in; 45° lead-ins
  for (y = post_ys) {
    box([tray_x[0] - 1, post_x[1] + tray_stroke + 1], pm(y, slot_w / 2), [tray_bot - 1, tray_top + 1]);
    translate([tray_x[0], y, tray_bot - 1]) linear_extrude(tray_t + 2)
      polygon([[-1, -slot_w / 2 - 2], [1.5, -slot_w / 2 + 0.01], [1.5, slot_w / 2 - 0.01], [-1, slot_w / 2 + 2]]);
  }
  // right edge: 0.5 chamfer on top (the pile steps down onto it from the divider)
  translate([tray_x[1], tray_yf - tab_w - 1, tray_top]) rotate([-90, 0, 0]) linear_extrude(tray_yb - tray_yf + tab_w + 2)
    polygon([[eps, -eps], [-0.5, -eps], [eps, 0.5 + eps]]);
}
// Stop: bar + fingers + strut + arm + hub, in the plane stop_x (one YZ outline, extruded); turns about X at stop_axis.
module stop(a = 0) translate([0, stop_axis[0], stop_axis[1]]) rotate([a * stop_open, 0, 0])
  translate([0, -stop_axis[0], -stop_axis[1]]) difference() {
  bz = tray_top + stop_gap;
  ya = stop_axis[0]; za = stop_axis[1];
  union() {
    translate([stop_x[0], 0, 0]) rotate([90, 0, 90]) linear_extrude(stop_x[1] - stop_x[0]) union() {
      translate([card_yc - card[1] / 2 + 1, bz]) square([stop_strut[1] - (card_yc - card[1] / 2 + 1), stop_bar_h]);
      for (y = slot_ys) translate([y - finger_w / 2, tray_top - finger_drop]) square([finger_w, bz + 1 - (tray_top - finger_drop)]);
      translate([stop_strut[0], bz + 1]) square([stop_strut[1] - stop_strut[0], za - (bz + 1)]);
      translate([stop_strut[0], za - 3.5]) square([ya - stop_strut[0], 7]);
      translate([ya, za]) circle(d = stop_hub[0]);
      hull() { translate([ya, za]) circle(d = stop_hub[0] - 1); translate([ya, za + horn_arm]) circle(d = 8); }   // under the hub, 0.5 wider
    }
    // hub right of the plate (towards the servo), up over the horn's arm
    translate([stop_x[1] - eps, 0, 0]) rotate([90, 0, 90]) linear_extrude(stop_hub[1] + eps)
      hull() { translate([ya, za]) circle(d = stop_hub[0] - 2); translate([ya, za + horn_arm]) circle(d = 7); }
  }
  // horn: its arm in a pocket in the hub's face (pointing up, out of the cards' way), pressed in. No centre screw: the left wall,
  // 2 off the stop, keeps it on the spline ⚠️ measure the horn
  translate([stop_x[1] + stop_hub[1] + eps, 0, 0]) rotate([90, 0, -90]) linear_extrude(horn_depth)
    translate([-ya, za]) rotate(90) horn2d();
  translate([stop_x[0] - 1, ya, za]) rotate([0, 90, 0]) cylinder(d = 2.5, h = 10);   // spline's screw hole, unused
  // fingers' tips: 45° on both sides (into the slots)
  for (y = slot_ys, s = [-1, 1]) translate([stop_x[0] - 1, y + s * finger_w / 2, tray_top - finger_drop])
    rotate([90, 0, 90]) linear_extrude(stop_x[1] - stop_x[0] + 2) polygon([[s * eps, -eps], [-s * 0.8, -eps], [s * eps, 0.8]]);
}
// Horn pocket outline: shaft at the origin, arm along +x; l = the arm cut shorter (shaft .. tip circle's centre)
module horn2d(l = horn_arm) hull() { circle(d = horn_hub); translate([l, 0]) circle(d = horn_tip); }
// Horn test (plate 0b): one lever-like block, the horn pocket grown by w per side across and by l at each end along
// the arm, pocket on the bed as the lever prints. Engraved on top in tenths: "w/l".
module horn_test(w, l) {
  t = lev_t;
  difference() {
    linear_extrude(t) translate([-horn_hub / 2 - 3, -horn_hub / 2 - 3]) square([horn_l + 6, horn_hub + 6]);
    translate([0, 0, -eps]) linear_extrude(horn_depth + eps) hull() {
      translate([-(l - w), 0]) circle(d = horn_hub + 2 * w);
      translate([horn_arm + l - w, 0]) circle(d = horn_tip + 2 * w);
    }
    translate([0, 0, -1]) cylinder(d = 2.5, h = t + 2);
    translate([horn_arm / 2 + 1, 0, t - 0.6]) linear_extrude(1)
      text(str(round(w * 10), "/", round(l * 10)), size = 4, halign = "center", valign = "center");
  }
}
// Lever, local: shaft at the origin, arm along -Y, z 0 = its underside (the horn's face). The horn's long arm presses
// into a pocket in the underside; no centre screw: the floor, lev_gap over the arm, keeps it on the spline (as the
// stop's) ⚠️ measure the horn. The pin stands on the arm's end. PETG, prints as placed (pocket on the bed).
module lever() difference() {
  union() {
    linear_extrude(lev_t) hull() { circle(d = lev_hub); translate([0, -lev_l]) circle(d = lev_w); }
    translate([0, -lev_l, lev_t - eps]) cylinder(d = lev_pin, h = lev_pin_h + eps);
    translate([0, -lev_l, lev_t + lev_pin_h - 0.4]) cylinder(d1 = lev_pin, d2 = lev_pin - 0.8, h = 0.4);
  }
  translate([0, 0, -eps]) linear_extrude(horn_depth + eps) rotate(-90) horn2d();
  translate([0, 0, -1]) cylinder(d = 2.5, h = lev_t + 2);   // the horn's screw hole, unused
  translate([0, -lev_l, lev_t + lev_pin_h - 0.4]) difference() {   // pin tip chamfered: finds the plate's slot
    cylinder(d = lev_pin + 1, h = 1); cylinder(d1 = lev_pin, d2 = lev_pin - 0.8, h = 0.4); }
}
module lever_placed(lx, a) translate([lx, lev_y, lev_z[0]]) rotate(a) lever();
// MG90S dummy under the floor: body (+X from the shaft), tabs, spline + horn hub up to the lever
module lev_servo(lx) let(bc = lev_bc(lx)) {
  box(pm(bc, servo_body[0] / 2), pm(lev_y, servo_body[1] / 2), [lev_stop - servo_body[2], lev_stop]);
  box(pm(bc, servo_tabs[0] / 2), pm(lev_y, servo_body[1] / 2), lev_tabz);
  translate([lx, lev_y, lev_stop - eps]) cylinder(d = 7, h = servo_top - 0.5 + eps);
}
// Servo mount under a garage floor (x0: the garage's rear outer face): a ring on the tabs' top faces (2 M2 up into it,
// body through it from below) on a back wall up to the floor, which runs out to it behind the garage (from gyb). Prints
// with the garage on its rear wall (+X up): the back wall grows from the bed, the ring's low-x end runs back to it at 45°,
// the body's hole is a 13 mm bridge.
module lev_mount(lx, x0, gyb) let(r = lev_ring_x(lx), yf = lev_y - servo_body[1] / 2 - servo_clr - wall_t,
                                  d = lev_back[0] + 1 - yf) difference() {
  union() {
    translate([0, 0, lev_ring[0]]) linear_extrude(ring_t)
      polygon([[r[0], yf], [r[1], yf], [r[1], lev_back[0] + 1], [r[0] - d, lev_back[0] + 1]]);
    box([x0, r[1] - 1], lev_back, [lev_ring[0] + 0.01, slide_z]);   // 1 short of the ring's end: no coplanar end faces
    box([x0, r[1]], [gyb - 1, lev_back[1]], [slide_z - wall_t + 0.01, slide_z]);
  }
  box(pm(lev_bc(lx), servo_body[0] / 2 + servo_clr), pm(lev_y, servo_body[1] / 2 + servo_clr), [lev_ring[0] - 1, lev_ring[1] + 1]);
  for (s = [-1, 1]) hole_zx(lev_bc(lx) + s * servo_tabs[3] / 2, lev_y, m2_pilot, lev_ring[0] - 1, lev_ring[1] + 1);
}
// Arc slot through the floor for the pin (± 3° past the stroke's ends)
module lev_floor_slot(lx, s) let(a = lev_phi(s) + 3, w = lev_pin + 2 * lev_play[1], n = 24)
  translate([lx, lev_y, slide_z - wall_t - 1]) linear_extrude(wall_t + 2) union() {
    intersection() {
      difference() { circle(r = lev_l + w / 2); circle(r = lev_l - w / 2); }
      polygon(concat([[0, 0]], [for (i = [0:n]) let(b = -a + 2 * a * i / n) 2 * lev_l * [sin(b), -cos(b)]]));
    }
    for (b = [-a, a]) translate(lev_l * [sin(b), -cos(b)]) circle(d = w);
  }
module hold_lever(t) lever_placed(tray_lx, lev_a(t, tray_stroke));
module hold_servo() lev_servo(tray_lx);
// MG90S dummy: body, tabs, gear dome + spline to the stop's hub
module servo_dummy() {
  box([servo_x, servo_x + servo_body[2]], pm(stop_axis[0], servo_body[1] / 2), pm(servo_zc, servo_body[0] / 2));
  box([servo_tab_x, servo_tab_x + servo_tabs[1]], pm(stop_axis[0], servo_body[1] / 2), pm(servo_zc, servo_tabs[0] / 2));
  translate([servo_x + eps, stop_axis[0], stop_axis[1]]) rotate([0, -90, 0]) cylinder(d = 7, h = servo_top - 0.5);
}
// Holes for the garage's print (on its rear wall, +X up): horizontal ones are teardrops pointing +X
module hole_zx(x, y, d, z0, z1) translate([x, y, z0]) linear_extrude(z1 - z0) rotate(-90) teardrop2d(d, 1);
module hole_yx(x, z, d, y0, y1) translate([x, y1, z]) rotate([90, 0, 0]) linear_extrude(y1 - y0) rotate(-90) teardrop2d(d, 1);
// Garage: floor, walls, roof, rear wall, the rail over the tray's tabs; its open end on the left wall's outer face,
// 4 bolts through ears and the wall; the tray's servo on a mount under the floor, the lever's arc slot through it.
// Prints on its rear wall (+X up): walls and rail grow straight up, ears get 45° backs.
module garage() union() {
  garage_shell();
  // posts (#133): hold the held pile's bottom card while the tray slides in under it; 45° left face (print: underside)
  for (y = post_ys) let(pt = tray_top + post[2])
    translate([0, y + post[1] / 2, 0]) rotate([90, 0, 0]) linear_extrude(post[1])
      polygon([[post_x[1], slide_z - 1], [post_x[1], pt], [post_x[0], pt], [post_x[0] - (pt - slide_z) - 1, slide_z - 1]]);
}
module garage_shell() difference() {
  x0 = gar_x[0] - wall_t; x1 = lw_out;
  rz = tray_top + rail[1];
  union() {
    box([x0, x1], gar_out_y, [gar_floor[0], gar_roof[1]]);
    // ears: front and back, 45° backs
    for (s = [0, 1]) let(yw = gar_out_y[s], d = s == 0 ? -1 : 1, e = gar_ear[0], t = gar_ear[1])
      translate([0, 0, gar_bolt_z[0] - 6]) linear_extrude(gar_bolt_z[1] - gar_bolt_z[0] + 12)
        polygon([[x1, yw - d], [x1, yw + d * e], [x1 - t, yw + d * e], [x1 - t - e - 1, yw - d]]);
    lev_mount(tray_lx, x0, gar_out_y[1]);
  }
  // inside, the rail over the tabs left standing at the front; no roof (Dev 2026-12-05: nothing needs it, bury comes
  // from above, #127): the walls stand wall_t over the inside's top
  box([gar_x[0], x1 + 1], gar_y, [slide_z, rz]);
  box([gar_x[0], x1 + 1], [tray_yf - 0.5, gar_y[1]], [slide_z, gar_top]);
  box([gar_x[0], x1 + 1], gar_y, [rz + rail[0], gar_roof[1] + 1]);
  lev_floor_slot(tray_lx, tray_stroke);
  // bolts through the ears (vertical in print), the head's seat counterbored through the 45° back to the plate
  for (y = gar_bolt_y, z = gar_bolt_z) {
    translate([x1 - gar_ear[1] - 1, y, z]) rotate([0, 90, 0]) cylinder(d = screw_clear, h = gar_ear[1] + 2);
    translate([x1 - gar_ear[1] - gar_ear[0] - 2, y, z]) rotate([0, 90, 0]) cylinder(d = gar_head, h = gar_ear[0] + 2);
  }
}
// Garage spares: the same garage minus what carries nothing (hold-garage-spares.scad). Kept solid: the floor (the tray
// slides on it, the lever's slot and mount under it), the rail, the ears and a rim round every window. Prints on its
// rear wall like the garage: that wall's window lies on the bed; the side walls stand, so their windows are diamonds
// (45° roofs in print, no bridges), only whole ones in the print's up direction (+X).
module garage_spares() difference() {
  garage();
  garage_spare_cuts();
}
module garage_spare_cuts() let(r = spare_rim, x1 = lw_out, ear = gar_ear[1] + gar_ear[0] + 1,
                               side_x = [gar_x[0] + r, x1 - ear - r]) {
  // front wall above the rail, back wall above the floor; both clear of the ears
  for (w = [[gar_y[0] + 1, [tray_top + rail[1] + rail[0] + r, gar_top - r]], [gar_out_y[1] + 1, [slide_z + r, gar_top - r]]])
    translate([0, w[0], 0]) rotate([90, 0, 0]) linear_extrude(wall_t + 2) swap_uv() diamond_windows(w[1], side_x);
  box([gar_x[0] - wall_t - 1, gar_x[0] + 1], [gar_y[0] + r, gar_y[1] - r], [slide_z + r, gar_top - r]);   // rear wall: on the bed
}
// 2D, (u, v) with v = up in print: diamond windows (half diagonal a, struts s between them) over ur × vr. A window's
// top tip stays inside vr (no flat roof); its sides and bottom may be clipped (vertical and floor edges print fine).
module diamond_windows(ur, vr, a = spare_dia, s = spare_strut)
  let(p = 2 * a + s * sqrt(2), um = (ur[0] + ur[1]) / 2, nv = floor((vr[1] - a - vr[0]) / (p / 2)), nu = ceil((ur[1] - ur[0]) / p))
  intersection() {
    translate([ur[0], vr[0]]) square([ur[1] - ur[0], vr[1] - vr[0]]);
    for (i = [0:max(0, nv)], j = [-nu:nu]) let(vc = vr[1] - a - i * p / 2, uc = um + (j + (i % 2) / 2) * p)
      if (uc >= ur[0] && uc <= ur[1] && vc >= vr[0]) translate([uc, vc]) rotate(45) square(a * sqrt(2), center = true);
  }
module swap_uv() multmatrix([[0, 1, 0, 0], [1, 0, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]) children();   // 2D (u, v) → (v, u)
// Case changes for the hold: window in the left wall, holes for the garage's bolts, the servo arms' pilots, its cable slot
// (arms: hold_case_add; H's back border cut to the tray's slide: h_back_border; border H's front: h_insert)
module hold_case_cuts() {
  box([lw_out - 1, left_wall[1] + 1], hold_open[0], hold_open[1]);
  for (y = gar_bolt_y, z = gar_bolt_z) hole_x(y, z, screw_clear, lw_out - 1, left_wall[1] + 1, front = true);
  for (s = [-1, 1]) hole_x(stop_axis[0], servo_zc + s * servo_tabs[3] / 2, m2_pilot, arm_x[0] - 1, arm_x[1] + 1, front = true);
  // servo plug: through the back wall, the border notched under it (roof in print: 5 wide)
  box(servo_slot_x, [back_wall - servo_slot_d, back_out + 1], servo_slot_z);
}
module hold_case_add() for (z = arm_zs) box(arm_x, arm_y, z);
