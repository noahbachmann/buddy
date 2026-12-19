"""Free rewards (#106, #121): the Loot Cart, achievements, the season track's free row, the Trader's free deal and the
shop's free gift. Every session, any active mode.

**Loot Cart** (left of the village at the start view): what defences lost, and a returning player's bonus (seen
2026-11-30: 9M gold, 8M elixir, 80k dark). Its bar's Collect takes what fits and leaves the rest in the cart: tried
at a session's start and again after every upgrade round (spending makes room).

**Season track** (the pass's button bottom left): every claimable tile in the free row, left to right, first in the
view it opens on (the current progress), then stroke by stroke back to the track's start. An item claims in place;
a chest opens in its room (the session's chest steps: Tap!, Continue, Skip); (found by colour: green; claimed is grey, not reached light blue) a resource that doesn't fit shows
"Storage Full … Sell the extra for gems?" (all or nothing): with `BUDDY_FARMER_SELL_FULL` on sold (Dev 2026-12-03:
what fits goes in, the rest for gems; only a resource read off the popup, never an item), else closed with its X and the tile left. "Choose your reward!" (gold or
elixir): the side with room; none: with selling on the side the HUD holds less of, else closed. Left tiles: after
an upgrade round spent loot the track is visited again (at most hourly) for what was left, once the storages have
room for it: Storage Full names
the amount ("150000x Elixir") and its icon the resource, both kept in the visit's event (`left`; unread → retried
as before). Nothing else in the
window is ever tapped (the paid row, the pass offer with its CHF button, the Hoggy Bank, perks): `screens.target`
allows a claim only inside the free row's band. At most every 6 h, counted across sessions (events); 24 h after a visit that claimed nothing.

**Achievements** (the profile's My Profile tab): a red count on the Town Hall icon says some are claimable. The tab
scrolls to the first claimable one when it opens (seen 2026-12-02, Dev's way): Claim Reward (gems and XP, in place),
the window closed, opened again for the next, until the badge is gone or the tab shows no Claim Reward. A visit
that found none (the badge counts other tabs' news too) isn't repeated in that session.

**Hero Journey** (the Hero Hall's Journey tab, Dev 2026-12-06): rewards along the hero levels, each claimable for a
limited time (the oldest one seen had 20 h left). The Hero Hall → its bar's Hero Hall → the Journey tab while it
shows its red "!" (it stays up with nothing left: every visit looks) → every green Claim! in the opening view (the
levels reached), then stroke by stroke back to the track's start. Items always claim (over their cap Supercell keeps
them in temporary storage). A resource that doesn't fit (Storage Full ⚠️ unseen here, the season's popup assumed):
left while the node has more than a day (Dev: wait for room); on its last day sold for gems with
`BUDDY_FARMER_SELL_FULL` on, as on the season. The time is read off a full-size screenshot under each Claim! before
its tap (the stream draws it ~7 px high; own glyphs, `glyphs-journey/`): unread counts as the last day (a reward
sold beats one lost). Every 6 h across sessions; an upgrade round that made room for one left sends the bot back.

**Trader** (#121, a camp top left; walked 2026-12-04): its speech bubble says a deal is new. Tapped: Weekly Deals,
about once a week one card free (green, its price FREE): tapped, it turns into "Sold Out!" in place, the bubble goes.
**Shop's free gift** (#121): the Shop button reads "Free!" → the shop (any tab) → Offers (opens at the row's start) →
stroke by stroke along the row until the Free Gift's FREE shows (12-19: mid-row, between the paid packs and the hero
skins; 12-04 2nd from the end) or the row stops moving → FREE → the loot flies in (it overfills a full storage). Nothing else in
either window is tapped (`screens._free`). Each once a session while its sign shows; a visit that found nothing to
claim under its sign isn't repeated for a day.
"""

import cv2
import numpy as np

from . import colours
from . import digits
from .layout import (CHOICE_FULL, CLAIM_BAND, FULL_AMOUNT, FULL_ICON, JOURNEY_BADGE, JOURNEY_BAND, JOURNEY_NODES,
                     JOURNEY_TIMER, PROFILE_BADGE, SHOP_CARDS)
