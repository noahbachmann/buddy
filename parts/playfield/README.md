# Playfield, gantry and head (Phase 5, #95, #125)

Buddy's side of the table: a raised field (the mat, 240 × 260) beside the two dispensers, and a gantry with a
**head** that moves cards with a sticky gel pad: out of the dispensers, onto the mat, turned (exhaust), back in. Dev's
sketches (2026-12-04): a bridge on side rails, a carriage on the bridge, a vertical arm, an L-shaped foot turned about
the arm by a servo; Dev's gripper (same day, instead of suction): a sticky pad inside a border that pushes the card
off, one servo for both. "Head" in the files: "hand" already means Buddy's cards and the hand dispenser.

**State:** first model. The layout, the reach check and the head's parts (foot, mount, the gripper's pad, frame and
rocker) are modelled. The frame
and gantry are stand-ins (bought parts as boxes). Not modelled yet: the gantry's printed parts, the field's tiles,
the dowel blocks. Nothing bought or printed. The marked (⚑) points are open for Dev's review (#125).

Built in the **hand dispenser's frame** (`playfield.scad` includes `deck-dispenser/src/deck.scad`, which includes the
hand's `lib.scad`). Every dock follows from the dispensers' own parameters: a change there moves it here. Only `pf_*`
names (`pf-params.scad`).

```
  seen from the front (−Y), the head at the hand dispenser's take
                                      ┌─ Z block on the X carriage (z 194, over everything the head passes)
  z 226  ════ bridge (2020 + MGN12) ══╪═══════════════════════════════════╗ right Y beam (over the garages)
  z 193  ═ left Y beam ═              ║ arm (MGN9 rail, moves)            ║
          ║                           ║                                   ║   ┌──── hold garage ────┐ box
          ║ post                      ▓ mount + servo                     ║   │                     │
  z 65    ║ ══════════ field (mat 240) ══ foot ══ grip servo ═ pad ═ card ══╫═══╪═ apron ══ belts ════╪═▶
  z −40   ║ table                       └ hub on the horn   (reach 54)    ║   └ the take tunnel 32.8 high
       x −446                       x −349.5 … −109.5 mat          x −89 garage            x −3
```

## Layout

