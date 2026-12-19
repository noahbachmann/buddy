"""What the phone shows, and what may be tapped there (#103).

`classify()`: a native dialog first (from the UI tree, #102), then the game's own screens by their marks, in order:
the first rule whose marks all match wins. Nothing matches → `UNKNOWN`: the session holds, never a blind tap.
`target()` is the tap allowlist: a screen's named actions only, at the mark that was found or a fixed box. Nothing
in the shop and no gem or money button exists here, but `buy_hut` (#106): the Builder's Hut row, `gems=True` only, and
the free ones (#121): the shop's Free Gift and the Trader's FREE card, each only on its own green (`_free`). A
builder menu row and an upgrade window's resource Confirm spend loot (#105): `SPEND`, refused unless the caller
upgrades. Find a Match and Next cost gold (350 each at TH7): `FARM` actions, refused unless the caller farms (#104), like editing
the army and every drop. A drop's point is computed at runtime (`deploy`): `target(…, at=)` checks it's off the
HUD's buttons. The "Remove …?" question's Okay is allowed only under its known titles; "End Battle?"'s Okay is its own
action (`end_okay`), not a farm one: a battle is ended in any session.
"""

from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np

from .layout import (HERO_SLOT, HERO_TICKS, PICK_CLOSE, RCONFIRM_CANCEL, WALL_COIN, WALL_ONE_COIN, WALLS_CANCEL, WALLS_OKAY, PLACE_DX, PLACE_DY, TH_CONTINUE, TUTORIAL_DX, TUTORIAL_SLACK, CHEST_BODY, COPY_CANCEL, COPY_SLOTS, DISCARD_OKAY, SET_ACTIVE, EDITOR_CLOSE, LOCKED_OKAY, MARKS, NOTICE_OKAY, NUMBERS, PROFILE, MY_PROFILE_TAB, ROW_NAMES, SCROLL_BUILDERS, SCROLL_SETTINGS, SETTINGS_TAB,
                     SPELL_CLOSE, SPELLS_EDIT, CHOICE_PICK, REWARD_PICK_CARDS, CLAIM_BAND, SCROLL_SEASON, TRAIN_CLOSE, TROOPS_EDIT, VILLAGE_GRASS, on_playfield, row_mark,
                     NEW_NAME_DY, ROW_SEARCH, FILTER_BUTTON, FILTERS, LAB_ROWS, TAB_LAB, GIFT_FREE, SHOP_OFFERS_TAB,
                     TRADER_GREEN, RUN_NAME_X, RUN_SEARCH, HH_HEROES_BG, HH_JOURNEY_BG, HH_JOURNEY_TAB, JOURNEY_BAND, SCROLL_JOURNEY,
                     SCROLL_SHOP)
from . import colours
from .phone import Box, Dialog
from .templates import Hit, Templates


class Kind(StrEnum):
    VILLAGE = "village"
    BUILDING = "building"             # a building tapped: its action bar
    OBSTACLE = "obstacle"             # an obstacle tapped: its bar with Remove (#108)
    PLACE = "place"                   # a new piece's ghost with ✗ and ✓ (#108)
    LAYOUT_COPY = "layout_copy"       # a copy link's dialog: which slot gets the layout
    EDITOR = "editor"                 # the Layout Editor's slots
    EDIT_NOTICE = "edit_notice"       # "Buildings not found … or blocked by obstacles … moved to your inventory"
    EDIT_DISCARD = "edit_discard"     # "Cancel editing?"
    EDIT_MODE = "edit_mode"           # Village Edit Mode (Remove All / Move All: never)
    BATTLE_MENU = "battle_menu"
    RANKED_JOIN = "ranked_join"       # "Join a Tournament" from Ranked Battle's card (#135)
    ARMY = "army"
    HERO_PICK = "hero_pick"           # My Army's Select Hero popup
    EQUIP_PICK = "equip_pick"         # the same popup on Select Equipment: no other hero free to swap in
    BUILDER_MENU = "builder_menu"
    POPUP = "popup"                   # any window with the red close button (info, events, offers, rewards)
    SCOUT = "scout"
    TRAIN = "train"                   # My Army's troop panel (Elixir Troops)
    SPELLS = "spells"                 # My Army's spell panel (Elixir Spells)
    CONFIRM = "confirm"               # the game's own Okay / Cancel or Yes / No question
    CHEST = "chest"                   # a reward chest opening: Skip (the reward is kept), else tapped open
    REWARD = "reward"                 # an item out of a chest: Continue
    STAR_BONUS = "star_bonus"         # Star Bonus received!: Claim
    PROFILE = "profile"               # the profile window (#105: the way to Settings; #106: achievements)
    SETTINGS = "settings"             # its Settings tab: More Settings
    MORE_SETTINGS = "more_settings"   # More Settings: Data Export's Copy (and Delete Account: never)
    UPGRADE = "upgrade"               # an upgrade window: Upgrade time, the resource Confirm
    WALL_BAR = "wall_bar"             # a wall selected from the builder menu: Upgrade More
    WALL_MULTI = "wall_multi"         # Upgrade More's bar: +10, +1, Upgrade
    WALL_CONFIRM = "wall_confirm"     # "Upgrade Walls": Okay pays (Okay/Cancel look like CONFIRM's)
    DAILY = "daily"                   # Daily Reward!: Claim (free), then its X
    CART = "cart"                     # the Loot Cart tapped: its bar with Collect (#106)
    CC_BAR = "cc_bar"                 # the Clan Castle tapped: its bar with Treasury (#105)
    TREASURY = "treasury"             # the Treasury's window: its bars, Collect
    SEASON = "season"                 # the season's track: free Claim! tiles (#106)
    TRADER = "trader"                 # the Trader's Weekly Deals: the green FREE card only (#121), X
    SHOP = "shop"                     # the shop: Offers, the axes to its end, the Free Gift's FREE only (#121), X
    HERO_HALL = "hero_hall"           # the Hero Hall's window on its Heroes tab: the Journey tab, X
    JOURNEY = "journey"               # its Journey tab: the nodes' green Claim! only, X
    STORAGE_FULL = "storage_full"     # a reward that doesn't fit: X (never "Sell for gems")
    FINISH_ITEM = "finish_item"       # "Finish now! … with Book of …?": the book's blue button (`books.py`), X
    TH_UPGRADED = "th_upgraded"       # "Town Hall Upgraded!": the boosts it gives, X
    LEAGUE = "league"                 # "You've been placed in a League!": X
    LAB = "lab"                       # the Laboratory's "Choose what to upgrade" (a tap on the Lab): X
    LAB_MENU = "lab_menu"             # the builder menu's Army Upgrades tab: research rows (#105)
    RESEARCHING = "researching"       # a research's window after Confirm: Finish Now (gems) where Confirm was, X
    MENU_FILTER = "menu_filter"       # the builder menu's filter popup: toggles, closed by its button
    BUSY = "busy"                     # "All builders are busy!" (finish one for gems): X
    NEED_MORE = "need_more"           # "You need more <resource>" (buy the missing loot for gems): X
    PASS_AD = "pass_ad"               # a new season's Gold Pass ad (CHF button): X only
    CHOOSE = "choose"                 # a season tile's "Choose your reward!": the side with room, else X
    TH_WARNING = "th_warning"         # "Before you upgrade...": Cancel / Continue (the TH; Dev's yes = Continue)
    LOCKED = "locked"                 # Upgrade Locked: what must be built first (Okay)
    TUTORIAL = "tutorial"             # a guide's speech bubble (tapped inside) or an event's explainer (Continue), #137
    RANKED_CONFIRM = "ranked_confirm"   # "Confirm Attack": one of the week's Ranked attacks (#135)
    RANKED_SCOUT = "ranked_scout"     # Ranked's base before the battle starts: Surrender, no Next (#135)
    BATTLE = "battle"                 # the battle running (no Next any more)
    REWARD_PICK = "reward_pick"       # an event's "Pick a Reward!" after 3 stars: a card without "Full!" (12-18)
    RESULTS = "results"               # the battle's end: stars, loot gained, Return Home
    DEFENSE = "defense"               # an attack on us, watched to its end: its stars, the loot it took, Return Home
    ATTACKED = "attacked"             # an attack on us still running: nothing to tap, its results come
    INACTIVITY = "inactivity"         # dialogs (#102)
    CONNECTION_LOST = "connection_lost"
    ANOTHER_DEVICE = "another_device"
    MAINTENANCE = "maintenance"
    UPDATE = "update_required"
    DIALOG = "dialog"                 # a native dialog we don't know
    OTHER_APP = "other_app"
    UNKNOWN = "unknown"


