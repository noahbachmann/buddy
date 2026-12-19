"""Where things are on the farmer phone's screen (Huawei P20 Lite, 2280 × 1080 landscape, village zoomed out).

Measured on real frames (2026-11-30, game 19.32.4). Boxes in full-size screen px. The pixels of each mark live on
the host (`templates/`: cut from frames that show the player name); their place lives here, in Git.
"""

from dataclasses import dataclass

from .phone import SCREEN_H, SCREEN_W, Box


@dataclass(frozen=True)
class Mark:
    """A template: cut at `box`, looked for in `search` (default: `box` grown by `margin` px)."""
    box: Box
    search: Box | None = None
    margin: int = 16
    threshold: float = 0.8
    tap: Box | None = None     # where a tap goes, relative to the match's top-left (default: the match itself)
    column: bool = False       # left-aligned text: only matched at `search`'s left edge (+ `margin`), never inside
    scales: tuple[float, ...] = (1.0,)   # zooms it shows at, × the cut's size (`Templates.match`: the best one)
    dim: float = 0.2           # brightness off by more than this: a dimmed copy under a popup (`Templates`)

    def area(self) -> Box:
        if self.search is not None:
            return self.search
        m = self.margin
        x0, y0 = max(0, self.box.x - m), max(0, self.box.y - m)   # a negative crop index would wrap around
        x1 = min(SCREEN_W, self.box.x + self.box.w + m)
        y1 = min(SCREEN_H, self.box.y + self.box.h + m)
        return Box(x0, y0, x1 - x0, y1 - y0)


