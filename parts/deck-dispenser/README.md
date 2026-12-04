# Deck dispenser: draw, put back, recycle (Phase 4, #94, #118, #120)

Buddy's deck (draw pile) in one compartment beside the hand dispenser (`parts/dispenser`). The deck can lose or gain a
card at both ends:

| Move | Game | Physically | How |
|---|---|---|---|
| **draw** | top of the deck | bottom card | bottom roller, out to the left under the gate |
| **put back** | top (peek, a card dealt too many) | under the deck | bottom roller, in from the left onto the lift |
| **recycle** | bottom of the deck | onto the deck's top | upper roller, through a slot in the left wall |

The deck stands face down (as dealt); which end is "top" is only the order the cards were loaded. No camera: a drawn card
is read at the hand dispenser.

Built in the hand dispenser's frame (`deck.scad` includes its `lib.scad`): card x 0.5…67, y −131.4…−40.4, belt top
z 65.49, left wall x −3…0. So the bottom roller, its drums, gears, pins, the left gate, the lift's TR8 nut and plug
coupling and the hold's servo lever are the hand's parts, and a fit tuned there is tuned here. **A param change in
`parts/dispenser/src/params.scad` rebuilds parts here too**: `cad build deck-dispenser` after it, commit both.

`src/deck-dispenser.stl` is the whole dispenser (`make_model.py`), deck at rest, bought parts as stand-ins.

## How it works

```
  seen from the front (−Y), deck at rest
                    upper roller (50×3 O-rings)                      riser (lift)
  z 152  ═══(outer drum)════════════════(inner)═▶ slot ┃ · · · · · · · · ┃│
         ┌──────────────────────────────────────┐       ┃  deck (≤ 40      ┃│ ← its left face stops every card
         │ garage: comb plate                   │       ┃  cards, ~47 mm)  ┃│
  z 104  │ ════ comb ═══════════════════════════│═══════╋══ comb fingers ══╋┷━━━━ tab ━━(nut)━━━━┓
         └──────────────────────────────────────┘       ┃  + lift fingers  ┃   (TR8 screw)        ┃ right wall
               └ comb's servo + lever under the floor   ┃                  ┃                      ┃
  z 66   ══════ outer belts ════ gate ▕══════════ bottom roller (80×3 O-rings) ═══(drive drum)    ┃
            (idler)                                     left wall           lift motor under the floor
  in front of both: the cross drive, an 80×3 O-ring from the bottom idler up to the upper outer drum
```

- **The two combs.** The deck rests on two sets of fingers along X at the same height (z 103.99): the **comb's** 3
  (from the left, 9 wide, over the belt columns: y = card centre ± 0, 20) and the **lift's** 4 (from the right, 5
  wide, between the belts: ± 10, 30). They interleave with 3 mm between neighbours, so either can hold the
  deck alone and either can pass the other. The comb never goes lower than its own height; the lift goes down
  between the belts until the deck sits on them.
- **Draw:** comb out → lift down to z 64.49 (fingers 1 under the belt top, the deck on the belts) → roller −X: the
  bottom card leaves under the left gate (0.55 over the belts: one card passes, two don't), the rest stays → lift up to
  104.49 → comb in → lift to 103.99.
- **Put back:** comb stays in and holds the deck → lift down → roller +X feeds the card in from the outer belts until
  it touches the riser → lift up to 99.99 (the card 0.5 under the comb) → comb out: the deck drops ~3.5 mm onto the
  card → lift to 104.49 → comb in → lift to 103.99.
- **Recycle:** comb out → lift raises the deck until its top is 1 under the upper belts (z 151.16 − deck height: the
  tracker knows the count ⚠️ card thickness) → the upper roller shoots the card in onto the deck → lift to 104.49 →
  comb in → lift to 103.99. A full deck at rest is already under the slot (40 cards fit).
- **Both rollers always turn together** (one motor, the cross drive below): in every move the other roller runs
  empty, the same way round. So a card may wait on only one input at a time: a drawn card leaves the outer belts
  (the hand takes it) before any put back or recycle, and a recycled card goes in as soon as it's placed. A card
  left waiting on the other input would be pulled in or thrown off.

### Bottom roller

The hand's roller (frame, back plate, 4023 behind the back wall, 20:16 gears, three 80 × 3 O-rings, 685ZZ on fixed pins,
left gate), with four changes:

- **Drive drum necked** (`dk_drive_drum`): the lift's fingers cross over it at its lowest, so the drum is Ø7.6 under
  each finger (6.6 long, 45° shoulders: it prints standing) and full size at the grooves. Torque reaches the front belts
  through the necks: a card needs a few mNm.
- **Bed grooved** (`dk_frame`): 6.2 wide under each finger, bottom 0.5 under the finger at its lowest.
- **Left gate with a lead-in** on its outer face (20°, 1 mm, as the hand's right gate #99): a single card fed **in**
  (put back) has no pile to flatten it; its bowed leading edge is led down under the bar. Inside it stays square: it
  holds the second card back on a draw.
- **Idler drum with a stub** (`dk_stub_drum`): it drives the upper roller through the cross drive (below).

The card fed in stops against the riser (z from 64.49: it clears the belt wrapping the drive drum by 1.05).

### Lift

- **One PLA part** (`lift.scad`): the riser (x 67.5…70.5, 55 high: over a full deck and the upper slot), the 4 fingers
  (5 × 3, x 3…70) and the tab (x 70…103.5) right of it. The tab's front and back edges run 0.5 off the front border
  and the back block: that keeps it from turning, as the hand's lift.
- **Drive:** the hand's lift drive: 17HS4401 under the floor at (82, −85.9), plug coupling, TR8x8 200 mm (uncut),
  printed nut pressed into the tab from below. Travel 86.7 mm (z 64.49 … 151.16), ~11 screw turns.
- **Home switch:** Dev's endstop board (#100) flat on the right wall, as on the hand: the tab's underside presses
  the lever at the lowest. 2 printed pins through the wall, cable out through the wall beside the plug.

### Comb and garage

- **Comb** (PLA, 2.5 thick): a plate in the garage and **3 fingers, 9 wide** (Dev, 2026-12-04: fewer, thicker; were
  5 × 5) through 9.6 wide slots in the left wall. Stroke 67: in, the finger tips stop 1 short of the riser; out, 0.5
  inside the wall. The lift's fingers can't move (they go down between the belts), so the comb's sit over the belt
  columns, 3 off them. While the comb alone holds the deck (put back), it carries it from y −24.5 to +24.5 of the
  card's ± 45.5; the 9 wide fingers sag about as much as the 5 thin ones did under a share of the deck.
- **Drive (#124):** the hold's servo lever (the hand's README → How the hold works → Drive): an MG90S under the garage
  floor, shaft at (x −65, y −11.9), a 42 mm lever on its horn at −53° … +53° (comb out … in), its pin up through an
  arc slot in the floor into a slot along Y in the comb's back-left corner (x −37…−26 in, y −56.2…−34.9). Stall
  force at the pin 4.2 N mid-stroke, ~7 N at the ends; the comb needs well under 1 N. No homing: the out and in pulse
  widths are calibrated. Until #124 a 4023 drove a rack bar that ran through the left wall into a channel in the back
  block; both are gone.
- **Garage** (PETG, one part with the upper roller's frame): floor 35.8 over the outer belts (the hand, Phase 5, takes a
  drawn card from under it ⚠️), the rail over the comb's hold-down tabs, the servo's mount under the floor (ring on its
  tabs, back wall to the floor), the lever's arc slot. 4 ears: 2 M3 + nuts in front (the nuts inside the box, in front
  of the border), 2 M3 into pilots in the back block.

### Upper roller

- On the garage's roof: two plates (y as the bottom roller's), an **inner drum** (the hand's idler drum: pins pressed
  in from outside at both ends) at x −11.9 and an **outer drum** at x −79.1, a stub drum like the bottom idler (pin
  at the back, driven through its front stub). Three **50 × 3 O-rings**: 67.2 between the drums (80 × 3 would put the
  outer drum 118 out).
- **Shelves** over the drums hold a card to ± 0.5 between the slot's edges (y −131.9…−39.9), with 45° lead-ins on top:
  the hand drops a card between them.