# Popups left only by their own X (each draws its own: popup_close scores low on it), known by their marks. Their
# rule (before POPUP), tap and way out come from here. Nothing else on them is ever tapped (gems, CHF), but Storage
# Full's Sell for gems with `gems=True` (`GEMS`: the season flow, BUDDY_FARMER_SELL_FULL on).
CLOSED_BY_X: dict[Kind, tuple[tuple[str, ...], str]] = {
    Kind.STORAGE_FULL: (("storage_title",), "storage_close"),
    Kind.TH_UPGRADED: (("thup_title",), "thup_close"),
    Kind.LEAGUE: (("league_title",), "league_close"),
    Kind.LAB: (("lab_title",), "lab_close"),
    Kind.RESEARCHING: (("research_left",), "popup_close"),
    Kind.BUSY: (("busy_title",), "busy_close"),
    Kind.NEED_MORE: (("need_title",), "need_close"),
    Kind.PASS_AD: (("passad_icon", "passad_close"), "passad_close"),   # its title changes each season
    Kind.TREASURY: (("treasury_title",), "treasury_close"),
    Kind.TRADER: (("trader_title",), "trader_close"),
    Kind.RANKED_JOIN: (("join_title",), "join_close"),   # + its Join (`join`, farm)
}

# The game's screens by their marks, most specific first: menus with their own red X before any popup, a popup
# before the village it covers.
RULES: list[tuple[Kind, tuple[str, ...]]] = [
    (Kind.MAINTENANCE, ("maint_banner",)),               # in-game, over its news (the dialog's: `DIALOGS`)
    (Kind.TUTORIAL, ("tut_bubble", "tut_bubble_r")),     # over windows and the village alike (#137): `_ornaments`
    (Kind.TUTORIAL, ("tut_card", "tut_card_r")),         # a bubble with a picture
    (Kind.EDIT_DISCARD, ("discard_title",)),             # its Okay / Cancel look like CONFIRM's
    (Kind.RANKED_CONFIRM, ("rconfirm_title", "rconfirm_attack")),   # over My Army
    (Kind.WALL_CONFIRM, ("walls_title",)),
    (Kind.FINISH_ITEM, ("finish_title", "finish_close")),   # over the builder menu and the hero's window: first
    # over the builder menu: before it. The labels change colour: "Add Wall" red once the level's last wall is
    # selected, "Remove Wall" white once more than one is (12-01 18:26: all 7 selected, the bar read as the menu and
    # the walls were left). One of them is white unless a level's only wall is selected
    (Kind.WALL_MULTI, ("wall_add", "wall_upgrade")),
    (Kind.WALL_MULTI, ("wall_remove", "wall_upgrade")),
    (Kind.WALL_BAR, ("wall_more",)),
    (Kind.WALL_BAR, ("wall_more_off",)),   # the level's only wall: nothing more to select (12-02)
    (Kind.TH_WARNING, ("th_warning",)),
    (Kind.DAILY, ("daily_title",)),
    (Kind.CONFIRM, ("confirm_okay", "confirm_cancel")),   # over My Army: first
    (Kind.CONFIRM, ("confirm_yes", "confirm_no")),
    (Kind.CHEST, ("chest_skip",)),
    (Kind.CHEST, ("chest_tap",)),
    (Kind.CHEST, ("chest_scene",)),
    (Kind.CHEST, ("room_tap",)),
    (Kind.REWARD, ("reward_continue",)),
    (Kind.REWARD, ("room_continue",)),
    (Kind.REWARD, ("hog_title",)),
    (Kind.CHEST, ("room_scene",)),            # the bare room: after its rewards (dimmed behind them)
    (Kind.CHEST, ("room_scene2",)),           # the season chests' hall, Tap! hidden by a hammer's swing
    (Kind.STAR_BONUS, ("bonus_claim",)),
    (Kind.TUTORIAL, ("tut_continue",)),       # an event's explainer over its window (its X): after REWARD's Continues
    (Kind.TRAIN, ("train_label",)),
    (Kind.SPELLS, ("spell_label",)),
    (Kind.HERO_PICK, ("hero_pick_title",)),   # over My Army
    (Kind.EQUIP_PICK, ("equip_pick_title",)),
    (Kind.ARMY, ("army_tab",)),
    (Kind.UPGRADE, ("upgrade_time", "upgrade_confirm")),   # over the builder menu: first; Info shows Upgrade time too
    (Kind.LOCKED, ("locked_title",)),
    (Kind.MORE_SETTINGS, ("profile_inbox", "settings_back")),
    (Kind.SETTINGS, ("profile_inbox", "settings_more")),
    (Kind.PROFILE, ("profile_inbox",)),
    (Kind.MENU_FILTER, ("filter_heading", "filter_sorting")),   # over the builder menu: first
    (Kind.BUILDER_MENU, ("builder_title",)),
    (Kind.LAB_MENU, ("lab_menu_title",)),
    (Kind.BATTLE_MENU, ("battle_find",)),
    (Kind.REWARD_PICK, ("reward_pick_title",)),   # over the battle's end: first
    (Kind.SCOUT, ("scout_next", "scout_end")),
    (Kind.BATTLE, ("battle_damage", "scout_end")),
    (Kind.BATTLE, ("battle_damage", "battle_surrender")),   # troops down, no star yet
    # Ranked's base (#135, 12-18 23:34): "Battle starts in", Surrender (red, End Battle's place: the regular scout
    # view has End Battle) and no Next; its loot where the scout view's is. After the battles' rules: once the
    # battle runs, Overall Damage shows beside the same Surrender
    (Kind.RANKED_SCOUT, ("battle_surrender",)),
    (Kind.RESULTS, ("results_home",)),
    (Kind.DEFENSE, ("defense_home", "defense_loot")),
    (Kind.ATTACKED, ("attack_banner",)),   # after DEFENSE: the results win if both show
    *((k, marks) for k, (marks, _) in CLOSED_BY_X.items()),   # popups with their own X: before POPUP
    (Kind.LEAGUE, ("league_promoted",)),   # the league window's other title (12-07): the same X
    (Kind.CHOOSE, ("choose_title",)),
    (Kind.SEASON, ("season_bank",)),
    (Kind.JOURNEY, ("hh_journey", "hh_close")),   # HERO_HALL unless its tab is the open one (`_tab`); X: before POPUP
    (Kind.JOURNEY, ("hh_journey2", "hh_close")),
    (Kind.SHOP, ("shop_tab", "shop_close")),     # one of the first two tabs unselected: never both open
    (Kind.SHOP, ("shop_tab2", "shop_close")),
    (Kind.POPUP, ("popup_close",)),
    (Kind.LAYOUT_COPY, ("editor_title", "copy_hint")),
    (Kind.EDITOR, ("editor_title", "editor_home")),
    (Kind.EDIT_NOTICE, ("notice_title",)),
    (Kind.EDIT_MODE, ("edit_title", "edit_cancel")),
    (Kind.PLACE, ("place_cancel", "place_ok")),
    (Kind.PLACE, ("place_cancel", "place_grey")),
    (Kind.CART, ("village_battle", "cart_title")),
    (Kind.CC_BAR, ("village_battle", "cc_title")),   # before BUILDING: its bar has Info too
    (Kind.OBSTACLE, ("village_battle", "bar_remove")),
    (Kind.BUILDING, ("village_battle", "bar_info")),
    (Kind.VILLAGE, ("village_battle", "village_build")),
]