MARKS: dict[str, Mark] = {
    # village HUD: the two big buttons' labels (a tutorial arrow can hang over the buttons' tops)
    "village_battle": Mark(Box(110, 1000, 160, 50)),
    "village_build": Mark(Box(2030, 1000, 130, 50)),
    # a building tapped: its action bar's Info button (the bar's length, so its place, varies by building)
    "bar_info": Mark(Box(540, 780, 150, 150), search=Box(300, 700, 1700, 300)),
    # menus
    "battle_find": Mark(Box(150, 740, 416, 120)),          # Multiplayer → Find a Match (350 gold)
    # Ranked Battle's card on the Battle menu (#135, 12-14): its blue Join Tournament (not signed up: the weekly
    # sign-up, "Stay signed up" didn't carry over), its grey "Signed up!" (preparing); the battle phase's card unseen
    "ranked_join": Mark(Box(730, 768, 340, 56)),
    "ranked_signed": Mark(Box(790, 748, 216, 44)),
    # the battle phase's card (12-18 08:02): an orange Find a Match (its label; the left card's is `battle_find`)
    # over a sword and the week's attacks ("0/6", `NUMBERS["ranked_attacks"]`), "Time Left: 2d 21h" under it
    "ranked_find": Mark(Box(768, 760, 264, 42)),
    # Ranked's My Army → Attack! asks first (12-18 23:31): "Confirm Attack" (Proceeding will use one of your
    # remaining attacks), Cancel / Attack!: the title and the green Attack!'s label
    "rconfirm_title": Mark(Box(904, 256, 492, 40)),
    "rconfirm_attack": Mark(Box(1236, 696, 180, 40)),
    # "Join a Tournament" (the card's Join): its title, its own Join Tournament button; "Stay signed up" never touched
    "join_title": Mark(Box(904, 136, 468, 54)),
    "join_go": Mark(Box(1280, 792, 424, 128)),
    "join_close": Mark(Box(1738, 124, 68, 66)),            # its red X (popup_close 0.57 on it)
    "army_tab": Mark(Box(440, 76, 240, 44)),               # My Army
    "army_attack": Mark(Box(1716, 938, 366, 72)),          # Find a Match opens My Army with Attack! (Battle otherwise)
    "builder_title": Mark(Box(1770, 20, 290, 44)),         # Buildings & Heroes
    # the menus' own red X (each menu draws its own: popup_close scored 0.73 / 0.46 on them)
    "army_close": Mark(Box(2022, 50, 80, 72)),
    "builder_close": Mark(Box(2150, 12, 64, 58)),
    # any popup's red close button, wherever its window ends
    "popup_close": Mark(Box(1836, 44, 84, 80), search=Box(300, 0, 1980, 300)),
    # full collectors' bubbles over the village (one tap collects every bubble of that resource)
    "bubble_gold": Mark(Box(926, 264, 28, 28), search=Box(200, 60, 1600, 880), threshold=0.85),
    "bubble_elixir": Mark(Box(986, 198, 28, 28), search=Box(200, 60, 1600, 880), threshold=0.85),
    # the Dark Elixir Drill's (cut 2026-12-03 from a frame with two; tapped only while the storage has room)
    "bubble_dark": Mark(Box(1374, 426, 28, 28), search=Box(200, 60, 1600, 880), threshold=0.85),
    # the battle scout view
    "scout_next": Mark(Box(1900, 700, 300, 130)),
    "scout_end": Mark(Box(90, 770, 220, 66)),              # End Battle: scout view and battle
    # the battle (the scout's 30 s ran out, or troops dropped): Overall Damage instead of Next
    "battle_damage": Mark(Box(1926, 752, 240, 30)),
    "battle_surrender": Mark(Box(90, 770, 220, 66)),       # End Battle's place once troops are down, before a star
    # after a battle: the results (stars, loot gained) with Return Home
    "results_home": Mark(Box(1020, 888, 246, 92)),
    # an attack on our village, watched to its end at a game start (12-02): the attacker's stars and loot, Return
    # Home bottom left (its label: the button is a face)
    "defense_home": Mark(Box(116, 970, 150, 64)),
    "defense_loot": Mark(Box(1310, 208, 146, 28)),         # "Loot gained:" over the attacker's loot
    # an attack on us still running (a game start shows it live, 12-03 13:08): the banner over the girl, right
    "attack_banner": Mark(Box(1888, 376, 300, 32)),        # "is attacking your Village!"
    # the game's own maintenance screen (12-08 08:04: news under a yellow-black "MAINTENANCE BREAK" banner, top centre)
    "maint_banner": Mark(Box(936, 12, 420, 48)),
    # the battle bar: the Dragons' card, its head only: count and level badge change (12-15: "x10" → "x11" and the
    # badge blue → black, 0.77 → held twice); grey once all are down (dim check halves it, `_drop_rest`)
    "slot_dragon": Mark(Box(340, 926, 128, 84), search=Box(320, 850, 170, 230)),   # selected: ~20 px higher
    # the spells' cards anywhere on the bar, their icons without the count ("x3" → "x2" after a drop; since the
    # King's unlock his card sits between Dragons and Rage and pushed Rage off its old box: 0.29, 2026-12-01)
    "slot_rage": Mark(Box(668, 932, 100, 110), search=Box(300, 900, 1700, 170), threshold=0.75),
    "slot_poison": Mark(Box(816, 932, 100, 110), search=Box(300, 900, 1700, 170), threshold=0.75),
    # a hero in the army: his card after the Dragons (2026-12-09), the portrait without the level badge
    "slot_king": Mark(Box(500, 910, 112, 100), search=Box(300, 900, 1700, 170), threshold=0.75),
    "slot_queen": Mark(Box(500, 910, 112, 100), search=Box(300, 900, 1700, 170), threshold=0.75),
    # Hero Hall 3's second slot (12-10: the Prince in it, never dropped: no mark), cut where he sat that day
    "slot_prince": Mark(Box(644, 904, 100, 88), search=Box(300, 900, 1700, 170), threshold=0.75),
    # a hero down (12-10 18:33): his card rises ~20 px while selected, a health bar on top and his ability's icon
    # (the King's fist) over the portrait's lower half; the portrait matched 0.72 at most, above its band: no
    # ability all day. The face's top only (crown, eyes), raised or not; Queen and Prince unseen ⚠️ (cut on sight)
    "slot_king_up": Mark(Box(512, 884, 96, 60), search=Box(300, 850, 1700, 200), threshold=0.75),
    "slot_queen_up": Mark(Box(512, 884, 96, 60), search=Box(300, 850, 1700, 200), threshold=0.75),
    "slot_prince_up": Mark(Box(512, 884, 96, 60), search=Box(300, 850, 1700, 200), threshold=0.75),
    # My Army's cards of the farming army (#104; right of the hero column since the King's unlock, 2026-11-30:
    # +276 px). Their counts don't decide (#140: "x10" scored 0.96 on x10, "x3" 0.93 on x4): the space does
    "army_dragon": Mark(Box(1016, 286, 148, 146)),
    "army_rage": Mark(Box(1016, 562, 148, 146)),
    "army_poison": Mark(Box(1176, 562, 148, 146)),
    "troop_bin": Mark(Box(2044, 220, 40, 44)),
    "spell_bin": Mark(Box(1648, 496, 40, 40)),
    "battle_edit": Mark(Box(104, 976, 216, 84)),           # battle menu: Edit Army
    # the in-game "Remove troops? / Remove Spells?" question (not a native dialog)
    "confirm_troops": Mark(Box(894, 300, 500, 64)),
    "confirm_spells": Mark(Box(894, 300, 500, 64)),
    "confirm_chest": Mark(Box(894, 300, 500, 64)),         # "Skip Chest opening" (Yes keeps the reward)
    "confirm_end": Mark(Box(894, 300, 500, 64)),           # "End Battle?" after End Battle mid-raid (12-02)
    # the buttons look alike (Okay vs Yes 0.86): the titles (≤ 0.49 on each other) decide what is answered
    "confirm_okay": Mark(Box(1170, 616, 360, 156), threshold=0.92),
    "confirm_yes": Mark(Box(1170, 616, 360, 156), threshold=0.92),
    "confirm_no": Mark(Box(750, 616, 360, 156), threshold=0.92),
    "confirm_cancel": Mark(Box(750, 616, 360, 156), threshold=0.92),
    # a reward chest opening ("Tap!", seen after a reload 2026-11-30): its Skip; the Star Bonus chest has none
    "chest_skip": Mark(Box(1960, 980, 160, 64)),
    "chest_tap": Mark(Box(1048, 172, 110, 44)),            # the "Tap!" over the chest
    # the kitchen every reward chest opens in: its pancakes, there between the taps too (neither Tap! nor Skip
    # shows; the rolling pins under the chest change with each tap: 0.70 held as unknown, 2026-11-30)
    "chest_scene": Mark(Box(180, 590, 330, 220)),
    "reward_continue": Mark(Box(950, 904, 340, 106)),      # an item out of a chest: Continue
    "bonus_claim": Mark(Box(996, 796, 290, 108)),          # Star Bonus received!: Claim (loot to the Treasury)
    # the training panels under My Army: their section labels, the farming army's cards (12-15: a Squads column on
    # the troops' left moved Elixir Troops 76 px right, the Dragon 80: the old cuts scored 0.32)
    "train_label": Mark(Box(640, 590, 224, 32)),           # Elixir Troops
    "train_dragon": Mark(Box(1384, 644, 176, 172), threshold=0.92),   # colour while space is left (grey: 0.79)
    "spell_label": Mark(Box(228, 590, 204, 32)),           # Elixir Spells
    "spell_rage": Mark(Box(372, 644, 176, 172), threshold=0.92),     # grey when full: 0.84
    "spell_poison": Mark(Box(796, 644, 176, 172), threshold=0.92),   # Dark Elixir Spells' first card, grey when full
    # the profile window (the Town Hall icon top-left): its tabs; Settings → More Settings → Data Export (#105)
    "profile_inbox": Mark(Box(1380, 60, 170, 60)),         # the Inbox tab: there with any tab open
    "profile_close": Mark(Box(1824, 52, 72, 72)),          # its own red X (popup_close: 0.53 on it)
    # My Profile's Home Village button (that tab open) and an achievement's Claim Reward (label; the button tapped),
    # wherever the list stands: the tab scrolls to the first claimable one on opening (2026-12-02)
    "profile_village": Mark(Box(536, 176, 228, 40)),
    "ach_claim": Mark(Box(1624, 680, 204, 36), search=Box(1600, 250, 260, 790), tap=Box(-54, -14, 266, 66)),
    "settings_more": Mark(Box(1004, 922, 286, 66)),        # Settings tab: More Settings
    "settings_back": Mark(Box(300, 56, 60, 84)),           # More Settings: the green < (Delete Account is on it!)
    # the Data Export row, wherever the list is scrolled: tapped at its Copy button (the row's text is no button)
    "export_row": Mark(Box(592, 662, 560, 40), search=Box(570, 200, 1170, 760), tap=Box(844, -12, 284, 64)),
    # the upgrade window (a builder menu row, a hero's Upgrade): Upgrade time, the resource Confirm and its coin
    "upgrade_time": Mark(Box(1716, 900, 180, 32)),   # the label; the time itself: NUMBERS["window_time"]
    "upgrade_confirm": Mark(Box(1456, 884, 140, 36), threshold=0.85, tap=Box(-60, 0, 260, 110)),
    "locked_title": Mark(Box(890, 28, 500, 64)),           # Upgrade Locked (TH8 before its walls and banner): Okay
    "coin_gold": Mark(Box(1616, 932, 52, 52), threshold=0.78),   # TH9 windows 0.84 (12-08); elixir/dark ≤ 0.28 on it
    "coin_elixir": Mark(Box(1616, 932, 52, 52), threshold=0.85),
    "coin_dark": Mark(Box(1616, 932, 52, 52), threshold=0.85),
}

# The village's ground at the start view where obstacles are looked for (#108); a point is tappable only off the
# HUD (profile and buttons left, resources and the shop's Free! right, the bottom bars).
PLAYFIELD = Box(260, 0, 1760, 1040)
# The bottom left: Battle (its stars from y 810) and, from y ~940, the season button and the bar (a log and a bush
# at y 820 above them went unseen while one box covered it all, 2026-11-30).
VILLAGE_HUD = (Box(0, 0, 260, 640), Box(0, 790, 300, 290), Box(300, 900, 650, 180), Box(1640, 770, 640, 310),
               Box(1780, 0, 500, 400), Box(2000, 440, 280, 200))


def on_playfield(x: int, y: int) -> bool:
    p = PLAYFIELD
    return (p.x <= x < p.x + p.w and p.y <= y < p.y + p.h
            and not any(b.x <= x < b.x + b.w and b.y <= y < b.y + b.h for b in VILLAGE_HUD))


