"""The books (#106, Dev 2026-12-10: "use when it pays most"): a Book of Building finishes a running building upgrade, a
Book of Heroes a running hero upgrade, each at once.

Walked 2026-12-10 (19.32.4): an item claimed past its cap goes in over it (Hammer of Building 2/1 in the Magic
Items), so a season or Journey tile never waits for a book to be used: the bot claims everything, and a held book
is never lost. When one is used is the only choice left.

**The rule** (pure, `pick`): a book goes on the running upgrade of its kind with the most time left, once that time
is at least `SHARE` of the longest step left at this Town Hall (the next TH counts for the Book of Building; the
running ones count with their whole time; every time × the game's pace) and at least `MIN_LEFT_S`: the TH, the
Squad Barracks, an Air Defense at TH9, never a 7 h Army Camp.

**The walk** (`use`): the builder menu, filter off: its running upgrades are the top rows (a green bar, the time
left, a clock at the right end), sorted by time left, soonest first; the research isn't among them. The row of the
target is found by that order against the inventory's running pieces (the rows counted by their clocks: a count
that differs, e.g. Dev started something by hand, uses nothing). A building's row selects it (the menu stays open beside it): its bar has the book's
blue "Finish Now" (with the item's count) beside Info, Cancel (never) and the gems' Finish Now (never). A hero's
row opens "Upgrading <hero>": the blue "Finish Now Book of Heroes" beside the gems' one. Either asks "Finish now!
… with Book of Building?" with one blue button, the book's picture on it: tapped only when that picture is the
book the rule picked, else its X. Done = the HUD's free builders one up. No book held: the button isn't there (a
`book` event "none", not looked for again for a day).
"""

from dataclasses import dataclass

from . import builder, hub
from .gamedata import GameData, Item
from .inventory import Inventory, Piece
from .layout import RUN_NAME_X
from .pace import Pace
from .planner import _steps
from .screens import Kind

SHARE = 0.75              # of the longest step left at this TH
MIN_LEFT_S = 24 * 3600    # never on less (game time): later THs' steps run for days
NONE_AGAIN_S = 24 * 3600  # no book held: not looked for again for this long
KINDS = {"building": "Book of Building", "hero": "Book of Heroes"}
BUILT = ("building", "trap")   # what a Book of Building finishes (walls are instant)


@dataclass(frozen=True)
class Use:
    book: str        # "building" | "hero"
    piece: Piece
    left: float      # s left on it now
    bar: float       # what it had to reach

    def __str__(self) -> str:
        return (f"{KINDS[self.book]} on {self.piece.item.name} → {self.piece.level + 1}, "
                f"{self.left / 3600:.1f} h left (bar {self.bar / 3600:.1f} h)")


def ends(inv: Inventory, p: Piece) -> float:
    return p.ends if p.ends is not None else (inv.ts or 0) + (p.timer or 0)


def _book_of(item: Item) -> str | None:
    return "hero" if item.kind == "hero" else "building" if item.kind in BUILT and item.name != "Wall" else None


def running(inv: Inventory) -> list[Piece]:
    """The builders' running upgrades (buildings, traps, heroes; not research), soonest end first: the builder
    menu's top rows in their order."""
    return sorted((p for p in inv.running() if _book_of(p.item) is not None), key=lambda p: ends(inv, p))


def longest(inv: Inventory, gd: GameData, book: str) -> int:
    """The longest step left at this TH for that book (data seconds): every step the planner could still make, the
    next TH for the Book of Building, and the running ones' whole time."""
    secs = [p.item.level(p.level + 1).seconds for p in inv.running() if _book_of(p.item) == book
            and p.level + 1 <= p.item.top]
    for it in gd.items.values():
        if it.deprecated or it.calendar or _book_of(it) != book:
            continue
        secs += [s.seconds for s in _steps(inv, gd, it.kind, it.name, 0)]
    if book == "building":
        th = next((it for it in gd.items.values() if it.kind == "building" and it.name == "Town Hall"), None)
        if th is not None and inv.th + 1 <= th.top:
            secs.append(th.level(inv.th + 1).seconds)
    return max(secs, default=0)