# Native dialogs by words in their title (⚠️ only the first two seen so far, #102; the rest are guesses that an
# unknown title turns into DIALOG → hold, never a tap).
DIALOGS: list[tuple[Kind, tuple[str, ...]]] = [
    (Kind.INACTIVITY, ("anyone there",)),
    (Kind.CONNECTION_LOST, ("connection lost",)),
    (Kind.ANOTHER_DEVICE, ("another device",)),
    (Kind.MAINTENANCE, ("maintenance",)),
    (Kind.UPDATE, ("update",)),
]
DIALOG_BUTTONS: dict[Kind, tuple[str, ...]] = {   # the only buttons tapped in a dialog
    Kind.INACTIVITY: ("RELOAD GAME",),
    Kind.CONNECTION_LOST: ("TRY AGAIN", "RELOAD GAME"),
}

# Per screen: action → the mark whose match is tapped, or a fixed box. Anything else is refused.
# the heroes' cards in the battle bar, when they're in the army and not upgrading (#134)
HEROES = {"king": "slot_king", "queen": "slot_queen", "prince": "slot_prince"}
ABILITIES = {f"{h}_ability": f"slot_{h}_up" for h in HEROES}   # his card once he's down (#134)
TAPS: dict[Kind, dict[str, str | Box]] = {
    Kind.VILLAGE: {"battle": "village_battle", "build": "village_build", "builders": NUMBERS["builders"],
                   "grass": VILLAGE_GRASS, "collect_gold": "bubble_gold", "collect_elixir": "bubble_elixir",
                   "profile": PROFILE, "cart": "cart", "season": "hud_season", "collect_dark": "bubble_dark",
                   "clan_castle": "cc", "clan_castle_empty": "cc_empty", "trader": "trader", "shop": "hud_shop_free",
                   "hero_hall": "hero_hall", "point": "tut_arrow"},   # `point`: the session's, after a bubble
    Kind.TUTORIAL: {"next": "tut_bubble", "next_card": "tut_card", "continue": "tut_continue"},
    Kind.CART: {"collect": "cart_collect", "grass": VILLAGE_GRASS},
    Kind.CC_BAR: {"treasury": "bar_treasury", "grass": VILLAGE_GRASS},
    Kind.SEASON: {"close": "season_close"},     # + "claim_tile" at a green tile (`target(…, at=)`)
    Kind.HERO_HALL: {"close": "hh_close", "journey": HH_JOURNEY_TAB},
    Kind.JOURNEY: {"close": "hh_close"},        # + "claim_node" at a green Claim! (`target(…, at=)`)
    **{k: {"close": x} for k, (_, x) in CLOSED_BY_X.items()},
    Kind.TREASURY: {"close": "treasury_close", "collect": "treasury_collect"},
    Kind.TRADER: {"close": "trader_close", "claim": "trader_free"},   # `_free`: only on its green card
    Kind.SHOP: {"close": "shop_close", "offers": SHOP_OFFERS_TAB, "claim": "shop_free",
                "gift": "shop_gift", "on_offers": "shop_offers", "tab": "shop_tab", "tab2": "shop_tab2"},   # `_free`: the gift's FREE only
    Kind.STORAGE_FULL: {"close": "storage_close", "sell": "storage_sell"},
    Kind.CHOOSE: {"close": "choose_close", "gold": CHOICE_PICK["gold"], "elixir": CHOICE_PICK["elixir"]},
    # achievements (#106): My Profile's tab, its Home Village list (looked for, never tapped), Claim Reward
    Kind.PROFILE: {"settings": SETTINGS_TAB, "close": "profile_close", "mine": MY_PROFILE_TAB,
                   "village": "profile_village", "claim": "ach_claim"},
    Kind.SETTINGS: {"more": "settings_more", "close": "profile_close", "mine": MY_PROFILE_TAB},
    Kind.MORE_SETTINGS: {"copy": "export_row", "close": "profile_close", "mine": MY_PROFILE_TAB},
    Kind.LOCKED: {"close": LOCKED_OKAY},
    Kind.WALL_BAR: {"more": "wall_more", "upgrade_gold": "wall_upgrade_gold", "upgrade_elixir": "wall_upgrade_elixir",
                    "close": "builder_close"},   # the Upgrades derived: `_wall_upgrades`
    Kind.WALL_MULTI: {"add10": "wall_add10", "add1": "wall_add1", "upgrade_gold": "wall_upgrade_gold",
                      "upgrade_elixir": "wall_upgrade_elixir", "close": "builder_close"},   # derived: `_wall_multi`
    Kind.WALL_CONFIRM: {"okay": WALLS_OKAY, "cancel": WALLS_CANCEL},
    Kind.DAILY: {"claim": "daily_claim", "close": "daily_close"},
    Kind.TH_WARNING: {"continue": TH_CONTINUE, "close": "popup_close"},
    Kind.UPGRADE: {"confirm": "upgrade_confirm", "close": "popup_close",
                   "coin_gold": "coin_gold", "coin_elixir": "coin_elixir", "coin_dark": "coin_dark"},
    Kind.BUILDING: {"info": "bar_info", "grass": VILLAGE_GRASS, "hero_hall": "bar_hero_hall"},
    Kind.OBSTACLE: {"remove": "bar_remove", "grass": VILLAGE_GRASS},
    Kind.PLACE: {"ok": "place_ok", "cancel": "place_cancel", "blocked": "place_grey"},
    Kind.LAYOUT_COPY: {"slot2": COPY_SLOTS[2], "slot3": COPY_SLOTS[3], "close": COPY_CANCEL},
    Kind.EDITOR: {"close": EDITOR_CLOSE, "activate": SET_ACTIVE},
    Kind.EDIT_NOTICE: {"okay": NOTICE_OKAY},
    Kind.EDIT_MODE: {"cancel": "edit_cancel", "save": "edit_save"},
    Kind.EDIT_DISCARD: {"okay": DISCARD_OKAY},
    Kind.BATTLE_MENU: {"close": VILLAGE_GRASS, "find": "battle_find", "ranked_join": "ranked_join",
                       "ranked_signed": "ranked_signed"},   # Ranked's card (#135)
    Kind.ARMY: {"close": "army_close", "attack": "army_attack",   # Attack! only when Find a Match opened it
                "bin_troops": "troop_bin", "bin_spells": "spell_bin", "edit_troops": TROOPS_EDIT,
                "edit_spells": SPELLS_EDIT, "has_dragon": "army_dragon", "has_rage": "army_rage",
                "has_poison": "army_poison", "heroes": HERO_SLOT},
    Kind.HERO_PICK: {"close": PICK_CLOSE, **{f"pick{i}": f"pick{i}" for i in range(len(HERO_TICKS))}},   # derived
    Kind.EQUIP_PICK: {"close": PICK_CLOSE},
    Kind.CONFIRM: {"okay": "confirm_okay", "cancel": "confirm_cancel", "yes": "confirm_yes", "no": "confirm_no",
                   "troops": "confirm_troops", "spells": "confirm_spells", "chest": "confirm_chest",
                   "end_q": "confirm_end", "end_okay": "confirm_okay",
                   "collect_q": "confirm_collect", "collect_okay": "confirm_okay"},
    Kind.CHEST: {"skip": "chest_skip", "open": CHEST_BODY},
    Kind.REWARD: {"continue": "reward_continue", "continue_room": "room_continue", "continue_hog": "hog_continue"},
    Kind.STAR_BONUS: {"claim": "bonus_claim"},
    Kind.TRAIN: {"dragon": "train_dragon", "close": TRAIN_CLOSE},
    Kind.SPELLS: {"rage": "spell_rage", "poison": "spell_poison", "close": SPELL_CLOSE},
    Kind.BUILDER_MENU: {"close": "builder_close", "hut": "new_builders_hut", "row_wall": "row_wall",
                        "filter": FILTER_BUTTON, "tab_lab": TAB_LAB,
                        "book": "book_bar", "selected": "bar_cancel",   # a running row's building selected (#106)
                        **{row_mark(n): row_mark(n) for n in ROW_NAMES}},
    Kind.MENU_FILTER: {"close": FILTER_BUTTON, **FILTERS},   # toggles: free, they only sort the list
    Kind.LAB_MENU: {"close": "builder_close", **{row_mark(n): row_mark(n) for n in LAB_ROWS}},
    Kind.POPUP: {"close": "popup_close"},
    # the books (#106): a Book of Building / Heroes on its own popup, only on its own picture (`books.use`)
    Kind.FINISH_ITEM: {"close": "finish_close", "use_building": "finish_building", "use_hero": "finish_hero"},
    Kind.SCOUT: {"end": "scout_end", "next": "scout_next", "dragons": "slot_dragon", "rage": "slot_rage",
                "poison": "slot_poison", **HEROES},
    Kind.RANKED_SCOUT: {"dragons": "slot_dragon", "rage": "slot_rage", "poison": "slot_poison",
                        **HEROES},   # no Next: Ranked gives one base (#135); never Surrender
    Kind.RESULTS: {"home": "results_home"},
    Kind.REWARD_PICK: {f"card{i}": b for i, b in enumerate(REWARD_PICK_CARDS)},
    Kind.DEFENSE: {"home": "defense_home"},
    Kind.BATTLE: {"end": "scout_end", "dragons": "slot_dragon", "rage": "slot_rage", "poison": "slot_poison",
                  **HEROES, **ABILITIES},   # never Surrender
}
FARM = {(Kind.BATTLE_MENU, "find"), (Kind.ARMY, "attack"), (Kind.SCOUT, "next"),
        (Kind.ARMY, "bin_troops"), (Kind.ARMY, "bin_spells"), (Kind.ARMY, "edit_troops"), (Kind.ARMY, "edit_spells"),
        (Kind.CONFIRM, "okay"), (Kind.TRAIN, "dragon"), (Kind.SPELLS, "rage"), (Kind.SPELLS, "poison"),
        (Kind.SCOUT, "dragons"), (Kind.SCOUT, "rage"), (Kind.SCOUT, "poison"), (Kind.BATTLE, "dragons"),
        (Kind.BATTLE, "rage"), (Kind.BATTLE, "poison"), (Kind.ARMY, "heroes"),
        *((Kind.HERO_PICK, f"pick{i}") for i in range(len(HERO_TICKS))),
        *((k, h) for k in (Kind.SCOUT, Kind.BATTLE) for h in HEROES), *((Kind.BATTLE, a) for a in ABILITIES)}