PROFILE = Box(96, 50, 144, 144)            # the Town Hall icon top-left: the profile window
SETTINGS_TAB = Box(1600, 56, 200, 68)       # the profile window's Settings tab
MY_PROFILE_TAB = Box(420, 56, 190, 68)      # its leftmost tab: achievements
PROFILE_BADGE = Box(190, 36, 64, 64)        # the red count on the Town Hall icon: achievements to claim (#106)

# Plain places to tap that carry no meaning in the village (deselects a building, closes a menu's side).
VILLAGE_GRASS = Box(1700, 760, 160, 120)
BASE_CENTRE = (1110, 560)  # the village's middle at the start view

# Obstacles at the game's start view (#108), one template per kind: found anywhere on the playfield (every match,
# not just the best), tapped, removed only when their bar shows Remove. Cut from a start-view frame (2026-11-30).
OBSTACLES = {
    "obs_rock": Box(496, 524, 80, 72),
    "obs_bush": Box(428, 300, 64, 60),
    "obs_pine": Box(364, 424, 60, 80),
    "obs_log": Box(624, 290, 72, 44),
    "obs_trunk": Box(404, 578, 44, 72),
    "obs_tree": Box(1280, 916, 84, 80),
    "obs_palm": Box(1676, 300, 52, 72),
    "obs_rock2": Box(1840, 466, 80, 72),     # the lighter grass on the right
    "obs_log2": Box(1834, 590, 72, 44),
    # cut from a later start-view frame (2026-11-30 14:36, `shots/obstacles2.png`): what the first set missed
    "obs_bush2": Box(512, 700, 64, 60),      # bigger, lighter bush
    "obs_rock3": Box(530, 406, 40, 36),      # small rock
    "obs_flowers": Box(1034, 958, 52, 44),   # flowering bush
    "obs_pine2": Box(340, 396, 60, 80),
    "obs_log3": Box(644, 804, 72, 44),
    "obs_grave": Box(838, 306, 24, 26),      # a defender's tombstone: one tap clears it (Dev), no bar
    # cut from a pinched start view (2026-11-30 22:00, `shots/o1.png`), what Dev saw left: the Gem Box (crate under
    # a green light beam: Remove 1000 elixir, gems inside), a lying Trunk, a lime Bush, two upright Trunks
    "obs_gembox": Box(480, 664, 36, 36),
    "obs_log4": Box(654, 802, 44, 36),
    "obs_bush3": Box(780, 802, 44, 38),
    "obs_trunk2": Box(882, 12, 34, 48),
    "obs_trunk3": Box(970, 28, 36, 42),
    # cut from `shots/now-0140.png` (2026-12-02): a small green plant with a red dot (the red "mushrooms" beside the
    # TH there are air bombs, Dev: no template)
    "obs_plant": Box(1090, 38, 48, 54),
    # cut from `shots/village-obs.png` (2026-12-02 23:50, TH8): 9 obstacles + 16 graves in the export, 1 found
    "obs_event": Box(482, 272, 48, 40),      # obstacle_april25 (×3, an event's): each a little different, 0.73–0.76
    "obs_grave2": Box(988, 692, 32, 32),     # TH8's darker tombstone (old grave template 0.75)
    "obs_gembox2": Box(1480, 818, 48, 46),   # the Gem Box under TH8's light (old template 0.72)
    # cut 2026-12-09 (TH9) from `shots/e0.png` (start view), `eBot.png` (panned up) and `eTop.png` (panned down):
    # the 8 the bot never found (#108)
    "obs_xmas": Box(836, 312, 56, 56),       # "2026 Clashmas Tree" (×3, this month's)
    "obs_xmas2": Box(1896, 392, 52, 52),     # the one under the shield's +, lit otherwise (`f0.png`; obs_xmas 0.66–0.68)
    "obs_pine3": Box(1446, 836, 38, 38),     # Pine Tree's lower part (its top hides behind buildings, Dragons)
    "obs_sqbush": Box(1200, 712, 56, 40),    # Square Bush: one lime lump
    "obs_sqtree": Box(1082, 58, 60, 52),     # Square Tree 2: three lime lumps
}
GRAVES = {"obs_grave", "obs_grave2"}
# obs_event: its three variants 0.73–0.76 on each other, anything else ≤ 0.5. 12-09's from 5 frames: Clashmas 0.77–1.0
# (its third half under the HUD's shield +), anything else ≤ 0.61; the pine 0.70–1.0 (a Dragon over it 0.55), else
# ≤ 0.53; the square bush 0.87–1.0 (0.66 under a Dragon), lime grass up to 0.70: 0.8 stays
# obs_xmas2 (7 frames): Clashmas 0.65–1.0, anything else ≤ 0.48
_THRESHOLD = {"obs_event": 0.7, "obs_xmas": 0.72, "obs_xmas2": 0.6, "obs_pine3": 0.65}
for _n, _b in OBSTACLES.items():
    MARKS[_n] = Mark(_b, search=PLAYFIELD, threshold=_THRESHOLD.get(_n, 0.8))
# an obstacle's bar: one button, Remove (its price above); it turns into Cancel while the obstacle goes
MARKS["bar_remove"] = Mark(Box(1076, 874, 132, 36), search=Box(200, 400, 1900, 680))

# Builder menu rows (Buildings & Heroes): an item's name, left-aligned at x 1712 in the list (a running upgrade's
# row sits further left: never matched). Cut per name from a frame showing it: `--cmd template row_<slug> <png>
# <x> <y> <w> <h>`. One template matches every row of that name ("Bomb x 4", "Bomb x 2").
ROW_SEARCH = Box(1698, 100, 520, 860)


def row_mark(name: str) -> str:
    return "row_" + name.lower().replace(" ", "_").replace("'", "")


ROW_NAMES = ["Barbarian King", "Archer Queen", "Grand Warden", "Minion Prince", "Royal Champion",
             "Laboratory", "Barracks", "Army Camp", "Spell Factory", "Dark Barracks", "Hero Hall", "Clan Castle",
             "Town Hall", "Gold Storage", "Elixir Storage", "Dark Elixir Storage", "Air Defense", "Wizard Tower",
             "Hidden Tesla", "Archer Tower", "Cannon", "Air Sweeper", "Mortar", "Gold Mine", "Elixir Collector",
             "Dark Elixir Drill", "Bomb", "Spring Trap", "Giant Bomb", "Air Bomb", "Seeking Air Mine",
             "Skeleton Trap", "Bomb Tower", "X-Bow", "Inferno Tower", "Eagle Artillery", "Workshop", "Pet House",
             "Blacksmith", "Dark Spell Factory", "Squad Barracks"]
for _n in ROW_NAMES:
    MARKS[row_mark(_n)] = Mark(Box(1712, 400, 120, 36), search=ROW_SEARCH, margin=14, threshold=0.85, column=True)
