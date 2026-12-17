# Card dispenser: roller (belt conveyor) and pusher

The box (Dev's Onshape model) holds Buddy's hand in two piles: **H** on the left, face down over a
camera, and **B** on the lift on the right (Phase 3, #93; pile model: `docs/02-riftbound/design.md`, hand trays H and B, `feed` / `take` / `stack`). This module adds
the roller under H and the pusher on the right wall. The roller moves the **bottom card** of H either way:

Compared with Dev's model: the roller's back plate and the lift's screw sit 8.5 mm further back (`shift`, the 4023
in the back wall). The cards are sleeved, 66.5 × 91 mm (`card`), and sit at y −131.4…−40.4: the lift is a printed part
of this module, its slope right in front of the nut. The box is 10.6 mm shorter at the front (y −154.4). All
coordinates here are the new ones.

**The case is printed from this module** (`case.scad`): Dev's box (`ref/box.stl`, cut out of the Onshape model) with every
change listed under "Changes to Dev's box", plus feet. Two borders slide in from the front as separate parts.

- **take** (−X): out through the open left side onto the belts outside the box, where the arm picks it up.
- **feed** (+X): through the divider's slot onto the lift pile B.

The pusher moves **all of B** back: **stack(B onto H)** (−X): the lift raises B to the pusher, which pushes the pile
over the divider into H's chute, where it drops onto H.

The **hold** on top (#115) keeps a third pile (mostly the graveyard) on a tray in a garage on the left wall:
"How the hold works".

Wiring (SKR Pico, motors, lift switch, 12 V, USB): `docs/03-hand-dispenser/wiring.html`. Where the board and the
cables go (sled under the floor, Pi bay behind it, before the deck dispenser, #113): "Cables" below.

`hand-dispenser.stl` is the whole dispenser: the printed case, the roller, the pusher and the lift in place, the 4023
turned, the cable parts and the hold. It also holds bought parts as stand-ins (motors, pins, screw, nut, O-rings).
`make_model.py` regenerates it.

## How the roller works

```
            left gate (x −5…0, under the left wall)      right gate (x 67.5…72, box)  divider slot
                 │  pile H (x 0.5…67)                          │                  │
   ──────────────▼────────────────────────────────────────────▼─────────────────▼──────── z 66.04
   ═══════════════════════ belts (3 O-rings), top at z 65.49 ══════════════════   lift / B
  (idler drum x −55.7)          bed: belts slide on it            (drive drum x 62) ◄─ 20:16 ◄─ 4023
```

- **Belts:** three NBR O-rings (80 × 3 mm) at y −65.9 / −85.9 / −105.9, running on a printed drive drum and idler drum. They are
  stretched 7 % (279.0 mm path, 260.8 mm free), which gives tension without a tensioner. The pile rests on the belts,
  rubber on card, so only the bottom card moves.
- **Gates:** a bar across the card path, `gap` = 0.55 mm above the belt top (Dev's choice: a pressed card is ≤ 0.5, two ~1.0; 0.05 mm over `card_t`). The bottom card fits
  under it, the second one doesn't. One gate stands on each side of the pile. Both sit at the height of the divider's
  upper block (z 66.04), so the belt top is `66.04 − gap`. The left gate is printed and swappable. The right gate is
  part of the case: the divider's upper block extended 4.5 mm to the left (x 67.5…72), so its
  gap is fixed by the box and the frame (see "Tuning the gap").
- **Slit profile (#99):** a single card has no pile on it to press it flat. With a square gate its bowed leading edge
  stood higher than the gap and stopped at the gate's face (Dev, 2026-11-29). Now, seen from the front, H → B: the
  gate's **lead-in** (20°, 1 mm high, x 67.5…70.25) leads the edge down to the **pinch** (0.55 over the belts on a
  1 mm flat, x 70.25…71.25: a sharp PETG edge would wear and the gap grow with it), then the **relief**: the roof
  rises 27° to 1.5 above the gap at x 74.2 and ends in a 45° chamfer at the divider's B face (z 68.34). The card is
  held flat only at the pinch, not along the 7.5 mm of bar and slot. The floor (lip, slot bottom) is unchanged: a
  floor falling towards B was tried and dropped, since the card's tail under pile H caps a stopped card's tilt at ~5°
  (gravity needs 17–22°). Shallow lead-in because pushing the edge down also presses the
  card onto the belts, so their grip grows with the push (at 45° the push would need ~2× what they give). The chamfer
  pushes a card in pile B that rises past the opening (3.6 mm at the B face) back out instead of catching it. ⚠️ Lead-in
  angle and height are estimates.
- **Left gate's profile (#123):** take had the same problem (Dev, 2026-12-04: a card not pressed down stops at the
  square inner face). The left gate has the same lead-in (20°, 1 mm) and pinch (1 mm flat) from its inner face, mirrored;
  behind the pinch only 1.25 mm of bar is left, so its relief rises just 0.5 to the outer face (open belts beyond, nothing
  to catch). The second card's edge stops in the lead-in, ~1 mm in, instead of at the face. The deck dispenser's gate
  stays square inside (its deck is always weighted).
- **Right gate's lip:** between the drive drum's top (x 62) and the divider (x 72) the card has 10 mm without support,
  and its leading edge would droop into the gap and hit the divider under the slot. The right gate has a lip under the
  card path there: flat top a card + 0.2 below the belt top (z 64.79; the case cuts the divider's lower part down to
  z 64.73 under the slot, Dev's is at 65), drum
  side clear of the drum gear's tips by 0.6 mm (r 9.6, the drums slide onto their pins under it). It runs between the
  frame plates and hangs from the gate's legs above them.
- **Slit ends:** the divider's slot is filled at both ends (case). The fill and the right gate's blocks
  form one 45° funnel. It narrows from the gate's entry side to the card's width + 1 mm per side at the divider's
  right face (y −132.4…−39.4). A card up to ~3 mm (front: the gate's front leg) or ~6 mm (back: the drum gear) off
  centre is led into it.
- **Bed:** the belts slide on a flat bed. One O-ring strand carries only ~2.5 N, so a pile of 20 cards would sag a free
  span by ~1.4 mm and the cards would sit on the bed instead of the rubber.
- **Drive:** the 4023 is turned 90° (shaft to the front, connector down) and sits behind the back plate, in a window
  through the back wall (y −20.5…3, 5 mm out at the back). It rests on a block of the case (the hold) under it, and
  its connector hangs in a 20 mm channel through the hold and the floor: the cable leaves under the box. A 20T
  gear on its shaft drives the 16T gear on the drum: 1.25 drum turns per motor turn, 54.6 mm of belt per motor turn,
  0.27 mm per full step. With the gear pair the drum can sit right at the divider (1 mm gap). A drum directly on the
  motor shaft would end 12 mm further left, because the motor body is 42 mm square.
- **Direction:** motor **clockwise seen from its shaft end** (that is, from the front) = **take**, counter-clockwise =
  feed. Which way "positive steps" turn depends on the coil wiring and the driver: set it once in the firmware (DIR
  inverted or not), no hardware change needed.
- **Why two parts:** a closed O-ring can't go around anything that is held at both ends. The frame (front plate, bed,
  ribs) and the back plate (4023, motor gear, back pins) are separate (Dev, 2026-11-24: the back plate is where all the
  screwing is, easier with no bed over it). The O-rings go on the drums while those sit on the back pins; the frame then
  slides in from the front with the bed between the belt runs (a 1.5 mm chamfer on its back edge lifts the belts).
  Ribs 0 and 1 end in 3 mm tongues, full height up to the bed's top (they print from the build plate up), that go into
  pockets open at the back plate's top: they line the frame up with it, so the front and back pins stay coaxial. The
  tongues' tips are chamfered like the bed's edge.
- **Into the box:** the right gate's legs and lip are in the way from above, so the back plate slides in from the open
  left side (under the left wall and the right gate's legs), the drums onto its pins from the front, then the frame from
  the front. The bed is open over both drums and the drum gear along its whole length, and the left gate's front peg runs
  in a slot through the bed into the front plate's socket. Swept in 1 mm steps against the case, border B, back plate,
  left gate, drums, motor gear and back pins: only the foot sliding on the floor touches.

## How the pusher works

```
  seen from the front (−Y), carriage at home
                                                                   right wall x 143…146
  z 164 ●══════ screw (TR8x8) ══════════╪coupling╪═ shaft ═│17HS4401 (x 146…186, on the wall's outer face)
        │nut│tab                        x 110…134          │
        │   │◣ gusset                                 ┌────┤
  z 141 │   │                                         │    │ plate: 35 high, rests on the lift, face pushes B
  z 116 │   └──────────── bar ─────────────────────── │    │
  z 105 └─────────────────────────────────────────────┴────┘ ← in the wall's notch at home (through the wall and 2.5 out, 2 mm skin)
        x 101.5                                      145.5 148.5
```

- **The carriage is the lift turned 90°:** the plate (35 × 94.5 × 3) is the lift's plate, the bar along the front
  strip its riser, the tab with the TR8 nut its nut tab. One printed part, no rods, every wall 3 mm: the bar is an
  upside-down U (two legs, a deck on top, open below, an end wall at the plate), the gusset two side walls, the tab a
  3 mm plate, round around the nut (Ø22, room for its 4 pegs). The guide ridge runs inside the U.
- **What keeps the nut from turning:** the carriage's weight. Its centre of mass hangs 26 mm behind the screw, so the
  plate presses its lower edge onto the lift (then onto the divider). That holds ~5 mNm (21 g printed). The screw's
  drag tries to lift the plate while pushing, at ~2 mNm per newton of push: the carriage only tips at ~2.5 N, and a
  full pile (30 cards) needs ~0.2 N.
- **Guide against turning:** a ridge along X under the bar (front face y −150.4, z 104.49…107.49, flat 1 mm top, back at
  45°) on the tops of border H, the divider and border B, inside the bar's U (y −150.5…−138.9, 7 high; under the tab
  and the end wall a groove y −150.5…−145.6, 3.5 deep). Turning the plate's far end up moves the bar back (+Y): the groove's front wall meets the ridge 0.1 mm
  later, 58 mm below the screw, so the far end (104 mm behind it) rises ≤ ~0.2 mm (~0.3 with the borders' print
  tolerance) however hard the screw drags. Turning the other way is what stepping onto the divider does (the bar moves
  ~0.6 forward): 0.8 mm behind the ridge (was 0.2 / 1.2: the printed bar sat too loose, Dev 2026-11-27). Free in Z: the plate still rests on the lift by its weight, the guide only
  stops the rise. Each ridge's front face is set back 0.6 mm at its ends, so the groove passes the joints between the
  three parts. At a jam the plate no longer rides up: the motor pushes into it, so keep the current moderate (needed
  for PLA anyway) and watch the TMC2209's stall value (StallGuard over UART) as a jam alarm.
- **Catching the bottom card:** the plate rests *on* the lift, so its lower edge sits at the lift's top, below the
  bottom card's edge. A 0.8 mm chamfer on that edge presses the card down instead of sliding over it. The lift's
  height still matters (calibrate it once, see "Untested assumptions"): if the lift is off by e, the plate tilts and
  its front end lifts by ~0.9 e.
- **Where it runs:** three things fix the layout. The divider block (z 66…104.49, raised for the hold, #115) spans the full depth, so everything that
  crosses it stays above z 105. The lift's slope (from y −40.4 at the plate) rises to z 152.5 while pushing, so nothing may
  sit behind the cards. The cards cover y −131.4…−40.4, and the arm drops cards onto H from above. So the screw, the
  coupling, the tab and the bar run in the **front strip** (bar y −153.5…−135.9); only the plate crosses the card area.
- **Pile height:** up to 35 mm (30 loose cards). The plate is as high as that pile; the motor and its lower screw
  sits on the notch's skin above it (plate top + 0.5 + 2), which sets the screw at z 164.14.
- **Motor:** a 17HS4401 screwed flat onto the right wall's outer face (4× M3 from inside the box). The wall is
  extended 15 mm forward around it, because the motor is wider than the front strip. A wedge under the motor (16 mm
  wide, 45° underside) carries it, so it doesn't hang on its screws alone. The printed plug coupling (Ø16 × 25, `plug-coupling.scad`)
  joins the 5 mm shaft and the screw inside the box; the screw runs to the left wall, turns in a plain hole there and,
  200 mm and uncut, sticks 75 mm out of the box's left side.
- **Home:** the plate sits in a notch in the right wall, its face 2.5 mm behind the inner face (x 145.5, `push_clear`),
  resting on the notch floor 0.3 below the lift's push height, so it can only step *down* onto the lift. The notch is
  5.5 mm deep: through the 3 mm wall and 2.5 out of it; a 2 mm skin behind it is the home stop. The plate's lower edge
  clears the lift plate's edge (x 142.44) by 3.06 mm: the carriage leans on its screw by the printed nut's play, and
  with the plate flush (0.56 mm, until 2026-12-04) the rising lift caught it on the bench. Threaded all
  along, the lean is the thread's radial gap (0.39 per side at `nut_flank` 0.10) over the nut's length: 3.0 mm with
  the 15 mm nut; 25 long it leaned 1.8 but printed too tight (2026-12-14). So the pusher nut (`pu_nut_len` 25) has
  its thread in the middle 13 mm, looser (`pu_flank` 0.15), and a plain Ø8.3 bore 6 long at each end (`pu_bush`)
  that rides on the screw's crests and sets the lean: 0.93 mm. `check_pusher.py` derives the lean from it and tilts
  the carriage by it against the lift at every height. Homed against the skin by StallGuard (SGTHRS 60 at 400 mA, 10 mm/s on the
  bench).
- **Push:** lift plate top to **z 105.49** (`push_lift` = divider top + 1). The plate travels **73.5 mm** (x 145.5 → 72,
  ~9.2 screw turns; the first 2.5 mm reach the pile), stepping down 1 mm from the lift onto the divider; at the end it stands on the divider and the
  pile lies at x 5.5…72 on the hold's tray out, fully over H's chute (#133: the tray is out for every push). Then back home with the lift still up: a 1.5 mm chamfer on the
  plate's return side ramps it back over the lift's edge. Then lower the lift.
- **Direction:** the TR8x8 is right-handed. Which way "positive steps" turn depends on the wiring: set DIR in the firmware.
- **Into H:** the tray pulls back from under the pile (the stop holds it) and it drops 38 mm (z 104 → H's top at ~66).
  Pushed off the divider straight into H it landed sloped (Dev's test, 2026-12-07, #133): it tips once its centre
  passes the edge. Pile H has borders like
  pile B: front and back (left wall to the divider, z 65.09…96: from 0.4 under the belt top, so no card slides out
  under them to the front or back) with inner faces 0.5 mm off the cards at the bottom, leaning out ~10° by 5.3 mm
  to the top (the back one solid to the back wall, the front one the slide-in `border-h`); on the divider side, a wedge on the right gate from its
  inner face (x 67.5, z 69.6) up to the divider's top edge. It leads the pile 4.5 mm to the left, onto the belts
  between the gates.

## Lift

- **Motor under the floor:** with a coupling, a motor inside the box would put the coupling (z 56…82) where the nut
  has to go. So the motor sits under the box: face against the floor's underside, boss in the floor's hole, M3 from
  inside. Its axis is at (109.8, −16.9) (Dev's nut centre, 2 mm left with the right wall), so it reaches under the back wall and its 2 back screw holes are out of reach. It's
  held by the 2 front screws and the boss (the load is the lift's few hundred grams). The coupling sits at z
  13.5…38.5. The motor hangs 40 mm below the floor: the case stands on two rails 42 mm high (below).
- **Lift (printed, `lift.scad`):** seen from the side, Dev's nut tab around the screw at the top (47 mm above the plate
  top), then one slope down to the plate. Plate 67 wide, 3 thick (x 75.44…142.44, 0.44 / 0.56 to the
  divider and the right wall: that keeps it from turning), its top 95 mm from the front edge to the slope's foot: the
  card + 4 mm in front, as Dev's. The slope starts at the cards' back
  edge (y −40.4) and leans back 8 mm up to the tab (~10°), so a card dropping onto a low lift slides down into place;
  it is a 3 mm wall (along Y), its back face leaning like the front;
  from the front it narrows upwards along straight sides from the plate's full width to the tab's 28 mm. The nut
  connection is Dev's as drawn, but the tab is 3 mm (his: 5): round end (r 10.5), Ø10.2 hole for the screw, the
  printed nut's flange against the tab's underside with its 4 pegs in the tab (16 mm square), body hanging below.
  Lowest plate position z 29.29 (a 35 mm pile under the lip); the nut is then at z 58.3…73.3, far above the coupling.
- **Home switch (#100):** Dev's endstop board (40 × 16 × 8, red PCB with the switch and an XH connector) lies flat on
  the right wall's inner face in pile B's back corner: lever edge up, switch end to the front (y −52…−12, lower edge
  z 5.79). The lift plate's underside presses the lever at the lift's lowest: lever tip 23 mm above the board's lower
  edge released, 20 pressed to its stop (Dev measured); at `lift_min` it stands at 20.5, so it clicks just above
  `lift_min` and never hits its stop. The tip is ~11 mm in front of the plate's back edge (y −40.4). The solder needles
  (2.5) sit in a 3 mm pocket in the wall; the PCB rests on one ledge along its lever edge, flush with the wall face, around both holes (2.5 from
  the lever edge, 3 and 22 from the switch end). The wall is 3 mm, so a 2 mm pad outside keeps the pocket closed.
  2 border pins go in from outside through wall, ledge and PCB (`fit_press_h`), tips 1.9 mm out on the switch side.
  The cable leaves straight out of the connector end through a 7 × 14 slot in the back wall (passes a 4-pin XH plug).
  Firmware: home downwards until the switch opens its NC contact; a homing timeout means "lift stuck" (below).
- **Front border (`border-b`, slides in):** in front of the lift plate, from the divider to the right wall, floor to
  the divider's top (z 104.49), filling the front strip to the box front. Its inner face is vertical 0.5 mm in front of
  the plate (y −135.9) up to the plate's lowest top (z 29.29), then leans forward at the slope's angle to y −142.0 at
  z 65, then vertical to the top, which carries the pusher's guide ridge. It keeps pile B from sliding out of the open
  front, and like the lift's slope it leads dropping cards into place.

## How the hold works (#115)

One pile (mostly the graveyard, sometimes the hand) waits in a **pocket** in a **garage** on the left wall's outer
face, over the roller, on a **tray**. Out over H at the push height, the tray takes the lift's pile from the pusher,
or drops a pile onto H while the **stop** holds it back. (First drawn behind the back wall; moved to the left on Dev's
word, 2026-12-03: nothing sticks out the back now.)

**The tray is the floor of every stack (#133, Dev 2026-12-07):** a pile pushed off the divider into H tips once its
centre passes the edge (at any speed) and lands sloped, held diagonally by the 67.5 chute. A floor pulled out from
under a held pile drops it flat (Dev's cardboard test). So B goes onto the tray and drops from there, while the held
pile stays in its pocket: the tray slides out under it and back.

```
  seen from the front (−Y), tray out
                 garage (on the left wall)                 left wall   stop (x 2…5)       divider
  z 140 │                 open on top                 │ ┊ ┃         ║ ┌ servo behind ┐       ┃
        │                                             │ ┊ ┃         ║   pile on the tray x 5.5…72
  z 104 │ ═══ tray (tab under the rail) ══════════════════════════════╪═ comb, slots open at its right edge ══┃
  z 101 └──── floor ──────────▲ post ───────────────┘ ┊ ┃ window  ║ pile H (≤ 35 mm) under it         ┃
         └ MG90S under the floor, shaft up: its lever's pin up through the floor into a slot in the tray (#124)
  x −110                    −68.5…−65.5 (posts)  x −3 ┊ 0  2  5                                     71 72
                 the held pile's pocket: x −65 … 1.5, between the posts and the stop; the tray out from −36
```

- **Sequences** (table, #116). *Stack* (B onto H, #133): stop closed; tray out (the stop holds the held pile, the
  tray slides out under it); lift to the push height, push B onto the tray; pusher home, lift down; tray in: the stop
  holds B, which drops flat onto H, and the posts hold the held pile while the tray slides back under it. *Swap*: feed
  H → B until H is empty (all of the active pile on the lift); stop open, tray out (the held pile rides over H); stop
  closed, tray in: it drops onto H; stop open, tray out; lift to the push height, push; pusher home, lift down; tray
  in with the new pile (it rides into the pocket). *Bury* (a card into the graveyard, no swap, #127): tray in, the playfield's
  head (#95) comes down into the open garage, sets the card on the pile 2 left of the box's left wall, slides it 6.5
  +X through the wall's window onto the pile's footprint (right edge x 1.5) and lets go.
- **Push height raised for it:** the pusher pushes at one height only (its carriage pivots on the screw, the guide
  ridge stops it lifting). So the divider block goes up to z 104.49 = belt top + a full pile (35) + 1 + the tray
  (2.5) + 0.5, and the pusher, borders and case moved up 8.45 with it. A full pile on H fits under the tray out.
  Every drop onto H (stack and swap) comes off the tray: 38 mm, flat.
- **Tray** (PLA, 107.1 × 107.5, 2.5 thick): top at z 103.99, 0.5 under the divider top, its right edge (x 71,
  chamfered) 0.5 off the right gate's wedge: the pushed pile steps down onto it, never into its edge. Slides along X,
  **stroke 70.5**: right edge x 71 out … 0.5 in (1.5 left of the stop; the pile, 1 over the edge, 0.5 off it). Out, its
  front and back edges ride on H's borders, both cut down to z 101.29 (front edge y −139.5 over border H's ledge, whose
  face is at −138.06 there; back edge y −32 over the back border, face −33.74); in, on the garage floor. A tab at its
  left end under the garage's front rail (0.2 play) holds it down. **Length 107.1** (#133): out, it reaches from x 71
  through the wall's window to −36.1, so 57 % of the held pile (x −65…1.5) stays on it (Dev: at least 55 %, `hold_on`);
  the rest hangs 2.7 over the garage floor. In, it moves 70.5 left to −106.6: the garage is 104 inside. Nothing fixed
  sits in H's chute, which would catch a falling pile.
- **Comb:** 3 slots along X (y −115.9, −85.9, −55.9, 5 wide), open at the right edge, to x 0 (out). The stop's fingers
  (3 wide) reach 1.5 under the tray top into them: a card (0.5) can't slip under the stop, and the tray moves either
  way with the stop closed. The pushed pile slides along the slots, not across them. Two more slots (y −125.4,
  −70.9), open at the **left** end with 45° lead-ins, let the garage's posts through.
- **Stop** (PLA): a bar (y −130.4…−38, 1.5 over the tray top, 6.5 high) with the fingers, a strut and a hub, in the
  plane x 2…5 (0.5 left of the pushed pile). It **turns in its own plane** about an axis along X at (y −25, z 128.49),
  like a car-park barrier: closed, the bar lies along the cards' left edges; open (90°), it stands up in front of the
  axis, up to z ~234 (47 over the box top: keep it free ⚠️). A pile is only ever right of that plane (tray out) or
  left of it (in the garage), never in it, so the stop turns with a pile on either side. Open, everything over the
  cards' y range is above a full pile going in.
- **Servo:** MG90S inside the box behind the cards, shaft to the left on the stop's axis, body hanging down
  (x 11.5…39.7, y −31…−19, z 111.74…134.49: box and gear boss, from Dev's model `ws90mgs_real.stl`, 2026-12-07). Its tabs rest against two arms from the back wall (case, x 15.9…18.9,
  M2 pilots at z 109.37 / 136.87). The horn's arm sits in a pocket in the stop's hub (pointing up, 21 × 6.5, 1.8 deep: Dev's print 2026-12-08), pressed in; no
  centre screw: the left wall, 2 off the stop, keeps it on the spline ⚠️ (the horn's height: check).
- **Posts** (#133, in the garage): 2 posts on the floor at the held pile's left edge (x −68.5…−65.5, 0.5 off the
  pile; y −125.4 and −70.9, 3 wide), 2.5 over the tray top, through the tray's left slots. The tray's friction drags
  only the bottom card, so a post as high as 5 cards holds the pile as the stop's 8 mm bar does on the other side; a
  wall instead would cut the bury's card (set down over the pocket's left end) and print as a 130 mm bridge. 45° left
  face (the underside in print). A card buried onto an empty tray is set down over them and drops the last 3 mm.
- **Drive (#124, a servo instead of a 4023 + rack, Dev 2026-12-04):** an MG90S hangs under the garage floor, shaft up
  at (x −65.83, y −11.8), body to +X (x −71.83…−49.08, y −17.8…−5.8, z 61.09…89.29). A **lever** (PETG, 42 mm shaft → pin,
  4 thick, z 93.79…97.79, 0.5 under the floor) sits on its horn: the horn's arm presses into a pocket in its underside,
  no centre screw (the floor keeps it on the spline, as the stop's). A Ø4 **pin** on its end goes up through an **arc
  slot** in the floor (5 wide) into a **slot along Y** in the tray's back-left corner (x −36.1…−25.1 out, y −56.1…−32.3,
  0.3 per side): pin in slot, only X reaches the tray. Tray in … out = the lever at −57° … +57° about −Y; mid-stroke the
  pin is 42 in front of the shaft (y −53.9), at the ends 22.8 (y −34.7). The slot's corner never leaves the garage.
  - Force: MG90S stall 1.8 kg·cm (4.8 V) → 4.2 N at the pin mid-stroke, 7.7 N at the ends (T / (L·cos φ)); the tray
    with a full pile needs < 1 N.
  - Position: no homing, the servo knows its angle. 1° is 0.4 mm at the ends, 0.7 mm mid-stroke; the in and out pulse
    widths are calibrated once (#116).
  - Mount: a **ring** on the servo's tabs (z 81.89…84.89, 2 × M2 up into it, the body through it from below) on a
    **back wall** (y −5.5…−2.5) that runs from the garage's rear wall to the ring and up into the floor, which runs out
    behind the garage to it. It prints with the garage on its rear wall: the back wall grows from the bed, the ring's
    low end runs back to it at 45°, the body's hole is a 13 mm bridge.
  - Why not a gear: 70.5 mm in 180° needs Ø48. Flat behind the rack it sticks 15 mm out the back; upright on the
    rack it would cut the deck's upper belts (same drive there). A crank-slider needs ~4 × its radius in X.
- **Garage** (PETG): inside x −107.1…−3, y −145…−14.9, z 101.29…140.49 (a full pile + 1.5), **open on top** (no roof:
  nothing needs one, and bury comes from above, #127; Dev 2026-12-05), the walls up to 143.49. The pocket is its right
  part (posts to the box); left of the posts only the tray's left end goes. The rear wall is closed: since #133 the
  bury's head hangs over that part, 3 clear of the rear wall (#127's slot in it is gone). Outside to x −110.1 (107.1
  from the left wall), y −148…−11.9. The rail over the tab along its front wall; the servo's mount under the floor,
  the lever's arc slot through it. 4 ears on the
  left wall, M3×10 through ear and wall at y −151 / −8.9, z 112 / 136, nuts inside the box; each ear's 45° back is
  counterbored (Ø5.9) down to the 3 mm plate, so the head sits flat on it (until 2026-12-14 the hole stopped in the
  back: blind) (in front of border H's top and
  behind the servo's arms: clear of the cards, the borders and the pusher's bar). Prints on its rear wall, 107 high.
- **Garage spares** (`hold-garage-spares.scad`): the same garage with ~15 cm³ less solid volume (96.3 → 80.8 cm³,
  ≈ 20 g PETG), same print; print either one. Windows where nothing rides or bolts, a 6 mm rim round each: both side
  walls get diamonds (20 across, 3 mm struts at 45°: their tops are 45° in print, no bridges; only whole
  tips in the print's up direction, clipped at the sides and bottom), the front wall only above the rail, both side
  walls clear of the ears; the rear wall (on the bed) one window. Solid: the floor (the tray slides on it, the lever's
  slot and the servo's mount under it), the rail, the ears.
- **Case:** window in the left wall y −140…−31.5, z 101.29…140.49 (in the print a 39 mm bridge); 4 bolt holes; H's back
  border cut down to z 101.29; the servo's 2 arms; the servo's cable slot (Cables). `case-spares` leaves a post in
  H's back-wall window behind the arms. **Border H:** cut down to z 101.29 from y −140.5 to the cards' front edge (the tray's ledge).
- `check_hold.py`: tray stroke and the pile on it, stop swing, piles, the lever with the tray (pin through the floor,
  pin in its slot), the servo and its mount, the stack (the held pile in its pocket at every tray position, the posts in
  the tray's slots, ≥ 55 % on the tray out), against everything (0 overlapping), 5 self-tests.

## Case

- **One piece.** The gate gap (0.55 mm) is set by a chain: floor → frame → belt top, and floor → divider → the
  divider block's underside (the right gate). A joint anywhere in that chain adds its tolerance to the gap, and every
  split plane through the box crosses it or the walls that carry the motors. It fits the X2D: 189 × 227 mm on the plate,
  167 mm high (256 × 256 × 260; also the 235.5 mm width in dual-nozzle mode).
- **On its back** (back wall's outer face on the plate, the front edge up). Upright it can't be printed: the slot's roof
  (the divider block's underside) is a 103 mm bridge 1 mm above the divider; it would sag shut, and support can't come
  out of a 1 mm slit. On its back, walls, divider, slot, gate and lip are all extruded along the print direction: the
  slot and the gate gap lie in the XY plane (the printer's most precise, as the left gate), and nothing overhangs
  more than 45°. No supports.
- **What that changed** (all in "Changes to Dev's box"): faces towards the back wall would print in mid-air, so the
  right gate's bar runs into the back wall, pile H's back border is solid back to the wall, the pusher motor's hold has
  a 45° back, and the 4023's hold stops at the wall's outer face (the motor's last 5 mm overhang it). Holes across the
  print direction are teardrops pointing to the front edge (up).
- **Front borders as slide-in parts** (`border-h`, `border-b`): their card faces point at the back wall, so on its back
  each would be a 68 mm roof with nothing under it. Supporting them would need 90–130 mm tall trees through the piles'
  space, H's standing on its back border's card face. Printed separately on their ends, the card face is a plain wall. Each fills the
  front strip in front of its pile, flush with the box front, and has a stop: border H's step against the right gate's
  front face (y −141.4), border B's lip over the floor's front edge. 0.2 mm play per side. They carry the pusher's
  guide ridge, so each is held at **both ends** (Dev, 2026-11-26): at the outer end by printed pins through the case
  (H: 2 through the left wall; B: 3 through the right wall + 2 up through the floor), and border H at the divider end by
  **2 more border pins through the divider** (Dev, 2026-11-27) at (y, z) = (−148, 73) and (−148, 87): pushed in from
  pile B's side, the head sunk in a Ø6.4 × 1.4 counterbore (the divider's face stays flat, the head 0.2 under it),
  the shank through Ø3.4 and 6.7 mm into a blind hole in H's end. A push away from the divider pulls the head against
  the counterbore's step; a push to the front shears the shank. Border B goes in after H and covers the heads, so they
  can't back out. Border B needs nothing at the divider (lip, floor and right-wall pins hold it). Replaced 2 steel ties
  in slots open to the front (2026-11-26): the slots held nothing against a push to the front.
- **Walls 3 mm** (Dev's are 5), thinned from the outside so every inner face stays where it was; the floor too (its
  underside at z 2). The divider is 3 (Dev, x 72…75), cut back at its right face: the slot a card runs through is 2 mm
  shorter, and the left face (gates, lip, roller) stays put; everything right of it (right wall, lift, both motors, pusher, border B) moves 2 mm
  left with it, so pile B's compartment and the lift plate keep Dev's 67 mm. No pads: the pusher screw turns in the 3 mm left
  wall (Ø8.6), the pusher motor sits on the 3 mm right wall (M3×6). The pusher's notch goes through the right wall and 2.5 mm out
  of it, so a 2 mm skin covers it from outside (x to 150.5, z 103.19…142.99, front edge to y −33.9, back end at 45°); the motor's underside
  rests on its top. With the top cut (below) the solid volume drops 732 → 470 cm³.
- **Solid-looking blocks** (pile H's back border, the 4023's hold, the border inserts) are not printed solid: the
  slicer fills them with the infill (15 %). Hollowing them in CAD would replace that infill with walls of their own
  and save next to nothing (pile H's back border: ~23 g as a block, ~23 g as a card wall + top + 4 ribs). The lever
  is the infill: 10 % for the case changes nothing that carries load.
- **Top cut at z 187.29** (Dev's box went to 200): the top of the pusher motor's wall extension, the highest thing the
  case carries. The pusher reaches z 176.1, the lift's tab at push height z 152.5.
- **Feet:** two rails under the floor along the left and right edges, 42 mm (the lift motor hangs 40 below the floor),
  front and back open for the cables and the lift motor, which reaches 6.25 mm past the back wall. The roller frame's
  left part now hangs 40 mm above the table instead of standing on it: it's held by its step against the floor's left
  edge and the 4 floor screws (the loads are a few newtons).

### Case spares (`case-spares.scad`)

The same case with ~80 cm³ less solid volume (469.5 → 389.8 cm³, ≈ 100 g PETG: everything removed is ≤ 3 mm wall,
which prints solid). Same print: on its back, no supports. `case.scad` stays as it was; print either one.

- **Rear top cut down:** behind the pusher motor the walls end at z 143.99 (3 over the pusher's notch; the highest card
  is at 140.49, the pushed pile on the lift at push height). In front of y −121.75 (motor face + 3) full height for
  the motor and the screw, 45° in between (prints as a 45° edge).
  The left wall ends higher over the hold's window: z 152.49 (12 over its top), 45° down to 143.99 behind it. Cut to
  143.99 the strip over the window was 3.5 × 3, in print a free post 72 tall: it failed (2026-12-14). Cut away
  entirely, the 45° above it would start in mid-air.
- **Back wall windows** (on the bed, any shape): above pile H's back border (x 6…69, z 110.49…137.99), and behind
  pile B: open from the floor to a crossbar at z 64.29…70.29, above it a solid post behind the lift tab's path
  (x 96.3…123.3; the tab runs 1.4 mm off the wall, the screw can lean it that far, and it
  must rub on a wall, not catch a window's edge), the slots beside the post X-braced (3 mm struts). The wall under pile H (4023, cable, camera) stays closed:
  no stray light under the bed.
- **Floor under the lift:** a window pointed to the front (its roof in print), flat at the back 3 mm short of the
  lift motor's face. The lift plate never comes lower than z 26.
- **Feet:** Warren truss, 3 triangular windows per rail, 45° diagonals, 6.5 mm bottom chord.
- Not cut: walls and divider wherever a card, the lift or the pusher runs along them; the floor under the roller
  (frame screws, the camera's lens and screw holes); the solid-looking blocks (they print at infill anyway, see above).
- Stiffness: the back wall still ties both side walls up to z 143.99 and is closed under pile H; the rims are ≥ 6 mm.

## Cables (#113)

Each dispenser carries its own SKR Pico; motor and switch cables never leave it. The Pi 5 sits in a **bay between this
dispenser's back and the deck dispenser** (Phase 4; Dev, 2026-12-03: the deck stands behind the hand dispenser). From
the back the bay gets one USB, one camera ribbon (≤ 300 mm, Pi 5 CAM0) and gives 12 V. The plan with drawings
(https://claude.ai/artifact/4obbKhQHWFeeNmg4jt2TnW) still has the bay in front: this section is the current state.

```
                   ▲ Pi bay (pi-bay.scad), then the deck dispenser ▲
 ┌──┬──────────────────────────── back ─────────────[lift motor]──┬──┐   seen from above through the floor
 │L │ribbon   servo  roller+hold  USB 12V                         │R │
 │  │ (ties)    [camera]  │ cables    │                           │  │   L, R: rails (42 mm, the table under them)
 │r │                     ▼           ▼ ┌─────────── sled ───────┐ │r ├─▶ window: the sled comes out to the right
 │a │                                   │ SKR Pico, sockets back │ │a │
 │i │                     DC socket     │             Z-STOP     │ │i │
 │l │                                   └────────────────────────┘ │l │
 └──┴──────────────────────────── front ─────────────────────────┴──┘
```

- **Sled (`sled.scad`):** the SKR Pico on 4 standoffs (Pi hole pattern, 58 × 49, M2.5 into Ø2.2 pilots), motor
  sockets to the back, a cradle for the DC socket (plug from the back, 2 tie slots to strap it), a row of tie slots
  along the back strip (USB strain relief, coiled cable). It lies on the table in front of the lift motor
  (x 30…142.5, y −130…−62) and comes out to the right through a **window in the right rail**. The window keeps a
  3 mm chord at the bottom: the plate's right end sits behind it, the finger tab's tooth outside it, so the sled
  can't slide on its own. Lift the tab ~3.5 mm and pull. In print the chord is a post 70 tall (1.5 × 3 failed,
  2026-12-14): 2 struts (1.6 × 2, 45°) tie it to the rail over the window while it prints. **Snip them off with flush
  cutters** after printing and file the stubs flush with the chord's top (the sled's plate slides along it). The window's front edge is a 45° point (the case prints on its
  back: a square edge would be a 36 mm bridge); top at z −2, 4 mm of rail left under the floor.
- **Height:** table z −40, floor underside z 2. Sled 2.5 + standoffs 5 + PCB 1.6 + parts with plugs 13 (⚠️) +
  cables bending up 10 = z −7.9, under the window's top (z −2) with the sled lifted (asserted in `lib.scad`).
- **Ribbon lane:** the camera's connector faces the left rail; the ribbon goes to the rail and back along its inner
  face, standing on edge, held by 2 zip tie pairs through the rail (y −45, −10; holes at z −34 and −16), out of the
  back and up the bay's left edge (its tie slots) to CAM0 ⚠️ where the Pi 5's connector sits decides the last bit.
  `case-spares` has no tie holes: its truss windows take the ties. Keep the ribbon ≥ 10 mm from the roller's cable
  (it comes down the 4023's channel at x 40…60) and cross motor cables only at right angles.
- **USB and 12 V:** from the bay straight in at the back between the roller's cable and the lift motor (x 65…85),
  forward to the sled's back strip (tie slots). USB to the board; the 12 V lead along the strip to the DC socket's
  plug end (y −96, from the back).
- **Camera (`camera-mount.scad`):** Camera Module 3 **Wide** (focus 5 cm…∞). On the case floor its lens would be
  ~48 mm from the card, too close. So it hangs **under the floor**, lens up through a Ø13 hole (teardrop) centred
  under the bed's window (28, −52.9): PCB at z −5…−3.9, the 10.8 mm square lens housing up to z 0.2 (under the
  floor), the Ø6.95 barrel up into the hole, lens front z 3.3, card at z 65.5: **62 mm** (asserted ≥ focus + 5).
  The mount is a plate under the board with 4 standoffs (2 mm, the board's back parts; M2 into Ø1.7 pilots) and 2
  posts up to the floor, held by 2 M3×10 from inside the box into the posts' pilots. The board's connector faces the
  left rail (−X), so the ribbon goes straight into the lane; the plate stops 0.5 short of the connector (2.75 deep on
  the back, the standoffs are 2). Sizes from Raspberry Pi's CM3 Wide mechanical drawing (2026-12-08): the lens sits
  level with the inner hole row, 14.4 from the hole edge (the model had CM2's 9.5 from a misread, 4.9 off: the barrel
  would have hit the floor hole's edge; the case didn't change, only the mount). Autofocus does the rest: set the lens
  once (`LensPosition` ≈ 1 / 0.062 m ≈ 16 dioptres) and keep it fixed while scanning. **Light:** the box is dark under pile H. No light yet: take test shots
  first (sleeve glare decides where LEDs go).
- **Hold cables (#115):** both go down the back to the floor space and on to the board with the roller's cable.
  - *Servo:* from the body's lower end down onto H's back border (z 101.29), back along its top behind the servo
    (y > −31: the tray's back edge runs in front of y −32) and out through a **slot in the back wall** at x 20…25,
    z 97.29…106.29 (the border notched 4 deep there): the plug passes on edge. Down the back wall's outer face (x 20…25,
    left of the roller's 4023, which sticks out 5 mm at x 28.8…71.2), under the floor, forward beside the roller's
    cable to SERVOS. ~280 mm in all: the MG90S's ~250 mm lead needs a **15 cm XH → Dupont lead** (the board's sockets are JST-XH) ⚠️ measure the lead.
  - *Tray servo (#124):* its lead leaves the body under the garage (y −18…−5.8, behind the roller frame, which ends
    at y −20.5), drops behind the box's back-left corner to the table, along the bay's front strip (between the
    rail ends and the Pi, crossing the ribbon at a right angle) to x ~40, into the floor space and forward beside the
    roller's cable to the RGB header (re-pinned lead: wiring sheet → Servos). ~350 mm: a **30 cm XH → Dupont lead** ⚠️ measure. Tie it to the
    stop servo's and the roller's cable.
  - Nothing runs over the mat side (left): the hand (Phase 5) works there.
- **Pusher cable:** down the right wall's outer face, tied to 2 blocks (y −112, z 20 and 60; tie slot along Y, 45°
  on their back), into the rail window over the sled.
- **Lift switch:** out of its back-wall slot, 15 mm down outside the wall, into the tunnel between the lift motor and
  the right rail, forward over the board to Z-STOP. No tie needed.
- **Pi bay (`pi-bay.scad`):** a 2.5 mm plate on the table, 75 mm between this dispenser's back rail ends and the
  deck's; prongs either side of each rail end (no floor under a rail: the dispensers stand on the table) fix both in
  X and the gap in Y, so the hand (Phase 5) finds them in the same place. The plate is cut back under the lift
  motor, which hangs 2 mm over the table and 6.25 mm past the back. Pi 5 on 4 standoffs at x 58…143, y 7.5…63.5,
  USB ports to the right (the hub, 12 V supplies and power strip stand there), open on top for the Active Cooler.
  Its power socket faces this dispenser (left of the lift motor): 9.5 mm free, an angled USB-C adapter (5 A) ⚠️.
  The deck's rails are assumed where this one's are.
- `check_cables.py`: the sled with a block for the board, its parts and plugs, seated and pulled out 2…95 mm (lifted 2),
  and the bay with the Pi, against the case, motors (the hold's too), switch and roller. Self-test: pulled without lifting, it hits the chord.

## Files

The folder holds the print plates ("Print"), `stl/` the single parts and `src/` everything below. All dimensions are in
`params.scad`, in Dev's Onshape model's own coordinates (`ref/box.stl`). Run `parts/cad build dispenser` for the
STLs and `parts/cad render dispenser` for the sheets (`parts/CLAUDE.md`).

| File | What | Print |
|---|---|---|
| `params.scad` | Box measurements, card, belts, drums, gears, layout | |
| `lib.scad` | Geometry of every piece, placed in the box frame | |
| `assembly.scad` | Preview in the box (cut box, lift, turned 4023, card, pile B); `part=` exports one placed piece; poses `-D push=0…1 -D lift_top=105.49 -D sled_out=0…95 -D sled_up=2` | – |
| `roller-frame.scad` | Frame: front plate (front pins, access holes for the motor screws), bed, 3 ribs (3 mm; ribs 0 and 1 with tongues into the back plate), slot for the left gate's front peg | bed down (upside down) |
| `back-plate.scad` | Back plate: holds the 4023, back pins (blind), pockets for the rib tongues | top edge down (upside down), brim |
| `drive-drum.scad` | 16T gear + 3 grooves, 2 bearing seats, solid between the pin pockets | standing, gear down |
| `idler-drum.scad` | 3 grooves, 2 bearing seats, solid between the pin pockets | standing |
| `motor-gear.scad` | 20T, D-bore for the 4023's shaft, M3 set screw + nut slot | gear down |
| `gate-left.scad` | Left gate (the right one is part of the case) | on its side |
| `case.scad` | The case: Dev's box with every change and the feet | on its back, no supports |
| `case-spares.scad` | The case with less filament ("Case spares") | on its back, no supports |
| `border-h.scad`, `border-b.scad` | Front borders of piles H and B, slide in from the front | on their end (as in the file) |
| `pusher.scad` | Pusher carriage: plate, bar, nut tab | as placed, bottom down |
| `lift.scad` | Lift: plate, slope, Dev's nut tab (replaces Dev's lift) | as placed, plate down, auto supports under the tab |
| `pusher-nut.scad` | TR8x8 nut (4 starts) of the pusher: brass nut's flange, body Ø11 × 25 (thread 13 in the middle, guide bores at the ends; the lift nut: 15, threaded), 4 pegs into the tab | flange down |
| `plug-coupling.scad` | Rigid coupling without bolts: D-bore pressed onto the 5 mm shaft, TR8x8 thread the screw turns into (used) | motor end down |
| `lift-nut.scad` | TR8x8 nut of the lift: body Ø11, 45° cone up to the flange, 4 pegs into the tab | body down |
| `border-pin.scad` | Pin with a head, 11×: holds the borders through the case's screw holes (9) and the lift's home switch (2) | head down |
| `fit-test.scad` | Fit test for the printed joints: peg holes (vertical, horizontal), steel pin holes | as in the file |
| `pilot-test.scad` | Pilot test: M3 pilot holes 2.6…3.0 in a 6 mm wall, as in the roller plates' feet | as in the file |
| `horn-test-{a,b,c}.scad` | Horn pocket test: the MG90S horn's pocket grown w/l = 0.2/0.2, 0.2/0.4, 0.4/0.6 (per side across / per end along, engraved in tenths), 4 thick as the lever | as placed: pocket down |
| `make_model.py` | `hand-dispenser.stl`: every placed piece of `assembly.scad` (case, roller, pusher, lift, lift motor under the floor, cables, hold) | – |
| `ref/` | Box, lift and 4023 as cut out of Dev's Onshape model once (frozen: the model itself is no longer in the repo) | – |
| `sled.scad` | Sled for the SKR Pico: standoffs, DC socket cradle, tie slots, finger tab ("Cables") | plate down, no supports |
| `pi-bay.scad` | Pi bay behind the dispenser, before the deck dispenser: plate, rail-end prongs, Pi standoffs, tie slots | plate down, no supports |
| `camera-mount.scad` | Camera Module 3 Wide under the floor: plate, 4 standoffs, 2 posts to the floor ("Cables") | plate down, no supports |
| `check_cables.py` | Collisions of the sled (seated, pulled out) and the Pi bay with the case and the motors ("Cables") | – |
| `hold-tray.scad` | Hold tray (#115): comb plate, the lever's slot in its back-left corner (#124), hold-down tab | plate down |
| `hold-stop.scad` | Hold stop: bar, fingers, strut, hub on the servo's horn | on its left face |
| `hold-lever.scad` | Hold lever (#124): on the tray servo's horn, Ø4 pin into the tray's slot | as placed: horn pocket down, pin up |
| `hold-garage.scad` | Hold garage: tray's room, rail, the tray servo's mount under the floor, the lever's arc slot, bolt ears | on its rear wall (x −110.1), no supports |
| `hold-garage-spares.scad` | The garage with less filament ("Garage spares") | as the garage |
| `check_hold.py` | Collisions of the hold: tray stroke with its pile, stop swing, a full pile on H ("How the hold works") | – |
| `check_pusher.py` | Collisions over the pusher's stroke with the lift at push height and a full pile, and of the lift with its nut (lowest, 2 between, push height) with the box, the pusher at home and its own motor and coupling | – |

```bash
cd parts/tools && uv run python ../dispenser/src/check_hold.py   # after a hold, pusher or box change: must print 0 overlapping
cd parts/tools && uv run python ../dispenser/src/make_model.py # after any change
cd parts/tools && uv run python ../dispenser/src/check_pusher.py # after a pusher, lift or box change: must print 0 overlapping
cd parts/tools && uv run python ../dispenser/src/check_cables.py # after a sled, bay or box change: must print 0 overlapping
```

## Parts

| Qty | Part | Note |
|---|---|---|
| 3 | NBR O-ring 80 × 3 mm (ID × cord), 70 Shore A | The belts. ⚠️ Different size: change `oring_id`, the drum distance follows |
| 4 | 685ZZ bearing, 5 × 11 × 5 | Pressed into the drum ends (#59; MR105 5 × 10 × 4 fits too with `bearing` changed back) |
| 6 | Dowel pin Ø5 × 20 mm, ISO 8734 (hardened, m6), RS PRO | One per bearing, bought ready-made: nothing to cut (#57). Fixed: the drums turn on their bearings. 2 spare |
| 3 | M3×6 socket head | 4023 to the back plate (the 4th hole would cut into the drive pin's hole) |
| 1 | M3×5 set screw + M3 nut | Motor gear onto the shaft's flat (5 mm from the flat to the hub surface: flush) |
| 4 | M3×12 | Back plate and frame to the box floor, from below (2 each): they set the belt height, so screws, not pegs. Plain machine screws, threaded into pilot holes sized by the pilot test |

**Pusher and lift motor**

| Qty | Part | Note |
|---|---|---|
| 2 | 17HS4401 + TR8x8 lead screw 200 mm | Pusher and lift. Screws uncut; nuts and couplings printed (`pusher-nut.scad`, `lift-nut.scad`, `plug-coupling.scad`). The Purecrea flexible couplings from the shopping list aren't used (below) |
| 4 | M3×6 socket head | Through the 3 mm right wall into the pusher motor's face, from inside (M3×8 would bottom out) |
| 2 | M3×6 socket head | Through the 3 mm floor into the lift motor's face, from inside (M3×8 would bottom out) |

**Both screws are 200 mm, not cut** (stock length). Each goes into its coupling up to the motor shaft's tip. The
pusher's then sticks out of the left wall by 75 mm (x −78…−3, at y −145.9, z 164.14), the lift's 39 mm above the box
top (z 187.3…226, at x 109.8, y −16.9). ⚠️ Both turn while the dispenser runs: keep cables, hair and fingers away from
the ends; nothing may be mounted there.

**Hold (#115)**

| Qty | Part | Note |
|---|---|---|
| 2 | MG90S micro servo (metal gears) | The stop on SERVOS, the tray (#124) on the RGB header, each on an XH → Dupont lead (wiring sheet → Servos). One is the motion controller's spare: **buy one** |
| 4 | M3×10 + M3 nut | Garage ears through the left wall, nuts inside the box |
| 4 | M2×5 | Servo tabs: the stop's into the arms' pilots, the tray's into the ring's ⚠️ not in the M3 assortment |
| 1 | Servo extension 15 cm (JR, 3-pin) | The stop's lead doesn't reach SERVOS (~280 mm route) ⚠️ |
| 1 | Servo extension 30 cm (JR, 3-pin) | The tray servo's lead to the board (~350 mm route) ⚠️ |

**Cables (#113)**

| Qty | Part | Note |
|---|---|---|
| 8 | M2.5×6 pan or socket head | SKR Pico and Pi 5 onto their standoffs, self-tapping into Ø2.2 pilots ⚠️ not in the M3 assortment |
| ~15 | Zip tie ≤ 3.6 × 1.2 mm | Ribbon lane (2), the hold's cables (3), pusher cable (2), DC socket (2), sled and bay (USB, coils) |
| 1 | Pi 5 camera cable 300 mm (22-pin 0.5 mm → 15-pin 1 mm) | Camera under pile H → CAM0 |
| 4 | M2×5 pan head | Camera onto its mount, self-tapping into Ø1.7 pilots ⚠️ not in the M3 assortment |
| 2 | M3×10 | Camera mount: from inside the box into the posts |
| 1 | Angled USB-C adapter, 5 A ⚠️ | Pi 5 power in the bay (9.5 mm free), or the bay grows for a straight plug |

Screws into printed parts go into pilot holes (`screw_pilot`, from the pilot test): only the 4 frame screws are left (#63).

## Printed joints

Instead of screws wherever a joint only locates or carries a light load (#63). Every peg is Ø3 (`peg_d`) with a
chamfered tip; the holes take their fit from the fit test (below). Screws stay where something must be clamped: the
motors, the motor gear's set screw, and the roller's 4 floor screws (the belt height and with it the 0.55 gap depend on
the frame being pulled flat onto the floor; the left wall and the gate's legs leave it 0.3 mm to lift).

| Joint | How | Fit |
|---|---|---|
| Lift nut → lift tab | 4 pegs on the flange's top into the tab (Ø3 holes at ±8). The screw pushes the nut up into the tab, the lift's weight keeps it there; the pegs only stop it turning | `fit_press` (vertical) |
| Pusher nut → pusher tab | 4 pegs on the flange's tab side (Ø3 holes at ±8, like the lift; the tab is round there, Ø22 like the flange). Pushing presses the flange onto the tab; the pressed pegs carry the light return stroke. No clip: a groove for one would cut into the nut's 1.3 mm wall under the thread | `fit_press_h` (horizontal, flat-topped teardrops) |
| Frame → back plate | Ribs 0 and 1: 3 mm full-height tongues into pockets open at the back plate's top. They line the frame up; its 2 floor screws hold it | `tongue_fit` 0.1 per side ⚠️ untested |
| Steel pins | Back ones in the back plate's blind holes, front ones pushed through the front plate into the bearings, flush with its outer face. All 4 holes Ø5.05 (Dev measured 2026-11-24: Ø5.2 printed ~5.2, Ø4.95 vertical printed 4.9) | `pin_hole` |
| Borders H, B | 9 printed pins (`border-pin`): head outside (in the divider: sunk in a counterbore), through the case's Ø3.4 holes into the border | H (left wall, divider), B through the right wall: `fit_press` (vertical); B from below: `bpin_up_fit` (−0.025, tighter than `fit_press_h`: the pins hang and fall out at 0) |
| Lift home switch | 2 border pins from outside through the right wall and its bosses into the PCB's Ø3 holes (#100). If the board is loose on them: a drop of hot glue on each tip | `fit_press_h` (horizontal) |

**13 holes, 9 pins:** the case has 13 Ø3.4 holes along the front and under the roller. 9 take border pins (2 through
the left wall and 2 through the divider into border H, 3 through the right wall and 2 up through the floor into border B). The other 4 (floor, under the roller) take the frame's
4× M3×12: they press their own thread into the pilot holes in the back plate's and the frame's feet, so a pin doesn't
fit there by design. Border B's pins hold against gravity: a pin that slides out of B means its hole is
too big, not a pin that's too short.

**Fit test first** (on `0-tests.stl`, PETG 0.2 mm, ~15 min). Holes 1…6 count from the chamfered corner:

| Hole | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| Peg holes, gap per side (`fit_steps`) | −0.05 | 0 | +0.05 | +0.10 | +0.15 | +0.20 |
| Steel pin holes, Ø (`pin_steps`) | 4.85 | 4.90 | 4.95 | 5.00 | 5.05 | 5.10 |

Try one of the two printed pins in every hole of the 3 mm base (vertical holes) and of the standing wall (horizontal):
- **press** = the tightest hole the pin goes into fully by thumb, and stays in when you turn the part over;
- **slip** = the tightest hole it slides into and out of freely without wobbling.

Same with a Ø5 dowel pin in the 6 mm block: the tightest hole it goes into by firm hand pressure. Tell Claude the
five hole numbers (press and slip, vertical and horizontal; pin): they go into `params.scad`, plates 2 and 3 are
rebuilt. The pegs themselves don't change, so plate 1 can print right away.

Result (2026-11-09): vertical press 3, slip 4; horizontal press 2, slip 3 (vertical holes print smaller). The steel
pin: Dev measured the first roller print instead (2026-11-24, above): `pin_hole` Ø5.05 in both plates.

Checked on the borders (2026-11-11): printed from a stale plate 2 with the pre-test fits, border H's Ø3.0 vertical
holes (= hole 2) were too tight and border B's Ø3.1 horizontal holes (= hole 3) let the pin slide out: both as the fit
test predicts, also in 7 mm deep holes. Current: H Ø3.1, B Ø3.0.

**Thread test** (printed 2026-11-17 on the 1b reprint plate). The first gear and nuts (2026-11-16) didn't fit: the gear's
D-bore was Ø5.15 (between press and slip: it predates the fit test), and the nuts had 0.2 mm radial gap, which on a
TR thread's 15° flanks is only 0.05 mm per flank (the flanks carry, not the crests), below even the press fit. Now
`bore_gap` = slip (Ø5.2, flat at 2.1) with a 0.4 chamfer at the bed face against elephant foot, and `nut_flank` is
the gap per flank. Ribs on a ring = its number:

| Ring | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Nut rings: gap per flank (`nut_flank_steps`) | 0.10 | 0.15 | 0.20 | 0.25 |
| D-bore rings: gap per side (`bore_steps`) | 0.10 | 0.15 | 0.20 | – |

Nut: the tightest ring that turns along the screw by fingers without binding, ring flat in the fingers (no rocking on
the screw). Bore: the tightest ring that slides onto the motor shaft by hand. The gear and nuts on the same plate have the
middle values (nut ring 2, bore ring 1): if they fit, done. If a ring other than that one is the right one, tell Claude
its number: it goes into `nut_flank` / `bore_gap`, and that part is reprinted from `stl/`.

**Result (Dev, 2026-11-17):** nut ring 1 fits (0.10 per flank), so `nut_flank` = 0.10. Bore ring 1 (0.10) is too tight,
ring 2 (0.15) very slightly loose, so `bore_gap` = 0.125 ⚠️ (between two tested steps). The gear and nuts from 1b
(bore 0.10, nuts 0.15) were reprinted with these values.

**Pilot test** (on `0-tests.stl`, PETG 0.2 mm, ~10 min). The first roller plates had Ø2.5 pilots: an M3
machine screw (core Ø2.39) can't be turned into them by hand (Dev, 2026-11-25). Vertical holes print ~0.1 small, so
that hole was the screw's core: the thread had to push aside its full depth of PETG, and a machine screw has no
cutting edge. 2.5 is the pilot for screws made for plastic (PT/K30 type), not for M3 machine screws. The test block
is the plates' feet: a 6 mm wall, holes 10 deep, open at the top with a 0.5 mm lead-in, holes 1…5 from the chamfered
corner:

| Hole | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Pilot Ø (`pilot_steps`) | 2.6 | 2.7 | 2.8 | 2.9 | 3.0 |

Turn an M3×12 into each hole with an Allen key or a screwdriver, all the way, then tighten it gently. Pick the
**tightest hole it goes into without a fight** that still grips: the screw doesn't spin freely when tightened and
doesn't pull out by hand. Tell Claude the number: it goes into `screw_pilot` and the roller plates
(`2-petg.stl`) are rebuilt and reprinted. Already printed plates: a drill bit of that size turned by hand (fingers or a pin vise)
opens the holes in soft PETG, no machine needed.

**Result (Dev, 2026-11-25):** hole 2 (Ø2.7) is right for M3, so `screw_pilot` = 2.7; plate 2 is rebuilt with it.

**Couplings: printed and rigid** (2026-11-17). The Purecrea flexible couplings let the screws flop: a flexible
coupling only works when the screw has its own bearing at the far end, and the lift's screw has none (its top is
free). A rigid coupling lets the motor's bearings hold the screw straight. No bought rigid coupling fit, so it's
printed: first a clamp coupling (Ø22 × 25, round bores, 2 × M3×12 across a slot), since 2026-11-19 the plug coupling.

**Plug coupling** (2026-11-19, replaces the clamp coupling): Ø16 × 25 PETG, no bolts. Lower half a D-bore pressed
onto the shaft (`plug_bore` 0.10 per side: the D-bore press fit from the thread test), upper half a TR8x8 internal
thread (`plug_flank` 0.10, as the nuts) the screw turns into until its end jams on the step in the middle (12.5 mm
each). The shaft and screw ends sit where they did with the clamp coupling; `check_pusher.py`: no collisions.
⚠️ Assumes the 17HS4401's shaft has a D-flat (4.5 mm across, as the 4023's) along its last 12.5 mm: check before
printing; a round shaft needs a clamp coupling (removed 2026-12-05; in Git: `git show 6e1af26:parts/dispenser/src/lib.scad`, `rigid_coupling()`). ⚠️ The jam is the only thing that keeps the screw from turning
out: it holds while the screw's torque stays below the tightening torque. Torque in the screw's unscrewing
direction (the motor reversing against a load or a stall) is what can loosen it. Tighten firmly; if a screw works loose
in use, the fix is a cross pin through coupling and screw, not tighter threads.

## Print (Bambu X2D)

**Print the `.stl` files in this folder**: one per print job, parts already in print orientation, laid out and spaced, centred.
Drag one file into Bambu Studio, pick the filament and the settings in its row, slice, print. Every plate is the
**current full set**, never a "reprint" plate: to reprint, print the plate again or only the changed parts from `stl/`
(one part alone needs no arranging). What changed since Dev's last prints is in #93. `parts/cad plate dispenser`
rebuilds the plates from `src/cad.toml`.

Numbers: **0** tests, **1** PETG 0.12 mm, **2** PETG 0.20 mm, **3** PLA, **4** PETG on textured PEI; a letter is
another job at the same layer height (other infill or brim, or parts that change together).

| Plate | Parts | Filament | Settings (rest: Bambu's preset) |
|---|---|---|---|
| `0-tests.stl` | fit test + 2 test pins ("Printed joints"), pilot test ("Pilot test"): after a printer or filament change. The thread test is `stl/thread-test.stl` (0.12 mm) | PETG | 0.20 mm, 4 walls, 15 %, no supports |
| `0b-horn-test.stl` | 3 horn pockets grown w/l = 0.2/0.2, 0.2/0.4, 0.4/0.6 (per side across / per end along, engraved 2/2, 2/4, 4/6): press the horn's flat side into each; the snuggest that goes fully in by hand sets the pocket for the stop, the levers and the playfield's foot and rocker | PETG | 0.12 mm, 4 walls, 15 %, no supports |
| `1-petg-fine.stl` | drive drum, idler drum, motor gear, left gate, pusher nut, lift nut, hold lever | PETG | 0.12 mm, 4 walls, 15 %, no supports, **brim: outer only** (the drums stand 107 mm on Ø15–18) |
| `1b-couplings.stl` | 2 plug couplings (lift, pusher) | PETG | 0.12 mm, 4 walls, **100 % infill**, no supports |
| `2-petg.stl` | roller frame, back plate | PETG | 0.20 mm, 4 walls, 15 %, no supports, **brim** (the back plate stands on its 6 mm edge) |
| `2b-borders.stl` | border H, border B, 11 border pins (9 hold the borders, 2 the lift's home switch). The borders change with the case: print them together | PETG | 0.20 mm, 4 walls, 15 %, no supports |
| `2c-cables.stl` | sled (SKR Pico), Pi bay, camera mount (#113) | PETG | 0.20 mm, 4 walls, 15 %, no supports |
| `3-pla.stl` | pusher, lift | PLA | 0.20 mm, 4 walls, 15 %, **supports on: tree (auto), on build plate only** |
| `3b-hold.stl` | hold tray, stop (#115) | PLA | 0.20 mm, 4 walls, 15 %, no supports |
| `4-garage.stl` | hold garage (#115), on its rear wall | PETG | 0.20 mm, 4 walls, 15 %, no supports, textured PEI |
| `stl/hold-garage-spares.stl` | or this one instead: the garage with ~20 g less PETG ("Garage spares") | PETG | as `4-garage` |
| `stl/case.stl` | case, on its back (a job of its own); snip the 2 struts in the sled window after (Cables) | PETG | 0.20 mm, 4 walls, 15 %, no supports, textured PEI |
| `stl/case-spares.stl` | or this one instead: the case with ~100 g less PETG | PETG | as the case |

Why these settings:

- **Plate 1 at 0.12 mm:** fits and teeth (bearing seats, gear mesh, the nut's thread, the left gate's gap step). The
  nut needs 0.12 most: the 1.3 mm under its thread root is all perimeters. One layer height for the whole plate (a
  plate prints as one object); the drums only cost time at 0.12, not accuracy.
- **Brim on plate 1:** the file is one object, so Bambu's "auto" brim judges the whole plate and leaves the drums
  and the lift nut without one. The lift nut stands on its Ø11 body (~30 mm², 16 mm² in the first layer: the thread's
  lead-in) with the Ø22 flange 15 mm up: without a brim it came loose on the 1b reprint (2026-11-17, spaghetti). Outer brim, 5 mm,
  Bambu's 0.1 mm gap: it peels off the gear teeth.
- **4 walls everywhere:** every wall is ≤ 3 mm, so 3 or 4 walls both print it solid; one value for all plates.
- **No supports:** horizontal holes are teardrops, the drum grooves are teardrop-shaped and the lower bearing seat
  ends in a 45° cone. The pusher's U is a bridge.
- **Supports on plate 3:** only the lift's nut tab needs them; Bambu Studio generates them ("on build plate only"
  keeps them off the lift's own faces). Clean the tab's underside after removing them (the nut flange's seat).
- **Card thickness:** the case is built for `card_t` 0.5 (sleeved, pressed flat; loose, bow and air make it > 1 mm)
  and `gap` 0.55. The belts sit at `66.04 − gap`, the right gate's lip a card + 0.2 below them, the slot's bottom just
  under the lip. If the gap needs changing, the printed case stays and only the frame moves the belts ("Tuning the
  gap"); the legs leave 0.5 above the plates for that.
- **Case:** on its back as the STL comes, the long side (227) along the plate's Y. ~0.5 kg PETG by my estimate (470 cm³
  solid). Textured PEI, no brim: the whole back wall is on the plate. Check the 4023 window's edges after the first
  layers (elephant foot: keep Bambu's compensation on, the window has only 0.3 mm play). Why one piece and on its
  back: "Case" above.
- **Borders** stand on their ends; border H is 72 mm tall on a 25 × 22 mm foot. Add a brim only if it wobbles.
- The left gate prints on its side so the gap step lies in the XY plane, where the printer is most accurate; the profile's relief overhangs 22° there, the lead-in leans inwards (no supports).
- **Lift and pusher: PLA.** Neither carries more than a few newtons. PLA is stiffer than PETG and holds the sliding
  edges and the lift's 0.44 / 0.56 mm side gaps more accurately. The limit is heat: PLA softens from ~55 °C, and at
  home the pusher's nut sits 1.5 mm from the coupling and its plate's top corner ~2 mm under the motor (through the
  wall's 2 mm skin). Run both motors at moderate current with a low hold current (a 17HS4401 at its full 1.7 A gets
  hotter than that) ⚠️.
- Lift: plate down. Every other side down either stands the 3 mm plate on its edge or turns the slope's sides past 45°.
- Pusher carriage: as it sits in the box, bottom down: the plate's lower edge, the one that slides, comes out of the
  bed flat, and the chamfers take the elephant foot. The nut hole is a teardrop with its tip cut flat (a full tip
  would cut into the upper peg hole). Every other side down puts the tab or the plate in mid-air.
- **Lift nut: body down.** Its pegs face the tab, which is above the flange, so they have to print upward: the flange
  sits on a 45° cone. It stands on a 26 mm² ring, 18 mm tall: plate 1's brim holds it.
- **Fit test (plate 0) at 0.20 like plates 2 and 3**, whose holes it tunes. The lift and pusher are PLA: their holes
  get the PETG values, PLA prints holes a little larger ⚠️.
- **TR8 nuts: PETG**, not PLA: it wears less on the steel screw. Test each on the screw by hand before assembly: it
  should turn along the whole screw without binding and without wobble. Binds → `nut_flank` + 0.05, wobbles → − 0.05
  (per flank, `params.scad`; from the thread test: 0.10). A printed nut drags more than brass: set the pusher's StallGuard threshold
  with these nuts (again with the 25 mm pusher nut: SGTHRS 60 was found on the 15 mm one).

## Assembly

The 4023 sits in the back wall and the right gate (case) is above the plates' right ends, so the back plate goes in
first, from the left, and everything else follows from behind and from the front.

1. **Bearings:** press 2 685ZZ into each drum, pushing only on the outer race.
2. **Back plate into the box:** left gate pressed into the back plate's socket first. Slide the plate in from the open
   left side, under the left wall and the right gate's legs, until its step sits against the left edge of the box
   floor. 2× M3×12 from below.
3. **Motor:** cable plugged in. Push the 4023 through the back wall's window from behind, sliding on the hold,
   connector down in the channel, cable out under the box. Boss into the plate's recess, 3× M3×6 from the front;
   the heads sink into the plate. The drum gear will run over them. Nothing is in front of the plate yet.
4. **Motor gear:** on the shaft, flush with the drum gear's plane (7 mm in front of the motor face). Tighten the set screw on the flat.
5. **Drums:** drop the 2 back pins into the back plate's blind holes, then slide the drums onto them from the front with
   the drive drum's gear at the back, meshing. The drive drum passes under the right gate's lip and front leg.
6. **Belts:** the 3 O-rings over both drums, into the grooves.
7. **Frame:** from the front, bed between the belts' top and bottom runs (its chamfered back edge lifts them), the left
   gate's front peg in the bed's slot, until the rib tongues sit in the back plate's pockets and the gate's peg in the
   front plate's socket. 2× M3×12 from below through the floor. Then push the 2 front pins through the plate into the
   front bearings until flush with its outer face (firm hand pressure; never hammer through a bearing). For new
   O-rings: border B and border H out (steps 9, 8), front pins and floor screws out, pull the frame off to the front.
8. **Border H**, last: it reaches down to under the belt top, so the drum gear and the O-rings can't pass under it.
   From the front between the left wall and the right gate, until its step stops at the gate's front face. 2 border
   pins through the left wall from outside, then 2 through the divider from pile B's side (lift down, finger in
   through pile B; the heads drop into the counterbores, push until flush).
9. **Border B** (after H: it covers H's divider pins): over the floor from the front until its lip stops at the
   floor's front edge; 2 border pins from below through the floor's holes and 3 through the right wall, pressed in by
   thumb. To take a border out, pull its pins by the heads (pliers); border B first.

**Coupling** (`plug-coupling.scad`, both screws): D-bore half onto the motor shaft, flat to flat, pressed on until
the shaft's tip reaches the step in the middle (shaft end on a hard surface, push the coupling by hand or with a
vise; never hammer the motor's shaft: its bearings take it). The screw then turns into the thread half until its end
jams on the step/shaft tip; tighten firmly by hand (hold the coupling with pliers wrapped in a cloth). A coupling
that turns on the shaft by hand is too loose: reprint it with a smaller `plug_bore`.

**Lift:** motor under the floor (boss into the floor's hole, 2× M3×6 from inside), coupling pressed on the shaft
(z 13.5…38.5). Nut under the lift's tab, flange up, its 4 pegs pressed into the tab's holes, body
down. Outside the box, turn the
screw through the nut (the lift can't turn once it's in). Lower lift and screw in together, screw end into the
coupling's thread, turn it in until it jams, tighten.

**Pusher:**

1. **Motor:** coupling pressed on the shaft (its middle at the shaft's tip, 24 mm from the face).
   Motor onto the right wall's outer face, boss in the wall's hole, 4× M3×6 from inside the box, **loosely** for now.
2. **Nut:** body through the tab from the right (motor side), its 4 pegs pressed into the tab's holes around it.
3. **Carriage in:** borders in, lift at push height (turn its screw by hand). The ridge is in the way of sliding the
   carriage straight into the notch, so put it in halfway along instead (plate over the lift, around x 100): from the
   front, held ~3 mm high, then set down with the groove over the ridge and the plate on the lift. Hold it there.
4. **Screw in:** through the left wall's hole from outside, thread it through the nut by turning it, into the coupling's
   thread until it jams; tighten (hold the coupling through the open front). Now the motor's 4 screws: the coupling is rigid and the screw also
   turns in the left wall's hole, so the motor has to line up with that hole. Turn the screw by hand while
   tightening them one by one; if it gets stiff, loosen, nudge the motor (its boss has 0.3 mm play), retry. Then turn
   the screw to bring the carriage home into the notch.
5. **Check:** turn the screw by hand with the lift at push height. The plate must slide on the lift, step down onto the
   divider, and come back over the lift's edge and into the notch without catching.

**Hold (#115)**, after the pusher:

1. **Tray into the garage** from its open end, tab under the front rail, all the way in (against the rear wall): its
   two slots at the left end (lead-ins) go over the floor's 2 posts (#133). It must slide its whole way without catching.
2. **Tray servo (#124):** horn's long arm pressed into the lever's pocket. Tray to mid-stroke; lever in from the
   front under the garage, its pin up through the floor's arc slot into the tray's slot, lever pointing straight to
   the front (−Y). Centre the servo (1.5 ms, or turn the spline by hand to the middle of its range) and push it up
   into the ring from below (the lever can't pass the ring, so it goes in first): the spline into the horn, tabs
   against the ring, 2× M2×5 up into the pilots. The floor (0.5 over the lever) keeps the horn on the spline: no
   centre screw.
3. **Stop and servo** (in the case): horn's arm pressed into the stop's hub pocket. Set the stop in its place from
   above (x 2…5, bar along the cards' left edges, fingers down), hub to the back. Servo at its closed end, slid in
   from the right between the arms, shaft to the left, until its spline is in the horn and its tabs rest on the
   arms; 2× M2×5 through the tabs. The left wall (2 off) keeps the stop on the spline: no centre screw. Servo
   cable (extension plugged on) down behind the servo onto H's back border and out through the back wall's slot.
4. **Garage onto the case:** stop open; the garage's open end against the left wall over the window, 4× M3×10
   through ears and wall, nuts inside (the front two in front of border H's top, the back two behind the servo).
   Check by hand: out and in with the stop closed (the fingers run in the slots), and the stop open and closed with
   the tray in and out.

**Camera (#113), before the roller** (its 2 screws go in from inside the box, under the bed): camera onto the
mount, lens up, connector towards the posts' open side (−X), 4× M2×5; ribbon plugged. Mount under the floor, lens up
through the floor's hole, 2× M3×10 from inside the box down into the posts. To swap the camera later: its 4 M2 screws
come out from below, the mount stays.

**Cables (#113)**, after the case is assembled:

1. **SKR Pico onto the sled:** motor sockets to the back (+Y, the long strip with the tie slots), 4× M2.5×6. Jump cap
   and jumpers as the wiring sheet. DC socket in its cradle, plug end to the back, strapped with 2 ties; its wires
   to POWER.
2. **Ribbon first:** camera end at the camera (contacts as the camera wants them), along the left rail, loosely tied
   at the 2 tie pairs, out of the back. USB-C cable and 12 V lead in from the back at x 65…85 (between the roller's
   cable and the lift motor).
3. **Sled in:** through the right rail's window, lift its tab over the chord, set it down: the tooth outside. Plug
   the 6 cables (pusher through the window over the sled, roller from the 4023's channel, lift, switch from the back,
   the hold's tray servo (RGB) and stop servo (SERVOS) from the back, "Cables") and USB; leave each a loop of ~100 mm so the sled comes out without unplugging; coil the rest on the sled's tie
   slots. Tie the USB cable 15 mm from its plug (the board's USB-C socket takes no pull).
4. **Pusher cable:** tied to the 2 blocks on the right wall, away from the pusher screw's end (it turns).
   **Hold cables:** both tied to the roller's cable under the floor; the tray servo's crosses the ribbon behind the box
   at a right angle, nowhere else near it.
5. **Pi bay:** behind the dispenser, prongs around both back rail ends (the cut-out under the lift motor), Pi on its standoffs (4× M2.5×6), ribbon to
   CAM0, USB to the hub on the right. Check: pull the sled out with everything plugged; nothing tight, nothing near
   a turning screw end.

## Tuning the gap

1. `gap` = 0.55 (set by Dev), `card_t` = 0.5 the sleeved card pressed flat (upper bound). Keep the case as printed:
   a different gap only changes the frame, back plate and left gate.
2. **Take** (left gate): if 2 cards pass or the bottom card jams, reprint only the left gate, e.g.
   `parts/cad build dispenser gate-left -D gate_gap=0.6`, and swap it.
3. **Feed** (right gate): its gap = the divider block's underside (z 66.04) − the belt top. Changing it means new belts
   heights: `parts/cad build dispenser roller-frame back-plate gate-left -D gap=0.5` (never the case: it stays at
   0.55, its legs leave room to raise the belts by 0.4), or shims under the frame to raise them.

## Changes to Dev's box (`case.scad`)

`case.scad` makes all of these from `ref/box.stl` (Dev's box as drawn in Onshape), so the case prints without
any work in Onshape. Draw them there only to keep Onshape in step; and if `ref/box.stl` is ever re-exported with
them, `case_add()` / `box_cuts()` have to stop adding them, or they're added twice.

- **Box 10.6 mm shorter:** front edge at y −154.4 instead of −165 (floor, side walls, divider).
- **Lift:** Dev's is dropped; the printed one from `lift.scad` replaces it.
- **Right gate** (the divider's upper block extended to the left):
  - bar x 67.5…72, y −141.4 to the back wall, underside at z 66.04 (= the block's underside) with the slit profile cut
    in between the legs (lead-in, pinch, relief: "Slit profile"), inner face vertical up to z 69.6, then the wedge: a straight face from (x 67.5, z 69.6) to (x 71.8, z 103.99), meeting the divider's top;
  - legs x 67.5…72 over the frame plates, y −141.4…−135.6 and −26.5…−20.5, from z 63.09 up into the bar (the front one 0.2 short of
    the plate's back face: the funnel's edge would otherwise run exactly through its corner);
  - lip x 68.67…72 under the card path (0.5 into the divider), y −136.4…−25.5 (into both legs), top at z 64.79, underside a circle r 9.6 around
    the drive drum's axis (x 62, z 57.09) down to its 45° point, then a 45° face down to the divider; the circle also
    cuts the front leg, so the drive drum slides through;
  - slit ends between lip and bar outside the funnel (45° lines below).
- **Pile H's back border:** x −1…72 (from inside the left wall to the divider), z 65.09…101.29 (cut down for the hold's tray,
  which rides on it), inner face from y −39.9 at the bottom leaning back to y −33.74 at the top, solid back to the back wall. Below the left wall's
  edge (z 70.5) only x 0.2…67.5: the left gate and the funnel's mouth at the right gate stay free. A channel r 9.6
  around the drive drum's axis (y −40.9…−25.5) for its gear, which slides in under it from the front. Its underside
  clears the bed by 2.5, the drum's rim by 0.76 and the 4023 by 0.4 (the window's top is 64.99).
- **Front borders: separate parts** (`border-h`, `border-b`), each filling the front strip to the box front:
  - H: x 0.2…71.8, z 65.09…104.49, inner face from y −131.9 at the bottom leaning forward to y −138.61 at the top;
    cut down to z 101.29 from y −140.5 to −131.4 (#115: the hold's tray rides on it);
    beside the right gate (y > −141.6) it stops 0.2 short of the gate's bar and wedge. 2 pin holes from the left
    face at (y, z) = (−146, 78), (−146, 89); 2 blind pin holes from its divider end at (−148, 73), (−148, 87), 7.7 deep.
  - B: x 75.2…142.8, z 5…104.49, inner face at y −135.9 up to z 29.29, then leaning forward to y −142.0 at z 65,
    vertical above; a lip
    2 mm thick down the floor's front edge (z 2.5…10). 2 pin holes from below at (x, y) = (93, −146), (125, −146),
    3 from the right face at (y, z) = (−148, 20), (−148, 50), (−148, 80). Nothing at its divider end.
- **4023 in the back wall:** window through the wall at x 28.55…71.45, z 22.39…64.99 (the motor + 0.3, its floor
  flush with the motor's underside). Hold under the motor: a block x 28.85…71.15, y −20.2…−2 (from 0.3 behind the
  frame's back plate to the wall's outer face; the motor's last 5 mm stick out behind it), z 2…22.39. Cable channel
  x 40…60, y −6.6…−2 (open at the back), from the hold's top down through the floor.
- **Holes Ø3.4 in the box floor:** frame at (x, y) = (20, −23.5), (60, −23.5), (20, −138.4), (60, −138.4); border B at
  (93, −146), (125, −146). **Through the left wall:** 2× Ø3.4 at (y, z) = (−146, 78), (−146, 89) for border H.
  **Through the right wall:** 3× Ø3.4 at (y, z) = (−148, 20), (−148, 50), (−148, 80) for border B. **Through the
  divider:** 2× Ø3.4 at (y, z) = (−148, 73), (−148, 87) for border H, counterbored Ø6.4 × 1.4 from its right face.
- Keep free for the camera: the bed has a window at x 10…46, y −61.9…−43.9 (between the back edge of the card and the first belt).
- **Hold (#115):** window in the left wall y −140…−31.5, z 101.29…140.49; 4× Ø3.4 through the left wall at (y, z) =
  (−151, 112), (−151, 136), (−8.9, 112), (−8.9, 136); 2 arms for the servo from the back wall, x 15.9…18.9,
  y −31…−4.5, z 105.47…111.44 and 134.79…140.77, M2 pilots Ø1.7 at (y −25, z 109.37 / 136.87); the servo's cable
  slot through the back wall, x 20…25, z 97.29…106.29, H's back border notched to y −9 under it.
- **Ribbon ties** (#113): 2 tie pairs through the left rail at y −45 and −10 (since the bay moved behind the box;
  before: y −45, −100, −140).
- **Divider raised** (#115): a block on Dev's divider top (z 96.04) up to z 104.49, x 72…75, full depth, for the
  hold's tray.
- **Divider 3 mm** (x 72…75): Dev's 5 cut back at the right face; the box right of it (floor, back wall, right
  wall) moved 2 mm left to meet it, the box 2 mm narrower.
- **Divider slot 1.31 mm tall:** the divider's lower part cut down from z 65 to 64.73 inside the funnel below.
- **Slit roof through the right gate and the divider** (#99, "Slit profile" above): inside the funnel below and 0.5
  off the gate's legs, cut to lead-in, pinch, relief and chamfer (up to z 68.34 at x 75).
- **Divider slot filled at both ends** (z 64.73…66.04, x 72…75), leaving the card's width open. Each fill ends in a 45°
  face toward the card. Front: from the front edge (y −154.4) to the line (72, −135.4)→(75, −132.4). Back: from
  the back wall (y −5) to the line (72, −36.4)→(75, −39.4). Seen from above, the opening is 99 mm wide at x 72 and 93 mm
  at x 75. This also ties the divider's upper block to the lower part.
- **Pusher guide ridge** (see "How the pusher works") on the divider's top, x 72.1…74.9 (its front face set back
  0.6 at both ends over 1.2 mm), and on both borders' tops, x 0.2…71.8 and 75.2…142.8 (set back over 2 mm).
- **Pusher notch** through the 3 mm right wall and 2.5 mm out of it (x 143…148.5), open to the front edge, a 2 mm skin
  behind it (x 148.5…150.5, z 103.19…142.99, to y −33.9, back end 45°): y −154.4…−40.4 at z 105.19…115.99 (bar), plus y −136.4…−40.4 up to z
  140.99 (plate).
- **Right wall extended forward** around the pusher motor: x 143…146, to y −169.05, z 141.49…187.29, the underside
  at 45° back to the wall's front edge.
- **Pusher motor hold:** a wedge on the right wall's outer face under the motor: y −153.9…−137.9, top at z 142.99 (the
  motor's underside, level with the notch skin's top) from x 146 to 186, 3 mm thick there, underside at 45° down to
  the wall at z 98.99; its back face
  runs at 45° back along the wall to y −96.9.
- **Holes through the right wall** for the pusher motor: Ø22.6 for the boss at (y, z) = (−145.9, 164.14), 4× Ø3.4 at
  (−161.4, 148.64), (−130.4, 148.64), (−161.4, 179.64), (−130.4, 179.64).
- **Screw hole Ø8.6 through the left wall** at (y, z) = (−145.9, 164.14).
- **Lift motor under the floor:** in the floor at (x, y) = (109.8, −16.9) a hole Ø22.6 for the boss and 2× Ø3.4 at
  (94.3, −32.4), (125.3, −32.4) (the back 2 would be under the wall). The motor reaches 6.25 mm past the back wall.
- **Box top cut at z 187.29** (the pusher motor's wall extension's top).
- **Walls and floor 3 mm** (outer faces at x −3, x 146, y −2, z 2), no pads ("Case").
- **Feet:** 2 rails under the floor, 3 mm, x 0…3 and 143…146, z −40…2, back wall to front edge.
- Horizontal holes (in the case's print direction) are teardrops pointing to the front edge.
- The spare 17HS4401 + screw + nut at x 354…396 are now the pusher's, and the lift's motor and screw move under the
  floor: the copy drops them and places its own.
- The pusher motor sticks out 40 mm to the right (x 186) and 13 mm in front of the box (y −167.05), the wall extension 15 mm.

## ⚠️ Open: feed stops short

A fed card is driven only while it sits on the belt. Its trailing edge stops over the drive drum (x 62), so the card
ends at x 62…128.5, while the divider ends at x 75. The last 13 mm still sit in the slot and under the right gate, on
the lip. The lip keeps them a card + 0.2 mm below the belt top, so the next card slides over them instead of into their edge,
but then two cards sit in the slot. No roller left of the divider can push further. (Gravity can't finish it: the
next card of pile H holds the tail at belt height, so the card tilts ≤ ~5° about the lip, far under the 17–22° a
sleeved card needs to slide on PETG. The slit's relief (#99) only lowers the drag for option 1.) Options:

1. **Software, test first:** feed fast so the card slides on over pile B until it hits the right wall (x 143). It then
   ends at x 76.5…143: clear of the divider by only 1.5 mm with the sleeved card (66.5 long), squared against the
   wall. That needs ≳ 0.31 m/s at the belt (~5.7 drum turns/s, ~340 rpm at the motor; card on card μ ≈ 0.3, 16.5 mm
   to slide); a bounce off the wall of more than 1.5 mm leaves it on the divider. Torque is no limit by estimate
   (2026-11-29, 4023 as listed: 0.7 A, 4 Ω, 3.2 mH, 14 N·cm): at 340 rpm on 12 V the driver still reaches full current
   (~9 V needed), ~70–100 mNm, against ~20–30 mNm for belts on the bed under 30 cards, the card under the pile, O-ring
   bending and the rotor's acceleration. Ramp over ≥ 25 ms (a lone card grips at ~μg ≈ 8 m/s²) and use SpreadCycle at
   that speed (StealthChop loses torque). ⚠️ The open question is the card: how far it slides and how it stops.
2. **Hardware:** a driven pinch roller on the lift side behind the slot, geared from the drum through the gear zone
   behind the cards (y −27.5…−34.5, 5.9 mm behind them). It would have to get out of the way when the lift pushes B back over to the left.

## ⚠️ Untested assumptions

- Hold (#115): the drop. A tray can't outrun gravity (66.5 mm out from under a pile in the ~0.09 s it takes to fall
  39 mm would need ~0.75 m/s): the pile falls right edge first, its left edge sliding down the stop. H's leaning
  borders and the right gate's wedge should square it; **cardboard test first** (a pile on a plate ~39 mm over the
  table between two walls, plate pulled out sideways against a ruler): **flat** (Dev, 2026-12-07), so every stack drops
  from the tray too (#133). Open: the held pile in its pocket while the tray slides under it, 43 % of it hanging
  2.7 over the garage floor with the tray out, and the bottom card held by 2.5 mm posts. The
  stop's bar gives a few tenths under the pile's push out of its plane (3 mm PLA); the MG90S's body and tabs are from Dev's
  model (2026-12-07), and the left wall keeping the stop on the spline needs the horn's real height; the comb's middle
  tines are cantilevered 71 mm from the tray's root (the outer edges ride on the borders). The open stop stands up to
  z ~234, 47 over the box top. Cables: the servo's slot passes a JR plug on edge (~7.6 × 3.5, not measured) and its
  lead is taken as ~250 mm (extensions in the BOM).
- Tray servo (#124): the MG90S's full range covers ±57° (any servo's does, but its end pulse widths are calibrated, not
  read from a data sheet); the horn presses into the lever's 21 × 6.5 pocket (as the stop's; 20 × 7.5 didn't fit, 2026-12-08); the lever's 0.5 gap under
  the floor keeps the horn on the spline under the pin's push; the 13 mm bridge over the ring's body hole prints flat
  enough for the tabs to sit on it.

- Cables (#113): the SKR Pico's holes are a Pi's and its tallest part with a plug in fits the window (Dev,
  2026-12-07); the DC socket is taken as 14 × 32 × 12, M2.5 pilots Ø2.2 scaled from the M3 pilot test. The finger tab sits beside the heater terminals
  (y −100…−80): check it blocks no plug. Pi bay: 75 mm gap with an angled power plug. Camera: holes and
  lens from the CM3 Wide drawing (check the connector edge on the real board: the edge 9.5 from the lens, away from
  the corner holes); M2 pilots Ø1.7 scaled ⚠️; no light yet.

- `card_t` = 0.5 mm is Dev's upper bound for a sleeved card pressed flat (< 0.5); loose it's > 1 mm (bow, air in the
  sleeve). The gates rely on the pile and the bar flattening it, a single card on the lead-in (#99). Exact value: "Tuning the gap".
- `pile_max` = 35 mm for 30 cards assumes they settle to ~1.2 mm each in a pile. Sleeved cards loose are > 1 mm each:
  stack 30 sleeved cards loosely and measure the height. If it's over 35, the pusher plate, the lift's lowest
  position and the pusher's screw height change (all from `pile_max`).
- The 685ZZ press fit (`press`; only 1.7 mm wall at the idler's ends, ~1.2 mm under the drive drum's gear roots: if the gear ring cracks or the mesh binds after pressing, lower `press`), the 5.2 mm pin holes and the printed gear mesh (`gear_slack`, `gear_backlash`) need a test print.
- Printed joints (#63): every hole fit is a guess until the fit test is in `params.scad`. The lift nut's pegs only
  stop it turning: if the lift ever sticks while going down, the nut leaves the tab, and once the pegs are out
  (2.7 mm) it turns with the screw and the lift stays up. The lift home switch would then never trigger: treat a
  homing timeout as "lift stuck". The front pins' press fit has to hold against the bearing's drag only.
- Home switch (#100): the hole offset from the switch end (3) is read off a photo, Dev measured the rest; the plug's
  position (~3.5 off the PCB, centred on its height) sets the cable slot. Check the click height once: it should come
  0.5 mm or less above `lift_min`.
- Pins instead of a through rod (#57): the printed drum carries the belt tension (~15 N) between its bearings itself.
  Estimate ~0.3 mm sideways bend toward the other drum, more as PETG creeps; belt height and gate gap don't change, the
  belts lose a little of their ~18 mm stretch. If they go slack: a through rod Ø5 × 119.9 needs only the drum's bore back.
- NBR on the card back is assumed to grip better than card on card. If the second card comes along, lower the gap first.
- The 4023's model (connector side, shaft flat at 2.0 mm from the axis) is taken from Dev's model as drawn (`ref/m4023.stl`).
- Pusher: the plate rests on the lift by its weight (~5 mNm holding torque, estimated for 21 g printed; tips at ~2.5 N
  push, then the guide ridge caps the rise at ~0.4 mm: check that a card can't slip under at a jam). The lift's push height has to be calibrated once: push a single card lying at the front (y ≈ −129.4), then one
  at the back (y ≈ −46.4), and change the height in 0.05 mm steps until both are caught. Bowed cards may still slip
  under the plate's front end; if they do, the fix is a comb (slots in the lift plate) so the plate's
  edge can dip below the lift top.
- Pusher: the screw turns in a plain Ø8.6 hole in the left wall (PETG on steel, slow, light load). Nut dimensions (TR8 nut Ø22 flange on a Ø16 bolt circle) are taken from Dev's model and the usual sizes.
