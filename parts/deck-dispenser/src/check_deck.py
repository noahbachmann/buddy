"""Collision check of the deck dispenser (#118): every step of draw, put back and recycle.

    cd parts/tools && uv run python ../deck-dispenser/src/check_deck.py

Exports the placed pieces from assembly.scad and intersects (Manifold):
- the fixed pieces with each other, except the pairs that touch or mesh on purpose (MESH);
- the lift at its stops (lowest, a put-back card under the comb, rest, comb pass, highest) and in between, with the
  fixed pieces and the comb in and out: the two combs interleave at every height;
- the comb in 5 positions with the fixed pieces, and its servo lever (#124) there with the fixed pieces (its pin
  through the garage floor's arc slot) and the comb (the pin in its slot);
- the deck (empty .. full) on the lift on its way down to the belts (draw) and up to the upper slot (recycle), with the
  fixed pieces and the comb out; on the comb in, with the lift under it (put back) and the comb sliding in under it;
- a card on the belts all the way in and out (draw, put back), a card on the lift under the comb, a card on the upper
  belts all the way in onto the deck.
Exit 1 on any overlap. Canaries (must overlap): the lift 1 mm under its lowest (drum necks, bed grooves), the comb
2 mm past out (garage's rear wall), the lift's fingers 7 mm wider (comb fingers, 3 off them), a card on the upper belts
1 mm off centre (shelves), the cross drive's pulleys 1 mm into the front plates (frame, garage), the lever 4° past
in (the comb: its slot ends there).
"""

from __future__ import annotations

import itertools
import re
import sys
import tempfile
from pathlib import Path

import manifold3d as m3
import numpy as np
import trimesh

from cad import scad

HERE = Path(__file__).resolve().parent
FIXED = ["case", "border", "frame", "back-plate", "drive-drum", "idler-drum", "motor-gear", "gate-left", "motor", "pins",
         "belts", "lift-motor", "lift-coupling", "lift-screw", "lift-switch", "garage", "comb-servo",
         "up-inner-drum", "up-outer-drum", "up-belts", "up-pins", "x-pulleys", "x-stubs", "x-belt", "skr"]
# pairs that touch or mesh on purpose
MESH = {frozenset(p) for p in [
    ("drive-drum", "motor-gear"), ("pins", "frame"), ("pins", "back-plate"), ("pins", "drive-drum"), ("pins", "idler-drum"),
    ("belts", "drive-drum"), ("belts", "idler-drum"), ("motor", "motor-gear"), ("motor", "back-plate"),
    ("lift-motor", "lift-coupling"), ("lift-coupling", "lift-screw"),
    ("up-pins", "garage"), ("up-pins", "up-inner-drum"), ("up-pins", "up-outer-drum"), ("up-belts", "up-inner-drum"),
    ("up-belts", "up-outer-drum"), ("x-stubs", "idler-drum"), ("x-stubs", "up-outer-drum"),
    ("x-stubs", "x-pulleys"), ("x-belt", "x-pulleys"),
    ("gate-left", "frame"), ("gate-left", "back-plate"), ("lift-switch", "case"), ("lift-motor", "case")]}
COMBS = [0, 0.25, 0.5, 0.75, 1.0]


def solid(t: trimesh.Trimesh) -> m3.Manifold:
    return m3.Manifold(m3.Mesh(vert_properties=np.asarray(t.vertices, np.float32),
                               tri_verts=np.asarray(t.faces, np.uint32)))