def pick(inv: Inventory, gd: GameData, now: float, pace: Pace | None = None,
         books: tuple[str, ...] = ("building", "hero")) -> list[Use]:
    """Per book, the running upgrade it pays most on now, if it clears the bar."""
    pace = pace or Pace(None)
    out = []
    for book in books:
        cands = [p for p in running(inv) if _book_of(p.item) == book]
        if not cands:
            continue
        p = max(cands, key=lambda p: ends(inv, p))
        left = ends(inv, p) - now
        bar = max(MIN_LEFT_S, SHARE * longest(inv, gd, book) * pace.of("builder"))
        if left >= bar:
            out.append(Use(book, p, left, bar))
    return out


def held_none(store, now: float, book: str) -> bool:
    """The last look for this book found none, less than `NONE_AGAIN_S` ago."""
    last = store.events(now - NONE_AGAIN_S, "book")
    return any(d.startswith(f"none: {KINDS[book]}") for _, _, d in last)


USED, NONE, SKIPPED, STOP = "used", "none", "skipped", "stop"


def use(s, inv: Inventory, u: Use) -> str:
    """The book on `u`'s piece (see the module's doc). USED, NONE (no book held), SKIPPED (rows not as planned, the
    popup's book another) or STOP (out of the menu, nothing done)."""
    from .session import HOLD, End
    free = s.free_builders()
    if free is None:
        return STOP
    order = running(inv)
    idx = order.index(u.piece)
    got = builder.open_row(s, lambda m: m)   # the running rows sit on top: the first view
    if got is None:
        return STOP
    m = got[0]
    clocks = sorted(s.tpl.find_all("run_clock", s._frame), key=lambda h: h.box.y)
    if len(clocks) != len(order):
        s._save_frame("run-rows")
        return _skip(s, m, u, f"{len(clocks)} running rows, the export {len(order)}")
    y = clocks[idx].box.center[1]
    s.sleep(s.human.delay("read"))
    s.tap(m, "run_row", at=(RUN_NAME_X, y), spend=True)
    w = s.look()
    # a building is selected with the menu still open, its bar beside it (known by Cancel, never tapped: the bar is
    # zoomed in, its Info scored 0.44 as the village's); a hero opens his window
    opened = (w.kind == Kind.RESEARCHING if u.book == "hero"
              else w.kind == Kind.BUILDER_MENU and "bar_cancel" in w.hits)
    if not opened:
        s._save_frame("book-row")
        return _skip(s, w, u, f"its row opened {w.kind.value}")
    if ("book_hero" if u.book == "hero" else "book_bar") not in w.hits:
        s.store.add_event(s.sid, "book", f"none: {KINDS[u.book]} ({u.piece.item.name})", ts=s.clock())
        s.back(w)
        return NONE
    s.sleep(s.human.delay("read"))
    s.tap(w, "book", spend=True)
    q = s.look()
    if q.kind != Kind.FINISH_ITEM:
        s._save_frame("book")
        s._hold(hub.UNKNOWN, f"after the book's Finish Now on {u.piece.item.name}: {q.kind.value}")
        raise End(HOLD, "book")
    action = "use_hero" if u.book == "hero" else "use_building"
    if f"finish_{u.book}" not in q.hits:
        s._save_frame("book-ask")
        return _skip(s, q, u, "the popup offers another item")
    s.sleep(s.human.delay("read"))
    s.tap(q, action, spend=True)
    after = s.look()
    if after.kind == Kind.FINISH_ITEM:   # still asking: never tapped twice
        s._save_frame("book-ask")
        return _skip(s, after, u, "the popup stayed")
    s.back(after)
    now = s.free_builders()
    ok = now is not None and now > free
    s.store.add_event(s.sid, "book" if ok else "book_unsure", str(u), ts=s.clock())
    s.log(f"book {'used' if ok else 'unconfirmed'}: {u}")
    return USED if ok else STOP


def _skip(s, screen, u: Use, why: str) -> str:
    s.store.add_event(s.sid, "book_skip", f"{KINDS[u.book]} on {u.piece.item.name}: {why}", ts=s.clock())
    s.back(screen)
    return SKIPPED