# Spending (#105): a builder menu row opens its upgrade window, Confirm pays. Refused unless the caller upgrades.
SPEND = {(Kind.WALL_CONFIRM, "okay"), (Kind.WALL_MULTI, "upgrade_gold"), (Kind.WALL_MULTI, "upgrade_elixir"),
         (Kind.WALL_BAR, "upgrade_gold"), (Kind.WALL_BAR, "upgrade_elixir"),
         (Kind.BUILDER_MENU, "row_wall"), (Kind.EDITOR, "activate"), (Kind.EDIT_MODE, "save"), (Kind.UPGRADE, "confirm"), (Kind.TH_WARNING, "continue"), (Kind.OBSTACLE, "remove"), (Kind.PLACE, "ok"), (Kind.BUILDER_MENU, "new")} | {(Kind.BUILDER_MENU, row_mark(n)) for n in ROW_NAMES}
SPEND |= {(Kind.LAB_MENU, row_mark(n)) for n in LAB_ROWS}
TAPS[Kind.RANKED_JOIN]["join"] = "join_go"   # Ranked's weekly sign-up (#135)
FARM |= {(Kind.BATTLE_MENU, "ranked_join"), (Kind.RANKED_JOIN, "join")}
TAPS[Kind.BATTLE_MENU]["ranked_find"] = "ranked_find"   # Ranked's attack (#135): free, one of the week's
TAPS[Kind.RANKED_CONFIRM] = {"cancel": RCONFIRM_CANCEL, "attack": "rconfirm_attack"}   # attack: farm, its flow only
FARM |= {(Kind.BATTLE_MENU, "ranked_find"), (Kind.RANKED_CONFIRM, "attack"), *((Kind.RANKED_SCOUT, a) for a in TAPS[Kind.RANKED_SCOUT])}
TAPS[Kind.RESEARCHING]["book"] = "book_hero"   # a hero's running upgrade, its window (#106)
# the books (#106): a held item spent, so only for the caller that means to (`books.py`)
SPEND |= {(Kind.BUILDER_MENU, "book"), (Kind.RESEARCHING, "book"), (Kind.FINISH_ITEM, "use_building"),
          (Kind.FINISH_ITEM, "use_hero")}