- The card leaves the belts at the inner drum (x −11.9) with its front edge at x 54.6: the last 13 mm it slides on
  its own speed ⚠️ (feed fast, ≳ 0.5 m/s; the riser stops it).

### Cross drive (#120)

One motor for both rollers: the bottom roller's 4023 turns the upper roller through the bottom belts and an O-ring on
the front. 4023 → gears → drive drum → bottom belts → **bottom idler** → its stub → **80 × 3 O-ring** (the bottom belts'
size, stretched 7 %, no tensioner) → **upper outer drum** → upper belts. 1 : 1: both rollers' belts run at the same
speed, the firmware picks it per move (a draw slow, a recycle fast).

- **Stub drums** (`dk_stub_drum`, twice): the hand's idler drum with a **Ø5 × 25 dowel pressed into its front end**
  instead of the front bearing. The dowel turns with the drum in a **685ZZ in the front plate** (frame: at the
  idler; garage: at the outer drum), seated from the inside against a 1 mm lip on the outer race; a 1 mm boss on the
  drum's end runs on the inner race. The back end is unchanged (bearing in the drum on the pressed back pin).
- **Pulleys** (Ø31.9, 7 wide, PETG): pressed onto the dowels 1 mm in front of the front plates (y −142.4…−149.4).
  Centre distance 89.8; the cord sits half in a teardrop groove like the drums'.
- **Why there:** the inner upper drum (closer to the motor) had no free path: in front the case's corner and the
  garage's ears, behind the comb's 4023 and pinion (until #124). Behind the outer drum the cord would have grazed that
  4023. In front of the outer drum nothing is in the way.
- **Load:** the upper roller (one card, 4 bearings, 3 belts bending) takes a few mNm; the bottom belts grip the drums
  with ~100 mNm. If a card jams up top, the cross O-ring slips first.
- The frame's bearing seat breaks 0.05 through its top (the plate ends 5.5 over the axis): that face is on the bed.

### Case and front border

- **Case** (PETG, one piece, on its back like the hand's): floor, left wall (open under z 70: the gate and the
  roller), right wall, back wall (the bottom roller's 4023 window, the hand's), **back block** behind the cards (solid:
  the slicer's infill; on its back a thinner wall would be a roof), and two rails 42 high (the lift motor hangs
  between them). The left wall carries the comb's slots, the upper slot (z 151.66…
  156.16) and the garage's bolts.
- **Front border** (PETG, flat): 3 mm plate in front of the deck and the lift tab, slides down into grooves in both
  side walls (1.5 deep, 0.2 play). It also ties the left wall's front to the right wall against the garage's pull.
- **SKR Pico** hangs under the floor on 4 standoffs (M2.5 pilots), parts down, between the left rail and the lift
  motor.

## Motors (one SKR Pico, D24)

