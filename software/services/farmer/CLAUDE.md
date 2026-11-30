# services/farmer – the farmer service (#101)

Plays Dev's Clash of Clans account (TH7) on the screener phone (Huawei P20 Lite, Android 9, adb on the Pi's USB).
Plan and steps: #101 (#102 spike, #103 this service, #104 farming, #105 upgrades, #106 rewards and gems).
**Public repo:** never the player name, tag or clan. Screenshots, templates and glyphs show them: only in
`~/buddy/data/farmer` on the Pi (and copies in the VM's scratch). The game's name is no secret.

`BUDDY_FARMER_MODE` (host `buddy.env`): `off` (default: state only, never touches the phone) | `idle` (sessions by
the day plan: open, collect, idle, log off) | `scout` (idle + dry scouting, #104: sittings of 6–16 searches every
3–12 min, ≤ `SCOUT_DAY` a day, not below `SCOUT_GOLD_MIN` gold; every offer in `searches`) | `farm` (idle + raids:
search until an offer clears the threshold, ≤ `RAID_DAY` a day; the farming army (10 Dragons + 3 Rage) checked once
a session at its first battle and fixed in My Army; results in `raids`).

## Modules (`buddy_farmer/`)

| File | What |
|---|---|
| `config.py` | `BUDDY_FARMER_*`, data paths, kill switch files (`stop`, `paused`, `hold` in the data dir), `guard()` |
| `touch.py` + `touch/` | Our helper on the phone (C++, static aarch64, built on the Pi, `~/buddy/share/farmer`, pushed to `/data/local/tmp` when its size differs): script lines → protocol A frames on the real touchscreen node; `s <token>` answers when a gesture is done; EOF lifts every finger. Python maps landscape px → raw (`Mapping`, rotation from `dumpsys input`: read with the game in front) |
| `stream.py` | scrcpy server (jar from `setup.sh farmer`, version from its file name) raw H.264 → PyAV → newest BGR frame in memory; `after(ts)` = first frame decoded after an input |
| `phone.py` | `Box` (full-size screen px; `crop`/`scaled` for any frame width), `Phone`: adb (`buddy_shared.android`), battery, focus, native dialogs (UI dump only when the focused window is a dialog), `frame()` (stream, else screencap), open/close the game |
| `human.py` | Tap points (2-D Gaussian in a safe box, never the same twice), hold/pressure, log-normal delays × drifting tempo, curved swipes, asymmetric pinch |
| `layout.py` | Every mark's box (and search area) and every number's box on the P20 Lite at full zoom-out |
| `templates.py` | Marks' pixels on the host (`templates/<mark>.png` + `index.json` frame width); colour TM_CCOEFF_NORMED, a match off by > 20 % brightness counts half (dimmed screens behind popups) |
| `screens.py` | `classify()` → `Kind` (dialog by title first, then `RULES` in order, else UNKNOWN); `TAPS` = the allowlist per screen; `target()` raises `Forbidden` for anything else |
| `digits.py` | Numbers: white blobs → grey cells → nearest learned glyph (`templates/glyphs/<char>_<n>.png`); too far or ambiguous → None |
| `session.py` | One session: open, wait for a known screen, pinch once per game start, collect bubbles, read the HUD twice, idle with an input every 70–220 s, popups/dialogs/another device/maintenance/update/unknown, battery and heat, log off. `scout` mode: `_sitting` (Battle → Find a Match → My Army's Attack! → per base: offer read twice, stored with the gold the search took (HUD before − after) and its seconds → Next … End). `farm`: the same sitting attacks the first offer ≥ the threshold (`_attack_threshold`, once a session, `MIN_OFFER` until enough is scouted), `_ensure_army` (bin → Okay → panel → card taps until it greys → close), `_attack` (Dragons, 3 Rage on the centre at +9–32 s, End Battle after a star once the loot stalls 30 s), `_results` (stars by brightness, loot won) → `raids`, Return Home |
| `deploy.py` | Drops (pure): the map's diamond at full zoom-out, the side facing the most buildings (non-grass share per triangle), jittered points just outside its middle quarter, the base centre for Rage; never near the HUD (Boost Army!) |
| `loot.py` | Target rule (pure): `Need` weights → an offer's value; `best_threshold` = the scouted value that maximises net loot per hour (search cost and time against raid time and win share) |
| `dayplan.py` | The day's plan (pure): night shifted, play time Beta over `DAY_H` capped by what fits, sessions/breaks/meals/away, the 2 h rule |
| `day.py` | Today's plan (stored, `plan-secret` seeds it) and every reason to wait between sessions; runs one session per step |
| `store.py` | SQLite `farmer.db`: sessions, actions, events, readings, searches, raids (schema 3) |
| `hub.py` | Holds on Telegram (fixed texts, Resume/Stop), notices, answers |
| `fixtures.py` | Checked real screenshots (`fixtures/expected.json`): the screen model's acceptance set |
| `main.py` | Service (worker thread runs `Day.step`, main thread MQTT + watchdog) and every `--cmd` |

## Commands (`deploy/run.sh farmer --cmd …`)

`phone`, `shot [name]`, `look [png…]`, `template <mark> [png]`, `glyphs <number> <text> [png]`, `fixtures`,
`fixture <name> <kind> [number=text…] [png]`, `plan [date]`, `open`, `tap <x> <y>`, `pinch`, `close`,
`session <minutes> [idle|scout|farm]`, `loot [days] [g e d]` (scouted offers: percentiles, gold and seconds per search,
the best threshold; raid length and win share ⚠️ assumed until raids are measured). Dev's commands work during a hold, not while stopped or paused.

A new screen: `shot` it (or take it from `data/farmer/unknown/`, where holds save it), measure the mark's box on
the frame (full-size px = half-frame px × 2), add it to `layout.MARKS` and a rule to `screens.RULES` (+ `TAPS`),
deploy, `--cmd template <mark> <png>`, then `fixture` it. New digits: `glyphs <number> <text> <png>`.

## Rules the code enforces

- Act only on a screen read the same twice; unknown → hold for Dev (frame saved), never a blind tap.
- Taps only via `screens.target()`; nothing in the shop, no gem button, never Boost Army or Surrender. Find a Match,
  Next (gold), the army edit and every drop are `FARM` actions: refused unless the session farms
  (`target(…, farm=True)`). A drop's point is checked against the HUD's buttons. Okay answers only "Remove troops /
  Spells", Yes only "Skip Chest opening"; any other question is cancelled, one during a raid holds.
- Kill switch: `stop` file / `cmd stop`, `paused` file / `cmd pause`, `systemctl stop`, unplug. `guard()` before
  every input. A hold leaves the phone as it is.
- Never while `buddy@screener` is active (same phone).
- Battery ≤ `BATTERY_MIN` or ≥ `TEMP_PAUSE_C` ends the session; the next waits for `BATTERY_RESUME` /
  `TEMP_RESUME_C`.

## Gotchas (measured)

- One tap on a gold or elixir bubble collects every bubble of that resource.
- The zoom persists across reloads; one pinch per game start anyway (#103).
- The Build button opens the same Buildings & Heroes list as the builders counter.
- Correlation is brightness-blind: without the dim check, the village behind an info popup matched at 0.96.
- `stat`/`sha256sum` on a missing phone file exit non-zero: the install checks run them with `; true`.
- A 22:00–06:00 night with meals and the 2 h rule holds ~11 h of play: `DAY_H`'s top (12, Dev) is rarely reached.
  The plan is an upper bound anyway: with full storages and every builder busy there's nothing to do (#104/#105).
- Find a Match opens My Army first (Attack! instead of Battle at the bottom right); the search starts there.
- A native dialog can sit inside the game's window (focus …/GameApp): an unknown frame gets a UI dump first.
- A reward chest opening ("Tap!") can follow a reload: Skip → "Skip Chest opening" → Yes keeps the reward.
- End Battle reads Surrender while troops are down and no star is in, End Battle again after one.
- Look-alike marks need margins: Okay vs Yes 0.86 on each other, a full (grey) Rage card 0.84: those take 0.92.
- The scout view starts the battle by itself after 30 s: a sitting reads the offer and taps within ~15 s.
- Clouds between two bases can pass between two reads (seen): a new base = our gold dropped by the search, or
  clouds seen, or other loot.
- Held on a scout view, the game starts the battle at 30 s (Battle ends in, Overall Damage): End Battle goes home.
- `loot_dark`'s box is a guess from the rows' 60 px step ⚠️: check it on the first base with dark elixir.
- The digits are ~9 × 11 px in the half-size stream: readable, but every new digit needs a glyph first (an unknown
  one reads as None, never a guess).
