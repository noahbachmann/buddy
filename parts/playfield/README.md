# Playfield, gantry and head (Phase 5, #95, #125)

Buddy's side of the table: a raised field (the mat, 240 × 260) beside the two dispensers, and a gantry with a
**head** that moves cards with a suction cup: out of the dispensers, onto the mat, turned (exhaust), back in. Dev's
sketches (2026-12-04): a bridge on side rails, a carriage on the bridge, a vertical arm, an L-shaped foot turned about
the arm by a servo. "Head" in the files: "hand" already means Buddy's cards and the hand dispenser.

**State:** first model. The layout, the reach check and the head's two parts (foot, mount) are modelled. The frame
and gantry are stand-ins (bought parts as boxes). Not modelled yet: the gantry's printed parts, the field's tiles,
the dowel blocks. Nothing bought or printed. The marked (⚑) points are open for Dev's review (#125).

Built in the **hand dispenser's frame** (`playfield.scad` includes `deck-dispenser/src/deck.scad`, which includes the
hand's `lib.scad`). Every dock follows from the dispensers' own parameters: a change there moves it here. Only `pf_*`
names (`pf-params.scad`).

```
  seen from the front (−Y), the head at the hand dispenser's take
                                      ┌─ Z block on the X carriage (z 197.5, over everything the head passes)
  z 230  ════ bridge (2020 + MGN12) ══╪═══════════════════════════════════╗ right Y beam (over the garages)
  z 197  ═ left Y beam ═              ║ arm (MGN9 rail, moves)            ║
          ║                           ║                                   ║   ┌──── hold garage ────┐ box
          ║ post                      ▓ mount + servo                     ║   │                     │
  z 65    ║ ══════════ field (mat 240) ══ foot ═════════════ cup ═ card ══╫═══╪═ apron ══ belts ════╪═▶
  z −40   ║ table                       └ hub on the horn   (reach 50)    ║   └ the take tunnel 32.8 high
       x −451                       x −354 … −114 mat              x −112 garage           x −3
```

## Layout