# Gems in or out: refused unless the caller passes `gems=True` (a reward sold, Dev 2026-12-03)
GEMS = {(Kind.STORAGE_FULL, "sell")}
LOOKS = {"ranked_signed", "selected", "gift", "on_offers", "tab", "tab2", "village", "has_dragon", "has_rage", "has_poison", "troops", "spells", "chest", "end_q", "coin_gold", "coin_elixir", "coin_dark", "blocked", "hut", "collect_q"}   # never tapped
# Lists scrolled by one stroke from row text to row text (no tap: it moves). Nowhere else.
SCROLLS = {Kind.MORE_SETTINGS: SCROLL_SETTINGS, Kind.BUILDER_MENU: SCROLL_BUILDERS, Kind.LAB_MENU: SCROLL_BUILDERS,
           Kind.SEASON: SCROLL_SEASON, Kind.JOURNEY: SCROLL_JOURNEY, Kind.SHOP: SCROLL_SHOP}
DROPS = {Kind.SCOUT, Kind.RANKED_SCOUT, Kind.BATTLE}   # where `drop` (a computed point) may go
UNDER = {"okay": ("confirm_troops", "confirm_spells"),   # the only questions a yes answers
         "yes": ("confirm_chest",),   # spend gold: only a farming session asks for these
         "end_okay": ("confirm_end",),   # End Battle? spends nothing: any session ends a battle
         "collect_okay": ("confirm_collect",)}   # the Treasury into the storages (#105): what fits, the rest stays


