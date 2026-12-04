// Playfield, gantry and head in place, with both dispensers as ghosts. Preview only (F5). part = one placed piece
// for check_reach.py and make_model.py.
// Pose: ax, ay = the head's axis; hz = the contact plane; turn = the foot (0: +X, 90: +Y); grip = the rocker
// (pf_grip_pick: the pad out, pf_grip_rel: the frame out); carry = a card under the pad.
include <playfield.scad>

part = "all";
ax = pf_take_x - pf_reach;
ay = pf_lanes[0];
hz = pf_hz_low;
turn = 0;
grip = pf_grip_pick;
carry = true;

module piece(name) {
  if (name == "hand")        pf_hand_ghost();
  else if (name == "deck")   pf_deck_ghost();
  else if (name == "field")  pf_field();
  else if (name == "guides") pf_guides();
  else if (name == "posts")  pf_posts();
  else if (name == "ybeams") pf_ybeams();
  else if (name == "yrails") pf_yrails();
  else if (name == "yblocks") pf_yblocks(ay);
  else if (name == "bridge") pf_bridge(ay);
  else if (name == "xrail")  pf_xrail(ay);
  else if (name == "xblock") pf_xblock(ax, ay);
  else if (name == "cplate") pf_cplate(ax, ay);
  else if (name == "zblock") pf_zblock(ax, ay);
  else if (name == "zmotor") pf_zmotor(ax, ay);
  else if (name == "zscrew") pf_zscrew(ax, ay);
  else if (name == "arm")    pf_arm(ax, ay, hz);
  else if (name == "servo")  pf_servo(ax, ay, hz);
  else if (name == "mount")  pf_mount(ax, ay, hz);
  else if (name == "foot")   pf_foot(ax, ay, hz, turn);
  else if (name == "pin")    pf_pin(ax, ay, hz, turn);
  else if (name == "gservo") pf_gservo(ax, ay, hz, turn);
  else if (name == "rocker") pf_rocker(ax, ay, hz, turn, grip);
  else if (name == "pad")    pf_pad(ax, ay, hz, turn, grip);
  else if (name == "frame")  pf_frame(ax, ay, hz, turn, grip);
  else if (name == "card")   if (carry) pf_card(ax, ay, hz, turn);
}

if (part != "all") piece(part);
else {
  %piece("hand");
  %piece("deck");
  color("darkseagreen") piece("field");
  color("seagreen") piece("guides");
  color("silver") { piece("posts"); piece("ybeams"); piece("bridge"); }
  color("dimgray") { piece("yrails"); piece("xrail"); piece("arm"); piece("zmotor"); piece("servo"); piece("gservo"); }
  color("steelblue") { piece("yblocks"); piece("xblock"); piece("zblock"); }
  color("orange") { piece("cplate"); piece("mount"); piece("foot"); }
  color("gold") { piece("pad"); piece("frame"); piece("rocker"); }
  color("black") piece("pin");
  color("white") piece("card");
  color("silver") piece("zscrew");
}