| Output | Motor | Homes |
|---|---|---|
| X | bottom roller, 4023 | — |
| Y | lift, 17HS4401 + TR8 | endstop board (#100), at the lowest |
| Z, E | spare | — (the upper roller runs off X through the cross drive) |
| SERVOS | comb, MG90S + lever (#124) | — (absolute: calibrated pulse widths for in and out) |

The table's `DeckDispenser` sequences and the firmware's deck role: follow-up issue (see #118).

## Parts

| Qty | Part | Note |
|---|---|---|
| 1 | NEMA 17 pancake 17HS4023 + cable | Bottom roller (both rollers) |
| 1 | MG90S micro servo (metal gears) | Comb (#124), on SERVOS ⚠️ the board's 5 V rail (hand's wiring sheet) |
| 1 | 17HS4401 + TR8x8 lead screw 200 mm | Lift (uncut: its top end turns 61 mm above the case top, z 226: keep it free) |
| 4 | NBR O-ring 80 × 3 mm | Bottom belts (as the hand's) 3, cross drive 1 |
| 3 | NBR O-ring 50 × 3 mm | Upper belts ⚠️ to buy; stretched 7 % like the bottom ones |
| 8 | 685ZZ, 5 × 11 × 5 | Drive drum 2, upper inner drum 2, the 2 stub drums 1 each (back) + 1 each in the front plates |
| 6 | Dowel pin Ø5 × 20 | Bottom roller 3 (the idler has no front pin), upper roller 3 (pressed into the garage's plates) |
| 2 | Dowel pin Ø5 × 25 | Stubs: pressed into the stub drums' front ends, the pulleys pressed on ⚠️ to buy |
| 1 | Endstop board (#100's kind) | Lift home |
| 1 | BTT SKR Pico + 12 V supply | 2 steppers (drivers Z and E spare) and the comb servo |
| 4 | M3×6 | Lift motor through the floor, from inside (the left two before the roller frame goes in) |
| 4 | M3×12 | Roller frame and back plate to the floor, from below (the hand's) |
| 3 | M3×6 | Bottom 4023 to the back plate (the hand's) |
| 2 | M2×5 | Comb servo's tabs up into the ring under the garage ⚠️ not in the M3 assortment |
| 2 | M3×10 + nut | Garage's front ears |
| 2 | M3×16 | Garage's back ears, into pilots in the back block |
| 2 | M3×5 set screw + nut | Motor gear (and a spare) |
| 4 | M2.5×6 | SKR Pico onto its standoffs |

## Print (Bambu X2D)

| Plate | Parts | Filament | Settings |
|---|---|---|---|
| `1-petg-fine.stl` | drive drum, idler drum (upper inner), 2 stub drums, 2 cross pulleys, motor gear, lever, left gate, lift nut | PETG | 0.12 mm, 4 walls, 15 %, no supports, **brim: outer only** (drums stand 107 mm) |
| `1b-coupling.stl` | plug coupling | PETG | 0.12 mm, 4 walls, **100 %**, no supports |
| `2-petg.stl` | roller frame, back plate | PETG | 0.20 mm, 4 walls, 15 %, no supports, **brim** (the back plate stands on its 6 mm edge) |
| `2b-border.stl` | front border (flat), 2 switch pins | PETG | 0.20 mm, 4 walls, 15 %, no supports |
| `3-pla.stl` | lift, comb | PLA | 0.20 mm, 4 walls, 15 %, no supports |
| `4-garage.stl` | garage + upper frame, on its rear wall (104 high) | PETG | 0.20 mm, 4 walls, 15 %, no supports, textured PEI |
| `stl/case.stl` | case, on its back (112 × 205 on the plate, 146 high) | PETG | 0.20 mm, 4 walls, 15 %, no supports, textured PEI |

- Why 0.12, the brims, PETG for nuts and gears, PLA for the sliding parts: the hand's README → Print. The lift and the comb
  slide and stay away from the motors. The lever is PETG (on the servo).
- **Case:** 675 cm³ solid (the hand's: 466), mostly the back block, which prints with the infill. Its finger slots
  print as short bridges (≤ 10 mm).
- **Garage** on its rear wall: plates, shelves, floor and roof grow straight up; the ears have 45° backs; the servo's
  back wall grows from the bed, its ring's low end runs back to it at 45°; every hole along Y or Z is a teardrop
  pointing up.
- Every part was sliced in 0.2 mm layers before it went out: no floating islands, no slivers (2026-12-03; the cross
  drive's parts, frame and garage again 2026-12-04; garage, comb, lever and case after #124).

## Assembly

1. **Lift motor:** from below into the floor's boss hole, 4 × M3×6 from inside. Press the plug coupling on its shaft,
   turn the TR8 screw in until it jams (the hand's README → plug coupling).
2. **Home switch:** board into its pocket on the right wall, lever edge up, switch end to the front; 2 printed pins from
   outside through the wall and the PCB. Cable out through the slot beside the plug.
3. **Bottom roller:** as the hand's (its README → Assembly): back plate in from the left under the left wall, 4023 and
   motor gear, back pins, drums (the **necked** one is the drive drum, gear to the back; the idler is a **stub drum**:
   press its 5 × 25 dowel in first, flush with the socket's floor) with the O-rings. A 685ZZ into the frame's front
   plate at the idler, from the inside against the lip. Frame from the front (the stub slides through the bearing),
   the drive drum's front pin, 4 × M3×12 from below, left gate onto its pegs (lead-in to the outside).
4. **Lift:** press the nut's 4 pegs into the tab from below (flange against the tab). Lower the lift in from above, fingers
   between the belts, nut onto the screw; turn the screw by hand to run it down.
5. **Front border:** down into the two grooves until it stands on the floor.
6. **Garage:** comb into the garage from its open end, tabs under the front rail, to mid-stroke. Comb servo (#124)
   as the hold's (the hand's README → Assembly → Hold, step 2): horn into the lever's pocket, lever in from the front
   under the floor, its pin up through the arc slot into the comb's slot, pointing straight to the front; the servo
   centred, pushed up into the ring into the horn, 2 × M2×5.
7. **Upper roller:** a 685ZZ into the garage's front plate at the outer drum (from the inside against the lip). Press
   the outer drum's 5 × 25 dowel in, put the three 50 × 3 O-rings round both upper drums (bearings in), hold the bundle
   between the plates (the stub through the front bearing), press the inner drum's two pins and both back pins in from
   outside.
8. **Garage onto the case:** comb fully out (servo at its out angle, or turned slowly by hand), fingers into the left
   wall's slots, 2 × M3×10 + nuts in
   front, 2 × M3×16 into the back block's pilots.
9. **Cross drive:** press a pulley onto each stub (1 mm off the front plate), roll the 80 × 3 O-ring into both grooves.

## Files

| File | What |
|---|---|
| `src/deck-params.scad` | every dimension (`dk_*`); the rest comes from the hand's `params.scad` |
| `src/deck.scad` | geometry: drum, frame, gate, lift, comb, garage + upper frame, stub drum, cross drive, case, border, switch, SKR standoffs |
| `src/assembly.scad` | the dispenser placed; poses `lift_top`, `comb` (1 in … 0 out), `deck` (cards) |
| `src/check_deck.py` | collision check through every step of draw, put back and recycle (0 overlapping, 5 canaries) |
| `src/make_model.py` | `deck-dispenser.stl` |
| `src/<part>.scad` | one per printed part, in print orientation |

```bash
parts/cad build deck-dispenser && parts/cad plate deck-dispenser && parts/cad render deck-dispenser
parts/cad render deck-dispenser -D comb=0 -D lift_top=64.49     # draw pose
cd parts/tools && uv run python ../deck-dispenser/src/check_deck.py && uv run python ../deck-dispenser/src/make_model.py
```

## ⚠️ Untested assumptions

- **Deck height:** 40 loose sleeved cards ≈ 46.7 mm (the hand's 35 for 30). Measure a stack: it sets the upper slot's
  height and the lift's recycle height per card.
- **The card's last 13 mm from the upper roller** run on its own speed. If it stops short: feed faster, or move the
  inner drum closer (it's 0.5 off the wall now).
- **The deck dropping 3.5 mm onto a put-back card** lands square (the walls are 0.5 off the cards).
- **The comb sliding under a 40-card deck** 0.5 above it: the tips are chamfered; a bowed bottom card may still catch.
- **The deck on the comb alone** (put back) with its edges 21 mm past the outer fingers: the bottom card's edges droop
  onto the card fed in under it (0.5 below the comb)? If so, the lift's outer fingers go up with the card first.
- **Comb servo:** as the hold's (the hand's README → untested): the horn in the lever's pocket, the range over ±53°.
- **Necked drum:** Ø7.6 PETG carries the belts' torque.
- **Cross drive:** the bottom belts turn the idler hard enough to run the upper roller (a few mNm against ~100), and
  the printed press fits (dowel in drum, pulley on dowel, 4.95 vertical holes) hold the torque. The frame's and the
  garage's bearing seats are horizontal in print (11.1, teardrops): the bearing may sit loose; a drop of glue then.
- **The pulleys in front** sit at the front of the drawn card's pickup zone (x −97…−37, in front of the cards): whether
  the hand (Phase 5) reaches in from the front or the left. A guard if fingers get near.
- **Pins pressed into the garage's plates** (Ø4.95 holes, horizontal in print): nothing else holds them.
- **O-ring 50 × 3** in stock in that size; the upper roller's span follows `dk_up_oring`.
- **The drawn card under the garage:** 35.8 mm over the outer belts; the comb's lever 28 mm over the card, reaching
  18 mm in over its back edge mid-stroke; the servo behind the card: whether the hand (Phase 5) gets there.