# The builder menu's filter (its top-left button, walked 2026-12-02): a popup of toggles, Resource (gold, elixir, dark),
# Type (Army, Defense, Hero, Resource, New, Permanent), Sorting. A toggle that's on is yellow, and so is the button
# while any is on (yellow fill on 0.68–0.80, off ≤ 0.10). The filter stays set when the menu closes. New lists only
# the pieces to buy, under a "Filtered" bar at the list's top. The popup closes by the button again. Toggles are
# named `filter_<name>` ("new" alone is a new piece's row in `screens.target`).
FILTER_BUTTON = Box(1616, 12, 116, 60)
MARKS["filter_heading"] = Mark(Box(894, 164, 196, 36))    # "Resource", the first heading
MARKS["filter_sorting"] = Mark(Box(894, 608, 156, 36))    # "Sorting"
FILTERS = {"filter_gold": Box(894, 222, 250, 88), "filter_elixir": Box(1170, 222, 248, 88),
           "filter_dark": Box(1444, 222, 250, 88), "filter_army": Box(894, 392, 250, 88),
           "filter_defense": Box(1170, 392, 248, 88), "filter_hero": Box(1444, 392, 250, 88),
           "filter_resource": Box(894, 498, 250, 88), "filter_new": Box(1170, 498, 248, 88),
           "filter_permanent": Box(1444, 498, 250, 88), "filter_cost_max": Box(894, 664, 250, 88),
           "filter_cost_min": Box(1170, 664, 248, 88)}

# The menu's second tab: Army Upgrades, the Laboratory's research as rows like the builder menu's (the running one on
# top, further left; "Suggested upgrades": the army's spells; then the rest). A row opens the research window (the
# upgrade window's layout: its left Confirm spends a Hammer item, never tapped). After Confirm the window stays,
# "Upgrading … to Level N" with Time Left and Finish Now (gems) where Confirm was: left by its X. Walked 2026-12-02.
TAB_LAB = Box(1772, 960, 126, 96)
MARKS["lab_menu_title"] = Mark(Box(1794, 24, 232, 32))   # "Army Upgrades"
MARKS["research_left"] = Mark(Box(1736, 900, 144, 28))   # "Time Left:" on a running research's window

# The books (#106, walked 2026-12-10, `books.py`). The builder menu's running upgrades are its top rows (filter off),
# soonest end first, each with a clock at its right end (counted, never tapped); a row tapped on its name (x
# `RUN_NAME_X`) selects the building with the menu still open: its bar's blue "Finish Now" with the book (beside
# Cancel and the gems' Finish Now: never) or, for a hero, opens "Upgrading <hero>" (Time Left as research's) with
# the blue "Finish Now Book of Heroes". Both ask "Finish now! … with Book of Building?": one blue button, the
# book's picture on it (`finish_building`, `finish_hero`: the cover's emblem, the same box, cut from each), and an X.
RUN_SEARCH = Box(2150, 90, 70, 470)     # the running rows' clocks: up to 6 rows, 70 px apart from y 110
RUN_NAME_X = 1700                       # where a running row is tapped: on its name, left of the time
MARKS["run_clock"] = Mark(Box(2176, 114, 24, 26), search=RUN_SEARCH)
# The running rows are counted by the "Suggested upgrades" header under them (#143, measured on 4 menus 12-12 →
# 12-19, 3 rows each): `run_clock` scored 0.68–0.87 on the running rows' clocks and 0.63–0.66 on the suggested
# rows', so books found 0–1 of 3 rows. Rows from y 123 (centres), 70 apart; the header's centre 56 under the last
# (⚠️ 0, 1, 2, 4, 5 rows unseen). Each row's time left ("20H 43M", "1d 14H", "14M 40S") ends left of its clock, in
# its own small font (`glyphs-run/`): `NUMBERS["run_time"]` is the first row's, the others `RUN_PITCH` further down
RUN_Y0, RUN_PITCH, RUN_HEADER_DY = 123, 70, 56
MARKS["run_header"] = Mark(Box(1780, 306, 270, 26), search=Box(1760, 90, 310, 520))
MARKS["bar_cancel"] = Mark(Box(730, 690, 140, 140), search=Box(100, 600, 1500, 460), threshold=0.85)   # look only
MARKS["book_bar"] = Mark(Box(614, 866, 170, 166), search=Box(100, 800, 1500, 260), threshold=0.85)
MARKS["book_hero"] = Mark(Box(1086, 876, 274, 128), threshold=0.85)
MARKS["finish_title"] = Mark(Box(954, 300, 296, 40))
MARKS["finish_close"] = Mark(Box(1484, 280, 96, 96))
# the cover's emblem only (hammer / battlements): the whole book scored 0.94 on the other one, the emblem 0.75
MARKS["finish_building"] = Mark(Box(1210, 680, 56, 64), threshold=0.9)
MARKS["finish_hero"] = Mark(Box(1210, 680, 56, 64), threshold=0.9)
# A spell's row reads "<name> Spell" ("Rage Spell"); the game data says "Rage" (`lab.row_name`)
LAB_ROWS = ["Barbarian", "Archer", "Giant", "Goblin", "Wall Breaker", "Balloon", "Wizard", "Healer", "Dragon",
            "PEKKA", "Baby Dragon", "Minion", "Hog Rider", "Valkyrie", "Golem", "Witch", "Lava Hound",
            "Lightning Spell", "Healing Spell", "Rage Spell",
            "Jump Spell", "Freeze Spell", "Poison Spell", "Earthquake Spell", "Haste Spell"]
for _n in LAB_ROWS:
    MARKS[row_mark(_n)] = Mark(Box(1712, 400, 120, 36), search=ROW_SEARCH, margin=14, threshold=0.85, column=True)
# A new piece's row (Wall x 50, later new defences): its green "New" under the name; the Builder's Hut's (gems) is
# known by its name 34 px above and never tapped.
MARKS["row_new"] = Mark(Box(1712, 286, 46, 22), search=ROW_SEARCH, margin=14, threshold=0.85, column=True)
MARKS["new_builders_hut"] = Mark(Box(1712, 354, 184, 28), search=ROW_SEARCH, margin=14, threshold=0.85,
                                 column=True)
NEW_NAME_DY = 34   # the name sits this far above its "New"
# A "New" row's price and its coin, from the "New" mark's top-left (12-07, TH9 menu: "125 000" ends ~14 px left of
# the coin; 7 digits reach ~300 px right of "New"). The time sits a line higher, outside the box.
NEW_PRICE = Box(270, -12, 188, 34)
NEW_COIN = Box(460, -8, 30, 30)


def new_mark(name: str) -> str:
    """A new piece's name over its "New" (green: white row templates score ~0.81 on it), cut per name as it first
    shows (#112): `--cmd template new_<name> <png> 1712 <y> <w> 28`."""
    return "new_" + row_mark(name)[4:]


for _n in ROW_NAMES:
    MARKS[new_mark(_n)] = Mark(Box(1712, 400, 120, 28), search=ROW_SEARCH, margin=14, threshold=0.85, column=True)

# A list scrolled down by one stroke (start, end), on row text, never a button.
SCROLL_SETTINGS = ((900, 880), (900, 260))
SCROLL_BUILDERS = ((1760, 860), (1760, 420))

# Upgrade windows that answer instead: the Town Hall's warning, Upgrade Locked.
MARKS["th_warning"] = Mark(Box(840, 30, 600, 60))   # "Before you upgrade..." (the TH: heroes recommended first)
TH_CONTINUE = Box(1180, 880, 270, 100)
LOCKED_OKAY = Box(1010, 880, 260, 100)      # Upgrade Locked: Okay