| | |
|---|---|
| Field | top z 64.99 (0.5 under the belts: a card leaving a dispenser drops onto it), the mat x −349.5 … −109.5 (left of the garages: the deck's reaches out to −107.5, the hold's to −89), y centred between the two lanes |
| Aprons | per lane, the field runs on under the garage to 0.5 off the roller frame (x −66.7), 100 wide |
| Lanes | 3 × 3 guides along each card edge (0.5 off), 45° lead-in on their inner top edge, from 20 out on the mat to the apron's end |
| Deck | right behind the hand dispenser, y +154.4 (`pf_pi_bay = false`, the proposal: the Pi under the field). With #113's Pi bay between them (`pf_pi_bay = true`): +221 |
| Frame | 4 posts (2020), Y beams at z 193.2 … 213.2 (MGN12 on top), the bridge on their blocks (z 226.2 … 246.2); footprint 419.5 (X) × 386.5 (Y), 286 tall over the table; the arm sticks up to 383 over the table at its highest |
| Travel | the head's axis x −372.83 … −85.75 (bury's slide), y −159.45 … 75.8; Z stroke 105 (contact plane 65.49 on a card on the field … 170.5: a carried card 4 over the deck's upper frame, the highest thing under the travel) |

⚑ **Fixed raised rails on 4 posts, not legs on floor rails** (Dev's sketch). A floor rail between the field and the
dispensers would cross the card exits. One beyond the dispensers would make the bridge ~550 long and over 230 tall.
The right Y beam runs over the garages (left of the boxes' walls), its posts in front of the hand dispenser and
behind the deck.

**Why so tall:** the take tunnel is at belt height, while the deck's recycle input is on its garage's roof (z 152, its
frame to 166), so the stroke is 105. The arm's block must sit above the head's highest point, and the arm is stroke +
block long. The Y beams are above the foot at travel height: at the right end the foot reaches past the right beam.
Lowering the recycle input would shorten everything.

## How the head works

- **Foot:** a hub on the turning servo's horn and a blade out to the gripper, whose pad centre is 50 from the arm's
  axis. Under a garage only the blade and the gripper go in: the tunnel over the outer belts is 32.8 high (to the hold
  garage's floor); the head reaches 20.7 over its contact plane, so with a card lifted 3 it stays 9.1 under the floor
  (5.8 with the suction cup). The hub (Ø 24) stays outside.
- **Gripper** (Dev's): a square of washable PU gel ("nano" tape, 15 × 15) on a **pad slider**, inside a **stripper
  frame** (a ring round it). A second MG90S lies on the blade, shaft along +X. On its horn sits a **rocker** with two
  pins, one each side of the shaft, each in a slot of one slider's plate: the pad's pin goes down while the frame's
  goes up, and the other way round (a double crank: no gears, the stock horn, cut short).
  - **Pick / carry** (rocker +32°): the pad 4.8 out past the frame. Press it 0.5 onto the card, lift.
  - **Release** (−32°): the frame comes out 4.8 past the pad. With the card set down it holds the card while the pad
    pulls up and peels off from the edges in. The card's top stays at the contact plane either way.
  - **Idle** = release: the gel sits back inside the frame and doesn't pick up lint.
  - The MG90S pushes ~30 N at the pins; peeling a card off a 15 mm pad takes a few N. Near the ends a push on the pad
    hardly turns the servo, so pressing a card doesn't drive it back.
- **Turning:** an MG90S (180°, positional) on the arm, shaft down; the foot on its horn (horn pressed into a pocket,
  M2 × 8 from below). ⚑ Not a 360° servo: a continuous-rotation one can't stop at an angle. An MG90S alone is ±1°
  (±0.9 at the pad). **Hard stops:** an M3 × 6 cap screw in the hub's top is the pin. It swings through the front
  between the mount's two side walls, whose front faces stop it at **0°** (foot along +X: every dock) and **90°**
  (+Y: exhaust). The servo is set 3° past each end, which holds the pin on the face. Ready = 90° → 0°.
- **Exhaust:** pick at 0°, turn to 90°, put down. The card turns about the arm, so the gantry moves by the reach to
  bring it back over its spot.
- **Sleeves** (Dev's: Ultimate Guard Katana): glossy front, **textured back**. Cards come out of both dispensers face
  down, so the pad picks those by the textured back; cards on the mat lie face up (glossy). ⚠️ The gel's hold on the
  textured back is the bench test that decides this gripper.
- **No pick sensor** yet (the vacuum sensor went with the suction). Option: a reflective sensor (TCRT5000) in the frame
  that sees a card under the pad.

## Docking: precision where the card is

1. **One base:** the frame, the field and both dispensers stand together. Each dispenser sits on 2 printed dowel
   blocks, so one lifted out goes back to the same place (not modelled yet).
2. **Homed gantry + calibrated dock points:** switches on X, Y, Z (repeatable to ~0.05). Per dispenser the take, put
   back, recycle and bury positions are measured once by jogging the head (the table service keeps them like the
   dispensers' calibration).
3. **Lanes:** the guides continue each dispenser's card lane onto the field. A taken card comes out between them. A
   card for put back is set down into the lane from 2 up: the lead-ins correct ±3, whatever the head's error. Then
   the pad pushes it +X onto the belts while the roller feeds in.

## The jobs (what `check_reach.py` walks)

| Job | Head | Where |
|---|---|---|
| **take** (both) | down outside the garage, in at 3 over the card, pick, out with the card until it clears the garage, up | card centre x −88.9 (pushed out until it leaves the belts), axis −138.9 |
| **put back** (deck) | in with the card at 3 over the belts, set down, out | pad as far in as the mount clears the deck's garage by 2 (pad x −73): 16 of the card on the belts |
| **recycle** (deck) | over the upper roller at travel height, down until the card is 1 over its belts, release | card centre x −45.5, between the shelves (±0.5) |
| **bury** (#127) | down into the hold's open garage onto its pile (tray in), the card 2 left of the box's left wall; slide 6.5 +X through the wall's window onto the pile's footprint; release, up | the garage has no roof; the head's hub comes down over the garage's left part, clear of its rear wall (#133 made the garage 21 longer: the slot in the rear wall is gone); the card is set down over the pocket's 2.5 mm posts and drops the rest onto an empty tray; checked from the empty tray (the lowest), canary: the card 1 lower meets the posts |
| mat | anywhere on the mat at 0° and 90°, cards to its edges | |

Run it after any change here or in a dispenser:

```bash
cd parts/tools && uv run python ../playfield/src/check_reach.py              # the proposal (deck right behind)
cd parts/tools && uv run python ../playfield/src/check_reach.py -D pf_pi_bay=true   # #113's Pi bay between them
```

It sweeps every move of every job against every body of both dispensers' models, the field and the frame. It also
checks the bridge and carriage over their travel, the head against its own carriage over the stroke, and the stop
pin (free from 0° to 90°) and the gripper's own motion (rocker, pad, frame, foot, grip servo from release to pick in
8° steps). Canaries must overlap: the foot 0.5 into the hand's garage floor, the head 3 past the put back, the
recycled card 1 off centre, the rocker 1 lower at release, the pin 3° past either stop, travel 5 lower. 2026-12-04
(gripper): 62,475 pairs, 0 overlaps in both layouts.

## Parts

Printed (plates `1-head.stl`, `2-grip.stl`):

| Part | What | Filament |
|---|---|---|
| `stl/foot.stl` | hub, blade with the grip servo's posts, the bore for the frame's ring, the cross wall that guides the plates | PETG |
| `stl/mount.stl` | servo mount on the arm's lower end, the two stop walls | PETG |
| `stl/pad.stl` | pad slider: the gel's block, its plate with the slot | PLA (sliding fit) |
| `stl/frame.stl` | stripper frame: the ring, its column and tab with the slot | PLA |
| `stl/rocker.stl` | on the grip servo's horn, its two pins | PLA |

Bought (the head; the gantry's list is in `buddy-hardware.md` → Playfield):

| Qty | Part | Where |
|---|---|---|
| 2 | MG90S (180°, metal gears) | the head's turn; the gripper |
| 1 | washable PU gel tape ("nano tape"), 2 mm, cut 14.6 × 14.6 | under the pad slider ⚠️ thickness |
| 1 | M2 × 8 | horn screw through the foot |
| 2 | M2 × 5 | the turning servo's tabs into the mount |
| 2 | M2 × 5 | the grip servo's tabs into the foot's posts |
| 1 | M3 × 6 cap screw | the stop pin |
| 2 | M3 × 10 | the arm (MGN9 rail) into the mount |

## Print

| Plate | Parts | Filament | Settings |
|---|---|---|---|
| `1-head.stl` | foot (as used: its underside on the bed), mount (on its back plate) | PETG | 0.20 mm, 4 walls, 25 %, no supports, textured PEI |
| `2-grip.stl` | pad (on its face), frame (standing on its column), rocker (on its back) | PLA | 0.20 mm, 4 walls, 25 %, no supports, textured PEI |

- The foot's cross wall bridges 22.6 between the side walls; the frame's window bridges 15.3 at its top.
- Sliding fits are 0.15 per side (block in the ring, ring in the bore) ⚠️ untested: `docs/3d-printing.md` has no
  "slides freely" value yet. Sand or reprint if they bind.

## Assembly (the head)

1. **Turning servo into the mount** from below, its lead out through the slot at the back; 2 × M2 × 5 up through the
   tabs.
2. **Stop pin:** M3 × 6 cap screw into the foot's hub (the pilot at the back left of the top face), fully in.
3. **Horn:** the turning servo's single-arm horn pressed into the foot's top pocket. Set the servo to its middle
   (1500 µs), and the foot onto the spline at 45° (the blade halfway between +X and +Y). M2 × 8 up through the hub
   into the spline.
4. **Calibrate the stops:** drive the servo slowly towards 0° until the pin touches the left wall, then 3° further
   (note the µs). The same for 90° at the right wall.
5. **Gripper:** cut the grip servo's single-arm horn to 5 from its centre hole (plus the round tip) and press it into
   the rocker's pocket. Stick the gel square under the pad's block. Put the pad's block into the frame's window, then
   both sliders' slots onto the rocker's pins (the pad's plate on the horn arm's side). Push all of it up through the
   foot's bore from below, plates in front of the cross wall's back face.
6. **Grip servo:** set it to its middle (1500 µs), lay it on the blade between the posts, slide it +X so its spline
   goes into the horn (the rocker level, the pins left and right). 2 × M2 × 5 through its tabs into the posts. Find
   the pick and release pulse widths by eye: the pad 4.8 out, then the frame 4.8 out.
7. **Arm:** cut the MGN9 rail so a hole sits 15 from its lower end; 2 × M3 × 10 from the rail's running face into
   the mount.

## Open (⚠️)

- The gel's hold on the Katana sleeves' textured back (cards from the dispensers lie face down), and how cleanly it
  peels. Bench test by hand before printing the head.
- The gel's thickness (2 assumed): thicker lowers the frame's lead in release; adjust `pf_gel`.
- The dispenser change the model asks for: the Pi under the field (both lanes in the 260, #128).
- Gantry parts, field tiles and dowel blocks; Z drive: TR8 lead 2 (self-locking) on a 17HS4401 with an integrated
  screw, nut on the arm's top; Z home switch.
- The grip servo's lead runs along the blade to the hub and up beside the mount: a loop that allows the 90° turn.
