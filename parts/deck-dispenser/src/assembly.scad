// Deck dispenser in place. Preview only (F5). part = one placed piece for make_model.py and check_deck.py.
// Poses: lift_top = the lift fingers' top (dk_low .. dk_lift_top; rest: dk_rest), comb = 1 (in) .. 0 (out),
// deck = cards in the deck (drawn on the lift, or on the comb when the lift is lower).
include <deck.scad>

part = "all";
lift_top = dk_rest;
comb = 1;
lev_da = 0;   // the comb's lever turned this much further (°, check_deck's self-test)
deck = dk_cards;

deck_h = dk_deck_max * deck / dk_cards;
module piece(name) {
  if (name == "case")               dk_case();
  else if (name == "border")        dk_border();
  else if (name == "frame")         dk_frame();
  else if (name == "back-plate")    back_plate();
  else if (name == "drive-drum")    drum_tf(drive_x) dk_drive_drum();
  else if (name == "idler-drum")    drum_tf(idler_x) dk_stub_drum();
  else if (name == "motor-gear")    motor_tf() motor_gear();
  else if (name == "gate-left")     dk_gate_placed();
  else if (name == "motor")         motor_4023();
  else if (name == "pins")          dk_pins();
  else if (name == "belts")         belts();
  else if (name == "lift")          dk_lift(lift_top);
  else if (name == "lift-nut")      dk_lift_nut(lift_top);
  else if (name == "lift-motor")    dk_lift_motor();
  else if (name == "lift-coupling") dk_lift_coupling();
  else if (name == "lift-screw")    dk_lift_screw();
  else if (name == "lift-switch")   dk_lift_switch(lever = false);
  else if (name == "comb")          dk_comb(comb);
  else if (name == "garage")        dk_garage_part();
  else if (name == "comb-lever")    dk_comb_lever(comb, lev_da);
  else if (name == "comb-servo")    dk_comb_servo();
  else if (name == "up-inner-drum") dk_up_tf(dk_up_xin) drum(false);
  else if (name == "up-outer-drum") dk_up_tf(dk_up_xout) dk_stub_drum();
  else if (name == "up-belts")      dk_up_belts();
  else if (name == "up-pins")       dk_up_pins();
  else if (name == "x-pulleys")     dk_x_pulleys();
  else if (name == "x-stubs")       dk_x_stubs();
  else if (name == "x-belt")        dk_x_belt();
  else if (name == "skr")           dk_skr_dummy();
  // the deck where it lies: on the lift, or on the comb while the lift is under it
  else if (name == "deck") let(z = comb == 1 && lift_top < dk_rest ? dk_rest : max(lift_top, belt_top))
    if (deck > 0) translate([card_x0, card_yc - card[1] / 2, z]) cube([card[0], card[1], deck_h]);
}

if (part != "all") piece(part);
else {
  %piece("case");
  color("lightsteelblue") piece("border");
  color("orange") { piece("frame"); piece("back-plate"); }
  color("teal") { piece("drive-drum"); piece("idler-drum"); piece("motor-gear"); piece("up-inner-drum"); piece("up-outer-drum"); piece("x-pulleys"); }
  color("gold") piece("gate-left");
  color("black") { piece("belts"); piece("up-belts"); piece("x-belt"); }
  color("silver") { piece("pins"); piece("up-pins"); piece("lift-screw"); piece("lift-coupling"); piece("x-stubs"); }
  color("dimgray") { piece("motor"); piece("lift-motor"); piece("comb-servo"); }
  color("plum") piece("lift");
  color("goldenrod") piece("lift-nut");
  piece("lift-switch");
  color("saddlebrown") piece("comb");
  color("lightsteelblue") piece("garage");
  color("teal") piece("comb-lever");
  color("palegreen") piece("skr");
  color("white", 0.6) piece("deck");
}
