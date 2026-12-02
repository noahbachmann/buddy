# services/table – Buddy's physical Riftbound cards (2.5)

What table does **now** (after #45: sim backend, soak gate passed; #114: the dispensers' hardware backend, not run on
hardware yet). Why it's built this way and the soak numbers:
`docs/02-riftbound/design.md` → "2.5 design", "2.5 as built". Protocol: `shared/include/buddy/table_protocol.hpp`.
The engine side (which commands a game step needs): `services/game/table_moves.*`.

## Files (`table_core`: no MQTT)

| File | What |
|---|---|
| `backend.hpp` | The primitive ops, sim now, hardware from Phase 3: `scan` (bottom card: code / unreadable / empty, empty is reliable), `feed` (H → B), `take` (H → spot), `deal` (deck top → spot), `stack`, `place` (the spot's bottom card → pile end or spot as an id), `put` (a card on a spot → pile or spot), `turn`, `shuffle_trash_into_deck`, `token`, `remove`. Piles: `Deck`, `Runes`, `H` (the hand pile on the roller, over the camera), `B` (the buffer on the lift), `Spot` (the scan spot). `keeps_exhausted`: board → board moves keep the state, like the engine |
| `tracker` | `Belief` (hand bottom → top, spots by `Place`, deck/rune counts, a held peeked card) and the procedures: `read` (votes: `confirm_reads` reads of one code), `deal` (read, place, post-check: extras back on top), `play` (k feeds, confirm, take, place, post-check: an extra goes on B's top, merge = `stack(B, H)`: the belief rotates by the cards on B, #114; mismatch → merge, `recover`, `search` card by card through the spot), `recover` (passes through the spot until the multiset matches or two passes agree; `adopt`: by code, or an edit-distance alignment → `replaced`/`extra`/`missing`), `peek`/`peek_done` (Vision; a double deal under a card going back on top is fixed by dealing it again). Every procedure throws `Failure{reason}`; `OpCounts` cumulative |
| `table` | `Command` → tracker → events: `hand_corrected` first (seq filled in), then exactly one `done`/`failed` (a play's `done` carries the hand after it); any backend exception = `failed hardware`; before any setup every command fails `no_game` (#52: a table that restarted lost its piles). The last command is idempotent (#52): the same command with the same seq gets its stored events again without running (game resends its command in flight after a restart or a timeout); setup always runs. `state()` = the belief as JSON (`buddy/table/debug`) |
| `sim` | `Sim`: true piles (`Phys` with a serial) and spots, seeded faults per op (`SimFaults`, `parse_faults`: `stress` = the 2.5 rates), `placed()` (cards the spot gave away this command, not onto the trays: in a play the first is the card that left the hand), `compare(belief, hand_pile, hand_only)` = "" if the belief is the truth. `configure()` per setup (the service: decks from the command or `SIM-n` placeholders, shuffled) |
| `soak` | `StandIn` plays one workload game for game: engine objects → table ids (`deal`/`token`/`peek` map them in order), extra cards back on the deck top, a failed play or deal retried once; counts unrecovered (wrong card played per the engine's code, `failed`, belief ≠ truth after a recovery or after the final rescan). `soak()` reads JSON lines, `print_report()` |
| `board.hpp` | `Board`: one dispenser board's primitives, blocking until they end (driver, limit, move → position, home, status, off, ping); `epoch()` bumps when settings/homes may be gone; `HardwareError` |
| `dispenser_link` | `DispenserLink : Board` over `LineLink` and `dispenser_protocol.hpp`: opens on first use (HELLO: version and role checked), a move waits for DONE/HOMED with a timeout from its length; STALL/FAULT/OFF/BOOT → `HardwareError`; OFF/BOOT/reconnect bump the epoch |
| `dispensers` | `HandDispenser` (`ready()`: drivers, limits, lift home → up → pusher home → down, once per epoch; `feed` roller +, `take` roller −, `stack` lift up, pusher out and back, lift down; `scan_bottom` = hand camera), `DeckDispenser` (⚠️ #94: roller deal, lift home); `HandConfig`/`DeckConfig` in mm/mA (⚠️ guesses), `AxisConfig::steps()` |
| `scanner.hpp` | `Scanner::read(Camera::Hand\|Spot)`; `NoScanner` throws until the reader exists (#113, `vision` service, D24) |
| `hardware` | `HardwareBackend : Backend`: H ops → hand dispenser, deck deals → deck dispenser, scans → Scanner; placing/moving/turning/tokens/runes/trash shuffle virtual (logged once per kind) until #95; what the mechanism can't do (stack H onto B, scan B, …) throws; `ping()`, `status()` per dispenser (ready, last error) |
| `main.cpp` | Service (`BUDDY_TABLE_*`: `BACKEND` sim\|hardware, devices, `HOLD_S`, calibration keys), `--cmd '<json>'…` (fresh sim, seq optional), `--soak <file\|->`, `--hw <op>` (bench: one dispenser op, no MQTT) |

## Tests

- `tests/test_tracker.cpp`: fault-free sim: every command, a play costs exactly its index in feeds, hand order after
  plays, returns and mulligans, runes/exhaust/tokens/peek/Burn Out, bad commands fail `invalid` and change nothing.
- `tests/test_faults.cpp`: random command sequences, each fault alone and all together (fixed seeds): what leaves the
  hand is what was reported, the hand is true after every recovery, everything after a final rescan, one end per seq,
  no unasked recovery without faults. `TABLE_DEBUG=1` prints failures and corrections.
- `tests/test_dispenser_link.cpp`: `DispenserLink` against `FakeFirmware` on a pty (`shared/tests/pty_peer.hpp`):
  handshake, wrong role, refusals, stall, timeout, OFF/BOOT → epoch, unplugged mid-move.
- `tests/test_hardware.cpp`: a recording `FakeBoard` + `CannedScanner`: steps from mm, homing once per epoch and again
  after a failure, what the backend refuses, a `Table` dealing and playing through the dispensers (rotated hand in
  the done), a pusher jam → `failed hardware` with the error in `status()`.
- `services/game/tests/test_table_moves.cpp` (label `riftbound`): engine games replayed on the sim after every action,
  and `SoakUnderStress` (200 random-player games).

## Gotchas

- `buddy/table/debug`, not `/state`: web streams every retained `buddy/+/state` to the browser, and this one holds
  Buddy's hand.
- The table plays exactly the id asked. Of same-code copies game asks for the nearest (`game::nearest_copy`): else the
  engine's hand order stops being the pile's.
- A double feed can land a same-code copy further up at the bottom: the confirm read accepts it, the belief's order
  drifts until the next recovery. Same codes, so nothing wrong gets played; the final rescan fixes it.
- Ids are the table's, per game from 1 (legend, champion); a card going into a deck loses its id.
- A play whose recovery finds the asked card misread (`replaced`: the id is another code) fails `not_in_hand` (#48):
  nobody chose to play the other card; game rebinds it and decides again.
- `Sim::compare` needs the hand pile: `tracker().hand_pile()` (always `H`).
- A recovery pass ends with `stack(B, H)` (H is empty then, the order stays): one pusher stroke per pass.
- Hardware: every dispenser op first calls `ready()`, which asks the board's epoch (one serial round trip); a board
  that reset or timed out its drivers is configured and homed again inside the next op (seconds of homing).
- Hardware: the spot (where dealt and taken cards land) has no camera yet, so deals and the post-check fail
  `hardware` until #94/#95 add one; plays work with `BUDDY_TABLE_POST_CHECK=0`. The hand camera has no reader yet
  (#113): every read fails until then.
- `--hw` and the service both open the ports (flock): stop `buddy@table` before a bench run.