# Walls (#105, walked 2026-11-30 and 12-01): one "Wall x N" row per level (the price of one wall up from it; its icon's
# badge is the level it reaches) selects one wall of that level → its bar (Upgrade More) → the multi bar (−1, +10,
# +1, Upgrade: one wall preselected; from level 4 an Upgrade per resource) → "Upgrade Walls" → Okay. Instant.
# Beside the builder menu a bar with more than three buttons wraps into two rows (walls from level 4: two Upgrade
# buttons, gold and elixir; the Laboratory: Research): its top row starts ~100 px higher (seen 11-30, 12-01)
_BAR = Box(300, 560, 1500, 520)   # to the bottom: the wrapped Upgrades end at ~1030
# any builder menu row's price, from its name's top-left (a "Wall x N" row: one wall's; 12-15: the TH9 menu's
# Laboratory, Hero Hall, Gold Mine, King, … read with the HUD's glyphs)
ROW_PRICE = Box(218, 32, 250, 30)
MARKS["row_wall"] = Mark(Box(1712, 290, 96, 28), search=ROW_SEARCH, margin=14, threshold=0.85, column=True)
# the new walls' row: a new piece's name is green (white "Wall x" scored 0.81 on it, 2026-12-01)
MARKS["row_wall_new"] = Mark(Box(1712, 542, 96, 28), search=ROW_SEARCH, margin=14, threshold=0.85, column=True)
# The buttons' pictures are the selected wall's level (a level-1 cut scored 0.79 on level 4, 2026-12-01): their labels
# only. +10 and +1 share "Add Wall" (+1 alone scored 0.79 on −1 and inside +10): left of the two is +10 (`screens`)
MARKS["wall_more"] = Mark(Box(932, 768, 152, 68), search=_BAR)   # "Upgrade More"
MARKS["wall_more_off"] = Mark(Box(932, 768, 152, 68), search=_BAR)   # "Upgrade More" red: the level's only wall
MARKS["wall_add"] = Mark(Box(728, 784, 148, 44), search=_BAR)    # "Add Wall" (under +10 and +1)
MARKS["wall_upgrade"] = Mark(Box(1030, 812, 164, 116), search=_BAR)  # the hammers and "Upgrade", not the price
MARKS["wall_remove"] = Mark(Box(528, 862, 124, 64), search=_BAR)   # "Remove Wall", white (> 1 selected)
# From level 4 two Upgrades, gold and elixir: each one's coin sits at its top right, here from the hammers' top-left
WALL_COIN = Box(136, -38, 28, 28)
# the level's only wall (12-02): its bar's Upgrades show one hammer, the price's coin above it
MARKS["wall_upgrade_one"] = Mark(Box(626, 906, 146, 104), search=_BAR)
WALL_ONE_COIN = Box(121, -31, 28, 28)
MARKS["walls_title"] = Mark(Box(900, 290, 480, 70))
WALLS_OKAY, WALLS_CANCEL = MARKS["confirm_okay"].box, MARKS["confirm_cancel"].box   # CONFIRM's places

# Placing a new piece (#108): the game puts a ghost on a free spot with ✗ and ✓ above it; ✓ grey on a blocked spot.
# Cut inside the buttons, matched anywhere (they move with the ghost). Tiny (13 px in the stream): the ground
# behind swings their scores (✗ 0.79–1.0 on real ghosts, ≤ 0.63 on plain village frames), so PLACE also needs
# the pair: ✓ PLACE_DX right of ✗, level with it (`screens.classify`). A wall's ghost comes at full zoom-out; a
# building's "New" row zooms in and pans to its ghost first: buttons × GHOST_ZOOM (2.4 on both, 12-01: ✗ 0.86–0.88,
# ✓ 0.88–0.89 there, ✗ 0.62–0.64 at 1×), so every offset from them scales with the hit (`Hit.scale`). At the
# screen's top edge they read 0.79–0.82 as bright (12-01 16:01); under a popup the ghost is at 0.44: dim 0.3.
GHOST_ZOOM = 2.4
for _n, _b in (("place_ok", Box(1150, 412, 26, 26)), ("place_grey", Box(1150, 436, 26, 26)),
               ("place_cancel", Box(1082, 412, 26, 26))):
    MARKS[_n] = Mark(_b, search=PLAYFIELD, threshold=0.72, scales=(1.0, GHOST_ZOOM), dim=0.3)
PLACE_DX = (60, 76)   # ✓.x − ✗.x seen: 66–68 px (at 1×)
PLACE_DY = 10
GHOST_BELOW = (44, 70)   # a wall's ghost from its ✗'s top-left (full px at 1×): where a drag of it starts

# The Layout Editor (#108): a copy link's dialog (3 home slots), the editor's slot list, Village Edit Mode with its
# notice ("… moved to your inventory") and its discard question. Cut 2026-11-30.
for _n, _b in (("editor_title", Box(896, 50, 484, 66)), ("copy_hint", Box(800, 846, 676, 30)),
               ("editor_home", Box(710, 210, 270, 40)), ("edit_title", Box(80, 14, 470, 46)),
               ("edit_cancel", Box(1880, 724, 314, 72)), ("notice_title", Box(874, 300, 532, 64)),

               ("discard_title", Box(910, 296, 470, 60))):
    MARKS[_n] = Mark(_b)
MARKS["edit_save"] = Mark(Box(1880, 626, 314, 74), threshold=0.9)   # "Save"; "Finish later" scores 0.71–0.78
COPY_SLOTS = {2: Box(890, 380, 500, 340), 3: Box(1560, 380, 500, 340)}   # the copy dialog's home slots 2, 3
EDIT_SAVE = MARKS["edit_save"].box         # "Save" (every building placed) or "Finish later"; grey = overlap
SET_ACTIVE = Box(1284, 930, 288, 114)      # the editor: Set as active (green on a saved, inactive slot)
TRAY_FIRST = (230, 960)


def edit_ground(x: int, y: int) -> bool:
    """Where a piece may go in edit mode: the playfield above the tray, left of the side buttons."""
    return on_playfield(x, y) and x <= 1800 and y < 860
                    # edit mode: the tray's first card (buildings come before decorations)
COPY_CANCEL = Box(1010, 935, 270, 100)
EDITOR_CLOSE = Box(2096, 44, 76, 76)
NOTICE_OKAY = Box(990, 640, 310, 120)
DISCARD_OKAY = Box(1190, 640, 330, 120)

# Daily Reward! (a login reward per day): the day's green Claim wherever that day sits; its own grey X
MARKS["daily_title"] = Mark(Box(940, 140, 356, 52))
MARKS["daily_claim"] = Mark(Box(760, 414, 236, 80), search=Box(440, 220, 1300, 600), threshold=0.85)
MARKS["daily_close"] = Mark(Box(1760, 120, 76, 72))

