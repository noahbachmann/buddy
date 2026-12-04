# Buddy – Hardware & Software Context

Current hardware and software used for the Buddy desk robot. Roadmap, architecture, decisions and progress live in `CLAUDE.md`.

---

## 3D printing & design

| Item | Details |
|---|---|
| Printer | Bambu Lab X2D + AMS: dual nozzle, enclosed. Build volume 256 × 256 × 260 mm with one nozzle, 235.5 × 256 × 256 mm with both |
| Filament | PETG for structure, load and anything near heat; PLA for low-load fits away from heat, support interfaces, jigs (rules: `CLAUDE.md` → Output formats, `docs/3d-printing.md`). No TPU |
| CAD | Onshape |

## Compute & power

| Item | Details |
|---|---|
| Board | Raspberry Pi 5, 8 GB |
| Cooling | Official Raspberry Pi 5 Active Cooler (aluminium heatsink + PWM fan on the 4-pin FAN header, push-pin mount) |
| Power | Official Raspberry Pi 27W USB-C power supply |
| Storage | 128 GB microSD |

## Audio

| Item | Details |
|---|---|
| Mic + speaker | Jabra Speak 510 MS (USB speakerphone, microphone and speaker in one device) |
| Music | Music box: **Google Nest Audio** "Main speaker", LAN 192.168.1.221 (fixed in the router). Plays from the Pi over **Bluetooth** (A2DP, SBC; D20): Soloist on the Pi → speakers connects it on demand. Also a Cast device (phones can cast to it directly). Music never plays through the Jabra |
| Other speakers | **Google Nest Mini**, Bluetooth alias "Bathroom speaker" (its Cast name: "Bathroom speaker haha"), LAN 192.168.1.222 (fixed in the router), −69 dBm at the Pi. Only one Nest connected at a time (the Pi's Bluetooth refuses a second A2DP link; a USB adapter might allow two ⚠️). Nest mics are not accessible |
| Bluetooth | Pi 5 on-board (BlueZ 5.82, PipeWire `libspa-0.2-bluetooth`); Pi's Wi-Fi on 5 GHz, so no 2.4 GHz contention |

## Smart home

| Item | Details |
|---|---|
| Hue Bridge | Philips Hue Bridge v2 (square, model BSB002), fixed LAN IP 192.168.1.219 (router). Buddy talks to it locally (D18) |
| Hue lights | 5 (`deploy/run.sh hue --cmd list`, 2026-10-30): colour "Bedroom Ceiling"; white "Kitchen Ceiling", "Living Room Corner"; colour "Hue color lamp 2" and "3" (in no room). Room "Home" (the three ceiling/corner lights), zones "Bedroom" and "Living Room", each with scenes |

## Card dispenser (Phase 3, `parts/dispenser`, #93)

All bought 2026-11-26 (parts per module: `parts/dispenser/README.md` → Parts).

| Item | Details |
|---|---|
| Controller | BTT SKR Pico V1.0: 4 × TMC2209 on board (3 used), endstop inputs, 12–24 V |
| Motors | 2 × NEMA 17 17HS4401 (lift, pusher), 1 × NEMA 17 pancake 17HS4023 (roller); cables 6p PH2.0 → 4p XH2.54 |
| Motion | 2 × TR8 lead screw 200 mm, pitch 8 (printed nuts); 2 × mechanical limit switch (lift home + spare; the pusher homes by stall detection) |
| Roller | 3 × NBR O-ring 80 × 3 mm (belts), 4 × 685ZZ bearing, Ø5 × 20 dowel pins (drum axles), M3 grub screw |
| Power | 12 V 4 A plug-in supply (5.5/2.1) + DC socket with screw terminals |
| Screws | M3 stainless assortment (340 pcs) |
| Hold on top (#115) | **To buy:** 2 × MG90S metal-gear servo: the stop (SERVOS) and the tray (#124: a servo lever, no 4023; RGB header). The motion controller's servo 2 is a spare for one of them. 4 × M2×5 for their tabs; 4× M3×10 + nuts for the garage; servo extensions (JR, 3-pin) 15 cm (stop) and 30 cm (tray): the leads don't reach the SKR Pico |

## Deck dispenser (Phase 4, `parts/deck-dispenser`, #94)

Modelled 2026-12-03 (#118), nothing bought yet (parts per module: `parts/deck-dispenser/README.md` → Parts).

| Item | Details |
|---|---|
| **To buy** | BTT SKR Pico V1.0 + 12 V supply (2 of 4 drivers used, the comb servo on SERVOS); 1 × NEMA 17 pancake 17HS4023 + cable (bottom roller, which also drives the upper roller (#120)); 1 × MG90S metal-gear servo (comb, #124) + 2 × M2×5; 1 × 17HS4401 + TR8 lead screw 200 mm (lift); 4 × NBR O-ring 80 × 3 mm (3 bottom belts, 1 cross drive), 3 × NBR O-ring **50 × 3 mm** (upper roller); 8 × 685ZZ; 6 × Ø5 × 20 and 2 × Ø5 × 25 dowel pins; 1 endstop board like #100's (lift home); M2.5×6 × 4 (SKR Pico); M3 from the assortment |

## Playfield & head (Phase 5, `parts/playfield`, #125)

Modelled 2026-12-04, nothing bought yet. Where each part goes: `parts/playfield/README.md` → Parts.

**Head: buy now** (2026-12-04, for a suction bench test by hand: pump, valve and cup on the printed foot, a sleeved
card picked and dropped). Links checked by search only, not opened: check stock and the variant before ordering.

| Qty | Part | Link | Price | Note |
|---|---|---|---|---|
| 1 | MG90S metal-gear servo | [Bastelgarage](https://www.bastelgarage.ch/) (search "MG90S"), or [Digitec: WaveShare MG90S](https://www.digitec.ch/en/s1/product/waveshare-micro-servo-mg90s-with-metal-gearbox-development-boards-kits-24962704) | CHF 7.90 (Bastelgarage) | buy together with the hold's 2 and the deck comb's 1 (4 in all) |
| 1 | 12 V micro diaphragm vacuum pump (YW11-DC12, 0.3 A) | [BerryBase.ch](https://www.berrybase.ch/mikro-membran-vakuumpumpe-fuer-gas-fluessigkeiten-12v) | CHF 11.40 | low flow (180 ml/min), fine for one sealed cup ⚠️ vacuum not specified: a card (2 g) on a Ø15 cup needs only ~−5 kPa, a weak pump (−40 kPa) holds 7 N |
| 1–2 | 0520D mini solenoid valve, **12 V**, normally closed, 3.5 mm barb | [AliExpress](https://www.aliexpress.us/item/3256805593342434.html), [eBay](https://www.ebay.com/itm/127199280913) | ~USD 3.5 | vents the cup (fast release); < 120 mA. Pick the 12 V variant |
| 2–4 | silicone bellows suction cup, Ø 15, 4 mm bore | [eBay](https://www.ebay.com/itm/325206517805) | | ⚠️ its neck decides the foot's stud (now Ø 5 / head Ø 6.5): measure it, I adjust the stud |
| 1 m | silicone tube 4 × 2 mm | [eBay.de 2 × 4 mm](https://www.ebay.de/itm/406074196994) | | onto the valve's 3.5 mm barbs and into the foot's socket. BerryBase's 4 × 2 is out of stock |
| 1 | vacuum sensor CFSensor **XGZP6847A100KPGN33** (−100 … 0 kPa, 3.3 V, 0.2 … 2.7 V out) | [DigiKey](https://www.digikey.ch/en/products/detail/cfsensor/XGZP6847A100KPGN33/22530823) | ~CHF 7 + shipping | marketplace part, ~14 days; the "33" is the 3.3 V version. Optional for the bench test |
| | M2 × 5 (2), M2 × 8 (1), M3 × 6 cap (1), M3 × 10 (2) | — | | M2: not in the M3 assortment, needed for the hold's servos too |

**Gantry: after Dev's review of #125** (lengths from the model, stand-ins so far; no links yet, no Swiss stock found
for MGN rails; 2020 profile: [waerchzueg.ch](https://www.waerchzueg.ch/en/products/aluminum-profile-20mm-x-20mm-1850mm-long-with-groove-b-black)):
BTT SKR Pico + 12 V supply (X, Y, Z; E free; pump FAN1, valve FAN2, sensor TH0); 3 × 17HS4401 (Z with an integrated
TR8 lead 2 screw + brass nut); 2020 profile: 4 posts ~236, 2 Y beams ~387, bridge ~423; MGN12: 2 rails ~387 + 2 H
blocks, 1 rail ~400 + 1 H block; MGN9: 1 rail 150 + 1 H block; GT2 6 mm belt, 20T pulleys, idlers; Ø 8 cross shaft
~430 + 2 bearings; 3 endstop switches.

## Motion controller (side project, `docs/motion-controller/`)

State 2026-10-30: one Pico with one servo (ch0) on the breadboard; Pico not on the Pi's USB yet.

| Item | Details |
|---|---|
| Motion controller | 2 × Raspberry Pi Pico 2 H (RP2350). One in use: firmware `pico-motion` flashed 2026-10-29, on the Pi's USB as `/dev/buddy-pico` (D17). The second is a spare |
| Servos | 2 × MG90S metal-gear micro servo, 180°. Servo 1 on ch0 (GP2) = the `demo` joint; servo 2 for ch1 (GP3) |
| Servo supply | Purecrea 5 V / 5 A plug-in supply (5.5 × 2.1 mm) + Purecrea DC socket with screw terminals, as in the `pico.md` parts list |
| Breadboard | Half size: 400 holes, 30 columns, with pre-cut solid copper jumper wires. `pico.md` step 3 is laid out for it (Pico in columns 1–20, two servos in 21–30). No room for a third servo |
| Wiring | Assorted jumper wires (Dupont) |
| Capacitors | Electrolytic 1000 µF, several (one on the servo rail) |
| Resistors | Assortment (330 Ω used: one per servo signal line) |
| Multimeter | XL830L, backlit (instead of the UNI-T UT33C+ in the parts list). Sockets: COM, VΩmA, 10A |

## Dev machines

| Item | Details |
|---|---|
| PC | Dev's home PC with an NVIDIA GPU: CLion, speech-to-text training (`docs/voice-training.md`) |
| Dev VM | Proxmox VM (x86_64, no GPU) used by Claude Code for edits, compile checks, eval runs against the Pi |