from .phone import Box
from .screens import Kind

SEASON_EVERY_S = 6 * 3600
SEASON_EMPTY_S = 24 * 3600   # after a visit that claimed nothing (full storages leave only resource tiles)
CART_EVERY_S = 600
RETRY_S = 3600       # the track again after an upgrade round at most this often
MAX_CLAIMS = 40
MAX_STROKES = 16     # a season's track: ~10 views (seen 2026-11-30: 12 didn't reach the start)
SAME_SHARE = 0.05    # share of the free row's pixels changed (blurred grey, by > 30) under which a stroke moved
                     # nothing (measured: the same view 0.03 with its tiles' shine, a stroke 0.34–0.39)
SHOP_STROKES = 12    # the Offers row: ~8 views (12-19: the gift after 6 strokes, ~3 more to the end)
CHEST_STEPS = 30     # chest taps, items and Continues for one claim
MAX_ACHIEVEMENTS = 12   # claims in one go (one per opening of the window)
FREE_EMPTY_S = 24 * 3600   # the Trader or the shop showed its sign but had nothing free: not again for this long
JOURNEY_EVERY_S = 6 * 3600
LAST_DAY_S = 24 * 3600     # a Journey node with less left: what doesn't fit is sold (Dev 12-06: wait until then)
JOURNEY_WHITE = 140        # the times' light grey: ≤ 185 at full size (the HUD's white cut, 170, broke them up)
UNLOCK_S = 2.5             # equipment's "Unlocked!" over the track after its claim (~2 s)