# Free rewards (#106, cut 2026-11-30 21:00). The Loot Cart stands left of the village at the start view (holds what
# defences lost, and a returning player's bonus): tapped, its bar's Collect takes what fits, the rest stays.
MARKS["cart"] = Mark(Box(244, 300, 72, 44), margin=80)   # the view after a pinch sits ~30 px off the start view
MARKS["cart_title"] = Mark(Box(1010, 698, 264, 42), search=Box(300, 560, 1700, 300))   # "Loot Cart" over its bar
MARKS["cart_collect"] = Mark(Box(1086, 876, 124, 34), search=Box(300, 700, 1700, 340))
# The Treasury (#105, walked 2026-12-03): the Clan Castle (wherever the layout puts it: the whole playfield) → its
# bar's Treasury → the window: three bars (gold, elixir, dark), Collect → "Collect resources?" Okay → back on the bar.
# `cc`: the castle's crenellated ring and walls, no tip (a badge hangs there), no clan (Dev left it 12-10). The
# village's zoom differs per visit by up to 7.5 %: the 12-10 cut scored 0.71–0.80 on the castle in plain view, 7 of 9
# visits missed it. Cut 12-15 from a mid-zoom frame, matched at ±5 %: ≥ 0.84 on all 8 missed visits (badge or not),
# ≤ 0.72 on every other village frame (enemy castles in the scout view 0.80–0.83: never looked for there)
MARKS["cc"] = Mark(Box(1134, 668, 82, 74), search=Box(200, 60, 1600, 880), threshold=0.80,
                   scales=(0.95, 0.975, 1.0, 1.025, 1.05))
# the castle with an empty Treasury: bare roof, no badge (cc scored 0.70 on it, 12-04)
MARKS["cc_empty"] = Mark(Box(608, 754, 84, 108), search=Box(200, 60, 1600, 880))
# My Army's "Select Hero" popup (2026-12-09). It hangs off the first hero's card, whose width follows the Hero
# Hall's slots: one slot (cut) x 800, two slots 686 (12-09 15:01, missed at its fixed place: hold). Looked for along
# the header; the portraits and tick boxes follow its x (`screens.pick_dx`).
PICK_TITLE_ROW = Box(400, 170, 1000, 100)
MARKS["hero_pick_title"] = Mark(Box(800, 190, 220, 44), search=PICK_TITLE_ROW)
# the same popup's "Select Equipment": what the slot opens while no other hero is free (12-09: King and Queen both
# upgrading; its hero portrait then only says "Upgrade Hero Hall to unlock more Heroes!"). With a second slot free
# the game opens Select Hero instead, every hero grey (12-09 15:01)
MARKS["equip_pick_title"] = Mark(Box(756, 190, 304, 44), search=PICK_TITLE_ROW)
MARKS["cc_title"] = Mark(Box(880, 694, 296, 48), search=Box(300, 560, 1700, 300))   # "Clan Castle" over its bar
MARKS["bar_treasury"] = Mark(Box(1476, 874, 168, 40), search=Box(300, 700, 1700, 340))   # the button's label
MARKS["treasury_title"] = Mark(Box(1054, 146, 228, 48))
MARKS["treasury_close"] = Mark(Box(1644, 132, 76, 76))
MARKS["treasury_collect"] = Mark(Box(1080, 760, 156, 44))
MARKS["confirm_collect"] = Mark(Box(860, 292, 566, 64))     # "Collect resources?" over Cancel / Okay
# the bars' bottom rows, under their text ("Gold: 847 629/2 000 000"): green from the left as far as it's full
TREASURY_BARS = {"gold": Box(1130, 280, 542, 12), "elixir": Box(1130, 376, 542, 12), "dark": Box(1130, 472, 542, 8)}
# The season's button (bottom left, the pass's shield; its badge counts the claimable rewards: left out) and its
# window: the track, the free row below the bar. A claimable (green) tile there is tapped; nothing above the bar
# (the paid row), nothing left of x 560 (the pass offer with its CHF button), nothing on the Hoggy Bank or perks.
MARKS["hud_season"] = Mark(Box(372, 972, 52, 68))
MARKS["season_bank"] = Mark(Box(1904, 42, 116, 60))      # "Hoggy Bank" (top right, next to the X)
MARKS["season_close"] = Mark(Box(2108, 40, 76, 74))
CLAIM_BAND = Box(560, 590, 1720, 190)       # the free row's tiles (`colours.green_tiles`)
SCROLL_SEASON = ((900, 470), (1900, 470))   # the track back towards its start (on the bar, between the rows)
# A reward that doesn't fit: "Storage Full … Sell the extra for N Gems?" (never sold: its X)
MARKS["storage_title"] = Mark(Box(958, 154, 366, 48))
MARKS["choose_title"] = Mark(Box(902, 104, 478, 38))   # "Choose your reward!" (gold or elixir): its X, tile left
MARKS["choose_close"] = Mark(Box(1640, 122, 56, 58))
# its two cards (gold left, elixir right, seen once ⚠️): the red "Storage full!" over a card that doesn't fit
CHOICE_FULL = {"gold": Box(794, 342, 198, 28), "elixir": Box(1284, 342, 198, 28)}
CHOICE_PICK = {"gold": Box(800, 830, 184, 70), "elixir": Box(1290, 830, 186, 70)}   # their Choose! buttons
# "Pick a Reward!" after a 3-star raid (an event's, 12-18: three cards of event currency, Clay/Rock/Wood/Rune; the bar
# under the title a timer). Cards centred at x 742/1142/1542 whatever their size (the suggested one, a thumb on it,
# grows); a red "Full!" ribbon on their top left over a card at its cap (y 370–450 by the cards' size)
MARKS["reward_pick_title"] = Mark(Box(1010, 286, 266, 32))
REWARD_PICK_FULL = tuple(Box(570 + 400 * i, 360, 150, 100) for i in range(3))
REWARD_PICK_CARDS = tuple(Box(662 + 400 * i, 520, 160, 120) for i in range(3))   # each card's icon
# Storage Full's line "<n>x <resource>" (centred over the icon: the box spans the popup) and the icon below it
FULL_AMOUNT = Box(580, 366, 1130, 56)
FULL_ICON = Box(680, 500, 380, 220)
# its "Sell for N Gems" (the label's first words: N changes): tapped only with BUDDY_FARMER_SELL_FULL on
MARKS["storage_sell"] = Mark(Box(1060, 784, 136, 32), search=Box(900, 700, 500, 200), tap=Box(-40, -12, 216, 80))
MARKS["storage_close"] = Mark(Box(1640, 136, 76, 74))   # its own X: popup_close scored 0.45 over the season
# "Town Hall Upgraded!" (boosts for 4 days, seen 2026-12-01 at TH8): its own X (popup_close 0.17 on it)
MARKS["thup_title"] = Mark(Box(870, 360, 544, 60))
MARKS["thup_close"] = Mark(Box(1604, 422, 68, 66))
# "You've been placed in a League!" (after TH8, 2026-12-01; Back/Next pages): its X (popup_close 0.79 on it)
MARKS["league_title"] = Mark(Box(766, 256, 754, 56))
MARKS["league_close"] = Mark(Box(2052, 48, 72, 72))
# the same window after a TH upgrade (12-07, TH9): "You've been promoted due to your Town Hall upgrade!"
MARKS["league_promoted"] = Mark(Box(370, 228, 1550, 56))
MARKS["lab_title"] = Mark(Box(856, 36, 564, 54))      # "Choose what to upgrade"
MARKS["lab_close"] = Mark(Box(1746, 24, 80, 76))
# "All builders are busy!" after a new piece's ✓ (pieces bought earlier still building, 2026-12-01): its X, never
# the gem button
MARKS["busy_title"] = Mark(Box(890, 282, 490, 54))
MARKS["busy_close"] = Mark(Box(1484, 280, 96, 96))
# "You need more <resource> / Buy the missing N <resource>?" (a gem button) after paying more than the storage holds
# (12-07, a new piece's ✓): its X, never the gems (Dev: out, not buy). Title's first line only: the resource changes
MARKS["need_title"] = Mark(Box(900, 284, 476, 50))
MARKS["need_close"] = Mark(Box(1484, 280, 96, 96))
# A new season's Gold Pass ad (2026-12-01 after the Hoggy Bank; its title changes each season, the pass shield top
# left doesn't): only its X, never the CHF button
MARKS["passad_icon"] = Mark(Box(412, 88, 160, 150))
MARKS["passad_close"] = Mark(Box(1820, 90, 70, 66))
# Chests from the season open in a room (torch, window): its Tap! and Continue sit elsewhere than the kitchen's
MARKS["room_tap"] = Mark(Box(1072, 222, 106, 46))
MARKS["room_continue"] = Mark(Box(1060, 964, 194, 36))
# The room's own background (stained-glass shield between the torches): every reward in it is tapped through
# (Dev); seen bare (no Tap!) with the Hoggy Bank at the season's end, 2026-12-01: several taps, then its rewards
MARKS["room_scene"] = Mark(Box(940, 40, 400, 300))
# The season chests' hall (arched window, torch left, roped pillar right; 2026-12-12): between taps a hammer's swing
# hides Tap! and Skip (held as unknown after 20 s): the pillar alone, 0.98–1.0 on every frame, ≤ 0.21 elsewhere
MARKS["room_scene2"] = Mark(Box(1580, 40, 140, 300))
MARKS["hog_title"] = Mark(Box(820, 116, 640, 56))        # "Hoggy Bank Rewards" (the room dimmed behind): Continue
MARKS["hog_continue"] = Mark(Box(1036, 956, 212, 44))

