# Buddy – desk robot

A stationary desk robot on a Raspberry Pi 5. It started as a local voice assistant ("Hey Jarvis, play Spotify", "…
lights off in the bedroom"), and now plays Riftbound against you (Phase 2, software done). Next it handles its own
real cards: a hand/graveyard dispenser (3), a deck dispenser (4) and a "hand" that moves over the play mat and docks
onto them (5). Every part is a small C++ or Python service; they talk only over MQTT.

```
Jabra mic → [ears] wake word, speech-to-text → [brain] intent → [spotify] [hue] [motion] … → [voice] reply
                                     phone/PC browser ⇄ [web] panel ⇄ MQTT
                             any service → [messenger] ⇄ Dev's Telegram chat (notices, questions)
```

**Status and what's left:** `CLAUDE.md` → Progress and Open work.

## Where things are

| You want | Read |
|---|---|
| Status, open work, decisions, architecture | `CLAUDE.md` |
| What's planned, what's left per phase | GitHub issues (#93 hand dispenser, #94 deck dispenser, #95 playfield) |
| Rebuild the Pi, config, every Phase 1 feature, troubleshooting | `docs/01-voice.md` |
| Motion controller side project (Pico 2 + servos, motion service) | `docs/motion-controller/` |
| How the Riftbound software is built and why | `docs/02-riftbound/design.md` |
| Play Riftbound against Buddy with your real cards | Panel `http://buddy.local:8080/#riftbound` → New game (*You play* = your deck); name your champion and battlefield, then the page is the referee. Buddy's cards live on the sim table until Phase 3 |
| Train speech-to-text on your voice | `docs/voice-training.md` |
| Print a part: settings, design rules, tolerances, print log | `docs/3d-printing.md` |
| Parts in use | `buddy-hardware.md` |
| Code map: services, shared helpers, tests, gotchas | `software/CLAUDE.md` (web panel: `software/services/web/CLAUDE.md`) |

## Everyday commands

From the repo's `software/` folder on the PC (or the dev VM). `buddy` is the SSH alias for the Pi.

| Do | Command |
|---|---|
| Run all tests (C++ under ASan/UBSan, pytest, shellcheck) | `deploy/test.sh` (one suite: `deploy/test.sh -R Player`) |
| C++ tests on the Pi (what really counts) | `deploy/test.sh --pi` |
| With the Riftbound engine's tests (skipped by default; incl. the 1000-game gates and 100 session soak games, ~160 s) | `deploy/test.sh --riftbound`, `deploy/test.sh --pi --riftbound` |
| Deploy everything / some services | `deploy/deploy.sh` / `deploy/deploy.sh hue web` |
| Build and flash the Pico firmware | `deploy/deploy.sh --firmware` (every connected board), `--firmware=hand` (one board; a fresh one in BOOTSEL: name it alone) |
| Health: services, restarts, memory, temperature | `deploy/status.sh` (`-l`: plus recent log lines) |
| Follow one service's log | `deploy/logs.sh spotify` |
| Watch the MQTT bus | `ssh buddy "mosquitto_sub -v -t 'buddy/#'"` |
| Send a command by hand | `ssh buddy "mosquitto_pub -t buddy/hue/cmd -m '{\"action\":\"off\",\"device\":\"bedroom\"}'"` |
| Send yourself a notice / a question | `ssh buddy "mosquitto_pub -t buddy/messenger/cmd -m '{\"action\":\"notify\",\"text\":\"hello\"}'"` / `…'{\"action\":\"ask\",\"id\":\"t1\",\"text\":\"Tea or coffee?\",\"options\":[\"tea\",\"coffee\"]}'`, answer on `buddy/messenger/event` |
| Restart a service on the Pi | `ssh buddy systemctl --user restart buddy@hue` |
| Web panel | `http://buddy.local:8080` (Android: `http://192.168.1.72:8080`); the phone and its services: `…:8080/#phone`; Riftbound against Buddy: `…:8080/#riftbound` |
| Change config | `ssh buddy micro ~/buddy/config/buddy.env`, then restart the service. All keys: `deploy/config/buddy.env.example` |
| Record / train speech-to-text | `deploy/record.sh <label> [test\|new\|test-new]`, `deploy/train.sh [history]` (`docs/voice-training.md`) |
| Shut the Pi down (never just pull power) | `ssh buddy sudo poweroff` |

### A service on its own: `deploy/run.sh <service> …`

Runs `~/buddy/bin/buddy-<service>` on the Pi with `buddy.env` loaded. These modes skip MQTT and print instead, but
the hardware is real: lights switch, music plays, servos move.

| Service | Examples |
|---|---|
| brain | `--test "play some jazz" "lights off"`: what Buddy would do with a sentence |
| spotify | `--cmd devices`, `--cmd play "daft punk"`, `--cmd pause`, `--cmd duck` / `restore`, `--login` (new Spotify login) |
| hue | `--cmd list` (rooms, zones, scenes, lights), `--cmd off "" bedroom`, `--cmd scene relax "living room"`, `--pair` |
| voice | `--say "Hello"` (plays through `buddy_voice`: the Jabra, or the Nest that plays music), `--say "Hello" --wav /tmp/out.wav` |
| speakers | `--cmd list` (the Nests, connected?), `--cmd connect "bathroom speaker"`, `--cmd disconnect`, `--pair "Bathroom speaker"` (say "Hey Google, pair Bluetooth" to the Nest first). The running service disconnects a Nest without music: stop `buddy@speakers` to keep one connected |
| messenger | `--notify "hello"` (a push on your phone), `--ask "Tea or coffee?" tea coffee` (buttons; prints your answer. Stop `buddy@messenger` first: Telegram gives your messages to one listener only), `--pair` (bot token from @BotFather) |
| ears | `--transcribe a.wav b.wav`, `--wav a.wav` (whole pipeline on a file on the Pi) |
| motion | `--cmd move demo=30 --ms 400`, `--cmd gesture shake`, `--cmd relax`, `--raw "1 PING"`. Stop `buddy@motion` first: it owns the Pico's port |
| game | `--check` (every Riftbound deck, card by card), `--deck zed-vendetta --check`, `--code "OGN • 007a/298"` (what a printed code is), `--random --games 1000` (random-vs-random games on the rules engine, vanilla cards; `--rules` with every card's rules; a failing one writes `replay-<seed>.txt`), `--replay <file>` (play a replay action by action), `--match greedy random` (AI against AI), `--table-workload --games 1000` (Buddy's card moves as JSON lines for the table soak), `--sim` (play Buddy in the terminal with your real cards, Buddy's side on the sim table; `--faults stress` for scan errors), `--sim --games 1000 --faults stress` (the session soak, 2.6's gate: SimDev against Buddy, checks after every step). Card data: `ssh buddy bash ~/buddy/src/deploy/pi/setup.sh cards`. Live (`buddy@game`): a bot game `ssh buddy "mosquitto_pub -t buddy/game/cmd -m '{\"action\":\"new\",\"buddy\":\"vi\",\"dev\":\"greedy\"}'"` (`\"voice\":true`: Buddy speaks, off by default; `dev: human` = you: play on the panel's Riftbound page, `http://buddy.local:8080/#riftbound`, which also starts games), the board on `buddy/game/state`; each game's journal and replay in `~/buddy/data/riftbound/games` (`--replay <file>.txt`); a restart of `buddy@game` resumes the game |
| phone | `--once` (the phone's vitals as JSON: link, battery, screen, the app in front by kind, storage, RAM, Wi-Fi) |
| screener | `--cmd screen` (what the phone shows), `--cmd shadow` (judge the profile on screen) → `--cmd label <id> like\|skip`, `--cmd type <id>` / `send <id>` / `skip <id>` (carry out your label; likes stop before the day's free likes run out), `--cmd rows` (the dry loop's profiles you haven't labelled, with their screenshots), `--cmd report --since <id>` (agreement numbers). The loop: `BUDDY_SCREENER_BROWSE=dry\|live` in `buddy.env` + `deploy.sh screener`; it asks on Telegram when it needs you, Resume there. The chats: `BUDDY_SCREENER_CHAT=hold` (each message waits typed in the chat for your Resume) or `live`; names in `~/buddy/config/screener/chat-ignore` stay yours. Details: `software/services/screener/CLAUDE.md` |
| system | `--once` (one host-metrics snapshot as JSON: CPU, RAM, disk, temperature, fan, network, throttle flags) |
| table | `--cmd '{"action":"setup","legend":"L","champion":"C","deck":40,"runes":12}' '{"action":"deal","from":"deck","to":"hand","n":4}'` (commands on a fresh sim, prints events and the belief). Soak (2.5's gate, ~2.5 min): `ssh buddy '~/buddy/bin/buddy-game --table-workload --games 10000 --seed 0 --jobs 3 \| ~/buddy/bin/buddy-table --soak - --faults stress'`. Live: `mosquitto_pub -t buddy/table/cmd -m '{"action":"rescan_hand","seq":1}'`, events on `buddy/table/event`, the belief on `buddy/table/debug`. Hand dispenser on the bench (stop `buddy@table` first: it holds the port): `--hw status`, `--hw home`, `--hw feed 3`, `--hw take`, `--hw stack`, `--hw off`, `--hw raw hand "1 MOVE Y 400 2000 20000"` (calibration keys: `BUDDY_TABLE_HAND_*` in `buddy.env.example`) |

## Rules that protect the hardware

1. Never power servos from the Pi or the Pico: separate 5 V supply, shared ground.
2. `sudo poweroff` before pulling the Pi's power (microSD corruption).
3. Recordings of your voice never go into Git (the repo is public); neither do `buddy.env` or the token files.