# Screens met outside a flow (a reload mid-flow, a popup, Dev's own taps): how a session leaves them. The first of
# the actions `target()` allows is tapped after a `human` delay of that kind; a counter bounds a loop (popups that
# keep coming, rewards that never end). None allowed → a hold. Battles, dialogs and the village are the session's.
LEAVE: dict[Kind, tuple[tuple[str, ...], str, str | None]] = {
    Kind.POPUP: (("close",), "read", "popups"),
    Kind.BUILDING: (("grass",), "read", None),
    Kind.CART: (("grass",), "read", None),
    Kind.CC_BAR: (("grass",), "read", None),
    Kind.SEASON: (("close",), "read", None),
    Kind.HERO_HALL: (("close",), "read", None),
    Kind.JOURNEY: (("close",), "read", None),
    Kind.SHOP: (("close",), "read", None),
    **{k: (("close",), "read", None) for k in CLOSED_BY_X},
    Kind.CHOOSE: (("close",), "read", None),
    Kind.HERO_PICK: (("close",), "read", None),
    Kind.EQUIP_PICK: (("close",), "read", None),
    Kind.OBSTACLE: (("grass",), "read", None),
    **{k: (("close",), "read", None) for k in (
        Kind.BATTLE_MENU, Kind.ARMY, Kind.BUILDER_MENU, Kind.PROFILE, Kind.SETTINGS, Kind.MORE_SETTINGS,
        Kind.UPGRADE, Kind.LOCKED, Kind.TH_WARNING, Kind.WALL_BAR, Kind.WALL_MULTI, Kind.LAYOUT_COPY, Kind.EDITOR,
        Kind.MENU_FILTER, Kind.LAB_MENU)},
    # the Layout Editor: out without saving, never a slot made active
    Kind.EDIT_NOTICE: (("okay",), "read", None),
    Kind.EDIT_MODE: (("cancel",), "read", None),
    Kind.EDIT_DISCARD: (("okay",), "read", None),
    Kind.WALL_CONFIRM: (("cancel",), "read", None),            # never paid outside the wall flow
    Kind.FINISH_ITEM: (("close",), "read", None),              # a book never used outside its flow
    Kind.RANKED_CONFIRM: (("cancel",), "read", None),          # a Ranked attack only from its flow (#135)
    Kind.PLACE: (("cancel",), "read", None),                   # a ghost left over (a hold): ✗, never ✓ (it pays)
    # rewards: claimed, the chest tapped open (Dev 12-12: each tap swings a hammer that can raise its rarity, 4 taps
    # took a season chest Common → Rare; Skip would give that up), Continue
    Kind.DAILY: (("claim", "close"), "read", "rewards"),
    Kind.CHEST: (("open", "skip"), "tap", "rewards"),
    Kind.REWARD: (("continue", "continue_room", "continue_hog"), "read", "rewards"),
    Kind.STAR_BONUS: (("claim",), "read", "rewards"),
    Kind.TUTORIAL: (("next", "next_card", "continue"), "read", "tutorial"),   # a guide's lines tapped through (#137)
    Kind.CONFIRM: (("yes", "end_okay", "cancel", "no"), "read", None),   # Yes/Okay only under their titles (UNDER)
    Kind.RESULTS: (("home",), "read", None),                   # a raid's own results are read in its flow
    Kind.DEFENSE: (("home",), "read", None),                   # `_step` reads it first (`Session._defense`)
    Kind.SCOUT: (("end",), "read", None),                      # a scout outside a sitting, a battle that started
    Kind.BATTLE: (("end",), "read", None),                     # by itself: left (troops down: see session)
}


class Forbidden(RuntimeError):
    """A tap the allowlist doesn't have: a bug, never tapped."""


@dataclass
class Screen:
    kind: Kind
    hits: dict[str, Hit] = field(default_factory=dict)
    dialog: Dialog | None = None
    scores: dict[str, float] = field(default_factory=dict)   # every mark tried: for --cmd look and logs

    def same(self, other: "Screen") -> bool:
        """Two reads agree: same kind, same dialog, same optional marks seen."""
        return (self.kind == other.kind and set(self.hits) == set(other.hits)
                and (self.dialog.title if self.dialog else None) == (other.dialog.title if other.dialog else None))


def classify_dialog(d: Dialog) -> Kind:
    title = d.title.lower()
    for kind, words in DIALOGS:
        if any(w in title for w in words):
            return kind
    return Kind.DIALOG


def _pair(cancel: Hit, ok: Hit) -> bool:
    """A ghost's ✗ and ✓ sit side by side, at one zoom: anything else is two look-alikes apart."""
    if ok.scale != cancel.scale:
        return False
    k = cancel.scale
    dx, dy = ok.box.x - cancel.box.x, ok.box.y - cancel.box.y
    return PLACE_DX[0] * k <= dx <= PLACE_DX[1] * k and abs(dy) <= PLACE_DY * k


def _ornaments(left: Hit, right: Hit) -> bool:
    """A guide's bubble: its two top ornaments one bubble's width apart, level (#137)."""
    dx, dy = right.box.x - left.box.x - TUTORIAL_DX, right.box.y - left.box.y
    return abs(dx) <= TUTORIAL_SLACK[0] and abs(dy) <= TUTORIAL_SLACK[1]


def _wall_multi(screen: Screen, frame: np.ndarray, tpl: Templates) -> None:
    """The multi bar's buttons by what they say, not their pictures (the wall's level): Remove, +10, +1, Upgrade.
    The +1 is the rightmost "Add Wall", the +10 the one left of it. Fewer than 10 left: the +10's label turns red
    (no match); only a few left: the game drops the +10 (2026-12-01, 5 walls at level 2). Each Upgrade by its coin
    (from level 4 one per resource)."""
    adds = sorted(tpl.find_all("wall_add", frame), key=lambda h: h.box.x)
    if adds:
        screen.hits["wall_add1"] = adds[-1]
    if len(adds) >= 2 and abs(adds[-2].box.y - adds[-1].box.y) < 20:
        screen.hits["wall_add10"] = adds[-2]
    _wall_upgrades(screen, frame, tpl, "wall_upgrade", WALL_COIN)


