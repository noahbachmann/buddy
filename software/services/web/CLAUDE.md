# services/web – web panel (D19)

HTTP ⇄ MQTT bridge plus a static page. No skill logic: the page sends the same commands brain does, the skills answer
with their retained state. User-facing behaviour and troubleshooting: `docs/01-voice.md` → 1.14.

## Server (C++, `web_core` + `main.cpp`)

| File | What |
|---|---|
| `main.cpp` | Config (`BUDDY_WEB_*`), MQTT subscribes `buddy/+/state` + `buddy/+/status` → `StateStore::set`, runs the server; on stop `store.close()` so open event streams return |
| `state.*` | `StateStore`: last payload per topic + version counter. Each change is encoded once into shared SSE frames: whole payload, or an RFC 6902 patch (`json::diff`) against the previous one when smaller. `wait(since)` gives a stream only what changed since it last looked |
| `access.*` | Host allowlist (IPs, `localhost`, `*.local`, `BUDDY_WEB_HOSTS`) against DNS rebinding; POSTs must be `application/json` and same-origin; `<svc>` must have a command topic in `topic::commands` (generated from `topics.json`, minus `"web": false`, e.g. motion) |
| `server.*` | cpp-httplib routes: `GET /api/state` (snapshot), `GET /api/events` (SSE, keepalive comments), `POST /api/cmd/<svc>` → publish `buddy/<svc>/cmd`, static files from `BUDDY_WEB_ROOT` (`~/buddy/share/web`, installed from `www/`) |

## Page (`www/`, vanilla JS, no build step, no tests)

`app.js` sections, top to bottom:

| Section | What |
|---|---|
| core | `state` (topic → payload), `el()` DOM builder, `keyed(container, [key, sig, make])`: rebuilds only children whose `sig` (JSON of their inputs) changed, `rebuild()` forgets that cache (snaps an optimistic switch back after a failed command) |
| talking to Buddy | `send(svc, cmd)` → POST, toast on error; `throttled()` for sliders (≤ 1 cmd per interval, always the last value); `hold()`/`held()`: a light slider's value wins over lagging hue states until reported (≤ 5 s); `applyPatch()`; `connect()`: EventSource, on a patch that doesn't fit it reconnects (new stream = full payloads) |
| widgets, lights | toggles/sliders (`interacting` > 0 blocks re-render while a finger holds a slider), light colour from `mirek`/`xy`, room cards, "All lights" bar, room layout (order/hidden) in `localStorage` key `buddy.lights.layout` |
| hue tab | `#hue`: scene editor and list (`scene_save` / `scene_delete`, `savingScene` toasts once the bridge reports it) |
| music | Spotify card from `buddy/spotify/state`, progress bar runs locally from `progress.at`; `watchSpotify()` POSTs `{"action":"watch"}` every 20 s while the dashboard is visible and had input (pointer, key, wheel, touch, tab shown) in the last 30 min (spotify only polls Spotify while watched; a forgotten tab got the app locked out by a 429) |
| system | `renderSystem()`: one card per host from every `buddy/system(-<name>)?/state` (sorted by label; no fixed list: new hosts just appear), `meter()` bars for CPU/RAM/disk, throttle badges, card dims when that host's status isn't online; after the hosts the phone's card (`phoneCard()`, the Phone tab's) while `buddy/phone/state` exists. No chip in `SERVICE_CHIPS` (host names aren't fixed) |
| phone | `#phone` (#122): `renderPhone()`: the phone card from `buddy/phone/state` (model, link, screen and the app in front by kind, battery/storage/RAM meters, Wi-Fi, uptime), who has the phone in the section head (`PHONE_SERVICES[].user`), then one card per entry of `PHONE_SERVICES` (fixed list like the chips; a new phone service = one entry). `farmerCard()` (#103): state flag, today's played/planned minutes, next session, the session's phase/screen/raids, the village (TH, % built, research, walls: `village` from the last export) and loot against the storages' caps (`reading`, kept between sessions). No buttons (`cmd` is `web: false`) |
| services | `SERVICE_CHIPS`: fixed list of chips, each green when all its member services are `online`; beside the name the first member state that isn't `idle`, or the chip's own `detail()` (messenger: link trouble, else "2 open"; game (members game + table): the running game's status, "your move", "thinking", "paused"). Under 640 px the chips fold behind a burger button (`#menu`, `.top.open`) that shows "N down" or a green dot; a tap outside the header or Escape closes it |
| riftbound | `#riftbound` (#53), see below |
| render | `render()` picks the page by `location.hash` (`PAGES`: dashboard / `#hue` / `#phone` / `#riftbound`; `page()`) |

`index.html` holds the static skeleton, including the forms: re-rendered inputs would lose typed text and focus.

## Riftbound page (`#riftbound`, 2.6)

Everything from `buddy/game/state` (public cards only, `services/game/CLAUDE.md` → Public state); commands to
`buddy/game/cmd`. Buddy's side on top, battlefields in the middle (units one compact line each), Dev's side below.
- A side (`rbSide`): runes, then base objects on the left (`rb-play`), legend over the champion (while in its zone)
  on the right (`rb-zones`). Tiles show `effects` per source ("Vault Breaker: Assault 2 · Ganking", `rbEffects`).
- ≥ 1024 px: `main` widens to 1180 px on this page (the tab bar stays at `--page-w`, the other pages' width) and the log section (`rb-log-sec`) becomes a sticky left column
  (CSS grid on `#page-riftbound`); narrower, it stays below. Log names from `l.cards` are links to the sheet
  (`rbLinked`).
- "↶ Undo my last step" beside Concede while the payload's `undo` is true (`undo {v}`, #97). The runes prompt names
  the runes it doesn't ask for (`prompt.known`).
- `rbPlace(g)`: each option goes on Dev's base (`base`: a "Base" button in the base row, like a battlefield's name;
  one option acts at once, more open the base sheet), else on a board object (`obj` shown on the board: a `!` badge,
  `rbMark`), else on a hand tile by `card` (every card Dev could hold, sorted by name: Buddy doesn't know Dev's
  hand), else the bar (pass, keep, done, optional costs). `rbAll`: every option as a list (fallback).
- Picking units to move (`direct`: Choose with purpose `move`): a tap on a unit with one option is the pick, no
  sheet; `decision.picked` units get the `picked` look.
- The card sheet (`<dialog id="rb-sheet">`, `rbOpen({id}|{code}|{pile, who})`): card text (`rbText`: `:rb_…:` →
  symbols), the object's state, its moves; rebuilt on updates only when its sig changes.
- `rbPrompt(g)`: Dev names cards that turned public; tap a candidate per copy, Confirm at `n`; runes as whole
  combinations (`rbCombos`, ≤ 6). Selection in `rbPick`, reset when the prompt changes.
- `rbSend(cmd)` adds the shown `v`; `rbPending` blocks the controls until the payload's `v` moves on. **Refusals:**
  game doesn't answer them on the bus; an accepted command always brings a new payload at once, so none within 4 s
  = refused → toast.
- Paused: Resume only when `pause.resumable`; Concede and the "Buddy speaks" switch (`voice {on}`, off by default)
  while a game runs; the new-game form (static, `index.html`, with the voice checkbox) only without a running game.
  `v` goes only on `act`/`reveal` (the host refuses unknown fields).

## Adding something

- **New service on the panel:** a chip in `SERVICE_CHIPS`; a card reads `state["buddy/<svc>/state"]` and sends with
  `send("<svc>", {...})`. The command topic must exist in `topics.json` (and not be `"web": false`).
- **Anything that moves (motion) needs a login first** (D19). Until then `"web": false` keeps it off.
- **New command field from the panel:** prefer ids (`id`) over spoken names; the skill must accept it.

## Gotchas

- Each open `/api/events` holds one httplib worker thread; `StateStore::close()` ends them on shutdown.
- A stream gets a patch only if it already has the version the patch applies to (else the whole payload); the page
  must apply frames in order and reconnect on any mismatch.
- Service status chips are a fixed list on purpose: stale retained statuses (removed services, test clients) never show.
- `mosquitto_pub -r` test payloads on `buddy/+/state` stay retained and show up on the panel: clear with `-r -n`.