def box(lo, hi) -> m3.Manifold:
    return solid(trimesh.creation.box(bounds=[lo, hi]))


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)

        def params(names: list[str]) -> dict[str, float]:
            src = tmp / "echo.scad"
            src.write_text(f'include <{HERE / "deck.scad"}>\n' + "".join(f'echo(k = "{n}", v = {n});\n' for n in names)
                           + "cube(1);\n")
            log = scad.run(src, tmp / "echo.stl")
            return {k: float(v) for k, v in re.findall(r'ECHO: k = "([^"]+)", v = ([-\d.e]+)', log)}

        p = params(["dk_low", "dk_under", "dk_rest", "dk_pass", "dk_lift_top", "dk_deck_max", "dk_cards", "dk_card_up",
                    "dk_stroke", "belt_top", "card_t", "card_x0", "card[0]", "card[1]", "card_yc", "idler_x",
                    "dk_up_belt", "dk_up_xout", "dk_riser_x[0]", "lw_out", "tray_t"])
        cx0, cw, cd = p["card_x0"], p["card[0]"], p["card[1]"]
        cy0 = p["card_yc"] - cd / 2
        n = 0

        def piece(name: str, **defs) -> m3.Manifold:
            nonlocal n
            n += 1
            out = tmp / f"{n}.stl"
            scad.export_stl(HERE / "assembly.scad", out, {"part": name, **defs})
            mesh = trimesh.load_mesh(out)
            if not mesh.is_watertight:
                sys.exit(f"{name} {defs}: not watertight, can't check it")
            return solid(mesh)

        def deck(z: float, cards: float) -> m3.Manifold:   # the deck's bottom at z
            h = p["dk_deck_max"] * cards / p["dk_cards"]
            return box([cx0, cy0, z], [cx0 + cw, cy0 + cd, z + h])

        def card(x0: float, z: float, t: float = None) -> m3.Manifold:   # one card, left edge at x0, underside z
            return box([x0, cy0, z], [x0 + cw, cy0 + cd, z + (t or p["card_t"])])

        fixed = {k: piece(k) for k in FIXED}
        hits = []

        def check(a: str, ma: m3.Manifold, others: dict[str, m3.Manifold]) -> None:
            for b, mb in others.items():
                hits.append((f"{a} x {b}", (ma ^ mb).volume()))

        for a, b in itertools.combinations(FIXED, 2):
            if frozenset((a, b)) not in MESH:
                check(a, fixed[a], {b: fixed[b]})

        lo, under, rest, pas, top = (p[k] for k in ["dk_low", "dk_under", "dk_rest", "dk_pass", "dk_lift_top"])
        heights = sorted({lo, (lo + under) / 2, under, rest, pas, (pas + top) / 2, top})
        combs = {c: piece("comb", comb=c) for c in COMBS}
        lifts = {h: piece("lift", lift_top=h) + piece("lift-nut", lift_top=h) for h in heights}
        no_screw = {k: v for k, v in fixed.items() if k != "lift-screw"}
        for h, ml in lifts.items():
            check(f"lift {h:.2f}", ml, {k: v for k, v in fixed.items() if k != "lift-screw"})
            check(f"lift {h:.2f}", piece("lift", lift_top=h), {"lift-screw": fixed["lift-screw"]})
            check(f"lift {h:.2f}", ml, {f"comb {c}": combs[c] for c in COMBS})
        for c, mc in combs.items():
            check(f"comb {c}", mc, fixed)
            check(f"lever {c}", piece("comb-lever", comb=c), {**fixed, f"comb {c}": mc})

        # draw: the deck rides the lift down to the belts (comb out), the bottom card leaves under the gate
        for cards in [1, p["dk_cards"] / 2, p["dk_cards"]]:
            for h in heights:
                if h <= pas:
                    check(f"deck {cards:.0f} on lift {h:.2f}", deck(max(h, p["belt_top"]), cards), {**no_screw, "comb out": combs[0]})
            check(f"deck {cards:.0f} at pass", deck(pas, cards), {f"comb {c}": combs[c] for c in COMBS})
            check(f"deck {cards:.0f} on comb", deck(rest, cards), {**no_screw, "comb in": combs[1.0]})
        others = {k: v for k, v in no_screw.items() if k not in ("belts",)}
        for x in np.linspace(p["idler_x"] - cw / 2, cx0, 7):
            check(f"card on the belts x {x:.1f}", card(x, p["belt_top"]), {**others, "lift lowest": lifts[lo]})
        # put back: the card on the lift rises under the comb holding the deck
        for h in [lo, (lo + under) / 2, under]:
            check(f"put-back card on lift {h:.2f}", card(cx0, max(h, p["belt_top"]), p["dk_card_up"]),
                  {**no_screw, "comb in": combs[1.0], "deck on comb": deck(rest, p["dk_cards"] - 1)})
        # recycle: the deck rides up under the upper slot, a card comes in over the upper belts
        for cards in [0, 1, p["dk_cards"] / 2, p["dk_cards"] - 1]:
            h = p["dk_up_belt"] - 1 - p["dk_deck_max"] * cards / p["dk_cards"]
            ml = piece("lift", lift_top=h) + piece("lift-nut", lift_top=h)
            check(f"lift {h:.2f} (recycle onto {cards:.0f})", ml, {**no_screw, "comb out": combs[0]})
            if cards:
                check(f"deck {cards:.0f} under the upper slot", deck(h, cards), {**no_screw, "comb out": combs[0]})
            for x in np.linspace(p["dk_up_xout"] - 8, p["dk_riser_x[0]"] - cw, 6):
                check(f"card into the deck x {x:.1f} ({cards:.0f})", card(x, p["dk_up_belt"]),
                      {**{k: v for k, v in no_screw.items() if k != "up-belts"}, "lift": ml})

        canaries = {
            "lift 1 mm under its lowest vs drive drum + frame":
                (piece("lift", lift_top=lo - 1) ^ (fixed["drive-drum"] + fixed["frame"])).volume(),
            "comb 2 mm past out vs garage": (piece("comb", comb=-2 / p["dk_stroke"]) ^ fixed["garage"]).volume(),
            "lift fingers 7 wider vs comb in": (piece("lift", lift_top=rest, dk_lf_w=12) ^ combs[1.0]).volume(),
            "upper card 1 mm off centre vs the shelves": (box([p["dk_up_xout"], cy0 - 1, p["dk_up_belt"]],
                [p["dk_up_xout"] + cw, cy0 - 1 + cd, p["dk_up_belt"] + p["card_t"]]) ^ fixed["garage"]).volume(),
            "cross pulleys 1 mm into the front plates": (piece("x-pulleys", dk_x_gap=-1) ^ (fixed["frame"] + fixed["garage"])).volume(),
            "lever 4° past in vs comb in": (piece("comb-lever", comb=1, lev_da=4) ^ combs[1.0]).volume(),
        }
    bad = [(k, v) for k, v in hits if v > 1e-3]
    for k, v in bad:
        print(f"{k}: {v:.2f} mm³")
    print(f"{len(hits)} pairs, {len(bad)} overlapping; canaries: " + ", ".join(f"{k} {v:.0f} mm³" for k, v in canaries.items()))
    return 1 if bad or min(canaries.values()) < 1 else 0


if __name__ == "__main__":
    sys.exit(main())