| | |
|---|---|
| Field | top z 64.99 (0.5 under the belts: a card leaving a dispenser drops onto it), the mat x −354 … −114 (left of the garages), y centred between the two lanes |
| Aprons | per lane, the field runs on under the garage to 0.5 off the roller frame (x −66.7), 100 wide |
| Lanes | 3 × 3 guides along each card edge (0.5 off), 45° lead-in on their inner top edge, from 20 out on the mat to the apron's end |
| Deck | right behind the hand dispenser, y +154.4 (`pf_pi_bay = false`, the proposal: the Pi under the field). With #113's Pi bay between them (`pf_pi_bay = true`): +221 |
| Frame | 4 posts (2020), Y beams at z 196.5 … 216.5 (MGN12 on top), the bridge on their blocks (z 229.5 … 249.5); footprint 422.5 (X) × 386.5 (Y), 290 tall over the table; the arm sticks up to 386 over the table at its highest |
| Travel | the head's axis x −370.75 … −83.25 (bury's slide), y −155.5 … 75.8; Z stroke 105 (cup tip 65.49 on a card on the field … 170.5: a carried card 4 over the deck's upper frame, the highest thing under the travel) |

⚑ **Fixed raised rails on 4 posts, not legs on floor rails** (Dev's sketch). A floor rail between the field and the
dispensers would cross the card exits. One beyond the dispensers would make the bridge ~550 long and over 230 tall.
The right Y beam runs over the garages (left of the boxes' walls), its posts in front of the hand dispenser and
behind the deck.

**Why so tall:** the take tunnel is at belt height, while the deck's recycle input is on its garage's roof (z 152, its
frame to 166), so the stroke is 105. The arm's block must sit above the head's highest point, and the arm is stroke +
block long. The Y beams are above the foot at travel height: at the right end the foot reaches past the right beam.
Lowering the recycle input would shorten everything.

## How the head works

- **Foot:** a blade 18 wide and 8 thick, reaching 50 from the arm's axis to a bellows suction cup (Ø ~16) at its tip.
  Under a garage only the blade and the cup go in: the tunnel over the outer belts is 32.8 high (to the hold garage's
  floor); the foot and cup over a card lifted 3 reach 27 over the belts, 5.8 under the floor. The hub (Ø 24, a boss Ø 22 under it) stays outside.
- **Air:** stud → up into the blade → along it → a cross bore → down into the boss → a socket for the 4 × 2 silicone
  tube in the boss's side, away from the blade. Inside the part, so nothing rises over the blade. ⚠️ PETG's
  airtightness at −50 kPa.
- **Turning:** an MG90S (180°, positional) on the arm, shaft down; the foot on its horn (horn pressed into a pocket,
  M2 × 8 from below). ⚑ Not a 360° servo: a continuous-rotation one can't stop at an angle. An MG90S alone is ±1°
  (±0.9 at the cup). **Hard stops:** an M3 × 6 cap screw in the hub's top is the pin. It swings through the front
  between the mount's two side walls, whose front faces stop it at **0°** (foot along +X: every dock) and **90°**
  (+Y: exhaust). The servo is set 3° past each end, which holds the pin on the face. Ready = 90° → 0°.
- **Exhaust:** pick at 0°, turn to 90°, put down. The card turns about the arm, so the gantry moves by the reach to
  bring it back over its spot.
- **Suction:** a 12 V mini diaphragm pump, and a 12 V 2/2 normally-closed valve that vents the cup for a fast release
  (the pump's check valve would hold the card). A vacuum sensor confirms a pick. The cup sits at the card's centre,
  away from the sleeve's open end.

## Docking: precision where the card is

1. **One base:** the frame, the field and both dispensers stand together. Each dispenser sits on 2 printed dowel
   blocks, so one lifted out goes back to the same place (not modelled yet).
2. **Homed gantry + calibrated dock points:** switches on X, Y, Z (repeatable to ~0.05). Per dispenser the take, put
   back, recycle and bury positions are measured once by jogging the head (the table service keeps them like the
   dispensers' calibration).
3. **Lanes:** the guides continue each dispenser's card lane onto the field. A taken card comes out between them. A
   card for put back is set down into the lane from 2 up: the lead-ins correct ±3, whatever the head's error. Then
   the cup pushes it +X onto the belts while the roller feeds in.

## The jobs (what `check_reach.py` walks)

| Job | Head | Where |
|---|---|---|
| **take** (both) | down outside the garage, in at 3 over the card, pick, out with the card until it clears the garage, up | card centre x −88.9 (pushed out until it leaves the belts), axis −138.9 |
| **put back** (deck) | in with the card at 3 over the belts, set down, out | cup as far in as the mount clears the deck's garage by 2 (cup x −73): 16 of the card on the belts |
| **recycle** (deck) | over the upper roller at travel height, down until the card is 1 over its belts, release | card centre x −45.5, between the shelves (±0.5) |
| **bury** (proposal) | down onto the hold's pile in its garage, slide 3.5 +X through the left wall's window into line | needs the hold garage's roof open (#125); checked against everything else |
| mat | anywhere on the mat at 0° and 90°, cards to its edges | |

Run it after any change here or in a dispenser:

```bash
cd parts/tools && uv run python ../playfield/src/check_reach.py              # the proposal (deck right behind)
cd parts/tools && uv run python ../playfield/src/check_reach.py -D pf_pi_bay=true   # #113's Pi bay between them
```

It sweeps every move of every job against every body of both dispensers' models, the field and the frame. It also
checks the bridge and carriage over their travel, the head against its own carriage over the stroke, and the stop
pin (free from 0° to 90°). Canaries must overlap: the foot 0.5 into the hand's garage floor, the head 3 past the put
back, the recycled card 1 off centre, the pin 3° past either stop, travel 5 lower. 2026-12-04: 0 overlaps in both
layouts.

## Parts

Printed so far (plate `1-head.stl`):

| Part | What | Filament |
|---|---|---|
| `stl/foot.stl` | hub, blade, cup stud, air channel, tube socket | PETG |
| `stl/mount.stl` | servo mount on the arm's lower end, the two stop walls | PETG |

Bought (the head; the gantry's list is in `buddy-hardware.md` → Playfield):

| Qty | Part | Where |
|---|---|---|
| 1 | MG90S (180°, metal gears) | the head's turn |
| 1 | bellows suction cup Ø ~16, silicone, with a rubber neck (no fitting) ⚠️ the stud fits its neck: measure | the foot's tip |
| 1 | 12 V mini diaphragm vacuum pump (~−60 kPa) | under the field |
| 1 | 12 V 2/2 solenoid valve, normally closed, small air | vents the cup |
| 1 m | silicone tube 4 × 2 | pump → foot |
| 1 | vacuum sensor XGZP6847A (−100 … 0 kPa, 3.3 V analog) ⚠️ | confirms a pick |
| 2 | M2 × 5 | servo tabs into the mount |
| 1 | M2 × 8 | horn screw through the foot |
| 1 | M3 × 6 cap screw | the stop pin |
| 2 | M3 × 10 | the arm (MGN9 rail) into the mount |

## Print

| Plate | Parts | Filament | Settings |
|---|---|---|---|
| `1-head.stl` | foot (upside down: its top on the bed), mount (on its back plate) | PETG | 0.20 mm, 4 walls, 25 %, no supports, textured PEI |

- Both sliced in 0.2 mm layers: no floating islands. The foot's horn pocket is a 7.5 mm bridge on the bed side, and
  the mount's front tab seat bridges 12.8 over the servo's pocket.
- The foot's air channel: 4 walls keep it tight ⚠️. Blow through the socket after printing: the air must come out
  at the stud only.

## Assembly (the head)

1. **Servo into the mount** from below, its lead out through the slot at the back; 2 × M2 × 5 up through the tabs.
2. **Stop pin:** M3 × 6 cap screw into the foot's hub (the pilot at the back left of the top face), fully in.
3. **Horn:** the servo's single-arm horn pressed into the foot's top pocket. Set the servo to its middle (1500 µs),
   and the foot onto the spline at 45° (the blade halfway between +X and +Y). M2 × 8 up through the hub into the
   spline.
4. **Calibrate:** drive the servo slowly towards 0° until the pin touches the left wall, then 3° further (note the
   µs). The same for 90° at the right wall.
5. **Tube** into the boss's socket with a drop of silicone. **Cup** over the stud.
6. **Arm:** cut the MGN9 rail so a hole sits 15 from its lower end; 2 × M3 × 10 from the rail's running face into
   the mount.

## Open (⚠️)

- The cup: height (16 assumed), neck vs stud. A real cup decides the tunnel margin (5.8 with a card lifted 3).
- The dispenser changes the model asks for: the hold garage's roof open (bury); the Pi under the field (both lanes in
  the 260). Separate issues.
- Gantry parts, field tiles and dowel blocks; Z drive: TR8 lead 2 (self-locking) on a 17HS4401 with an integrated
  screw, nut on the arm's top; Z home switch.