def _wall_upgrades(screen: Screen, frame: np.ndarray, tpl: Templates, mark: str, c: Box) -> None:
    """A wall bar's Upgrades, each by its coin `c` (relative to the mark; from level 4 one per resource)."""
    for h in tpl.find_all(mark, frame):
        r = colours.coin(frame, Box(h.box.x + c.x, h.box.y + c.y, c.w, c.h))
        if r is not None and f"wall_upgrade_{r}" not in screen.hits:
            screen.hits[f"wall_upgrade_{r}"] = h


def _free(screen: Screen, frame: np.ndarray) -> None:
    """A free claim is kept only where it is one (#121): the Trader's FREE on a green card (a sold one is beige with
    FREE still on it), the shop's FREE right under "Free Gift!" (every other card there costs gems or money)."""
    if screen.kind == Kind.TRADER and (h := screen.hits.get("trader_free")) is not None:
        g = TRADER_GREEN
        if not colours.is_green(frame, Box(h.box.x + g.x, h.box.y + g.y, g.w, g.h)):
            del screen.hits["trader_free"]
    if screen.kind == Kind.SHOP and (h := screen.hits.get("shop_free")) is not None:
        gift = screen.hits.get("shop_gift")
        dy, off = GIFT_FREE
        if (gift is None or abs(h.box.center[0] - gift.box.center[0]) > off
                or abs(h.box.y - gift.box.y - dy) > off):
            del screen.hits["shop_free"]


def pick_dx(screen: Screen) -> int:
    """How far Select Hero sits from where its title was cut (the Hero Hall's slot count moves it)."""
    return screen.hits["hero_pick_title"].box.x - MARKS["hero_pick_title"].box.x


def shifted(b: Box, dx: int) -> Box:
    return Box(b.x + dx, b.y, b.w, b.h)


def _hero_ticks(screen: Screen) -> None:
    """Select Hero's tick boxes as hits, moved with the popup."""
    dx = pick_dx(screen)
    for i, b in enumerate(HERO_TICKS):
        screen.hits[f"pick{i}"] = Hit(1.0, shifted(b, dx))


def classify(frame: np.ndarray | None, tpl: Templates, dialog: Dialog | None = None,
             in_front: bool = True) -> Screen:
    if not in_front:
        return Screen(Kind.OTHER_APP)
    if dialog is not None:
        return Screen(classify_dialog(dialog), dialog=dialog)
    if frame is None:
        return Screen(Kind.UNKNOWN)
    hits: dict[str, Hit] = {}
    scores: dict[str, float] = {}

    def has(name: str) -> bool:
        if name not in scores:
            h = tpl.match(name, frame)
            scores[name] = round(h.score, 3) if h else -1.0
            if h is not None and h.score >= MARKS[name].threshold:
                hits[name] = h
        return name in hits
    for kind, marks in RULES:
        if all(has(m) for m in marks):
            if kind == Kind.PLACE and not _pair(hits[marks[0]], hits[marks[1]]):
                continue
            if kind == Kind.TUTORIAL and len(marks) == 2 and not _ornaments(hits[marks[0]], hits[marks[1]]):
                continue
            # every mark a tap here needs is looked for too: the menus are known by their title, closed by their X
            taps = {m for m in TAPS.get(kind, {}).values() if isinstance(m, str) and has(m)}
            screen = Screen(kind, {k: v for k, v in hits.items() if k in marks or k in taps}, scores=scores)
            if kind == Kind.WALL_MULTI:
                _wall_multi(screen, frame, tpl)
            elif kind == Kind.WALL_BAR:   # the level's only wall: one hammer each (two on the multi bar's)
                _wall_upgrades(screen, frame, tpl, "wall_upgrade_one", WALL_ONE_COIN)
            elif kind == Kind.HERO_PICK:
                _hero_ticks(screen)
            elif kind in (Kind.TRADER, Kind.SHOP):
                _free(screen, frame)
            elif kind == Kind.JOURNEY and not colours.brighter(frame, HH_JOURNEY_BG, HH_HEROES_BG):
                screen.kind = Kind.HERO_HALL   # the Heroes tab open
            return screen
    return Screen(Kind.UNKNOWN, scores=scores)


def _in_names(at: tuple[int, int]) -> bool:
    """A point on the builder menu's rows, where their names start (a row tapped at its name)."""
    return ROW_SEARCH.x <= at[0] < ROW_SEARCH.x + 200 and ROW_SEARCH.y <= at[1] < ROW_SEARCH.y + ROW_SEARCH.h