# The game's guides (#137, walked 2026-12-10: the Blacksmith's Craft Event, back on every reload until done). A
# character's speech bubble, over the village or a window, left or right: known by the gold ornaments in its top
# corners, a pair `TUTORIAL_DX` apart (the bubble grows with its text, its width stays; one corner alone scored 0.85
# on the village and 0.90 on a card's corner), tapped inside to go on. A bubble holding a picture draws them a little
# off (`tut_card`). The orange arrow a guide points with: the piece under its tip tapped (the camera pans there). An
# event's explainer after the bubbles: Continue.
TUTORIAL_DX, TUTORIAL_SLACK = 448, (12, 8)   # right ornament − left one; ± x, ± y
for _n, _y, _t in (("tut_bubble", 520, 0.82), ("tut_card", 462, 0.85)):
    MARKS[_n] = Mark(Box(464, _y, 44, 32), search=Box(0, 60, 1800, 900), threshold=_t, tap=Box(80, 40, 300, 80))
    MARKS[_n + "_r"] = Mark(Box(464 + TUTORIAL_DX, _y, 44, 32), search=Box(400, 60, 1880, 900), threshold=_t)
MARKS["tut_arrow"] = Mark(Box(1100, 306, 80, 84), search=Box(260, 0, 1760, 1040), threshold=0.85,
                          tap=Box(0, 150, 80, 60))
MARKS["tut_continue"] = Mark(Box(1044, 890, 190, 34), search=Box(600, 700, 1080, 380), threshold=0.85,
                             tap=Box(-40, -20, 270, 74))

# The Trader (#121, walked 2026-12-04): a camp top left of the village with a speech bubble over it while a deal is
# new (gone once the free one was claimed). Tapped at the bubble: "Weekly Deals", cards for gems or raid medals and
# about once a week one green card whose price reads FREE (top left that week). The claim is in place: the card
# turns beige under "Sold Out!", its FREE stays printed. Only a FREE on green is tapped (`TRADER_GREEN`).
MARKS["trader"] = Mark(Box(568, 258, 68, 68), margin=80)      # the bubble; a pinch shifts the view ~30 px
MARKS["trader_title"] = Mark(Box(964, 76, 346, 56))           # "Weekly Deals"
MARKS["trader_close"] = Mark(Box(1806, 80, 74, 70))
MARKS["trader_free"] = Mark(Box(866, 524, 98, 36), search=Box(700, 160, 1220, 880))   # FREE on its card's green
TRADER_GREEN = Box(-90, -40, 60, 30)   # the card left of the amount, from the FREE match: green, beige once sold
# The shop's free gift (#121, walked 2026-12-04): the HUD's Shop button reads "Free!" (green, under the coins)
# while one is up. The shop opens on any tab (12-04: Cosmetics, its badge's) → Offers (the last tab) → the crossed
# axes at the right edge jump to the end of the row → "Free Gift!" (green, 2nd from the right) → its FREE: the
# shop closes, "Special Offer received!" over the village, the loot flies in (overfills a full storage: 4.39M →
# 5.42M elixir at a 4.4M cap). Everything else in the shop costs gems or money: only that FREE is tapped.
MARKS["hud_shop_free"] = Mark(Box(2064, 562, 104, 36))
MARKS["shop_close"] = Mark(Box(2100, 40, 84, 84))
# the tabs' row is centred: a tab more or less (12-14: a 7th, keys and hammer, left of the rest) moves them all 80 px
SHOP_TABS = Box(0, 28, 2280, 152)
MARKS["shop_tab"] = Mark(Box(660, 44, 150, 120), search=SHOP_TABS)    # the sword's tab, unselected: the shop (any other tab open)
MARKS["shop_tab2"] = Mark(Box(820, 44, 150, 120), search=SHOP_TABS)   # the gems' tab: the shop while the sword's is open
MARKS["shop_offers"] = Mark(Box(1010, 214, 260, 60))   # the Offers tab's title
MARKS["shop_gift"] = Mark(Box(1336, 364, 240, 50), search=Box(0, 300, 2280, 140))    # "Free Gift!"
MARKS["shop_free"] = Mark(Box(1392, 908, 128, 44), search=Box(0, 860, 2280, 140))    # its FREE (`GIFT_FREE`)
SHOP_OFFERS_TAB = Box(1474, 36, 140, 120)   # where Offers sat with shop_tab cut at 660: moved with that tab's hit
SCROLL_SHOP = ((1800, 700), (700, 700))   # the Offers row one view on (~a card and a half), over the cards' pictures
SHOP_CARDS = Box(0, 330, 2280, 680)       # the row's cards: unchanged after a stroke = its end
GIFT_FREE = (544, 40)   # the gift's FREE under its title: dy, and how far off centre either way it may sit

