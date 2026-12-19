# software/ – code quick reference

Project root for CMake (C++) and the uv workspace (Python). One executable per service, `buddy@<name>` on the Pi.
Roadmap, decisions and conventions: `../CLAUDE.md`. Everyday commands for Dev: `../README.md`. Deeper per-directory
notes: `services/web/CLAUDE.md`, `services/game/CLAUDE.md` (Riftbound engine), `services/table/CLAUDE.md` (Buddy's
physical cards), `services/screener/CLAUDE.md` (the screener phone, #66), `services/farmer/CLAUDE.md` (the game bot, #103).

## Service pattern (C++: `services/<name>/main.cpp`; Python: same steps with `buddy_shared`)

1. `install_signal_handlers()` (`lifecycle.*` / `buddy_shared.lifecycle`): SIGINT/SIGTERM → `running()` false,
   `on_stop()` callbacks, `sleep()` wakes.
2. Parse test flags first (`--wav`, `--transcribe`, `--test`, `--say`, `--cmd`, `--login`): no MQTT, print instead of publishing.
3. Config from `BUDDY_*` env (`config.hpp` `env_string/int/float` / `buddy_shared.config`): typos throw → exit 1 before MQTT.
4. Load models/devices inside one try block, exit 1 on failure.
5. `Mqtt("<name>", …)`, `subscribe(…)`, `start()`: sends READY, blocks until connected.
6. Main loop: `notify_watchdog()` + `BlockingQueue::pop(5 s)` with `on_stop([&] { queue.close(); })`, or `sleep(5s)`:
   idle services don't wake to poll `running()`; a push wakes `pop()` at once. Slow work never on Paho's thread.
7. Publish final retained state, `mqtt.stop()`.

## shared/

| File | What |
|---|---|
| `topics.json` | All topic names (single source). CMake generates `build/shared/include/buddy/topics.hpp` from it (`topics.hpp.in`), incl. `topic::commands` (command topics in use and not `"web": false`: what web may publish) |
| `src/topics.cpp` | Wildcard `matches()` |
| `mqtt.*` | Paho wrapper: client id `buddy-<svc>`, retained status + last will, resubscribe on reconnect, backoff, exceptions contained |
| `lifecycle.*` | Signal handler → eventfd → stop thread: `on_stop()` callbacks, wakes `sleep()`; works whichever thread takes the signal |
| `systemd.*` | READY / WATCHDOG (rate-limited) / STATUS via `$NOTIFY_SOCKET`; no-op outside systemd |
| `queue.hpp` | `BlockingQueue<T>`: Paho callback → service thread; `close()` wakes `pop()` for good |
| `config.*` | Env lookups, trims whitespace and `\r` |
| `http.*`, `curl_http.*` | `Http` interface + `url_encode` (`buddy_http`, no libcurl: logic and tests); `CurlHttp` (`buddy_curl_http`): keep-alive, own CA (PEM blob), `CURLOPT_RESOLVE`, `stream()` for server-sent events |
| `motion_protocol.hpp` | Protocol v1 Pi ⇄ Pico (header only, constexpr, no heap/exceptions): `parse_request`/`format_*` for the firmware, `format_request`/`parse_message`/`parse_hello` for motion |
| `dispenser_protocol.hpp` | Protocol v1 table ⇄ dispenser boards (D24), same shape: axes X/Y/Z/E, DRIVER/LIMIT/MOVE/HOME/STOP/OFF/STATUS, servos 0/1 SLIMIT/SERVO (fw 0.2.0), events DONE/HOMED/STALL/FAULT/OFF/BOOT/SDONE, HELLO with the role |
| `stepper_ramp.hpp`, `tmc2209.hpp` | The dispenser firmware's pure parts, host-tested: integer trapezoid ramp for a 40 kHz step ISR; TMC2209 UART datagrams + CRC, current scale (0.11 Ω), register values |
| `line_link.*` | `buddy_line_link`: a Pico's USB serial port (flock, raw termios, reader thread, id-matched replies, `* …` events queue, lost after an I/O error or 3 timeouts); motion's `SerialLink` and table's `DispenserLink` add their handshakes |
| `table_protocol.*` | `buddy_table_protocol`: game ⇄ table commands and events (`Command`, `Event`, `Place`) ⇄ JSON, `ProtocolError` (2.5) |
| `names.*` | `buddy_names`: fuzzy matching of spoken names (`best_matches`, `match_score`): spotify speakers/playlists, hue rooms/lights |
| `python/buddy_shared/` | The same for Python: `topics` (reads topics.json), `mqtt` (paho-mqtt 2), `systemd`, `config`, `lifecycle`; `android` (`Adb`: one phone over adb, guarded jittered input, raw screenshots; screener and farmer) |

## Services

| Service | Key files | Offline entry point |
|---|---|---|
| ears | `audio_source` (ALSA capture thread, reopens device; WAV read/write), `wake_word` (3 ONNX models), `vad` (Silero), `endpoint` (endpointer + level gate on a `SpeechModel` interface, no ONNX = `ears_core`), `stt` (whisper.cpp; `audio_ctx` auto = `auto_audio_ctx()`, shared with tools/voice), `transcript` (hallucination guards: `max_tokens` by length, repeated first sentence dropped; in `ears_core`) | `--wav f.wav`, `--transcribe f.wav…` |
| brain | `rules` (normalize + regex `RuleParser` behind `IntentParser`; light rules (skill hue) first, need a light word, `light_device()` turns "the kitchen lights" into "kitchen", `parse_room()` splits "… in the kitchen") = `brain_core` | `--test "text"…` |
| spotify | `auth` (PKCE, token file), `player` (Web API; `fetch_devices()` → `with_nests()`: Soloist ("Buddy") replaced by one entry per Nest (`bt:<mac>`, `local_id` = Soloist's id) from `buddy/speakers/state`, so everything below works on Nests; `device_of()` maps back, playing on a Nest calls `on_output` first (main → `buddy/speakers/cmd`); target = `device_id` (panel) / named speaker (`speaker()`, `names::best_matches`) / box / active device, own-playlist cache, duck/restore by device id with tmpfs recovery file, `seek` (panel only), `snapshot()` = live state for the panel: playing, device, track, progress, devices; values a command just set win over lagging polls for 8 s; a 429 locks every request out for its `Retry-After` (≥ 30 s): `locked()`, duck/warm-up skip, commands say "blocked until HH:MM"); main: polls `snapshot()` every `BUDDY_SPOTIFY_POLL_S` (3 s) only while a panel sends `watch` (30 s), once 1 s after each command; `Result::device` shows a move at once | `--login`, `--cmd <action> [query] [speaker]`, `--cmd devices\|duck\|restore` |
| hue | `bridge` (CLIP v2 on `Http`: TLS by bridge id + compiled-in root CA, pairing, discovery, key file), `home` (rooms/zones/lights/scenes from `/clip/v2/resource`, eventstream updates, `find()` by spoken name: room > zone > light), `lights` (`plan()`: command → requests + reply, no I/O; `scene_save` snapshots a group's lights → POST scene, same name → PUT; `scene_delete`), `sse` (event parser), `throttle` (per-resource interval, merges piled-up bodies); main: eventstream thread → queue; PUTs via throttle, POST/DELETE direct | `--pair`, `--cmd <action> [query] [device]`, `--cmd list` |
| web | `state` (`StateStore`: last payload per topic, SSE frames shared by all streams, JSON Patch deltas), `access` (Host allowlist, same-origin JSON-only POSTs), `server` (cpp-httplib routes) = `web_core`; `www/` vanilla HTML/CSS/JS, no build step (pages: dashboard, `#hue`, `#phone` (#122), `#riftbound`: Dev plays Riftbound against Buddy, 2.6). Details: `services/web/CLAUDE.md` | – (tests run a real server on a free port) |
| voice | `tts` (libpiper, sentence streaming), `audio_sink` (ALSA per utterance into `pipewire:NODE=buddy_voice`, falls back to `default` / WAV) | `--say "…" [--wav out.wav]` |
| speakers | `parse` (`pactl -f json` sinks/streams, `bluetoothctl devices/info`), `router` (World + ears/voice state → Actions: connect, release, link music, move voice, volumes; timers via `deadline()`; no I/O) = `speakers_core`; main: runs `pactl`/`pw-link`/`bluetoothctl` with `posix_spawn`, `PulseWatch` thread on `pactl subscribe` → queue, one PipeWire read per burst, background full disconnect after a profile release | `--cmd list\|connect <name>\|disconnect`, `--pair [alias]` |
| messenger | `command` (cmd JSON → `Notify`/`Ask`/`Cancel`), `chat` (the questions and the conversation: outbox, matching Dev's answers, expiry, what is saved; no I/O), `watch` (status topics + clock → notices, `deadline()`), `telegram` (Bot API on `Http`, pairing code, token redaction), `store` (atomic 0600 JSON) = `messenger_core`; details: `services/messenger/CLAUDE.md`; main: long-poll thread (`CurlHttp::stream`) → queue ← MQTT, outbox ≤ 1 message/s with backoff, retained link state | `--pair`, `--notify "text"`, `--ask "text" [option…]` |
| game | `riftbound/` lib (pure, no MQTT): `code` (printed codes in every spelling → `Code`, canonical `OGN-007a`), `card_db` (`cards.json` printings grouped into cards by name via `card_name()`: home printing, tags merged, stat conflicts flagged; `find_code` checks the `/total`, OPP promos share numbers), `deck` (Piltover Archive text → `Deck`, Core Rules 103 checks, all problems at once). Rules engine (2.2, design in `docs/02-riftbound/design.md`, how it runs: `services/game/CLAUDE.md`): `state` (`GameState` value: objects by `ObjId` + `gen` (124), zones as id lists, chain items with targets/cost/step counters, ability data (queued triggers, continuous effects, delayed abilities, use counts, links), `move_to`/`draw`/`recycle`/`channel`, `check_invariants`), `rules` (`CardRules` hooks via `Card::rules`, `AbilitySpec`/`TargetSpec`, `Resolution` step machine, targets, `total_cost`), `actions` (kill/deal/discard/… with replacements and events, layers → `traits()`), `pay` (rune payment; the domain is the only choice: `Recycle` decision), `rng` (xoshiro256** in the state, own `below`/shuffle: portable replays), `engine` (`new_game`, `legal_actions`/`apply` on `GameState::decision` incl. the generic `Choose`, `run()` = HOT FEPR: cleanup, resolving item, finalize step machine, triggers onto the chain, priority, showdown focus, tasks (turn phases, Standard Move, combat steps); `GameOptions::vanilla` for tests, else cards without rules are refused), `tokens` (Bird, Shadow Clone, Gold), `cards/` (2.3: one `CardRules` per deck card, attached by name in `CardDb::parse`), `random_game` (`play_random`: random vs random, `GameChecks` after every action, the action log), `hidden` (`view(s, p)`: cards p doesn't know (`Object::known`, 128) hidden; `determinize()` refills them from the decklists for search), `replay` (seed + decklists + actions as text, `run_replay`), `ai/` (2.4: `Player` sees only views, arena + `play_match`, `eval`, v1 greedy, v2 ISMCTS: root-parallel, iteration or time budget); `game_core`: `table_moves` (2.5: `move_log` → table commands, `nearest_copy`, `workload_game`), `session` (2.6: one game message-driven: step protocol, binds, Buddy's side, table failures, replay lines; Dev's options by card and reveal prompts), `sim_dev` (Dev's side for tests/soak/bot games: a true shuffled deck), `public_state` (#50: `buddy/game/state`'s payload from `public_view` + Dev's options/prompt + log, the card catalogue), `game_host` (#50: Dev's `buddy/game/cmd` commands, one session, bot Dev, payload version `v`; #52: the journal of its inputs, `restore()`); `game_store` (#52: journal + replay per game in `~/buddy/data/riftbound/games`, the newest unfinished one resumes); session also voices Buddy's action groups and scoring; `game_sim` (#51, game_core + table_core): `sim_game` (session games on an in-process sim table with the checks after every step, the soak and its report), `sim_terminal` (terminal play from the payload); `tests/test_cards.hpp` = cards in code, `tests/test_abilities.cpp` = a test card per ability kind. `decks/*.txt` installed to `~/buddy/share/game/decks`. main without flags = `service` (#52): one queue (game cmd, table events and status, AI answers), ISMCTS on a worker thread, files before publishing, table timeout, restore at start | `--check`, `--deck <name\|file> --check`, `--code <code>…`, `--random [--rules] [--games N] [--seed S]`, `--replay <file>`, `--match <a> <b> [--games N] [--jobs J] [--iterations N \| --budget-ms M] [--threads T] [--tune …]`, `--table-workload [greedy\|random] [--games N]`, `--sim [--games N] [--faults …] [--dev …] [--buddy …]` |
| table | `tracker` (belief + pile procedures: confirmed reads, play with post-check, recovery passes through the scan spot), `table` (commands → events; the last command idempotent, `no_game` before setup, #52), `sim` (true piles, seeded faults), `soak` (`StandIn` for game), hardware (#114, D24): `dispenser_link` (Board over the dispenser protocol), `dispensers` (hand/deck sequences, calibration), `scanner` (camera seam, stub), `hardware` (`HardwareBackend`) = `table_core`; details: `services/table/CLAUDE.md`; main: sim or hardware (`BUDDY_TABLE_BACKEND`), one queue, events on `buddy/table/event`, the belief (+ dispensers' state) retained on `buddy/table/debug` | `--cmd '<json>'…`, `--soak <file\|-> [--faults …] [--confirm-reads N] [--post-check on\|off]`, `--hw home\|feed\|take\|stack\|status\|off\|raw …` |
| system | `metrics` (`system_core`: parsers for /proc/meminfo, /proc/stat deltas, /proc/net/dev deltas, `vcgencmd get_throttled` bitfield, `sanitize_name`, `snapshot()` = rounded JSON payload); main: reads the files + statvfs + popen vcgencmd, publishes `buddy/<svc>/state` retained only on change. `BUDDY_SYSTEM_NAME` set → service `system-<name>` (own client id/status per host, D23) | `--once` |
| screener | Python (#66): `uitree`, `vocab` (the app's UI strings), `screens` (classify + readers + tap allowlist), `profile` (one profile stitched across scroll dumps), `device` (adb, guard before every input), `navigator` (tabs, capture, scroll to a section, comment sheet, back out, chat), `sanitize` (real dumps → fixtures), `library` (host preferences + like comments), `decide` (Agent SDK on Dev's plan, locked down, schema re-checked by code, usage + limits), `store` (SQLite), `shadow` (step 2: Dev taps, the bot labels), `likes` (the like budget from the action log, #80), `browse` (step 3's loop: dry/live, holds for Dev, #80), `hub` (holds on Telegram, Dev's answers), `chat` (the chat as a pure state machine, #77), `converse` (the chat's converse/verify calls), `chats` (the chats on the phone: links matches to our likes, hold/live, #77), `chatcmd` (Dev's chat commands: review, edit, give back, #88), `sim` + `sim_cases` + `sim_personas` (offline chat gate); details: `services/screener/CLAUDE.md`. Service: state + `stop\|pause\|resume`, one worker: the chats when `BUDDY_SCREENER_CHAT` is hold/live, the browse loop when `BUDDY_SCREENER_BROWSE` is dry/live (both default off) | `--cmd screen\|dump\|fixture\|profile\|back-out\|walk\|templates\|shadow\|label\|type\|report [--since id]\|rows\|chats\|chat-edit\|chat-back`, `--sim [--case …] [--personas N]` |
| farmer | Python (#103), details: `services/farmer/CLAUDE.md`: `touch` + `touch/` (C++ helper on the phone: protocol A frames on the real touchscreen), `stream` (scrcpy server → PyAV), `phone`, `human` (jittered taps, log-normal waits, curved swipes, pinch), `layout` + `templates` + `screens` (marks → screen kind, tap allowlist), `digits` (glyph reader), `session` (+ dry scouting, raids), `army` (the farming army from My Army's space), `deploy` (drops), `loot` (target rule), `gamedata` + `inventory` + `planner`, `village` → `upgrades` (the round) + `export`, `builder`, `walls`, `pieces`, `bases`, `obstacles`, `colours` (#105, #108), `gamefiles` (the game's CSVs out of the APKs on the phone, #144), `upkeep` (game data + daily cleanup before each session), `huts` + `questions` (Dev's yes on Telegram: Builder's Hut, next Town Hall), `dayplan` + `day` (Dev's play hours), `store`, `hub`, `fixtures`. Service: state + `stop\|pause\|resume`, the day loop when `BUDDY_FARMER_MODE` is idle, scout or farm | `--cmd phone\|shot\|look\|template\|glyphs\|fixtures\|fixture\|plan\|day\|gamedata\|cleanup\|open\|tap\|pinch\|swipe\|close\|session <min> [idle\|scout\|farm]\|upgrades\|loot` |
| phone | Python (#122): `vitals` (one read-only `adb shell` script → the `buddy/phone/state` payload: link, model, battery, screen, `front` by kind only (`game`/`screener` from `BUDDY_FARMER_GAME`/`BUDDY_SCREENER_APP`, launcher, lock, other), storage, RAM, boot, Wi-Fi dBm; pure, tested on a real dump); main: every `BUDDY_PHONE_CHECK_S` (60 s), retained, only on change. Never input, never wakes the screen | `--once` |
| motion | `joints` (table: name → channel/µs, `plan_move()` clamps + speed cap; `demo` on ch0), `gestures` (steps + spoken reply, `GesturePlayer` timing), `command` (cmd JSON), `serial_link` (shared `LineLink` + handshake HELLO → LIMITs, replies 500 ms) = `motion_core`; main: reconnect 1 → 10 s, PING 500 ms, unexpected `* BOOT` = re-handshake, `RELAX *` on stop | `--cmd move\|center\|relax\|gesture …`, `--raw "<id> <line>"` |

## firmware/pico-motion (Pico 2, own CMake project, `deploy.sh --firmware`)

| File | What |
|---|---|
| `CMakeLists.txt` | SDK 2.3.1 + TinyUSB as hashed tarballs before `project()`; picotool from `/opt/picotool`; `USBD_PRODUCT` → udev `/dev/buddy-pico`; warnings on our files only |
| `board.hpp` | Channel → GPIO (ch0 = GP2 …) |
| `servo.*` | PWM at 1 MHz tick / 50 Hz (level = µs, 0 = relaxed), limits, linear ramps, `update()` reports DONE |
| `main.cpp` | Line reader (bounded per loop), request handling, link watchdog (2 s → relax all), hardware watchdog 500 ms, `* BOOT` on first connect |

No unit tests on the Pico: the logic that can break (protocol) lives in the shared header and is tested on the host.

## firmware/pico-dispenser (SKR Pico, RP2040, own CMake project, `deploy.sh --firmware=hand|deck`, D24)

| File | What |
|---|---|
| `CMakeLists.txt` | Like pico-motion; `-DROLE=hand\|deck` (required) → `BUDDY_ROLE_*`, `USBD_PRODUCT` "rift-<role>-disp" (udev link of the same name; the SDK cuts USB strings at 19 chars), `buddy-dispenser-<role>.uf2` |
| `board.hpp` | Sockets X/Y/Z/E (STEP/DIR/EN, UART address) from the wiring sheet; per role what each axis is and how it homes (`Home::sw` / `stall` / `none` / `absent`); servo 0 = SERVOS (GPIO29), 1 = RGB (GPIO24) and which the role uses (hand: both, deck: 0) |
| `servos.*` | Hardware PWM, 1 µs ticks / 50 Hz like pico-motion; `SLIMIT` required, a pulse outside it is refused (not clamped); linear ramps, `poll()` → `* SDONE`; relaxed by `OFF *` and the link timeout |
| `tmc.*` | The four TMC2209s on uart1 (GPIO8/9, single wire: every byte echoes): `configure()` writes 6 registers, checks IFCNT; `read()` |
| `axes.*` | 40 kHz repeating timer: per axis `stepper::Ramp`, STEP pulse one tick high, stop pin watched (switch from the first step, DIAG after 150 ms blanking); `poll()` reports done / homed / stall / home timeout |
| `main.cpp` | Line reader (bounded), request checks (no-driver, not-homed, no-limit, out-of-range, busy), events, drivers off and servos relaxed 2 s after the last line, move or ramp, watchdog 500 ms, `* BOOT` |

Built on the Pi only (`arm-none-eabi-gcc` there); a quick check without flashing: rsync `firmware/pico-dispenser` and
`shared/include` to `/tmp` on the Pi and configure with `-DFETCHCONTENT_SOURCE_DIR_PICO_SDK=~/buddy/build-pico/_deps/pico_sdk-src` (and `_TINYUSB`).

## android/screener-ime (screener phone keyboard, own Gradle project, built on the VM)

Types and reads back text in the app's fields over adb broadcasts (the app hides field text from `uiautomator`).
Details, build and install: `android/screener-ime/CLAUDE.md`.

## tools/voice (Python, runs on the PC; `deploy/record.sh`, `deploy/train.sh`)

| File | What |
|---|---|
| `commands.tsv` | Corpus: set (train/test/wake/extra = brain test only), sentence, intent, query, device. Prompts, brain corpus test, intent scoring. Every `test` word ≥ 5× in `train` (pytest) |
| `buddy_voice/data.py` | `~/buddy-voice` layout, sessions, import of old record-voice.sh data, check, trimmed cache, `unrecorded()` (sentences without a clip from before today: `record.sh … new`) |
| `buddy_voice/cli.py` | Subcommands (`train.sh <cmd>`); `history` labels live clips, then `live_score()` (`score.live`: brain on heard vs. label) → `evals/live-*.json` |
| `vad.py`, `audio.py` | Silero trimming like ears; WAV I/O; `auto_audio_ctx` (= `stt.hpp`, both checked against `audio_ctx.json`) |
| `train.py` | HF Whisper fine-tune: sentence-level validation split, short-context encoder (`short_context()`), greedy validation; clips labelled with a `test` sentence are dropped |
| `convert.py` | GGML via whisper.cpp's converter (release from `third_party/whisper.json`, like CMake) + q8_0 |
| `evaluate.py`, `pi.py` | Scores on the Pi via ssh (`buddy-ears --transcribe`, `buddy-brain --test`), install |

## deploy/ (bash, run on the PC; `BUDDY_HOST` overrides the `buddy` SSH alias)

| Script | What |
|---|---|
| `sync.sh` | rsync `software/` → Pi `~/buddy/src` (warns about uncommitted changes); every script below that builds on the Pi calls it |
| `deploy.sh [--setup] [--firmware[=motion,hand,deck]] [svc…]` | sync, Release build + install to `~/buddy/bin` (C++) / uv sync (Python), restart `buddy@<svc>`; `SERVICES` = default list |
| `test.sh [--pi] [ctest args]` | see Tests |
| `run.sh <svc> [flags]` | `~/buddy/bin/buddy-<svc> <flags>` on the Pi with `buddy.env` exported (CRLF-safe), tty if interactive |
| `status.sh [-l]`, `logs.sh <svc>` | health overview (units, restarts, RSS, retained statuses, throttling) / `journalctl -f` of one unit |
| `record.sh`, `train.sh` | voice sessions on the Pi / training pipeline on the PC (`tools/voice`, `docs/voice-training.md`) |
| `pi/setup.sh [step…\|check]` | Pi provisioning, pinned versions + hashes at the top; `check` warns about unknown `buddy.env` keys |
| `pi/fetch-models.sh` | models `buddy.env` names → `~/buddy/models` |
| `pi/fetch-cards.sh` | Riftcodex → `~/buddy/data/riftbound/cards.json` (newest entry per printing, pruned, one per line; python3 stdlib: no jq on the Pi); `setup.sh cards` |
| `pi/soloist-update.sh` | fetches the current Soloist build (expires after 90 days); `buddy-soloist-update.timer` weekly |
| `config/` | `buddy.env.example` (every `BUDDY_*` key, defaults commented out), `soloist.env.example`, `systemd/buddy@.service` + `buddy-soloist*` (sandboxed Soloist, update timer), `pipewire/buddy-audio.conf` (sinks `buddy_music`/`buddy_voice`), `wireplumber/buddy-bluetooth.conf`, `udev/60-buddy-pico.rules` (`/dev/buddy-pico`, `-hand`, `-deck`), `journald/` (persistent, 50 MB) + `networkmanager/` (Wi-Fi power save off): `setup.sh system` |

A new service name goes into `SERVICES` in `deploy.sh` *and* the list in `logs.sh`.

## Tests

`deploy/test.sh [ctest args]`: C++ under ASan + UBSan (`build-test/`, target `buddy-tests` only: no ML libraries
built), pytest, shellcheck. `deploy/test.sh --pi`: the C++ tests on the Pi (`~/buddy/build-test`, no restarts).
`--riftbound` (with or without `--pi`): also the tests labelled `riftbound` (every game test, incl. the 1000-game
gates and 100 session soak games: ~160 s under ASan), skipped by default; only them: `deploy/test.sh --riftbound -L riftbound`.

| Where | What |
|---|---|
| `shared/tests/` | gtest: topics, config, motion and dispenser protocols, step ramp + TMC2209, queue, MQTT round trip (localhost broker, skipped without), systemd and lifecycle (own exes: process-wide state) |
| `shared/tests/cases/*.json` | Cases both languages check (`cases.hpp` / plain `json.load`): topic matching, `BUDDY_*` parsing, `audio_ctx` |
| `services/<svc>/tests/` | gtest, `test_<unit>.cpp` → `buddy-<svc>-tests`, linked against `<svc>_core` (the service's logic without main/hardware) |
| `services/table/tests/` | fault-free tracker tests; property tests with each sim fault (fixed seeds) |
| `shared/tests/pty_peer.hpp` | `PtyPeer`: the far end of a pseudo-terminal (`openpty`), answers lines, `unplug()`; motion's `FakePico` and table's `FakeFirmware` answer with the shared protocol code like their firmware |
| `shared/tests/fake_http.hpp` | `FakeHttp`: canned responses per `"METHOD /path"` (URL prefix → path mapping per service, e.g. `fake_spotify.hpp`), records requests; temp dir for token/state files |
| `shared/python/tests/`, `tools/voice/tests/` | pytest, `test_<module>.py` |
| `services/screener/tests/` | pytest on sanitized real dumps; `fake_phone.py` replays them as a phone |
| `services/farmer/tests/` | pytest on synthetic frames (`synth.py`: marks as noise patches, digits in an OpenCV font); flows on `flowphone.FlowPhone` (named screens + edges `(screen, action) → next`, the action read off the gesture; new tests use it), older session tests on a scripted fake phone; real screenshots only on the host (`BUDDY_FARMER_DATA`, skipped without) |

- pytest runs on 6 workers (pytest-xdist, `addopts` in `pyproject.toml`; Dev: 6 of the VM's 8 cores): the farmer's
  flow tests match templates for real, 11:19 serial → 3:11. `-n 0` for a serial run (pdb, one test). The farmer's
  `tpl` (every mark's template, ~1.2 s) is session-scoped in `conftest.py`: built once per worker, never changed by a test.
  `synth.frame` gives the same arguments the same frame object, **read-only** (a test that paints on one takes
  `.copy()`), and `tpl`'s `match`/`find_all` remember each such frame's matches (`synth.memo`): replayed sessions look
  at one screen hundreds of times, ~55 matches a look. #141, 12-15: 14:21 → 0:46 on 6 workers (the Trader test
  230 s → 12 s). A test that looks hung is a slow one: `-o faulthandler_timeout=150` names it.
- `buddy_add_tests(<name> <files…> LIBS … [LABELS …])` (root CMakeLists): every TEST is its own ctest entry (and in
  CLion), with the ctest labels.
  `BUDDY_SOURCE_DIR` points at `software/` for data files. deploy.sh builds with `BUDDY_TESTS=OFF`.
- Test logic that broke before or is invisible on the hardware: parsing, matching, state machines, file formats,
  protocols. Not: `main.cpp` glue, ALSA/Paho/libpiper/whisper wrappers, model quality (`train.sh eval`).
- A fact both languages need gets one source (topics.json, whisper.json, a cases file), never two copies plus a test.
- VM: `uv sync --all-packages --extra cpu` (train test needs PyTorch); `BUDDY_TORCH=cpu deploy/train.sh --base tiny.en --max-steps 2 --no-pull --no-eval` smoke-tests training.

## Gotchas

- Third-party code (`third_party/`) gets no project warning flags; whisper is forced to `-O2` even in Debug.
- `/opt/onnxruntime` and `/opt/libpiper` are imported targets with hand-written paths (their CMake configs are broken); binaries keep the rpath.
- A new main loop without `notify_watchdog()` gets killed by systemd every 60 s.
- Two copies of one service (CLion + unit) share the client id and kick each other off the broker.
- uv workspace members are listed explicitly (uv needs a pyproject.toml in every glob match, C++ service dirs have none).
- pytest imports test files by basename (no `__init__.py`): a new `tests/test_<x>.py` must not reuse a name from
  another Python package's tests.
- `train.py` replaces `WhisperEncoder.forward` of the pinned transformers version: `test_train.py` fails if a bump changes the encoder.
- `const json`'s `operator[]` asserts on a missing key: spotify reads device fields with `field()`.
- `for (… : make_json()["items"])` loops over a destroyed temporary (e0bf506): name the object first. ASan in
  `deploy/test.sh` catches it.
- `third_party/`: cpp-httplib pinned (FetchContent, header only, its CMakeLists skipped): the VM's apt has 0.14, the Pi's 0.18.
- web: an open `/api/events` stream holds one httplib worker thread; `StateStore::close()` ends them on shutdown.
- hue `Target` points into `Home`'s maps: use it before the next `load()`.
- hue fixtures: `resources.json` hand-written (edge cases), `resources-dev.json` = Dev's bridge trimmed; `test_dev_home.cpp`
  runs every corpus light line against it. Hue app renamed → refresh it from `GET /clip/v2/resource`.
- PipeWire/WirePlumber (D20): a stream with a missing `target.object` plus `node.dont-fallback` or `node.dont-reconnect` is
  destroyed, and a loopback sink with it: `buddy_music.output` uses `node.autoconnect = false` + `pw-link` instead.
  Headless WirePlumber needs `monitor.bluez.seat-monitoring = disabled`, else no Bluetooth audio.
- Nests: no stored pairing key (`Paired: no` while disconnected) → list `devices Trusted`; they reset their volume right
  after connecting (set ours 3 s later); a full disconnect takes 2.5–3 s, `bluetoothctl disconnect <mac> <A2DP uuid>` 15 ms.
- bluetoothd (5.82): a failed connect can leave a Nest's a2dp-sink in "connecting"; every later Connect fails at once
  with `InProgress br-connection-busy` (no HCI traffic) until a Disconnect: speakers' `connect()` disconnects before its retry.
- Config defaults live in the config struct (`RouterConfig`, `PlayerConfig`); `main.cpp` reads env with the struct's
  value as fallback, never a second literal.
- game fixture `services/game/tests/data/cards.json`: every printing of the two decks' cards, text removed except a
  leading `[Action]`/`[Reaction]` (`Card::timing`). A deck change → regenerate it from a fresh `cards.json` (keep the
  printings whose `card_name()` is in a decklist, and that keyword).
- web streams every retained `buddy/+/state` to the browser: anything hidden from Dev (Buddy's hand) goes on another
  name (`buddy/table/debug`).
- pytest gets the project root from `deploy/test.sh`: `norecursedirs` keeps it out of `build*/` (FetchContent sources
  ship their own tests; two build dirs made pytest fail on a duplicate module).
- `BUDDY_STT_AUDIO_CTX=auto` breaks stock whisper models (hallucination loops); only models trained with `--ctx auto`.