def target(screen: Screen, action: str, farm: bool = False, at: tuple[int, int] | None = None,
           spend: bool = False, gems: bool = False) -> Box:
    """Where `action` may be tapped on this screen; `Forbidden` if nowhere, a `FARM` action without `farm` or a
    `SPEND` action without `spend`.
    `drop` taps `at` (full px), farming only, in a scout or battle view, off the HUD's buttons."""
    if screen.dialog is not None:
        allowed = DIALOG_BUTTONS.get(screen.kind, ())
        if action in allowed and action in screen.dialog.buttons:
            return screen.dialog.buttons[action]
        raise Forbidden(f"{screen.kind}: no button {action!r} allowed")
    if action == "spot":   # an obstacle's place (#108): on the village's playfield, off its HUD
        if screen.kind != Kind.VILLAGE or at is None or not on_playfield(*at):
            raise Forbidden(f"{screen.kind}: spot at {at} isn't allowed")
        return Box(at[0] - 6, at[1] - 6, 13, 13)
    if action == "point" and screen.kind == Kind.VILLAGE and "tut_arrow" in screen.hits:   # a guide's arrow (#137)
        a = screen.hits["tut_arrow"].box
        t = MARKS["tut_arrow"].tap
        b = Box(a.x + t.x, a.y + t.y, t.w, t.h)
        if not on_playfield(*b.center):   # under an arrow over the HUD: a button, never tapped this way
            raise Forbidden(f"village: the arrow points off the playfield at {b.center}")
        return b
    if action == "open_grass":   # a bar (or Remove's Cancel) left on grass the frame showed (`at`), off the HUD (#108)
        if screen.kind not in (Kind.OBSTACLE, Kind.BUILDING, Kind.VILLAGE) or at is None or not on_playfield(*at):
            raise Forbidden(f"{screen.kind}: open_grass at {at} isn't allowed")
        return Box(at[0] - 10, at[1] - 10, 21, 21)
    if action == "new":   # a new piece's row at its "New" (`at`: that mark's centre), never the Builder's Hut's
        if (screen.kind != Kind.BUILDER_MENU or at is None or not spend
                or not _in_names(at)):
            raise Forbidden(f"{screen.kind}: new at {at} isn't allowed")
        hut = screen.hits.get("new_builders_hut")
        if hut is not None and abs(hut.box.center[1] + NEW_NAME_DY - at[1]) < 20:
            raise Forbidden("the Builder's Hut costs gems")
        return Box(at[0] - 10, at[1] - 30, 120, 40)   # the row's name and "New"
    if action == "row_wall" and at is not None:   # one of the per-level "Wall x N" rows (`walls.py` read its price)
        if (screen.kind != Kind.BUILDER_MENU or not spend
                or not _in_names(at)):
            raise Forbidden(f"{screen.kind}: row_wall at {at} isn't allowed")
        return Box(at[0] - 40, at[1] - 12, 100, 25)
    if action == "run_row":   # a running upgrade's row (#106, `books.py`): on its name, among the top rows' clocks
        if (screen.kind != Kind.BUILDER_MENU or at is None or not spend or at[0] != RUN_NAME_X
                or not RUN_SEARCH.y <= at[1] < RUN_SEARCH.y + RUN_SEARCH.h):
            raise Forbidden(f"{screen.kind}: run_row at {at} isn't allowed")
        return Box(at[0] - 40, at[1] - 12, 100, 25)
    if action == "buy_hut":   # the one gem spend (#106): the Builder's Hut row, after Dev's yes (`huts.py`)
        hut = screen.hits.get("new_builders_hut")
        if (screen.kind != Kind.BUILDER_MENU or not gems or hut is None or at is None
                or abs(at[0] - hut.box.center[0]) > 60 or abs(at[1] - hut.box.center[1]) > NEW_NAME_DY):
            raise Forbidden(f"{screen.kind}: buy_hut at {at} isn't allowed")
        return Box(at[0] - 50, at[1] - 12, 101, 25)
    if action == "claim_tile":   # a free reward on the season's track (#106): its Claim! (`at`), only in the free row
        b = CLAIM_BAND
        if (screen.kind != Kind.SEASON or at is None
                or not (b.x <= at[0] < b.x + b.w and b.y <= at[1] < b.y + b.h)):
            raise Forbidden(f"{screen.kind}: claim_tile at {at} isn't allowed")
        return Box(at[0] - 40, at[1] - 14, 81, 29)
    if action == "claim_node":   # a Journey reward's Claim! (`at`: a green button's centre), only in their band
        b = JOURNEY_BAND
        if (screen.kind != Kind.JOURNEY or at is None
                or not (b.x <= at[0] < b.x + b.w and b.y <= at[1] < b.y + b.h)):
            raise Forbidden(f"{screen.kind}: claim_node at {at} isn't allowed")
        return Box(at[0] - 60, at[1] - 18, 121, 37)
    if action == "drop":
        from .deploy import in_hud
        if not farm or screen.kind not in DROPS or at is None or in_hud(*at):
            raise Forbidden(f"{screen.kind}: drop at {at} isn't allowed")
        return Box(at[0] - 6, at[1] - 6, 13, 13)
    if action == "offers" and screen.kind == Kind.SHOP:   # 5 tabs right of the sword's: found from its hit or the gems'
        for m in ("shop_tab", "shop_tab2"):
            if m in screen.hits:
                o = SHOP_OFFERS_TAB
                return Box(o.x + screen.hits[m].box.x - MARKS[m].box.x, o.y, o.w, o.h)
        raise Forbidden("shop: no tab to find Offers from")
    spec = TAPS.get(screen.kind, {}).get(action)
    if (spec is None or action in LOOKS or ((screen.kind, action) in FARM and not farm)
            or ((screen.kind, action) in SPEND and not spend) or ((screen.kind, action) in GEMS and not gems)):
        raise Forbidden(f"{screen.kind}: {action!r} isn't allowed")
    if screen.kind == Kind.CONFIRM and action in UNDER and not any(m in screen.hits for m in UNDER[action]):
        raise Forbidden(f"confirm: {action!r} under an unknown question")
    if isinstance(spec, Box):
        return spec
    if spec not in screen.hits:
        raise Forbidden(f"{screen.kind}: {action!r}: {spec} not on screen")
    hit, tap = screen.hits[spec].box, getattr(MARKS.get(spec), "tap", None)   # a derived hit has no mark
    return hit if tap is None else Box(hit.x + tap.x, hit.y + tap.y, tap.w, tap.h)


def stroke(screen: Screen) -> tuple[tuple[int, int], tuple[int, int]]:
    """The one scroll stroke this screen allows; `Forbidden` elsewhere."""
    if screen.dialog is not None or screen.kind not in SCROLLS:
        raise Forbidden(f"{screen.kind}: no scrolling here")
    return SCROLLS[screen.kind]


def actions(screen: Screen, farm: bool = False, spend: bool = False) -> list[str]:
    """The actions `target()` would allow on this screen now."""
    out = []
    names = DIALOG_BUTTONS.get(screen.kind, ()) if screen.dialog else TAPS.get(screen.kind, {})
    for a in names:
        try:
            target(screen, a, farm, spend=spend)
            out.append(a)
        except Forbidden:
            pass
    return out
