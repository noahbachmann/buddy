"""A fake phone driven by transitions (#109): the game as named screens and edges, not a counted script.

`screens`: name → the marks drawn (synth frames; `at` per screen for marks off their layout box), or None for a
blank (loading) frame. `edges`: (screen, action) → the next screen. The action is worked out from the gesture:
a tap is the allowed action (`screens.TAPS`, farm and spend allowed) whose box holds the point, else "tap" (a
computed point: a spot, a drop, a "New" row); one finger moving is "drag" (scrolls too), two are "pinch"; a link
sent is "link". No edge: the screen stays. `effects`: (screen, action) → a function of the phone (a clipboard
filled, a builder taken). `trail` lists (screen, action) as they happened.
"""

from synth import frame

from buddy_farmer.phone import Battery
from buddy_farmer.screens import TAPS, Forbidden, classify, target


class FakeTouch:
    def __init__(self, phone):
        self.phone = phone

    def install(self):
        pass

    def run(self, frames):
        self.phone.guard()
        self.phone.gesture(frames)


class FakeStream:
    def install(self):
        pass

    def start(self):
        pass


class FlowPhone:
    def __init__(self, tpl, screens: dict, edges: dict, start: str, effects: dict | None = None,
                 at: dict | None = None, loading_reads: int = 6, guard=lambda: None):
        self.tpl, self.screens, self.edges, self.start_name = tpl, screens, edges, start
        self.effects, self.at = effects or {}, at or {}
        self.name = "loading" if loading_reads else start
        self.loading_reads, self.reads = loading_reads, 0
        self.touch, self.stream, self.guard = FakeTouch(self), FakeStream(), guard
        self.trail: list[tuple[str, str]] = []
        self.clip = ""
        self.closed = self.homed = self.screen_is_off = False

    # what the session reads

    def frame(self, fresh_after=None):
        if self.name == "loading":
            self.reads += 1
            if self.reads > self.loading_reads:
                self.name = self.start_name
            return frame([])
        return frame(self.screens[self.name] or [], at=self.at.get(self.name))

    def game_in_front(self):
        return True

    def dialog(self, force=False):
        return None

    def battery(self):
        return Battery(80, 30.0, False, 500)

    def clipboard(self):
        return self.clip

    # what the session does

    def gesture(self, frames):
        fingers = {f for _, contacts in frames for f in contacts}
        moves = sum(1 for _, c in frames if c)
        if len(fingers) > 1:
            action = "pinch"
        elif moves > 3:
            action = "drag"
        else:
            c = frames[0][1][0]
            action = self._which(round(c.x), round(c.y))
        self.go(action)

    def open_link(self, url):
        self.guard()
        self.go("link")

    def go(self, action: str) -> None:
        here = self.name
        self.trail.append((here, action))
        if (here, action) in self.effects:
            self.effects[(here, action)](self)
        self.name = self.edges.get((here, action), here)

    def _which(self, x: int, y: int) -> str:
        if self.name == "loading":
            return "tap"
        s = classify(self.frame(), self.tpl)
        for action in TAPS.get(s.kind, {}):
            try:
                b = target(s, action, farm=True, spend=True, gems=True)
            except Forbidden:
                continue
            if b.x <= x < b.x + b.w and b.y <= y < b.y + b.h:
                return action
        return "tap"

    def open_game(self, tap=None):
        self.guard()
        self.name = self.start_name

    def start_input(self):
        pass

    def close_game(self):
        self.guard()
        self.closed = True

    def home(self):
        self.guard()
        self.homed = True

    def screen_off(self):
        self.screen_is_off = True

    def close(self):
        pass
