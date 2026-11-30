"""What the phone shows, and what may be tapped there (#103).

`classify()`: a native dialog first (from the UI tree, #102), then the game's own screens by their marks, in order:
the first rule whose marks all match wins. Nothing matches → `UNKNOWN`: the session holds, never a blind tap.
`target()` is the tap allowlist: a screen's named actions only, at the mark that was found or a fixed box. Nothing
in the shop and no gem or money button exists here (#106 adds the builder-hut purchase, the one exception). Find a
Match and Next cost gold (350 each at TH7): `FARM` actions, refused unless the caller farms (#104).
"""

from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np

from .layout import MARKS, NUMBERS, VILLAGE_GRASS
from .phone import Box, Dialog
from .templates import Hit, Templates


class Kind(StrEnum):
    VILLAGE = "village"
    BUILDING = "building"             # a building tapped: its action bar
    BATTLE_MENU = "battle_menu"
    ARMY = "army"
    BUILDER_MENU = "builder_menu"
    POPUP = "popup"                   # any window with the red close button (info, events, offers, rewards)
    SCOUT = "scout"
    BATTLE = "battle"                 # the battle running (no Next any more)
    RESULTS = "results"               # the battle's end: stars, loot gained, Return Home
    INACTIVITY = "inactivity"         # dialogs (#102)
    CONNECTION_LOST = "connection_lost"
    ANOTHER_DEVICE = "another_device"
    MAINTENANCE = "maintenance"
    UPDATE = "update_required"
    DIALOG = "dialog"                 # a native dialog we don't know
    OTHER_APP = "other_app"
    UNKNOWN = "unknown"


# The game's screens by their marks, most specific first: menus with their own red X before any popup, a popup
# before the village it covers.
RULES: list[tuple[Kind, tuple[str, ...]]] = [
    (Kind.ARMY, ("army_tab",)),
    (Kind.BUILDER_MENU, ("builder_title",)),
    (Kind.BATTLE_MENU, ("battle_find",)),
    (Kind.SCOUT, ("scout_next", "scout_end")),
    (Kind.BATTLE, ("battle_damage", "scout_end")),
    (Kind.BATTLE, ("battle_damage", "battle_surrender")),   # troops down, no star yet
    (Kind.RESULTS, ("results_home",)),
    (Kind.POPUP, ("popup_close",)),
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
TAPS: dict[Kind, dict[str, str | Box]] = {
    Kind.VILLAGE: {"battle": "village_battle", "build": "village_build", "builders": NUMBERS["builders"],
                   "grass": VILLAGE_GRASS, "collect_gold": "bubble_gold", "collect_elixir": "bubble_elixir"},
    Kind.BUILDING: {"info": "bar_info", "grass": VILLAGE_GRASS},
    Kind.BATTLE_MENU: {"close": VILLAGE_GRASS, "find": "battle_find"},
    Kind.ARMY: {"close": "army_close", "attack": "army_attack"},   # Attack! only when Find a Match opened it
    Kind.BUILDER_MENU: {"close": "builder_close"},
    Kind.POPUP: {"close": "popup_close"},
    Kind.SCOUT: {"end": "scout_end", "next": "scout_next"},
    Kind.RESULTS: {"home": "results_home"},
    Kind.BATTLE: {"end": "scout_end"},   # nothing dropped yet: End Battle goes home (attacks: #104's deploy)
}
FARM = {(Kind.BATTLE_MENU, "find"), (Kind.ARMY, "attack"), (Kind.SCOUT, "next")}   # spend gold: only a farming session asks for these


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
            # every mark a tap here needs is looked for too: the menus are known by their title, closed by their X
            taps = {m for m in TAPS.get(kind, {}).values() if isinstance(m, str) and has(m)}
            return Screen(kind, {k: v for k, v in hits.items() if k in marks or k in taps}, scores=scores)
    return Screen(Kind.UNKNOWN, scores=scores)


def target(screen: Screen, action: str, farm: bool = False) -> Box:
    """Where `action` may be tapped on this screen; `Forbidden` if nowhere, or a `FARM` action without `farm`."""
    if screen.dialog is not None:
        allowed = DIALOG_BUTTONS.get(screen.kind, ())
        if action in allowed and action in screen.dialog.buttons:
            return screen.dialog.buttons[action]
        raise Forbidden(f"{screen.kind}: no button {action!r} allowed")
    spec = TAPS.get(screen.kind, {}).get(action)
    if spec is None or ((screen.kind, action) in FARM and not farm):
        raise Forbidden(f"{screen.kind}: {action!r} isn't allowed")
    if isinstance(spec, Box):
        return spec
    if spec not in screen.hits:
        raise Forbidden(f"{screen.kind}: {action!r}: {spec} not on screen")
    return screen.hits[spec].box


def actions(screen: Screen, farm: bool = False) -> list[str]:
    """The actions `target()` would allow on this screen now."""
    out = []
    names = DIALOG_BUTTONS.get(screen.kind, ()) if screen.dialog else TAPS.get(screen.kind, {})
    for a in names:
        try:
            target(screen, a, farm)
            out.append(a)
        except Forbidden:
            pass
    return out
