# services/farmer – the farmer service (#101)

Plays Dev's Clash of Clans account (TH9 since 2026-12-07) on the screener phone (Huawei P20 Lite, Android 9, adb
on the Pi's USB).
Plan and steps: #101 (#102 spike, #103 this service, #104 farming, #105 upgrades, #106 rewards, gems and books, #135 Ranked's weekly attacks).
**Public repo:** never the player name, tag or clan. Screenshots, templates and glyphs show them: only in
`~/buddy/data/farmer` on the Pi (and copies in the VM's scratch). The game's name is no secret.

**Looking like a person** (#136, Dev 12-10; detection is mostly server-side behaviour): a session ends once nothing
is left to do (no raid or scouting sitting to wait for: a 20 s – 4 min tail, then log off); rest days (drop-ins
only) and light days besides the normal ones (`DAY_H` 3–8); a drop-in session a few minutes after each upgrade's
finish (sometimes 10–40, now and then skipped); the game started from its launcher icon (a shell start names the
shell as referrer), left with Home, restarted only when a builder row's zoom must go.

`BUDDY_FARMER_MODE` (host `buddy.env`): `off` (default: state only, never touches the phone) | `idle` (sessions by
the day plan: open, collect, log off once done) | `scout` (idle + dry scouting, #104: sittings of 6–16 searches every
3–12 min, ≤ `SCOUT_DAY` a day, not below `SCOUT_GOLD_MIN` gold (30k: the busiest session searched for 26,400; the upgrade round never spends it in scout/farm:
`UpgradeConfig.gold_reserve`, 12-07: walls and new pieces took gold to 123k under the old 200k floor, no raid all
evening); every offer in `searches`) | `farm` (idle + raids:
search until an offer clears the threshold, ≤ `RAID_DAY` a day (200; Dev 12-08: 60 stopped the farming at 15:49, 20–90 s home between raids: troops train instantly); the farming army (Dragons filling the camps, Rages and a Poison
the spell space: `army.py`, #140; 12-15: 11 Dragons, 4 Rage, 1 Poison) checked once a session at its first battle by
My Army's counters and topped up there; results in `raids`; no raid without 300k of room by the
storages' caps, in gold-equivalents: dark weighs a full dark storage like a full gold one (`Need.of_caps`, TH8 × 75;
Dev 12-06: full gold and elixir still raid for dark); after 3 unreadable offers in a row no more searching that session: each Next costs gold).
`BUDDY_FARMER_UPGRADES=on` (any active mode): each session spends the loot by Dev's rules (#105, `upgrades.py`),
before the rewards (full storages take nothing); `BUDDY_FARMER_SELL_FULL=on`: a season resource that doesn't fit is
sold for gems (Dev 2026-12-03), off: left for later; the Town Hall only with Dev's yes: asked on Telegram per TH once
the village is done at its TH (`planner.th_waits`, Dev 2026-12-06: every building but traps and walls at its count
and top level, the heroes, the farming army's troops and spells at the lab built now, ≥ 90 % of the research time), `townhall.json`; a
yes given ahead (`BUDDY_FARMER_TH_YES`) waits for the same.

## Modules (`buddy_farmer/`)

| File | What |
|---|---|
| `config.py` | `BUDDY_FARMER_*`, data paths, kill switch files (`stop`, `paused`, `hold` in the data dir), `guard()` |
| `touch.py` + `touch/` | Our helper on the phone (C++, static aarch64, built on the Pi, `~/buddy/share/farmer`, pushed to `/data/local/tmp` when its size differs): script lines → protocol A frames on the real touchscreen node; `s <token>` answers when a gesture is done; EOF lifts every finger. Python maps landscape px → raw (`Mapping`, rotation from `dumpsys input`: read with the game in front; rotation 0, the launcher's portrait, swaps the screen's sides, #136) |
| `stream.py` | scrcpy server (jar from `setup.sh farmer`, version from its file name) raw H.264 → PyAV → newest BGR frame in memory; `after(ts)` = first frame decoded after an input |
| `phone.py` | `Box` (full-size screen px; `crop`/`scaled` for any frame width), `Phone`: adb (`buddy_shared.android`), battery, focus, native dialogs (UI dump only when the focused window is a dialog), `frame()` (stream, else screencap), open/close the game: `open_game(tap)` (#136) Home → the icon's place from `icon.json` tapped (the helper mapped to the launcher's portrait) → the game in front within 6 s, else the launcher's UI tree dumped once (`parse_icon`: the clickable node labelled `GAME_LABEL`) and tapped; no icon → `am start` (a `launch` event); `home()` for the log-off |
| `human.py` | Tap points (2-D Gaussian in a safe box, never the same twice), hold/pressure, log-normal delays × drifting tempo, curved swipes, asymmetric pinch |
| `layout.py` | Every mark's box (and search area) and every number's box on the P20 Lite at full zoom-out |
| `templates.py` | Marks' pixels on the host (`templates/<mark>.png` + `index.json` frame width); colour TM_CCOEFF_NORMED, a match off by more than the mark's `dim` (20 %) in brightness counts half (dimmed screens behind popups); a mark with `scales` is matched at each zoom, the `Hit` says which (`find_all`: 1× only) |
| `screens.py` | `classify()` → `Kind` (dialog by title first, then `RULES` in order, else UNKNOWN); `TAPS` = the allowlist per screen; `target()` raises `Forbidden` for anything else; `CLOSED_BY_X`: popups left only by their own X (marks → X), one line each |
| `digits.py` | Numbers: white blobs → grey cells → nearest learned glyph (`templates/glyphs/<char>_<n>.png`); too far or ambiguous → None. A `Reader` may fall back on another set for characters it lacks; numbers in their own font: `FONTS` + `reader_for` (the upgrade window's time: `glyphs-time/`, then the HUD's; Ranked's "0/6": `glyphs-ranked/`, pale yellow, text floor 140); `duration()` turns "12H", "1d", "15MM" into seconds (#117). `right=True` (the HUD's gold, elixir, dark, gems: they end at their icon, ~0.95 of the box): a read whose last digit ends before 0.85 lost its end → None (12-08: our 1.7M gold read "1" twice, no raid under the 30k floor; the session saves the first frame whose gold won't read, `-gold`) |
| `session.py` | (Screens met outside a flow: `screens.LEAVE` says how out, a guide's bubbles tapped through and its arrow followed, #137; `back()`, `free_builders()`, `lab_free()` (the HUD's lab counter), `reopen()` for the flows.) One session: open, wait for a known screen, pinch once per game start, collect bubbles (gold, elixir, the drills' dark: only while that storage has room, ≤ 6 taps a session each), read the HUD twice; nothing left (#136: no sitting due now or after its gap) → a tail (log-normal 20–240 s, no detours; an input restarts it) → `End(DONE)`; a sitting to come: idle with an input every 70–220 s; popups/dialogs/another device/maintenance/update/unknown, battery and heat, log off (Home, the game paused; closed only while `_dirty`: `reopen(lazy=True)` after an upgrade round marks a builder row's zoom, the next village step restarts the game only if work is due (`_work_due`: obstacles, a round, rewards but the cart, a sitting)). `scout` mode: `_sitting` (Battle → Find a Match → My Army's Attack! (missing: a `no_attack` event with its frame, the second time in a session a hold) → per base: offer read twice, stored with the gold the search took (HUD before − after; our gold is read again after a raid, a negative cost is stored as none) and its seconds → Next … End). `farm`: the same sitting attacks the first offer ≥ the threshold (`_attack_threshold`, once a session, `MIN_OFFER` until enough is scouted), `_ensure_army` (#140: My Army's counters `army_space`/`spell_space` ("200/220", "9/9", read twice) → `army.farming`; a part with room: binned first only if its cards aren't ours (bin → Okay), its panel → each card tapped until it greys → close; still room for a Dragon or a spell: a hold; counters unread: the cards decide, the attack plans TH8's 10/3/1; the spells' bin takes Rage and Poison both; then `_ensure_heroes`, #134: the hero count's red "!" → Select Hero → the first free hero (in colour, not ticked) ticked → popup closed; none free: the slot opens Select Equipment instead (12-09, King and Queen upgrading), closed, the raid goes without), `_attack` (every Dragon of `self.army`; any still in the bar after the sweep (red zone) dropped again one by one, a tile further out, ≤ 10 (`_drop_rest`; still there: a hold); the heroes in the bar (`slot_king`, `slot_queen`, `slot_prince`) behind them on their side, each one's ability 15–60 s after his own drop (Dev 12-10: the game fires it by itself too; ours only for a player's look, never at once): his card once he's down (`slot_<hero>_up`, the face's top: the card rises with a health bar and the ability's icon; the King's cut 12-10, the Queen's and Prince's ⚠️ unseen: cut on sight), else his plain card; the first Rage where they meet the base on their side, cast as they get there (+1–9 s by the distance), the second 9–12 s later, the third at +24–32 s, each further one 9–12 s after the last (#140), the Poison at +17–22 s (a second 8–12 s on), those further along the Dragons' path (`deploy.path_spells`, Dev 12-09: on the centre mostly wasted), End Battle after a star once the loot stalls 30 s; an event's "Pick a Reward!" after 3 stars: `_reward_pick`), `_results` (stars by brightness, loot won) → `raids`, Return Home. **Ranked** (#135, farm mode, once a session, before a raid sitting: `_ranked_visit`): Battle → Ranked's card: Join Tournament → signed up; "Signed up!" → nothing; the battle phase's Find a Match (`ranked_find`) → the week's count (`ranked_attacks` "0/6", read twice; unread: our `ranked` raids of the last 4 days against 6, its frame saved) → while short, 2.5–4.5 h after the last Ranked attack whatever the storages hold: Find a Match → My Army's Attack! (the army checked as for a raid) → "Confirm Attack"'s Attack! → the one base (`RANKED_SCOUT`: Surrender, no Next; its loot read as the offer) → `_attack(mode="ranked")` (no End Battle on a stall) → a raid with `mode` ranked; anything unknown after Find a Match holds; a look with nothing to do (a `ranked` event) isn't repeated for 6 h; without an attack the open menu goes on to a due raid sitting. An attack on us (`_defense`, at a game start): stars and the loot taken → a `defense` event + a notice on Telegram, Return Home; one still running (`_attacked`): watched untouched until its results |
| `army.py` | The farming army (pure, #140): `farming(troop cap, spell cap)` (Dragons = cap ÷ 20, Rages = (spells − 1) ÷ 2, the Poison the rest), `full()` (no Dragon or spell fits), `DEFAULT` (TH8's 10/3/1) |
| `gamedata.py`, `inventory.py`, `planner.py` | The game's CSVs (`<data>/gamedata/<version>/logic`, host only, from the phone: `gamefiles.py`) → counts, caps, prices per TH; the Data Export → pieces per level, running upgrades (`started()` marks one, `added()` a named new piece, `settle()` levels up what has ended, `busy()` against the HUD; `placed()` new walls, `fill()` a count set (no new-wall row left: the TH's cap), `set_end()` an end as the menu shows it, `diff()` the model against a fresh export (#143), `to_json`/`from_model` = `inventory.json`, `load()` the model else the export: the panel and `--cmd upgrades` read it too), `finishes()` (when each ends, #117), `caps()` (MaxStored* of the storages and the TH); Dev's builders' list (#112: Laboratory and Hero Hall (rule 1: the Hall before the heroes, the Laboratory's loot kept from research when a builder can start it now; Dev 12-07: research and hero steps go on while either is going up), new walls, new storages, new buildings, heroes, the army (`PRIORITY`, Dev 12-09: Army Camps, Spell Factory, Dark Spell Factory, Squad Barracks), storages, the rest (every building and trap of the village in no list too, `_unlisted`: 12-09 the Bomb Tower, Blacksmith and Skeleton Trap had never gone up); too dear or not there → the next; a hero comes with its Hero Hall level, each level also needs the Hall's, `Level.hall`), per free builder the first step it can pay, its loot reserved; the timing rule (`Timing`, #105: before the day's last session a step that would end after it starts is kept for it, loot reserved, `Plan.later`; at the last session the steps that end before morning go last; never an idle builder; rule 1 and research unmoved); `th_waits()` (what the next TH waits for; empty → `th_question`; `--cmd upgrades` prints it); `progress()` (#122, the panel: builder time done at this TH, research time, wall levels, in %); new pieces as steps (`who="new"`); walls from what the found steps leave (a step passed over reserves nothing: `waiting`, farmed for; walls past level 10 (`WALL_FREE_TOP`) wait for the TH's early work (`_walls_wait`, Dev 12-17, was every building at its top since 12-08): every building built and at least at the last TH's top, the Laboratory, the Hero Hall and the army buildings (`WALLS_AFTER`) at this TH's top: `Plan.walls_wait`, printed by `--cmd upgrades`; Dev 12-08: the research the free lab waits for keeps its loot from the walls and from ordinary builder steps (rule 1 and heroes go on), while the storages can hold it: 12-07 → 12-08 the lab sat idle waiting for Dragon 4's 3M elixir while walls spent it every round) (`skip`: items the game refused, `new:<name>` a new piece that didn't place) |
| `gamefiles.py` | The game's data straight from the phone (#144): the installed version (`dumpsys`) → its APKs' `assets/logic/*.csv` read in place (`PhoneFile`: `zipfile` over adb `exec-out dd bs=1M skip=k`, 0.1 s a block: the 726 MB asset pack never leaves the phone; 19.32.21: 95 CSVs, 10 MB read, 1.7 s), Supercell's `Sig:` + LZMA decoded (`decode`) → `gamedata/<version>/logic` once it parses as `GameData`; every other version's folder dropped |
| `upkeep.py` | Before each session (`Upkeep.run`, the service's `run_session`): `gamefiles.refresh` (a version check; a failure: a `gamedata` event, the old data stays), once a day the cleanup by `BUDDY_FARMER_KEEP_DAYS` (30): `unknown/` and `shots/` PNGs and `walks/<name>/` (by its newest file) older than that, the DB's `actions` and `battery` rows too, `events` and `readings` after 3× (`Store.prune`: then a WAL checkpoint, VACUUM after ≥ 10k rows); sessions, searches, raids, gems, templates, fixtures kept |
| `pace.py` | The game's pace (`pace.json`): its upgrade times ÷ the CSVs', per queue (`builder`, `lab`), learned from windows that can be no other level (never at a sale), the latest wins; the level check, the unread fallback and the timing rule (`Timing.pace`) scale the data by it |
| `village.py` | `Village` (built from the config): the session's village work in Dev's order: `clean()` (graves, obstacles: right after the zoom) and `spend()` (the upgrade round) |
| `upgrades.py` | The round's order only (Dev 12-02: obstacles, layout, walls, a new piece): inventory (the bot's model `inventory.json`, kept across sessions and settled to the running upgrades' ends; the Data Export only every ~3 days (Dev 12-18: an export per session looked like a tool), earlier only once the last is ≥ a day old and the model is off: the HUD's busy builders or lab differ from its running upgrades (not while one ends about now), the builder menu's running rows count otherwise, or a piece went down it can't name (an unnamed New row whose price names no single piece left to place); off within the day: a `model_off` event. #143: each export is compared with the model (`model_diff`: "held" or what differed); one that held stretches the next gap ×1.5 up to 7 d, a difference sets it back to 3 d. Once a session, while builders' upgrades run (`_check_rows`, before the inventory): the builder menu's running rows (`builder.running_rows`) against the model's, soonest first both: another count → the model off; an end off by more than the shown time's last unit, 10 min and 5 % → set to the shown one (`model_fix`); unread times: `model_rows` with the frame. New walls go in by the rows' lengths (`pieces.Bought.laid`), exact once the menu has no new-wall row (`fill` to the TH's cap); an unnamed New row's piece is named by its price and coin (`_priced`: one piece left to place costs that at level 1, or twice it at a sale; `new_named`)), the TH's layout when due, the Treasury when due (`treasury.py`), the timing from today's stored day plan (`timing()`), plan (the HUD's loot plus the Treasury's last reading, Dev 12-09; only the storages pay: walls take at most what they hold, a step they can't pay alone waits, `upgrade_wait`); a HUD that won't read ends the round: its event names the failed reads (`Session.misread`) and the two live frames (`unknown/…-hud1`, `-hud2`) → the lab's step first (`lab.start`, while the HUD's lab counter reads 1/1), walls from the excess first, while a builder is free (Dev 12-02: find the steps, walls, then start them; instant, but one must be free); then the plan's builder steps one at a time, planned again after each: a Laboratory/Hero Hall/TH step; new walls next (free and the layout needs them; their ✓ needs a free builder); then the rest of the list (`pieces.buy(name=)` for a new piece, `builder.start` for an upgrade; a new piece that didn't place → `new:<name>` skipped; `pieces.buy` returns `Bought`: placed, a row left, walls laid, an unnamed row's price), then the Treasury again once spending made room for it and the round from the plan again (`MAX_PASSES` 3: "upgrade walls, collect the Treasury, keep upgrading", Dev 12-09), then `session.reopen()`. Each round ends by writing `finishes.json` (`Inventory.finishes()`: the export's `timestamp` + `timer`, our own starts now + the data's time) for the day plan |
| `treasury.py` | The Treasury (#105): Clan Castle (`cc`, or `cc_empty` once the Treasury is emptied, anywhere on the playfield; not in the start view: the map panned up 400 px from open grass (`Session.pan`), panned back after; not even then: the frame saved for a cut) → bar's Treasury → the window's bars (`colours.bar_fill` × `GameData.treasury(th)`) → Collect → "Collect resources?" Okay. Collected whenever the storages take ≥ 5 % of the Treasury's cap in a resource (Dev 12-07: collect it and spend it; before it stayed safe from raids unless it paid a waiting step or was nearly full, and 12-07 held 1.86M gold while the farming stopped for gold), so the round spends it. Each visit's amounts in a `treasury` event; the next visit when they say something fits, else after 6 h; ≤ 3 a session (the round's start, then after spending made room), none after one that took nothing; `held()`: the last reading (≤ 24 h, × 0.97) the round plans with, unless the castle wasn't reached this session (`lost`) |
| `export.py` | Data Export: profile → Settings → More Settings → scroll → Copy → `phone.clipboard()`; timestamp must be now → `village.json` (0600); its event says why it was read (`no model`, `3.0 d old`, the model's drift) |
| `builder.py` | The builder menu: `in_village` (out of whatever is open, else the game reopened: a step never skips for where the round stands; `start`/`lab.start` STOP when even that fails), `open_row(find, only_new, lab)` (open, `set_filter`: New for new pieces, off for anything else, read off the toggles' yellow; `lab`: the Army Upgrades tab; scroll until `find` sees its row), `upgrade_rows`/`upgrade_row` (a name's rows without "New" under them: TH8 lists pieces to buy and to upgrade under one name), `start(step)` (`window_of_level`, #139: the menu lists a name's pieces one row per level, each with its price (`row_price`, `ROW_PRICE` from the name): a row whose price reads and is neither the step's nor its half is passed over unopened, the step's own price opened first; a price or a row tried once is never opened again (rows without a price: followed across the scroll by `menu_shift`, a strip of the column found again); opened, ≤ 6 windows, the window's time (`window_time`, read twice) must `fit` the step's level (the data's × the pace, at a sale also half of that; a step `alone`, every piece of the name at one level, takes its first window and teaches the pace); a time that doesn't read: the row is the step's only at its exact price without a sale (its time then the data's × the pace), else the next row, its frame saved for the glyphs → Confirm when the coin is the step's resource (looked for on the step's own window only: another level's goes on to the next row, 12-08; missing on its own: skipped, a `price` frame saved); "1M" (a 1 → 2 at TH9) reads as "1MM" (glyphs learned 12-08); TH warning → Continue); `window_seconds(step)` (the step's time: the window's own, unread → the data's × the pace, halved at a sale; `lab.start` uses it too, #117); the read time goes into the `upgrade`/`research` event |
| `lab.py` | Research (#105, Dev 12-02: the farming army's troops, then its spells, then the rest: `planner.FARM_TROOPS`, `FARM_SPELLS`; Dev 12-07: runs beside the Laboratory's upgrade, but the Laboratory's step is paid first when a builder can start it; levels capped by the lab built now): lab counter 1/1 → builder menu → Army Upgrades → the item's row (`row_name`: a spell's row reads "<name> Spell") → research window → Confirm when its coin is the step's resource → "Upgrading …" (RESEARCHING) closed by its X → counter 0/1 |
| `walls.py` | n walls of one level one up: that level's "Wall x N" row by its price (`builder.row_price`) (never the New one; a sale's halving decided over every wall row shown against the village's levels, unclear → skipped) → Upgrade More → +10/+1 → the Upgrade of the planned resource → Okay; a level's only wall (Upgrade More red): the bar's Upgrade of the resource → the upgrade window → Confirm by its coin |
| `pieces.py` | New pieces (only with a free builder: each one builds): green "New" rows (never the Builder's Hut's; a planned piece's by its green name `new_<name>` once cut, else the first whose price (`NEW_PRICE`, white digits) and coin (`NEW_COIN`) read and fit the loot the plan's other steps leave (`Upgrades._budget`; none → `new_skip` "no New row read within the loot", new pieces wait for the next round); not found → passed over) → ghost → dragged to grass if ✓ is grey → ✓; "All builders are busy!" → X, ghost cancelled, the rest later. New walls in rows (`rows`): the ghost to open grass first (⚠️ unseen live), ✓, then the selected wall's arrows (`colours.wall_arrows`) dragged outward, a wall per tile, again from the row's end |
| `colours.py` | `is_green(frame, box)` (green vs grey buttons), `is_yellow(frame, box)` (the menu filter's toggles that are on), `coin(frame, box)` (gold or elixir: the walls' two Upgrades), `struck(frame, box)` (a sale's red line through the window's old price, #117), `grass_spots(frame)` (open grass for a whole 3×3 footprint, 120 px, around the base), `green_tiles(frame, band)` (the season track's claimable tiles), `has_badge(frame, box)` (a red count badge: achievements), `wall_arrows(frame)` (a selected wall's arrows) |
| `obstacles.py` | A clean village (#108): every obstacle template's matches on the playfield (start view), one per obstacle; tap → bar with Remove → Remove → grass; a building's bar → spot skipped for the session (per view). While the Data Export counts more obstacles than the start view shows (`export_left`, less the removals since), the map panned to the top (+`PAN` 600 px), then the bottom (−600 twice) and back (`Session.pan_by`, shared with the Treasury); a bar there is closed on grass from the frame (`open_grass`: the fixed grass spot is the collectors in the top view). Every 10 min, all of them |
| `bases.py` | TH layouts (`bases.json`, TH7–17; from TH8 organized upgrade layouts, Dev 12-01: walls in blocks, buildings grouped, attacks don't matter): link → copy dialog → the inactive slot (2/3 alternating) → edit mode → tray buildings dragged to grass until the button reads Save → Save → Set as active; once per TH (`bases-state.json`) and again once pieces were placed after it (`new`/`wall_rows` events: the game drops them anywhere), first in the upgrade round |
| `deploy.py` | Drops (pure): the map's diamond at full zoom-out, the side facing the most buildings (non-grass share per triangle), jittered points just outside its middle quarter, each 2 tiles clear of anything but grass (the red zone; looked for past the diamond too, the grass's thin tile lines opened away; too few: the stretch widened to 0.2–0.8, then any point); `side_rage`: the first Rage 2 tiles past the base's edge on the line from the drops to the base centre (edge = two tile steps in a row whose box is ≥ half non-grass: a lone tree is one) and the Dragons' flight time to it (2 tiles/s ⚠️ not timed); `path_spells`: the later Rages and the Poison on the line from the first Rage to the base centre, 1–1.5 Rage radii (5 tiles) past it, never past the centre (Dev 12-09); never near the HUD (Boost Army!) |
| `loot.py` | Target rule (pure): `Need` weights (dark: `of_caps`) → an offer's value, each resource capped at the storages' room (`session._space()`: caps − HUD; the threshold is redone per raid sitting with it); `best_threshold` = the scouted value that maximises net loot per hour (search cost and time against raid time and win share) |
| `dayplan.py` | The day's plan (pure): the day's kind (`day_kind`, #136: rest ~15 % of weekdays, never two running: no sessions; light 25 %: `LIGHT_H` 1–3 h, breaks stretched over the day; else normal), night shifted, play time Beta over `DAY_H` capped by what fits, sessions/breaks/meals/away, the 2 h rule; `align` (#117, #136): a builder or the lab freed in a break gets a session 2–8 min after it (25 %: 10–40, 10 %: skipped; drawn per finish, so a restart doesn't jitter): the next session moved there if it starts ≤ 45 min later (length kept, `Session.moved`), else a **drop-in** (`Session.drop`, 6–25 min) put in before it or after the day's last, never into the night; ≥ a 10 min break, 20 after 2 h of play |
| `day.py` | Today's plan (stored, `plan-secret` seeds it) and every reason to wait between sessions; runs one session per step (a drop-in in mode idle: no raids); a `done` end cuts the plan's session to it (not started again); in a break it aligns to `finishes.json` and stores the changed plan |
| `rewards.py` | Free rewards (#106, #121), any active mode: the Trader (its bubble over the camp top left → Weekly Deals → the green FREE card, claimed in place) and the shop's free gift (the Shop button's "Free!" → the shop → Offers → strokes along the row (≤ `SHOP_STROKES`) until the Free Gift's FREE shows or the row stops moving → its FREE; the shop closed by its X once the card shows claimed, Dev 12-09: since 12-06 it stays open), each once a session while its sign shows, a day's pause after a visit that found nothing free; the Loot Cart (tap → bar → Collect; at the session's start and after every upgrade round), achievements (the Town Hall icon's red badge → profile → My Profile → Claim Reward → close, again until the badge is gone; once a session when none showed) and the season track's free row (every 6 h across sessions: green tiles by colour, `colours.green_tiles`, left to right, then strokes back to the start; chests via the session's chest steps, Storage Full closed and the tile left, its amount and resource kept in the event: an upgrade round sends the bot back only once the room holds one). Reward rooms (chests, the Hoggy Bank) are known by their background: tapped through. The **Hero Journey** (Dev 12-06): every 6 h, the Hero Hall → its bar's Hero Hall → Journey while its tab shows the red "!" → every green Claim! (`colours.green_buttons`), strokes back to the track's start; each node's time read off a full-size screencap first (`glyphs-journey/`, unread = last day): a resource that doesn't fit is left while > 1 day is left, sold on its last day (`SELL_FULL`); an upgrade round that made room sends the bot back |
| `books.py` | The books (#106, Dev 12-10: "use when it pays most"): once a session, at the round's start, a Book of Building / Heroes on the running upgrade of its kind with the most time left once that's ≥ `SHARE` (75 %) of the longest step left at this TH (the next TH counts; × the pace) and ≥ a day (`pick`, pure; at TH9 the TH, Squad Barracks, Dark Barracks). The builder menu's running rows (top, soonest end first, `builder.running_rows`: counted by the "Suggested upgrades" header under them against the model: a differing count uses nothing; #143: the clocks counted before found 0–1 of 3 rows, every book since 12-12 skipped) → the target's row by that order → the building's bar beside the menu (BUILDER_MENU + `bar_cancel`, a look: the zoomed bar's Info doesn't match) or the hero's window (RESEARCHING) → the blue Finish Now with the book (`book_bar`, `book_hero`) → "Finish now!" (`FINISH_ITEM`) → its blue button only on that book's picture (`finish_building`, `finish_hero`) → free builders one up. No book button: `book` "none: …", not looked for again for a day |
| `huts.py` | Builder's huts (#106): gems ≥ the next price (game data `WORKER_COST_*`) → `Hub.ask_hut` (Buy / Not now) → `huts.json`; on Buy: the hut row (`buy_hut`, `gems=True`) → ghost → ✓ → the HUD's total checked; screens after the row unseen ⚠️: anything else holds |
| `gems.py` | The gem ledger read back (pure): income by source, per day, the next hut's price and ETA (`--cmd gems`) |
| `store.py` | SQLite `farmer.db`: sessions, actions, events, readings, searches, raids (`mode` battle or ranked, #135), gems, battery (each check in a session: level, °C, charging; `--cmd day` sums it) (schema 6; a column on an existing table: `MIGRATE`, ALTER) |
| `hub.py` | Holds on Telegram (fixed texts, Resume/Stop; a picture only from the last 5 s and never another app's), notices, answers; the hut and Town Hall questions (`ask_hut`, `ask_th`; answers → `questions`, `noted`) |
| `questions.py` | Dev's yes on Telegram about one numbered thing, one JSON file each: the Builder's Hut (`huts.json`, #106) and the next Town Hall (`townhall.json`: asked when the planner's `th_question` comes, once `th_waits` is empty, a yes counts like `BUDDY_FARMER_TH_YES`). Not now waits a week, no answer 3 days |
| `fixtures.py` | Checked real screenshots (`fixtures/expected.json`): the screen model's acceptance set |
| `main.py` | Service (worker thread runs `Day.step`, main thread MQTT + watchdog) and every `--cmd`. `Shown`: what the state keeps between sessions for the panel (#122): the last HUD reading (the store's at start) and `village` (TH, `progress()`, caps) from `village.json`, worked out again when its mtime changes |

## Commands (`deploy/run.sh farmer --cmd …`)

`phone`, `shot [name]`, `look [png…]`, `template <mark> [png]`, `glyphs <number> <text> [png]`, `fixtures`,
`fixture <name> <kind> [number=text…] [png]`, `plan [date]` (the day's kind; a moved session: "(from HH:MM)", #117; a drop-in: "(drop-in)", #136), `day [date]` (that day's sessions against its plan:
ends, the bot's sessions outside the hours, every hold with its why and frame, Dev's `--cmd session` runs as `manual` (a `manual` event, never a fault); exit 1 unless clean), `open`, `tap <x> <y>`, `pinch`, `close`,
`swipe <x0> <y0> <x1> <y1>`, `session <minutes> [idle|scout|farm]`, `gems [days]` (the ledger: changes with their
source, gems a day, when the next Builder's Hut is paid), `upgrades [g e d free]` (the plan for the stored
`village.json`), `gamedata` (the installed version's CSVs from the phone, #144), `cleanup` (the daily cut now), `loot [days] [g e d]` (scouted offers: percentiles, gold and seconds per search,
the best threshold; raid length and win share ⚠️ assumed until raids are measured). Dev's commands work during a hold, not while stopped or paused.

A new screen: `shot` it (or take it from `data/farmer/unknown/`, where holds save it), measure the mark's box on
the frame (full-size px = half-frame px × 2), add it to `layout.MARKS` and a rule to `screens.RULES` (+ `TAPS`),
deploy, `--cmd template <mark> <png>`, then `fixture` it. New digits: `glyphs <number> <text> <png>`. A builder menu row
(`row_<name>`, `layout.ROW_NAMES`; Army Upgrades' rows: `layout.LAB_ROWS`): `--cmd template row_<name> <png> 1712 <y> <w> 36`, the name only (no " x 4").
A new piece's green name (`new_<name>`, same names): `--cmd template new_<name> <png> 1712 <y> <w> 28`, cut as each
first shows under the New filter (#112; until then that piece takes the first New row).

## Rules the code enforces

- Act only on a screen read the same twice; unknown → hold for Dev (frame saved), never a blind tap.
- Taps only via `screens.target()`; nothing in the shop but its Offers tab, strokes along its row and the Free
  Gift's FREE (only right under "Free Gift!", Dev 2026-12-04, #121); in the Trader only a FREE on a green card
  (`screens._free`); no gem button (but `buy_hut`, `gems=True`, after Dev's Buy on Telegram: `huts.py`), never Boost
  Army or Surrender. A season claim only inside the free row's band (right
  of the pass offer's CHF button, below the paid row); Storage Full's "Sell for gems" only with `BUDDY_FARMER_SELL_FULL=on` (Dev, 2026-12-03; never before), `gems=True`, from the season flow. Find a Match,
  Next (gold), the army edit and every drop are `FARM` actions: refused unless the session farms
  (`target(…, farm=True)`); a builder menu row and the upgrade window's Confirm are `SPEND` actions (`spend=True`,
  only `upgrades.py`). A drop's point is checked against the HUD's buttons. Okay answers only "Remove troops /
  Spells" (farm), "End Battle?" (`end_okay`, any session) and "Collect resources?" (`collect_okay`, the Treasury), Yes
  only "Skip Chest opening" (a fallback: chests are tapped open); any other question is cancelled, one during a raid holds.
- Confirm only when the upgrade window's coin is the step's resource; after it anything but the builder menu holds,
  but "You need more <resource>" (`NEED_MORE`, a gem offer for the missing loot: Dev 12-07, out, never buy): its X,
  a ghost under it cancelled (`builder.leave_short`), the step skipped (`upgrade_skip`/`new_skip`/`walls_skip` "short
  of …"); the same after a new piece's ✓, the walls' Upgrade and a research's Confirm. Never a tap on a remembered spot: Finish Now (gems) takes Upgrade's place.
- The bot places new pieces itself (Dev, 2026-11-30: no layout choices for Dev): where the game puts the ghost,
  later moved by the TH's layout (`bases.json`, #108). Never the Builder's Hut row (gems): refused in `target()`.
- An obstacle is removed only when its own bar shows Remove; a spot tap must be on the playfield, off the HUD.
- Kill switch: `stop` file / `cmd stop`, `paused` file / `cmd pause`, `systemctl stop`, unplug. `guard()` before
  every input. A hold leaves the game as it is and turns the screen off (12-08: on for 3 h in a morning hold). Every
  break and night starts with the screen off if the game is in front (`Day.tidy`, once each: a resumed hold, a restart
  mid-session or a walk left it on, 12-09; another app in front is Dev's, left alone).
- Never while `buddy@screener` is active (same phone).
- Battery ≤ `BATTERY_MIN` or ≥ `TEMP_PAUSE_C` ends the session; the next waits for `BATTERY_RESUME` /
  `TEMP_RESUME_C`. The floor is a safety net: on the Pi's USB (500 mA) the phone's smart charging holds ~80 %
  (`dumpsys battery` status 4 = *not charging* there, normal); no session has ended on it (#102).

## Gotchas (measured)

- One tap on a gold or elixir bubble collects every bubble of that resource.
- The zoom persists across reloads; one pinch per game start anyway (#103).
- Home, 20 s away and back (12-10): the view as it was, no reload: only a restart resets a builder row's zoom.
- The game's icon sits in the Huawei launcher's dock (content-desc "Clash of Clans", [36,1916][288,2060]).
- The Build button opens the same Buildings & Heroes list as the builders counter.
- Correlation is brightness-blind: without the dim check, the village behind an info popup matched at 0.96.
- `stat`/`sha256sum` on a missing phone file exit non-zero: the install checks run them with `; true`.
- A 22:00–06:00 night with meals and the 2 h rule holds ~11 h of play: `DAY_H`'s top (12, Dev) is rarely reached.
  The plan is an upper bound anyway: with full storages and every builder busy there's nothing to do (#104/#105).
- Find a Match opens My Army first (Attack! instead of Battle at the bottom right); the search starts there.
- A native dialog can sit inside the game's window (focus …/GameApp): an unknown frame gets a UI dump first.
- A reward chest opening ("Tap!") can follow a reload. Every chest is tapped open, never skipped (Dev 12-12: each tap
  swings a hammer that can raise the chest's rarity; Skip → "Skip Chest opening" → Yes kept the reward but gave that up).
- End Battle reads Surrender while troops are down and no star is in, End Battle again after one. Tapped while the
  battle runs, it asks "End Battle? … are you sure" (Okay / Cancel, 12-02: the first raid ended by a stall held on it).
- Look-alike marks need margins: Okay vs Yes 0.86 on each other, a full (grey) Rage card 0.84: those take 0.92.
- The scout view starts the battle by itself after 30 s: a sitting reads the offer and taps within ~15 s.
- Clouds between two bases can pass between two reads (seen): a new base = our gold dropped by the search, or
  clouds seen, or other loot.
- Next takes touches well left of its picture (drawn from x 1894 full px): 12-05 a drop at (1813, 695) searched on,
  the rest fell on the clouds (Defeat, 0 %, `hold: drops`); `deploy.HUD` keeps drops off (1700, 600) → the corner.
- The red zone (12-10 18:33): a building on the map's diamond edge (partly outside `DIAMOND`) sat on the drop line;
  5 of 10 Dragons went in, the rest raised "You cannot deploy troops on the red area!" and stayed in the bar ("x5").
  A selected card sits ~20 px higher (`slot_dragon` searched there too); a spent one greys out (no match).
  `slot_dragon` is the Dragon's head only: the count (x10 → x11) and the level badge (blue ↔ black) change; with
  them in the cut it fell to 0.77 and held two sessions at the scout view (12-15).
- A hero down (12-10): his card rises ~20 px while selected, a health bar on top, the ability's icon (the King's
  fist) over the portrait's lower half: the plain portrait scored 0.72, above its band, so no ability fired in the
  King's first 3 raids. Hero Hall 3's second slot held the Minion Prince (level 10), never dropped until his mark.
- Held on a scout view, the game starts the battle at 30 s (Battle ends in, Overall Damage): End Battle goes home.
- `loot_dark`'s box is a guess from the rows' 60 px step ⚠️: check it on the first base with dark elixir.
- Loot events (12-01: cupcakes, "Loot Available 2x") draw the offer's loot in **yellow** with the event's icon and
  "2x" after each number: `layout.COLOURED` boxes are read with `coloured=True` (min of red and green, blobs touching
  the box's top/bottom dropped, cut at the first wide gap, groups of three checked: snow through the band adds a
  "1", the icon swallows a last digit; either reads as None). 17 of 28 2x offers read both, 0 wrong.
- An event's **"Pick a Reward!"** (12-18, from the first 3-star raid of the day): over the battle's end, three cards
  of event currency (Clay, Rock, Wood, Rune), a red "Full!" ribbon top left on one at its cap ("You have: 1000/1000"),
  a thumb on the game's suggestion (that card grows; the cards' centres stay), a timer bar under the title. Unknown,
  it held twice as "a battle that never ended" (the 200 s limit). Now `REWARD_PICK` (ahead of the battle's limit
  and outside a raid): the first card without "Full!", all full → the middle one; still there after 3 taps → a hold.
  ⚠️ unseen: the screen after the tap (straight to the results?); the 08:06 raid before the first hold ended on the
  timer with no loot read, likely the same screen running out on its own.
- Storage Full's "150000x Elixir" reads with the HUD's digit glyphs plus an `x` (`read_amount`: the digits before
  it). Learning the whole "150000x" saved 10 new digit glyphs too and broke `scout.png`'s gold: learn only what's
  missing (the glyph files can be copied in by hand), then `--cmd fixtures`.
- The digits are ~9 × 11 px in the half-size stream: readable, but every new digit needs a glyph first (an unknown
  one reads as None, never a guess).
- A pinch from the game's start view changes nothing; from a builder row's zoomed-in view it ends further out than
  the start view. So the upgrade round reopens the game rather than pinching back.
- Obstacle removal: Remove turns into Cancel in place; no builder shown as busy (seconds); a bush gave +3 gems.
  The Gem Box (a crate under a green light beam, `obs_gembox`): Remove for 1000 elixir, +25 gems a reading later.
  Obstacles are tiny (~20 px in the stream): one template per look, cut from the pinched start view.
  TH8 (12-02, export 9 obstacles + 16 graves, 1 found): its tombstones are darker (`obs_grave2`; the old grave 0.75),
  the Gem Box's light differs (`obs_gembox2`; old 0.72), an event's obstacles (`obstacle_april25`, colourful, ×3,
  each a little different: `obs_event` at 0.7). One sat under the Shop button's HUD box: unreachable from the start
  view; the pine, square tree, a bush and the mushrooms didn't show at all ⚠️ (under the HUD too?).
  12-09 (TH9, export 8, none found for a week): the start view misses the village's top corner (a Square Tree 2 and
  a Square Bush: lime lumps, `obs_sqtree`, `obs_sqbush`, and a Pine Tree behind the Dragons) and its bottom (a Square
  Bush below the TH); 3 "2026 Clashmas Tree" (`obs_xmas`, this month's; the one under the shield's + lit otherwise:
  `obs_xmas2`) and a Pine Tree of a newer look (`obs_pine3`, "Tree", Remove 2000 elixir) stood in plain view
  without a template. A 600 px drag moves the map ~350 px (damped);
  the start view has no grass low enough for a full 600 px drag up: `pan_by(clip=True)` drags what it can (−420).
  Removed by the bot the same day: 7 in two sessions (+18 gems), the last tree once `obs_xmas2` came.
- A new wall: "Wall x 50 / New / FREE" row → ghost near the TH → ✓ (level 1, instant). The placed wall stays
  selected (its bar, BUILDING) with a pale green arrow per free direction (~20 × 14 px, ~25 × 19 frame px off it
  diagonally); dragging one out lays a wall per tile until the first obstacle (12-01: 6 in one drag; one by one
  took ~30 s each), and the row's end is selected with its own arrows ("Select Row" in the bar). The game's spot
  beside the TH is crowded: rows from there were 1–2 walls long. The ✓ needs a free builder all the same ("All
  builders are busy!" otherwise, 2026-12-01). The shop has no Defenses tab on 19.32 (Decorations, gems, Shields,
  skins, items, Offers): the builder menu is the only way.
  Traps (12-02, Spring Trap): the ghost comes at full zoom-out like a wall's; a ✓ pays and places it, and while
  more of that trap are to place the game puts the next one's ghost up at once (✗/✓ again, no village between).
  `pieces.buy` counts it as placed and cancels the next ghost unless its `limit` wants it; a ghost met outside the
  flow (after a hold) is left by ✗ (`LEAVE`), never ✓.
  The Hero Banner: Hero Hall → banner button → Place Hero Banner → ghost (red on the TH: drag it) → ✓.
- A copy link as an intent opens the Layout Editor's copy dialog (3 home slots) → Village Edit Mode; buildings the
  layout lacks or obstacles block go to the bottom tray. Decorations may stay there: the button reads "Finish later"
  while a building is left (grey when a held piece overlaps), "Save" once all are placed. After Save the editor
  has the slot selected: Set as active is green. TH7 (2026-11-30): the link predates the Hero Hall.
  Edit mode (12-02, walked): opens with the side panel out (Erase, Remove All, Move All, …) and keeps the last
  session's pan, so the start view's playfield doesn't hold. A tray card lands ~(+55, −40) px from the finger; a
  held (red) piece follows the finger 1:1 and must be grabbed on itself (beside it the drag pans the map). A 120 px
  grass window found gaps between grouped buildings (red every time); 200 px finds open grass only. TH8's link lacks
  the Hero Hall, the Blacksmith and the Dark Elixir Drill: they come from the tray.
- Opening a builder menu row zooms in and pans to the piece (before Confirm); the menu stays open after Confirm.
  A building's "New" row does the same: its ghost's ✗/✓ show 2.4× their full-zoom-out size (a wall's ghost
  doesn't zoom). Matched at 1× only, the ghost read as the village and no TH8 piece went down (12-01, `new_skip:
  the row opened village`): the place marks carry `scales=(1, 2.4)`, the pair check and the ghost's offsets scale.
  Ghost buttons at the screen's top edge read ~0.8 as bright (dim 0.3; under a popup 0.44).
- Tapping a builder menu row opens the upgrade window directly; Upgrade Locked instead when the next TH needs
  buildings first (TH8: the 50 walls and the Hero Banner).
- A sale halves prices and times (seen 2026-11-30: the price struck through): the planner reserves the data's price.
  The upgrade (and research) window then shows the old price struck through by a red line (`colours.struck`,
  `layout.SALE_STRIKE`) and its "Upgrade time" already halved; rows on sale carry a green tag top left in the
  builder menu. At a sale `builder.window_seconds` reads that time (`NUMBERS["window_time"]`, read twice) for the
  started piece's end in `finishes.json` (#117); unread → half the data's. Its font has its own glyphs
  (`templates/glyphs-time/`, the HUD's as fallback: the window's 5 reads as near the HUD's S as its 5): learn
  them with `--cmd glyphs window_time <text> <png>`; a wide M is two blobs, learned as "MM".
  A half price can be another level's full one (wall 4 → 5 at a sale = 3 → 4's 10,000, 12-01: the wrong level went
  up): a price alone never names a level.
- A hero upgrade takes a builder. The Hero Hall's first visit runs a tutorial (place the Hero Banner).
  A hero comes free with its Hero Hall level (the Queen with Hall 2, 12-03): until then her menu row is locked
  ("Upgrade Hero Hall to Level 2", a padlock). Each hero level needs a Hall level too (heroes.csv
  `RequiredHeroTavernLevel`): the planner checks it (`Level.hall`). A hero's row template is cut once it's unlocked.
- The building Info window shows "Upgrade time" and an Upgrade button too: UPGRADE needs the Confirm mark.
- The profile window has its own X (popup_close 0.53 on it) and may open on the tab it was left on.
- The clipboard (Android 9): `service call clipboard 3 s16 com.android.shell` (code 2 clears it!), a Parcel dump.
- A hold is released with `resume` (`buddy/farmer/cmd` `{"action": "resume"}` or Telegram's Resume): deleting the
  `hold` file alone leaves the service's state at hold.
- Reward chests open in the same kitchen: its pancakes mark the screen (Tap!/Skip come and go, one rolling pin
  lights per tap). The session taps until the chest is gone (never Skip, Dev 12-12).
- Walls: the builder menu has one "Wall x N" row per level (the price of one wall up; its icon's badge is the level
  it reaches; seen 12-01: x 125 → 8, x 50 → 5, x 5 → 2), not sorted by level: `walls.py` picks it by price. The row
  selects one wall of that level → Upgrade More → Remove, +10, +1 (one preselected; fewer than 10 left: +10's label
  red, only a few left: no +10 at all, 12-01 with 5 at level 2; so +1 = the rightmost "Add Wall") →
  Upgrade → "Upgrade Walls … for N Gold/Elixir" → Okay. Instant, no builder taken (one free needed). 50 walls 1→2
  for 25,000 gold at the sale. A level's **only** wall (12-02, walked; 1 of 225 left at level 7 all day): its row
  reads "Wall" (no "x 1"), "Upgrade More" is **red** (`wall_more_off`), the bar's Upgrades show one hammer
  (`wall_upgrade_one`, two on the multi bar's) and open the ordinary upgrade window (Confirm, the coin; a sale's
  price struck through); with 0 free builders Confirm gives "All builders are busy!". From level 4 an Upgrade per resource (gold left, elixir right), told apart by the
  coin's colour (`colours.coin`). The buttons' pictures show the selected wall's level: marks are their labels
  ("Upgrade More", "Add Wall": left +10, right +1). Beside the builder menu the bar is ~10 % smaller and, with more
  than three buttons, wraps into two rows (the Upgrades below, to y ~1030).
- The Loot Cart (left of the village) held a returning player's bonus (9M gold, 8M elixir, 80k dark, 2026-11-30):
  Collect takes what fits, the rest stays in the cart.
- The season window: the free row's claimable tiles are green (claimed grey with ✓, not reached light blue); "Claim!"
  as a template scored 0.4–0.7 over the tiles' art, the colour finds them all. An item claims in place; a chest
  opens in a room (torch, window: `room_tap`, `room_continue`), not the kitchen. That hall (walked 2026-12-12, a
  season chest): the chest on a pedestal with its rarity ("Common") and 4 hammers under it, "Tap!" and Skip; each
  tap swings a hammer (it darkens) and may raise the rarity (Common → Rare on the 4th), and while it swings Tap! and
  Skip are gone: the frame held as unknown after 20 s until `room_scene2` (the roped pillar on the right) came. After
  the 4th tap the chest opens: one item at a time ("Wall Ring" ×2) with Continue (`room_continue`), then the track. A resource that doesn't fit: Storage
  Full, "Sell the extra for 5 Gems?" (X: all or nothing, the tile stays; `BUDDY_FARMER_SELL_FULL=on`: Sell, Dev 12-03, only when the popup reads as a resource: gold/elixir/dark icon and ≥ 1,000, never an item ⚠️ the screen after it unseen). Unsold: an upgrade round
  that spent loot sends the bot back to the track (at most hourly) for what was left. "Choose your reward!": gold
  card left, elixir right, a red "Storage full!" over a card that doesn't fit. A stroke at the track's start changes ~3 % of the row (tile shine), a real
  one ~35 %. The window's first open in a season shows the Task Cards over it, with the girl's tutorial bubble ⚠️.
- Snacks (bottom right) activate by themselves at expiry.
- My Army (walked 2026-12-15, TH9): "200/220" over the troops (a red "!" while a Dragon's 20 would fit), "9/9" over
  the spells (4 Rage + 1 Poison: the game had filled Spell Factory 4's room itself; the attack cast 3 until #140).
  The count marks never told counts apart (`army_dragons10` 0.96 on x10, `army_rage3` 0.93 on x4): the counters
  decide (#140), the cards (`army_dragon`, …) only say whose they are. The troop panel gained a **Squads** column
  on its left: Elixir Troops 76 px right, the Dragon's card 80 (`train_label` 0.32 there, `train_dragon`'s old box
  on the Wizard): cut again 12-15. The spell panel is unchanged. Find a Match opens My Army without searching (the
  search starts at Attack!): a safe walk.
- The builder menu groups a name's pieces per level ("Gold Mine x 6"): one row per level, its next step's time and
  price on the right (white digits, the HUD's glyphs; red when the loot can't pay: no read). A stroke
  (`SCROLL_BUILDERS`, 440 px) moves the rows ~425 px (12-10's taps on one Wizard Tower: 763 → 333, 642 → 221).
- Magic Items (walked 2026-12-10: the backpack bottom right → Magic Items / Emotes): a red cushion per item held,
  grey at 0, the count under it ("1/1"); **an item claimed past its cap goes in over it** (Hammer of Building 2/1,
  pink glow): a season or Journey tile never waits for a full item, nothing is lost. Its tile has only Sell (never).
  Books are used on the running upgrade itself, not here (`books.py`); the Data Export lists no items.
- The builder menu's running upgrades (filter off) are its top rows: name on a green progress bar, the time left,
  a clock; sorted by time left, soonest first; research isn't among them.
  Counted by the "Suggested upgrades" header under them (`run_header`, 0.99–1.0 on 4 menus): rows from y 123, 70
  apart, the header 56 under the last (⚠️ 0–2, 4, 5 rows unseen). The clock scored 0.68–0.87 on running rows and
  0.63–0.66 on suggested ones: no count. The time left ("20H 43M", "1d 14H", "14M 40S": the last unit is the
  reading's resolution) in a small font of its own (`glyphs-run/`, learned 12-19 from 4 menus, 12 of 12 read; a new
  frame: `--cmd glyphs run_time#<row> <text> <png>`, a wide M is "MM"). A building's row selects it with the menu
  still open (reads as the menu): its bar has Info, **Cancel** (stops the upgrade), the gems' green Finish Now and
  the book's blue Finish Now ("1" badge) plus Boost Builders (a potion). A hero's row opens "Upgrading <hero> to
  Level N" (Time Left where research has it: RESEARCHING), its blue "Finish Now Book of Heroes" beside the gems'
  green one. Either blue one asks "Finish now! Do you want to finish the upgrade of <name> [with Book of
  Building]?" with one blue "1 📕" button and an X. ⚠️ the screen after that button unseen (the walk closed it).
- Maintenance comes in-game too (12-08 08:04): the season's news under a yellow-black "MAINTENANCE BREAK" banner
  (`maint_banner`, top centre), no native dialog: it held as unknown until the mark came.
- The Trader (walked 2026-12-04): a camp top left of the village, a speech bubble over it while a deal is new (gone
  after the claim; the bubble's icon may change with the deal ⚠️). Weekly Deals: cards for gems (left tab) or raid
  medals, the week's turn-over top left ("3d 23h"); that week's free card (Glowy Ore ×10) was green, top left, its
  price FREE. Tapped, it turns beige under "Sold Out!" in place with FREE still printed: a FREE alone is no claim.
- The shop's free gift (walked 2026-12-04): the Shop button reads "Free!" (seen for days in the frames: the bot never
  took it). The shop opens on any tab (on Cosmetics with the button's red skins badge); its tabs: builder items,
  gems, shields, cosmetics, events, Offers. Offers starts at the Welcome Back Bundle; a white crossed-axes button at
  the right edge jumps to the row's end, where "Free Gift!" (115,000 elixir, green) is 2nd from the right. Its FREE
  closed the shop at once on 12-04 ("Special Offer received!" over the village); since 12-06 the shop stays open
  with the card claimed and is closed by hand (`claim unseen (shop)` until 12-09). The loot overfills a full storage. Every
  other card costs gems or CHF. The tab row is centred: 12-14 a 7th tab (keys and hammer) on its left moved every
  tab 80 px right and the shop read unknown (a hold): `shop_tab`/`shop_tab2` are looked for along the whole row, the
  Offers tap follows whichever matched (`target`'s `offers`).
  12-17 (walked): the Shop button read "Free!" (gold and a gem, a red 1) with no Free Gift anywhere: the Offers row
  ends at the Builder Base Builder, nothing free under Gems or Cosmetics. The sign alone is no gift: "none free" is right.
  **Wrong** (12-19, Dev: "a green card, not the purple elixir one"): the Free Gift (5 gems, green, "FREE", 22 h left)
  sat **mid-row**, after Instant Development and Hero Mixer, before the hero skins; the crossed axes jump past it (they
  sit on several cards: a section's next, not the end), so every "none free" since 12-08 had missed it. The flow
  now strokes along the row from its start (the shop reopens there) and looks at each view: a stroke changes 41–61 %
  of the cards' pixels, the same view 0 % (`_same` on `SHOP_CARDS`, the row's end); the axes are no longer tapped.
- The Treasury (walked 2026-12-03): the Clan Castle's bar (Info, Upgrade, a Hammer item's Upgrade, Slices, Clan,
  Treasury, Guard) → window: a bar per resource ("Gold: 847 629/2 000 000", the text over the bar: its bottom rows
  are clear) and Collect → "Collect resources? … transfer all resources" (Cancel / Okay) → back on the bar. Collect
  moves what fits and leaves the rest (gold 1,940,000 → 847,629 with 1,092,371 of room); nothing is lost. Its cap is
  townhall_levels' `TreasuryWar*` (TH8 2M / 2M / 10k), not the empty `Treasury*`. A castle level or a clan's badge on it
  needs a new `cc` cut (`no Clan Castle in view` in the events).
  The castle's roof shows the Treasury's state: a badge while it holds loot (`cc`), a bare brown roof once
  collected (`cc_empty`; `cc` scored 0.70 on it: 3 visits missed the castle 12-03 23:28 → 12-04, each scored the other
  look 0.69–0.70). TH9 (12-07): the castle at level 5 is another look (`cc` cut again, 1.00 / 0.43 elsewhere), and
  TH9's layout put it with the TH below the bottom HUD, out of the start view: the visit pans for it. `cc_empty`
  is still TH8's castle. 12-07 20:06 the TH9 cut fell to 0.70 after the layout moved the pieces around the castle:
  `cc` is now the walls and the clan name only (no roof, no ground), so it holds with the Treasury emptied too ⚠️ unseen.
  That cut scored 0.73 with the castle in plain view from 12-07 20:06 on (every visit "no Clan Castle in view" until
  12-09): `cc` is now the badge's yellow V and the clan name only (0.82–0.84 with the Treasury's badge or a Request
  bubble over it, ≤ 0.44 elsewhere; threshold 0.72). It failed again from 12-09 13:25: the clan's badge and name
  change, so **Dev left the clan 2026-12-10** (the castle's bar keeps its Treasury without one; Clan, Sleep beside
  it). `cc` is now the bare level-4 castle's roof and upper walls (1.00, 0.78 with the old badge, ≤ 0.75 elsewhere;
  threshold 0.82). Joining a clan again puts a badge on it: a new cut. Its look with the Treasury emptied: ⚠️ unseen.
  That cut missed 7 of 9 visits to 12-15 (0.71–0.80, castle in plain view): **the village's zoom differs per visit
  by up to 7.5 %** (the pinch), and a few-dozen-px cut falls fast off its scale. 12-15: `cc` is the crenellated ring
  and walls without the tip (where a badge hangs), cut from a mid-zoom frame and matched at 0.95–1.05 (`scales`):
  ≥ 0.84 on all 8 missed frames, ≤ 0.72 on other village frames; threshold 0.80. An enemy castle in the scout view
  scores 0.80–0.83: harmless, `cc` is only looked for on the village.
  The window and "Collect resources?" **dim the HUD**: its digits don't read there (12-19: every collect since
  12-03 logged "no gain read" and ended the session's visits). The gain is the HUD on the castle's bar before the
  window against the bar after Okay; HUD unread → what left the Treasury's bars (≥ 5 % of its cap, `drop`).
- Collectors' bubbles stay up while their storage is full (12-03: pink ones over every collector at 4.7M elixir; the
  elixir template scored 0.65 on them). The drills' dark ones need their own template (`bubble_dark`).
- Raided (2026-12-02 21:24): a game start while the village is under attack shows the attack live, then its
  results: Defender (us) and Attacker, "Loot gained:" (what the attacker took), three small stars in a row, Return
  Home bottom left (not the raid results' centre). 12-03 13:08 the session opened into the attack itself (3 stars
  already in, still running): the same view without Return Home, "is attacking your Village!" over the girl on the
  right (`attack_banner` → ATTACKED). It held as unknown after 90 s; now the session taps nothing and looks every 5 s
  until the results come (`_attacked`, ≤ 6 min, else a hold), then reads them as before.
- Achievements (2026-12-02): the profile's leftmost tab, **My Profile** (Home Village list). A red count on the
  Town Hall icon (and the tab) = claimable ones; opening the window or tapping the tab scrolls the list to the first
  claimable one. Claim Reward pays in place (gems + XP: "Achievement completed! You received 20 Gems.") and the
  count drops; the list doesn't move on to the next by itself, so the window is closed and opened again.
- The Hero Hall's heroes brought a small tutorial onto My Army (12-02 → 12-04): an arrow at the hero slot (0/1 "!"),
  the guide girl over Attack!, cleared by tapping the screen until it ends (Dev did it by hand 12-04). The sittings
  had closed My Army quietly for two days (0 searches): now `no_attack` events, then a hold.
- The Hero Hall's Journey (walked 2026-12-06): Hero Hall (beside the Dragons' camp; a white "!" bubble over it
  while news waits) → bar → Hero Hall button (its own "!") → Heroes / Journey tabs; the open tab is a lighter brown
  (R ~120 vs ~83); the hall opens on either tab (12-14: Heroes, after days on Journey), and the Journey label on
  the closed tab's dark stripe needs its own cut (`hh_journey2`: `hh_journey` scored 0.42 there). Journey's "!" stayed after all five claims: it is no sign of a claim, only a reason to look.
  Claim! is a lighter green than the season's (hue 38–48, saturation from 72), 254 × 80 px, each node's time under it
  ("5d 15h", "20h 20m": the oldest node had 20 h left, 3,000 dark) ~7 px high in the stream: read off a screencap.
  Claims go in place; equipment shows "<name> Unlocked!" over the dimmed track ~2 s. The view opens at the levels
  reached, strokes to the right reach level 2; past Hero Hall 2's levels (25) the track is locked. Supercell: magic
  items over their cap go to temporary storage (an item claim never blocks).
- My Army's heroes (walked 2026-12-09, Hero Hall 2): one hero slot, three locked. An upgrading hero stays in his
  slot, greyed, the count reads "0/1" with a red "!", and the battle bar has no hero (the King upgraded 12-09: no
  hero in any raid; the Queen was never put in). The slot opens **Select Hero** (equipment on top, then King, Queen,
  Prince, Warden, a tick box under each; grey = upgrading or locked): ticking a free one swaps him in (1/1, no "!"),
  any tap outside the popup closes it. With one slot a free hero stays in until he upgrades: the heroes take turns.
  The bar: Dragons, the hero, Rage, Poison (the hero's card the same size as a troop's).
  Hero Hall 3 (12-09 15:01): two slots ("1/2 !"), the first hero's card narrower, so Select Hero hangs 114 px further
  left; at its cut place the title missed it (a hold, the second at this spot that day). Both titles are looked for
  along the header (`PICK_TITLE_ROW`), the portraits and ticks follow the title (`screens.pick_dx`). With a slot
  empty the game opens Select Hero even with every hero grey (King and Queen upgrading): closed, raid without.
- Ranked Battle (#135, walked 2026-12-09 at TH9): the Battle menu's right card. "Tap to unlock!" ran a tutorial
  (tapped through) to **Layout and Reinforcements**: the Ranked defense layout (set to the card "Active layout": the
  home village's) and 25 free defending CC slots (a Dragon + a Hog Rider). Join Tournament → "Join a Tournament"
  (every 7 d, groups ≤ 100, attacks and defenses limited, top promoted) with Stay signed up (ticked) → the card
  reads "Signed up! Preparing Tournament… Starting soon". League 3
  (skull badge). Phases: sign-up, battle (a set number of attacks by league, we're attacked by the group, the loot
  raided is kept), results (trophies → Ranked Medals for the Prestige Shop; a 4-week break keeps the rank). The card's
  two buttons: leaderboard (Leaderboard, Battle Log, League History; empty before the first tournament) and the
  defense setup. Find a Match and `battle_find` unchanged (fixture `battle-menu-ranked`).
  12-14 (walked): the first tournament (battle phase Fri 12-11 ~06:00 → Mon 12-14) had ended unplayed: League
  History "Skeleton League 3, placed #75, attacks 0/6, defenses 3/6, 79 trophies" (Battle Log: 3 Auto Defenses at
  +13 each, defenses +79, every attack row "No attack performed"; the top 30 all at 6/6). The card read **Join
  Tournament** again ("Sign-up ends in 3d 9h") with Stay signed up still ticked (greyed): it didn't carry over, so
  the sign-up is the bot's: the first raid sitting of a session taps the card's Join (`ranked_join`) → "Join a
  Tournament" (`RANKED_JOIN`, its own X `join_close`: `popup_close` 0.57) → its Join (`join_go`) → "Signed up!"
  (`ranked_signed`), a `ranked` event. A card with none of its known buttons: its frame saved (`unknown/…-ranked`,
  event `card unseen`), nothing tapped.
  12-18 (the bot's frame, 08:02): the battle phase's card: an orange **Find a Match** (`ranked_find`) over a sword
  and the week's count ("0/6", pale yellow on orange: `glyphs-ranked/`, blue channel ~155, so a text floor of 140;
  the HUD's '/' was 0.20 off), "Time Left: 2d 21h" under it; Rank 65.
  Walked 12-18 23:28–23:38 (Dev's ask, unit stopped; frames in `walks/ranked-1218/`): Find a Match → **My Army**
  as Battle's ("Ranked Battle" over the heroes) → Attack! → **"Confirm Attack"** ("Proceeding will use one of your
  remaining attacks", Cancel / Attack!: `RANKED_CONFIRM`, `rconfirm_title` + `rconfirm_attack`; met outside the
  flow: Cancel) → the base: "Battle starts in: 30s", Available Loot where the scout view has it (385,000 /
  385,000 / 2,700 read), **Surrender** (red) in End Battle's place, no Next (`RANKED_SCOUT` = `battle_surrender`
  without Overall Damage) → at 30 s the battle (`BATTLE`: damage + Surrender) → the usual results (Return Home).
  The first try missed the base view (End Battle 0.73) and attacked once the battle started: 3 stars, 149 s.
  ⚠️ unseen: the card at 6/6.
- The Tutorial Hub (the girl in the bottom bar, returning player) is never opened by the bot.
- The game's guides (#137, walked 2026-12-10: the Blacksmith's Craft Event, back on every reload until done; the bot
  had held on it since 09:35): a character beside a white speech bubble with gold corners (left over the village,
  right over a window; its height grows with the text, its width ~500 stays): a tap inside goes on. Mid-way the
  camera pans to the piece with an orange down arrow over it (the HUD stays: reads as the village); the piece under
  the tip opens the next part (the Craft Event window, three more bubbles), then an explainer with Continue, then the
  window by its X. `TUTORIAL` (first in the rules, over windows and the village: the
  bubble's two top ornaments as a pair `TUTORIAL_DX` apart, `tut_bubble` + `_r`, a picture bubble's `tut_card` + `_r`:
  one corner alone scored 0.85 on the village, 0.90 on the Craft Event's cards, a pair ≤ 0.63; `tut_continue` after
  the rewards' Continues; a bubble fading in reads unknown for a second) is tapped through in `LEAVE` (`max_tutorial` 40 in a row → hold); the arrow (`tut_arrow`, on the
  playfield) is followed only ≤ `tutorial_point_s` (2 min) after a bubble and never into the HUD (`target`'s
  `point`). A `tutorial` event per guide and per arrow, each with its frame in `unknown/`.
- TH8 (2026-12-01) brought new popups in a row: "Town Hall Upgraded!" (4-day boosts), "You've been placed in a
  League!", and with pieces still building "All builders are busy!" (finish one for 30 gems) after a new piece's ✓.
  Pieces under construction take builders; the Data Export doesn't show it, the HUD's `x/4` does.
- The season's end (1st of the month, 09:00 CET) pays the **Hoggy Bank** (its stored loot, 2M gold seen) in the
  reward room: no Tap!, a few taps on it, then "Hoggy Bank Rewards" → Continue. Then the new season's Gold Pass ad
  (CHF button: only its X). The Hoggy Bank's room has a stained-glass shield between two torches (`room_scene`); the
  season chests' hall another background (`room_scene2`).
- Storages can be overfilled by rewards (6.23M gold at TH8's 4.25M cap, 12-01; Dev: overfilled): the HUD then
  reads above `caps()`, room is 0 either way. `caps()` checked against the HUD's bars (they fill from the right):
  12-02 gold full at 4.75M, elixir 2.95M at ~67 % → ~4.4M; data 4,501,500 (TH8 1M + 2 × Gold Storage 11 + a
  level-1 one). Caps change with the TH and storage levels: the round's export is
  read again once a running upgrade's timer passed (at least hourly), so they follow.
- At TH8 the builder menu lists a new piece ("New") and the ones to upgrade under the same name (Hidden Tesla,
  Wizard Tower, Archer Tower, Mortar). Two pieces of one name at different levels are two rows, not sorted by level (12-03: the
  first Wizard Tower row was the level-4 one, the plan's 1 → 2 went to 4 → 5, Hidden Tesla the same): `builder.start`
  checks the window's time against the step (`fits`) and goes on down the menu: 12-03 the level-1
  Wizard Tower and Hidden Tesla rows sat views below the older ones. An unread time never starts anything (17:02:
  Archer Tower → 2 unread, the level-8 one went up). 12-03's sale windows ran 0.375–0.48 of the data's time, not
  exactly half (export timers vs our starts): the window's read time is the end, half only when unread. Row templates (`row_<name>`) are cut per name as the rows first show:
  missing → `upgrade_skip … no row template` in the events, and the item waits. A new piece's name is **green**
  (white templates score ~0.81 on it): the new walls have their own `row_wall_new`. The menu needs up to ~10
  strokes at TH8 (`builder.SCROLLS` 12).
- The game's times can run off the CSVs on the same app version (12-07, 19.32.4: every window since 12-03 at half the
  data's time, prices full, no sale sign; a server-side content patch): the window's time is the truth (`pace.py`).
  Laboratory → 7 read 12 h against the data's 24 h and was skipped as another level's until the pace came in.
- An unnamed "New" row is any piece, not the planned one (12-07, TH9: a 300-elixir Gold Storage planned, the first
  row was the Dark Elixir Drill at 180,000 elixir with 179,424 in store; its ✓ brought "You need more Elixir / Buy
  the missing 576 Elixir?" for 3 gems: a hold; now `NEED_MORE`, left by its X). A row's price the loot can't pay is drawn **red** (no white blobs:
  reads None), so only rows that read are taken. "100 000" (Wizard Tower, TH8 shot) doesn't read yet: its glyphs
  in the menu font are missing ⚠️, so such a row waits.
- Laboratory 6 needs TH8 (400k elixir, 16 h; half at a sale). A Laboratory that can't start no longer holds new
  pieces back (Dev 12-02, #112: the list goes on).
- The builder menu's filter (its top-left button, 2026-12-02): toggles for resource, type (Army, Defense, Hero,
  Resource, New, Permanent) and sorting; on = yellow, and the button turns yellow while any is on. It **stays set**
  after the menu closes, so every opening sets it (`builder.set_filter`). New lists every piece to buy at the top
  (TH8's buys otherwise sat up to ~10 strokes down). The popup closes by the button again.
- The research (2026-12-02): the HUD's second counter (right of the builders') is the lab, 1/1 free, 0/1 busy. The
  builders counter opens the builder menu; its bottom tabs are builders, **Army Upgrades** (the lab), Blacksmith.
  Army Upgrades lists the running research on top (further left), "Suggested upgrades" (the army's spells: Poison,
  Rage), then the rest; a row opens the research window even while the lab is busy. The window's left Confirm
  spends a Hammer item (never), the green right one the resource; after it the window stays as "Upgrading …" with
  Finish Now (gems) in Confirm's place: only its X. Tapping the Laboratory building instead gives a bar (Info,
  Boost: a potion item, Upgrade, Research) and a card grid (troops, spells, dark spells, dark troops, sieges, super
  troops) scrolled sideways: not used. Lab 6 at TH8: Dragon 3 (its cap at TH8), Rage 5, Poison 2. A level's
  `LaboratoryLevel` is the lab it needs: research is capped by the lab built now, not the TH's top lab (12-07, TH9 at
  lab 6: Poison 2 and Dragon 3 are maxed until lab 7).
  A research step whose row has no template (`lab.row_known`) is skipped without a menu and costs none of the round's
  `MAX_RESEARCH` tries (12-16 16:29 → 12-17 the lab sat idle: Barbarian, Archer, Giant had none and used all three).
  12-17: every TH9 lab row cut (`shots/lab1`, `lab2`, `lab5`); Witch and Lava Hound wait for their unlock (Dark
  Barracks 5, 6): a new row → `--cmd template row_<name>` as above.
- A building's footprint needs ~85 px of plain grass at full zoom-out; a one-tile window found the gaps between
  buildings inside the walls first (TH8's tray Barracks never fitted).
- The phone is shared and can be touched (12-01 13:04: Home, then another app from the dock, no ssh session): the
  game leaves the front → hold. Its event names the app in front (`in front: <package>`); no picture goes to Telegram.
- Walking the phone by hand: the service refuses `--cmd` while paused, so stop the unit (`systemctl --user stop
  buddy@farmer`), walk, start it. `deploy.sh` restarts the unit (mid-session: the session is closed as left open).
  `run.sh` in a shell loop needs `</dev/null` (it reads stdin).