# Plain places to tap in My Army's panels that close them (an empty header strip)
TRAIN_CLOSE = Box(1300, 500, 160, 30)
SPELL_CLOSE = Box(1200, 290, 200, 30)
CHEST_BODY = Box(960, 420, 320, 260)       # a chest to tap open (the Star Bonus chest: 4 taps)
TROOPS_EDIT = Box(1100, 290, 800, 120)      # My Army's troop row ("Tap to edit" when empty), right of the heroes
SPELLS_EDIT = Box(1100, 570, 500, 120)
# My Army's heroes (walked 2026-12-09, Hero Hall 2: one slot, three locked). An upgrading hero stays in his slot,
# grey, and the count reads "0/1" with a red "!" (`ARMY_HEROES_BANG`, 0.38 of the box red against 0): the slot
# opens Select Hero (Select Equipment instead while no other hero is free), a row of every hero (King, Queen,
# Prince, Warden; grey: upgrading or locked) with a tick box
# under each; ticking a free one swaps it in, a tap anywhere outside the popup closes it
ARMY_HEROES_BANG = Box(298, 218, 36, 36)
HERO_SLOT = Box(290, 380, 260, 380)        # the first hero's card (off its icons)
HERO_NAMES = ("Barbarian King", "Archer Queen", "Minion Prince", "Grand Warden")   # Select Hero's order
# portraits and tick boxes with the title at its cut place (shift by `screens.pick_dx`)
HERO_PICKS = [Box(612 + 148 * i, 428, 100, 76) for i in range(4)]   # portraits: colour = free (≥ 0.6 vs ≤ 0.34)
HERO_TICKS = [Box(646 + 148 * i, 524, 40, 40) for i in range(4)]    # tick boxes: green once ticked
PICK_CLOSE = Box(890, 860, 60, 60)         # outside the popup: the last locked slot's lower half (1 or 2 slots)

# Results: a won star is silver (mean ~220–250 seen), a missing one dark (~60). The middle star's centre is under
# the "Total damage" label: its top tip instead.
STARS = (Box(944, 204, 32, 32), Box(1128, 70, 24, 24), Box(1304, 204, 32, 32))
STAR_BRIGHT = 140
# An attack on us: three small stars in a row under "Total damage" (all three won on 12-02; a missing one ⚠️ unseen)
DEFENSE_STARS = (Box(1080, 400, 20, 20), Box(1132, 400, 20, 20), Box(1184, 400, 20, 20))

# The map at full zoom-out in a scout or battle view (measured on two bases, 2026-11-30): its diamond's corners
# left, top, right, bottom. Drops go just outside a side's middle stretch (where today's 10 Dragons all went in).
DIAMOND = ((190, 490), (1180, -10), (2170, 490), (1180, 990))

# Numbers the reader knows (white digits on the HUD's bars), by screen.
NUMBERS: dict[str, Box] = {
    "gold": Box(1930, 34, 200, 42),
    "elixir": Box(1930, 110, 200, 42),
    "dark": Box(1930, 186, 200, 42),
    "gems": Box(1960, 262, 170, 42),
    "builders": Box(2000, 808, 94, 44),       # free/total
    "lab": Box(2096, 808, 90, 44),            # the Laboratory: 1/1 free, 0/1 researching
    "loot_gold": Box(156, 130, 194, 42),      # scout view: Available Loot
    "loot_elixir": Box(156, 190, 194, 42),
    "loot_dark": Box(156, 250, 194, 42),      # read right on the first base with dark (813, 2026-11-30)
    "army_space": Box(1048, 220, 136, 40),    # My Army: "180/200" (right of the hero column)
    "spell_space": Box(1066, 500, 72, 34),    # My Army: "4/6"
    "spell_space_panel": Box(792, 292, 72, 34),   # the spell panel scrolls My Army up: "0/6" here
    "won_gold": Box(990, 474, 200, 42),       # results: You got
    "won_elixir": Box(990, 546, 200, 42),
    "won_dark": Box(990, 618, 200, 42),
    "lost_gold": Box(1362, 252, 200, 42),     # an attack on us: the attacker's Loot gained (white on the map)
    "lost_elixir": Box(1362, 316, 200, 42),
    "lost_dark": Box(1362, 380, 200, 42),
    # the upgrade / research window's time under its label ("12H", "1d", "15M"; a sale's already halved, #117):
    # read with its own glyphs (`glyphs-time/`: the window's 5 is as near the HUD's S as its 5)
    "window_time": Box(1708, 942, 196, 44),
    "run_time": Box(2000, 109, 168, 28),   # the builder menu's first running row's time left (#143)
    # Ranked's battle-phase card: the week's attacks done of the league's ("0/6", pale yellow on orange: its own
    # glyphs, `digits.FONTS`); left-bound by the sword, room on the right for two-digit counts
    "ranked_attacks": Box(846, 806, 150, 52),
}
RCONFIRM_CANCEL = Box(800, 656, 300, 120)   # "Confirm Attack"'s orange Cancel (#135)
# A sale (seen from 2026-11-30): the upgrade window's old price struck through by a red line under the new one
# (a red row of ~80 of 110 half-frame px; none without a sale)
SALE_STRIKE = Box(1400, 964, 220, 28)
# Read as white or yellow text (a 2x loot event, 2026-12-01: yellow digits, the event's icon (a cupcake) and "2x"
# after them)
COLOURED = frozenset({"loot_gold", "loot_elixir", "loot_dark"})

# The Hero Hall's Journey (Dev 2026-12-06, walked that day): the Hero Hall (its building at the start view, beside
# the Dragons' camp; a white "!" bubble over it while news waits) → its bar's "Hero Hall" → the window's two tabs,
# Heroes and Journey (the open one on a lighter brown, R ~120 against ~83: `colours.brighter` on the tabs' plain
# parts; the label scored 0.97 on either). The Journey tab carries a red "!" (it stayed after every claim was taken). Journey: a track along the
# hero levels (2 … 25 at King 15 + Queen 10), its view opens at the levels reached; each reward node has a green
# Claim! over it with the time it is kept ("5d 15h", "20h 20m": the oldest node 20 h from gone), Hero Quests a task
# box instead. A claim goes in place (grey, ✓); equipment shows "<name> Unlocked!" over the dimmed track for ~2 s.
# Strokes to the right reach the track's start. Magic items over their cap go to temporary storage (Supercell).
MARKS["hero_hall"] = Mark(Box(1490, 458, 96, 80), search=Box(260, 0, 1760, 1040), threshold=0.75)
MARKS["bar_hero_hall"] = Mark(Box(1378, 874, 150, 30), search=Box(300, 700, 1700, 300))   # the button's label
MARKS["hh_close"] = Mark(Box(2078, 62, 70, 66))
MARKS["hh_journey"] = Mark(Box(1320, 80, 260, 60))     # the "Journey" tab's label, cut open
MARKS["hh_journey2"] = Mark(Box(1320, 80, 260, 60))    # same, closed (Heroes tab open, 12-14): dark stripe, 0.42 on the first
HH_HEROES_BG = Box(580, 80, 60, 20)    # each tab's plain brown left of its label
HH_JOURNEY_BG = Box(1200, 80, 60, 20)
HH_JOURNEY_TAB = Box(1250, 76, 420, 64)
JOURNEY_BADGE = Box(1708, 60, 48, 48)    # the tab's red "!" (`colours.has_badge`)
JOURNEY_BAND = Box(130, 270, 2020, 140)  # the nodes' Claim! buttons (`colours.green_buttons`)
JOURNEY_TIMER = Box(-36, 50, 160, 44)    # a Claim!'s time under it, from the button's centre (full-size frame)
JOURNEY_NODES = Box(130, 440, 2020, 300)   # the nodes' art: unchanged by a stroke = the track's start
SCROLL_JOURNEY = ((600, 640), (1700, 640))   # towards the track's start (over the nodes)