class Rewards:
    def __init__(self, session):
        self.s = session
        self._cart_pending = True      # at the session's start, then after every spend round
        self._cart_after = 0.0         # ... but at most every CART_EVERY_S
        self._season_checked = False   # this session looked (or found no button): not again
        self._season_retry = False     # an upgrade round made room for tiles left last time (unsold)
        self._ach_checked = False      # achievements looked at this session: not again
        self._trader_checked = False   # the Trader's bubble followed this session (#121)
        self._shop_checked = False     # the shop's Free! followed this session (#121)
        self._journey_checked = False  # the Hero Journey looked at this session
        self._journey_retry = False    # an upgrade round made room for a node left last time
        self._signs: set[str] = set()  # the village's last look: its marks ("trader", "hud_shop_free")

    def after_spend(self) -> None:
        """An upgrade round spent loot: the cart may fit more now, and so may the season's resource tiles that
        didn't (Dev, 2026-11-30: collect them after upgrades; with selling on none are left). The track again at most
        every `RETRY_S`, only when the last visit left something."""
        s = self.s
        self._cart_pending = True
        last = s.store.events(s.clock() - SEASON_EMPTY_S, "season")
        if (last and _left(last[-1][2]) and s.clock() - last[-1][0] >= RETRY_S
                and (s.lim.sell_full or _fits(last[-1][2], s._space()))):   # sold now if it still doesn't fit
            self._season_retry = True
        last = s.store.events(s.clock() - JOURNEY_EVERY_S, "journey")
        if last and _left(last[-1][2]) and s.clock() - last[-1][0] >= RETRY_S and _fits(last[-1][2], s._space()):
            self._journey_retry = True

    def _cart_due(self) -> bool:
        return self._cart_pending and self.s.clock() >= self._cart_after

    def _ach_due(self) -> bool:
        return not self._ach_checked and colours.has_badge(self.s._frame, PROFILE_BADGE)

    def _free_due(self, sign: str, checked: bool, kind: str) -> bool:
        """The village shows `sign`, not followed this session, and the last visit under it found something."""
        if checked or sign not in self._signs:
            return False
        s = self.s
        last = s.store.events(s.clock() - FREE_EMPTY_S, kind)
        return not last or not last[-1][2].startswith("none")

    def _trader_due(self) -> bool:
        return self._free_due("trader", self._trader_checked, "trader")

    def _shop_due(self) -> bool:
        return self._free_due("hud_shop_free", self._shop_checked, "shop_gift")

    def due(self, village=None, cart: bool = True) -> bool:
        """`village`: the village's screen just read (its signs: the Trader's bubble, the shop's Free!). `cart`
        False: the Loot Cart alone doesn't count (#136: no game restart for it; the next session's start looks)."""
        if village is not None:
            self._signs = set(village.hits)
        return ((cart and self._cart_due()) or self._ach_due() or self._season_due() or self._trader_due()
                or self._shop_due() or self._journey_due())

    def run(self) -> bool:
        """Whatever is due; True if anything was tapped."""
        did = False
        if self._trader_due():
            did = self.trader() or did
        if self._shop_due():
            did = self.shop() or did
        if self._cart_due():
            did = self.cart() or did
        if self._ach_due():
            did = self.achievements() or did
        if self._season_due():
            did = self.season() or did
        if self._journey_due():
            did = self.journey() or did
        return did

    # --- Loot Cart ---

    def cart(self) -> bool:
        s = self.s
        self._cart_pending, self._cart_after = False, s.clock() + CART_EVERY_S
        v = s.look()
        if v.kind != Kind.VILLAGE or "cart" not in v.hits:
            return False
        s.sleep(s.human.delay("tap"))
        s.tap(v, "cart")
        b = s.look()
        if b.kind != Kind.CART:
            s.back(b)
            return True
        before = s._hud()
        s.sleep(s.human.delay("read"))
        s.tap(b, "collect")
        after = s.look()
        got = s._hud()
        delta = _gain(before, got)
        # Collect only adds: a drop is a misread (12-02 06:12: elixir read 12.4M before, "+-8,230,179")
        gain = {k: v for k, v in delta.items() if v > 0}
        if len(gain) < len(delta):
            s._save_frame("cart")
            s.store.add_event(s.sid, "cart_misread", " ".join(f"{k} {before[k]:,} → {got[k]:,}"
                                                              for k in delta if k not in gain), ts=s.clock())
        s.store.add_event(s.sid, "cart", " ".join(f"{k} +{v:,}" for k, v in gain.items()) or "nothing fitted",
                          ts=s.clock())
        s.log(f"loot cart: {gain or 'nothing fitted'}")
        s.back(after)
        return True

    # --- the Trader and the shop's free gift (#121) ---

    def trader(self) -> bool:
        s = self.s
        self._trader_checked = True
        v = s.look()
        if v.kind != Kind.VILLAGE or "trader" not in v.hits:
            return False
        s.sleep(s.human.delay("tap"))
        s.tap(v, "trader")
        w = s.look()
        if w.kind != Kind.TRADER:
            detail = f"no window ({w.kind.value})"
        elif "trader_free" not in w.hits:
            detail = "none free"
        else:
            s.sleep(s.human.delay("read"))
            s.tap(w, "claim")
            s.note_gems("trader")   # a free deal may be gems
            w = s.look()
            gone = w.kind == Kind.TRADER and "trader_free" not in w.hits   # Sold Out! in place
            detail = "claimed" if gone else f"claim unseen ({w.kind.value})"
            if not gone:
                s._save_frame("trader")
        s.store.add_event(s.sid, "trader", detail, ts=s.clock())
        s.log(f"trader: {detail}")
        s.back(w)
        return True

    def shop(self) -> bool:
        s = self.s
        self._shop_checked = True
        v = s.look()
        if v.kind != Kind.VILLAGE or "hud_shop_free" not in v.hits:
            return False
        before = s._hud()
        s.sleep(s.human.delay("tap"))
        s.tap(v, "shop")
        w = s.look()
        if w.kind == Kind.SHOP and "shop_offers" not in w.hits:   # opens on the tab it was left on, or a badge's
            s.sleep(s.human.delay("tap"))
            s.tap(w, "offers")
            w = s.look()
        strokes = 0
        while w.kind == Kind.SHOP and "shop_offers" in w.hits and "shop_free" not in w.hits and strokes < SHOP_STROKES:
            last = s._frame
            s.scroll(w)   # the gift moves around the row (12-19 mid-row; the axes jumped past it to the end)
            strokes += 1
            w = s.look()
            if w.kind == Kind.SHOP and _same(last, s._frame, SHOP_CARDS):
                break   # the row's end
        if w.kind != Kind.SHOP:
            detail = f"no shop ({w.kind.value})"
        elif "shop_offers" not in w.hits or "shop_free" not in w.hits:
            detail = f"none free (scrolled {strokes}×)"
        else:
            s.sleep(s.human.delay("read"))
            s.tap(w, "claim")
            s.note_gems("shop_gift")
            w = s.look()
            # 12-04 the shop closed by itself; since 12-06 it stays open, the card claimed (Dev 12-09: close it)
            if w.kind == Kind.SHOP and "shop_free" not in w.hits:
                s.back(w)
                w = s.look()
            if w.kind == Kind.VILLAGE:   # the loot lands within ~2 s
                s.sleep(2.0)
                gain = {k: n for k, n in _gain(before, s._hud()).items() if n > 0}
                detail = "claimed" + "".join(f" {k} +{n:,}" for k, n in gain.items())
            else:
                detail = f"claim unseen ({w.kind.value})"
                s._save_frame("shop")
        s.store.add_event(s.sid, "shop_gift", detail, ts=s.clock())
        s.log(f"shop gift: {detail}")
        s.back(w)
        return True

    # --- achievements ---

    def achievements(self) -> bool:
        """One claim per opening of the profile: the tab scrolls to the first claimable achievement by itself."""
        s = self.s
        self._ach_checked = True
        claimed, why = 0, f"stopped at {MAX_ACHIEVEMENTS}"
        while claimed < MAX_ACHIEVEMENTS:
            v = s.look()
            if v.kind != Kind.VILLAGE:
                why = f"left on {v.kind.value}"
                break
            if not colours.has_badge(s._frame, PROFILE_BADGE):
                why = "badge gone"
                break
            s.sleep(s.human.delay("tap"))
            s.tap(v, "profile")
            w = s.look()
            if w.kind in (Kind.PROFILE, Kind.SETTINGS, Kind.MORE_SETTINGS) and "profile_village" not in w.hits:
                s.tap(w, "mine")   # the window opens on the tab it was left on (the export's Settings)
                w = s.look()
            if w.kind != Kind.PROFILE or "ach_claim" not in w.hits:
                why = "none to claim" if w.kind == Kind.PROFILE else f"no profile ({w.kind.value})"
                s.back(w)
                break
            s.sleep(s.human.delay("read"))
            s.tap(w, "claim")
            s.note_gems("achievement")
            claimed += 1
            s.back(s.look())
        s.store.add_event(s.sid, "achievements", f"{claimed} claimed, {why}", ts=s.clock())
        s.log(f"achievements: {claimed} claimed, {why}")
        return True

    # --- the season track ---

    def _season_due(self) -> bool:
        if self._season_retry:
            return True
        if self._season_checked:
            return False
        s = self.s
        recent = s.store.events(s.clock() - SEASON_EMPTY_S, "season")
        if not recent:
            return True
        ts, _, detail = recent[-1]
        sells = s.lim.sell_full and _left(detail)   # a tile left before selling was on: it goes now
        return s.clock() - ts >= SEASON_EVERY_S and (sells or not detail.startswith("0 claimed"))

    def season(self) -> bool:
        s = self.s
        self._season_checked, self._season_retry = True, False
        v = s.look()
        if v.kind != Kind.VILLAGE or "hud_season" not in v.hits:
            s.log("season: no button on the village")
            return False
        s.sleep(s.human.delay("tap"))
        s.tap(v, "season")
        w = s.look()
        claimed, strokes, chests, full = 0, 0, 0, 0
        left: list[str] = []                 # what each Storage Full asked: "elixir 150000", "?" unread
        sold: list[str] = []                 # the same, sold for gems (BUDDY_FARMER_SELL_FULL)
        selling = False                      # the last tap was Sell: Storage Full again means it didn't go
        tried: list[tuple[int, int]] = []    # claims in this view that didn't go (Storage Full)
        last: tuple[int, int] | None = None
        while claimed < MAX_CLAIMS:
            if w.kind in (Kind.CHEST, Kind.REWARD, Kind.CONFIRM, Kind.POPUP):
                if w.kind in (Kind.CHEST, Kind.REWARD):
                    chests += 1
                    if chests > CHEST_STEPS * MAX_CLAIMS:
                        break
                s._leave(w)   # a chest tapped open / skipped, an item's Continue, the Task Cards' X
                w = s.look()
                continue
            if w.kind == Kind.CHOOSE and (side := self._choice()) is not None:
                s.sleep(s.human.delay("read"))
                s.tap(w, side)
                w = s.look()
                continue
            if (w.kind == Kind.STORAGE_FULL and s.lim.sell_full and "storage_sell" in w.hits and not selling
                    and _resource(what := self._full_left())):   # never an item (books, hammers: Dev 12-03)
                selling = True
                sold.append(what)
                s.sleep(s.human.delay("read"))
                s.tap(w, "sell", gems=True)
                s.note_gems("season")
                w = s.look()   # ⚠️ unseen (12-03): the track again, the tile claimed
                continue
            if w.kind in (Kind.STORAGE_FULL, Kind.CHOOSE):   # doesn't fit (all or nothing) / no side fits: left
                if selling:
                    sold.pop()   # still there after Sell: not sold
                selling = False
                full += 1
                left.append(self._full_left() if w.kind == Kind.STORAGE_FULL else "?")
                if last is not None:
                    tried.append(last)
                s.sleep(s.human.delay("read"))
                s.tap(w, "close")
                w = s.look()
                continue
            if w.kind != Kind.SEASON:
                if w.kind in (Kind.UNKNOWN, Kind.OTHER_APP):
                    w = s._wait_known(s.lim.unknown_s)   # a chest's frames between taps; else a hold
                    continue
                break   # anything else: `_step` deals with it
            s._loops["rewards"] = 0
            selling = False
            pts = [p for p in self._claims() if all(abs(p[0] - a) > 30 or abs(p[1] - b) > 30 for a, b in tried)]
            if pts:
                last = pts[0]
                s.sleep(s.human.delay("tap"))
                s.tap(w, "claim_tile", at=last)
                s.note_gems("season")
                claimed += 1
                w = s.look()
                continue
            if strokes >= MAX_STROKES:
                break
            before = s._frame
            s.scroll(w)
            strokes += 1
            tried = []
            w = s.look()
            if w.kind == Kind.SEASON and _same(before, s._frame):
                break   # the track's start
        s.store.add_event(s.sid, "season", f"{claimed - full} claimed, {full} didn't fit, scrolled {strokes}×"
                          + "".join(f", left {x}" for x in left) + "".join(f", sold {x}" for x in sold), ts=s.clock())
        s.log(f"season: {claimed - full} claimed, {full} didn't fit")
        if w.kind == Kind.SEASON:
            s.sleep(s.human.delay("read"))
            s.tap(w, "close")
            s.back(s.look())
        return True

    # --- the Hero Journey ---

    def _journey_due(self) -> bool:
        if self._journey_retry:
            return True
        if self._journey_checked:
            return False
        s = self.s
        return not s.store.events(s.clock() - JOURNEY_EVERY_S, "journey")

    def journey(self) -> bool:
        s = self.s
        self._journey_checked, self._journey_retry = True, False
        v = s.look()
        if v.kind != Kind.VILLAGE or "hero_hall" not in v.hits:
            s.log("journey: no Hero Hall in view")   # tried again next session (a dragon over it)
            return False
        hall, before = v.hits["hero_hall"], s._frame
        s.sleep(s.human.delay("tap"))
        s.tap(v, "hero_hall")
        w = s.look()
        if w.kind == Kind.VILLAGE:   # tap opened nothing (12-08 → 12-09, TH9 layout): keep what the mark matched
            s._save_frame("journey", before)
            s.log(f"journey: hero_hall {hall.score:.2f} at {hall.box.x},{hall.box.y} opened nothing")
        if w.kind == Kind.BUILDING and "bar_hero_hall" in w.hits:
            s.sleep(s.human.delay("read"))
            s.tap(w, "hero_hall")
            w = s.look()
        if w.kind == Kind.HERO_HALL and colours.has_badge(s._frame, JOURNEY_BADGE):
            s.sleep(s.human.delay("tap"))
            s.tap(w, "journey")
            w = s.look()
        if w.kind != Kind.JOURNEY:
            detail = "none: no ! on Journey" if w.kind == Kind.HERO_HALL else f"none: no window ({w.kind.value})"
            s.store.add_event(s.sid, "journey", detail, ts=s.clock())
            s.log(f"journey: {detail}")
            s.back(w)
            return True
        claimed, strokes, full = 0, 0, 0
        left: list[str] = []                 # Storage Full's "<resource> <amount>" and the node's time
        sold: list[str] = []
        selling = False
        tried: list[tuple[int, int]] = []    # claims in this view that didn't go
        last: tuple[int, int] | None = None
        last_left: int | None = None         # the node's time, s (None: unread)
        while claimed < MAX_CLAIMS:
            if w.kind == Kind.STORAGE_FULL:
                what = self._full_left()
                final = last_left is None or last_left <= LAST_DAY_S
                if s.lim.sell_full and final and "storage_sell" in w.hits and not selling and _resource(what):
                    selling = True
                    sold.append(what)
                    s.sleep(s.human.delay("read"))
                    s.tap(w, "sell", gems=True)
                    s.note_gems("journey")
                    w = s.look()
                    continue
                if selling:
                    sold.pop()
                selling = False
                full += 1
                left.append(f"{what} ({_hours(last_left)})")
                if last is not None:
                    tried.append(last)
                s.sleep(s.human.delay("read"))
                s.tap(w, "close")
                w = s.look()
                continue
            if w.kind in (Kind.UNKNOWN, Kind.OTHER_APP):
                w = s._wait_known(s.lim.unknown_s)   # "Unlocked!" over the dimmed track; else a hold
                continue
            if w.kind != Kind.JOURNEY:
                break   # anything else: `_step` deals with it
            s._loops["rewards"] = 0
            selling = False
            pts = [p for p in colours.green_buttons(s._frame, JOURNEY_BAND)
                   if all(abs(p[0] - a) > 30 or abs(p[1] - b) > 30 for a, b in tried)]
            if pts:
                last = pts[0]
                last_left = self._node_left(last)
                s.sleep(s.human.delay("tap"))
                s.tap(w, "claim_node", at=last)
                s.note_gems("journey")
                claimed += 1
                s.sleep(UNLOCK_S)
                w = s.look()
                continue
            if strokes >= MAX_STROKES:
                break
            before = s._frame
            s.scroll(w)
            strokes += 1
            tried = []
            w = s.look()
            if w.kind == Kind.JOURNEY and _same(before, s._frame, JOURNEY_NODES):
                break   # the track's start
        s.store.add_event(s.sid, "journey", f"{claimed - full} claimed, {full} didn't fit, scrolled {strokes}×"
                          + "".join(f", left {x}" for x in left) + "".join(f", sold {x}" for x in sold), ts=s.clock())
        s.log(f"journey: {claimed - full} claimed, {full} didn't fit")
        if w.kind == Kind.JOURNEY:
            s.sleep(s.human.delay("read"))
            s.tap(w, "close")
            s.back(s.look())
        return True

    def _node_left(self, at: tuple[int, int]) -> int | None:
        """The time a Journey node is kept, under its Claim! at `at`, in s; None unread (its frame saved for the
        glyphs: `--cmd glyphs` can't place this box, `Reader.learn` on the saved frame can)."""
        s = self.s
        frame = s.phone.screencap()   # full size: the stream's half frame draws it ~7 px high
        t = JOURNEY_TIMER
        box = Box(at[0] + t.x, at[1] + t.y, t.w, t.h)
        got = digits.duration(journey_reader(s).read(frame, box))
        if got is None:
            name = s._save_frame("journey-timer", frame)
            s.store.add_event(s.sid, "journey_timer", f"unread at {at[0]},{at[1]}, frame unknown/{name}.png",
                              ts=s.clock())
        return got

    def _choice(self) -> str | None:
        """"Choose your reward!": the side whose card doesn't say "Storage full!"; both free → the resource the HUD
        holds less of; both full → that one too when selling is on (its Storage Full sells it), else None."""
        s = self.s
        free = [side for side, box in CHOICE_FULL.items() if not colours.is_red_text(s._frame, box)]
        if not free and s.lim.sell_full:
            free = list(CHOICE_FULL)
        if len(free) < 2:
            return free[0] if free else None
        r = s.status.reading
        return min(free, key=lambda side: r.get(side) or 0)

    def _full_left(self) -> str:
        """Storage Full's reward as "<resource> <amount>"; "?" when either doesn't read."""
        f = self.s._frame
        r, n = colours.reward(f, FULL_ICON), self.s.reader.read_amount(f, FULL_AMOUNT)
        return f"{r} {n}" if r is not None and n is not None else "?"

    def _claims(self) -> list[tuple[int, int]]:
        """The free row's claimable tiles (green; full px), left to right. By colour: the Claim! text over each
        tile's own art matched 0.4–0.7 as a template (2026-11-30)."""
        return colours.green_tiles(self.s._frame, CLAIM_BAND)


