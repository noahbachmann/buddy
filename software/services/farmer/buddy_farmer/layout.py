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
    # the battle scout view
    "scout_next": Mark(Box(1900, 700, 300, 130)),
    "scout_end": Mark(Box(90, 770, 220, 66)),              # End Battle: scout view and battle
    # the battle (the scout's 30 s ran out, or troops dropped): Overall Damage instead of Next
    "battle_damage": Mark(Box(1926, 752, 240, 30)),
    "battle_surrender": Mark(Box(90, 770, 220, 66)),       # End Battle's place once troops are down, before a star
    # after a battle: the results (stars, loot gained) with Return Home
    "results_home": Mark(Box(1020, 888, 246, 92)),
}

# Numbers the reader knows (white digits on the HUD's bars), by screen.
NUMBERS: dict[str, Box] = {
    "gold": Box(1930, 34, 200, 42),
    "elixir": Box(1930, 110, 200, 42),
    "dark": Box(1930, 186, 200, 42),
    "gems": Box(1960, 262, 170, 42),
    "builders": Box(2000, 808, 94, 44),       # free/total
    "loot_gold": Box(156, 130, 194, 42),      # scout view: Available Loot
    "loot_elixir": Box(156, 190, 194, 42),
    "loot_dark": Box(156, 250, 194, 42),      # ⚠️ by the rows' 60 px step, not seen yet (a TH6 base has none)
}

# Plain places to tap that carry no meaning in the village (deselects a building, closes a menu's side).
VILLAGE_GRASS = Box(1700, 760, 160, 120)