def _gain(before: dict, after: dict) -> dict[str, int]:
    """What changed in each resource both readings have."""
    return {k: after[k] - before[k] for k in after if k in before and after[k] != before[k]}


def _left(detail: str) -> bool:
    """A season event's detail ("2 claimed, 25 didn't fit, …") says tiles were left."""
    try:
        return int(detail.split(", ")[1].split()[0]) > 0
    except (IndexError, ValueError):
        return False


SELL_MIN = 1000   # a resource reward is thousands; an item reads "1x …"


def _resource(what: str) -> bool:
    """`_full_left()`'s reading is a resource reward that may be sold: its icon gold, elixir or dark elixir and its
    amount at least `SELL_MIN`. Anything unread or smaller (an item's popup, unseen) is never sold."""
    parts = what.split()
    return (len(parts) == 2 and parts[0] in ("gold", "elixir", "dark") and parts[1].isdigit()
            and int(parts[1]) >= SELL_MIN)


def _fits(detail: str, space: dict[str, int] | None) -> bool:
    """Whether a tile the visit left fits now: one unread or no known room → True (tried); else one whose amount the
    storages' room holds (all or nothing)."""
    left = [x.removeprefix("left ") for x in detail.split(", ") if x.startswith("left ")]
    if not left or space is None or "?" in left:
        return True
    for x in left:
        r, n = x.split()
        if space.get(r, 0) >= int(n):
            return True
    return False


def journey_reader(s) -> "digits.Reader":
    """The Journey's times have their own font: `glyphs-journey/` beside the HUD's, nothing borrowed."""
    r = getattr(s, "_journey_reader", None)
    if r is None:
        r = s._journey_reader = digits.Reader(s.reader.dir.with_name("glyphs-journey"), white=JOURNEY_WHITE)
    return r


def _hours(secs: int | None) -> str:
    return "time unread" if secs is None else f"{secs / 3600:.0f} h left"


def _same(a, b, band: Box = CLAIM_BAND) -> bool:
    """`band` (the season's free row, the Journey's nodes) looks the same in both frames: the stroke hit the
    track's start."""
    if a is None or b is None or a.shape != b.shape:
        return False
    ra, rb = (cv2.GaussianBlur(cv2.cvtColor(band.crop(f), cv2.COLOR_BGR2GRAY), (0, 0), 3).astype(np.int16)
              for f in (a, b))
    return float(np.mean(np.abs(ra - rb) > 30)) < SAME_SHARE
