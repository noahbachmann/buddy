"""Collision check of the hold on top (#115): tray stroke, stop swing, piles.

    cd parts/tools && uv run python ../dispenser/src/check_hold.py

Exports the placed pieces from assembly.scad and intersects:
- the tray (5 positions) and the pile on it with everything fixed (case, borders, roller, garage, motor, servo, lift at
  push height and lowest, pusher at home and at the end of its stroke), and with the stop open (a pile going in or out)
  and closed (the tray alone: its fingers run in the comb's slots);
- the stop (5 angles) with the fixed parts, the tray in and out, and a pile on it in either place: the stop turns in
  its own plane, so a pile on either side never meets it;
- a full pile on H with the tray out and the stop closed;
- the stack (#133): the held pile stays in its pocket (stop closed on its right, the garage's posts on its left) while
  the tray slides out under it and back, with the lift's pile pushed onto the tray out: the pocket pile against the
  tray at every position, the stop closed, the garage and its posts, and the pushed pile; >= hold_on of it on the tray out;
- the tray's servo lever (#124) at each tray position with the fixed parts (its pin through the garage floor's arc
  slot), the tray there (the pin in its slot) and the pile on it; the servo and its mount (garage) with everything.
Exit 1 on any overlap. Self-tests: pile H 2 mm taller hits the tray out, the tray 2 mm past home hits the garage, the
pile out 1 mm further left hits the closed stop, the lever 4° past out hits the tray (its slot ends there), the
pocket pile 1 mm further left hits the posts.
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
TRAYS = [0, 0.25, 0.5, 0.75, 1.0]
STOPS = [0, 0.25, 0.5, 0.75, 1.0]
FIXED = ["case", "pi-bay", "sled", "camera-mount", "border-h", "border-b", "frame", "back-plate", "gate-left", "drive-drum", "idler-drum",
         "hold-garage", "hold-tray-servo", "hold-servo", "pusher-motor", "pusher-coupling", "pusher-screw"]


def param(tmp: Path, expr: str) -> float:
    src = tmp / "echo.scad"
    src.write_text(f'include <{HERE / "lib.scad"}>\necho(v = {expr});\ncube(1);\n')
    log = scad.run(src, tmp / "echo.stl")
    return float(re.search(r"ECHO: v = ([-\d.e]+)", log).group(1))


def solid(t: trimesh.Trimesh) -> m3.Manifold:
    return m3.Manifold(m3.Mesh(vert_properties=np.asarray(t.vertices, np.float32),
                               tri_verts=np.asarray(t.faces, np.uint32)))


def box(lo, hi) -> m3.Manifold:
    return solid(trimesh.creation.box(bounds=[lo, hi]))


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        p = {k: param(tmp, k) for k in ["push_lift", "lift_min", "tray_top", "pile_max", "divider_x", "card_x0",
                                         "belt_top", "tray_stroke", "hold_x[0]", "hold_on"]}
        card = [param(tmp, "card[0]"), param(tmp, "card[1]")]
        card_y0 = param(tmp, "card_yc - card[1] / 2")

        def piece(name: str, **defs) -> m3.Manifold:
            out = tmp / f"{name}-{len(list(tmp.iterdir()))}.stl"
            scad.export_stl(HERE / "assembly.scad", out, {"part": name, "lift_top": p["push_lift"], **defs})
            mesh = trimesh.load_mesh(out)
            if not mesh.is_watertight:
                sys.exit(f"{name}: not watertight, can't check it")
            return solid(mesh)

        def held(t: float) -> m3.Manifold:   # the pile on the tray, where the pusher leaves it
            x1 = p["divider_x"] - (1 - t) * p["tray_stroke"]
            return box([x1 - card[0], card_y0, p["tray_top"]], [x1, card_y0 + card[1], p["tray_top"] + p["pile_max"]])

        def pocket(dx: float = 0) -> m3.Manifold:   # the held pile in its pocket (it stays while the tray moves)
            x0 = p["hold_x[0]"] + dx
            return box([x0, card_y0, p["tray_top"]], [x0 + card[0], card_y0 + card[1], p["tray_top"] + p["pile_max"]])

        def pile_h(extra: float = 0) -> m3.Manifold:
            x0 = p["card_x0"]
            return box([x0, card_y0, p["belt_top"]], [x0 + card[0], card_y0 + card[1], p["belt_top"] + p["pile_max"] + extra])

        fixed = {n: piece(n) for n in FIXED}
        fixed["lift (push)"] = piece("lift") + piece("lift-nut")
        fixed["lift (lowest)"] = piece("lift", lift_top=p["lift_min"]) + piece("lift-nut", lift_top=p["lift_min"])
        fixed["pusher (home)"] = piece("pusher", push=0)
        fixed["pusher (end)"] = piece("pusher", push=1)
        stops = {a: piece("hold-stop", stop_a=a) for a in STOPS}
        trays = {t: piece("hold-tray", tray=t) for t in TRAYS}
        hits = []

        def check(a: str, ma: m3.Manifold, others: dict[str, m3.Manifold]) -> None:
            for b, mb in others.items():
                hits.append((f"{a} x {b}", (ma ^ mb).volume()))

        levers = {t: piece("hold-lever", tray=t) for t in TRAYS}
        for t, mt in trays.items():
            check(f"tray {t}", mt, fixed)
            check(f"lever {t}", levers[t], {**fixed, f"tray {t}": mt, "pile": held(t), "stop closed": stops[0]})
            check(f"tray {t}", mt, {"stop closed": stops[0], "stop open": stops[1.0]})
            check(f"pile on tray {t}", held(t), {**fixed, "stop open": stops[1.0]})
        check("pile on tray out", held(1), {"stop closed": stops[0]})
        for a, ms in stops.items():
            check(f"stop {a}", ms, {**fixed, "tray in": trays[0], "tray out": trays[1.0],
                                     "pile in": held(0), "pile out": held(1)})
        check("pile H (full)", pile_h(), {"tray out": trays[1.0], "stop closed": stops[0]})
        # stack (#133): the pocket pile over the tray at every position, the stop closed, the pushed pile on the tray out
        for t, mt in trays.items():
            check(f"pocket pile, tray {t}", pocket(), {**fixed, f"tray {t}": mt, f"lever {t}": levers[t], "stop closed": stops[0]})
        check("pocket pile", pocket(), {"pile pushed onto the tray out": held(1)})
        share = (p["hold_x[0]"] + card[0] - trays[1.0].bounding_box()[0]) / card[0]   # the tray out's left end
        if share < p["hold_on"] - 1e-6:
            hits.append((f"pocket pile on the tray out: {share:.0%} < {p['hold_on']:.0%}", 1.0))
        for n in ["hold-garage", "hold-tray-servo"]:   # the servo and its mount under the floor (#124)
            check(n, fixed[n], {k: v for k, v in fixed.items() if k not in ("hold-garage", "hold-tray-servo")})
        check("tray servo", fixed["hold-tray-servo"], {"hold-garage": fixed["hold-garage"]})
        canaries = {
            "pile H +2 mm vs tray out": (pile_h(2) ^ trays[1.0]).volume(),
            "tray 2 mm past home vs garage": (piece("hold-tray", tray=-2 / p["tray_stroke"]) ^ fixed["hold-garage"]).volume(),
            "pile out 1 mm further left vs stop closed": (held(1 - 1 / p["tray_stroke"]) ^ stops[0]).volume(),
            "lever 4° past out vs tray out": (piece("hold-lever", tray=1, lev_da=4) ^ trays[1.0]).volume(),
            "pocket pile 1 mm further left vs the posts": (pocket(-1) ^ fixed["hold-garage"]).volume(),
        }
    bad = [(n, v) for n, v in hits if v > 1e-3]
    for n, v in bad:
        print(f"{n}: {v:.2f} mm³")
    print(f"{len(hits)} pairs, {len(bad)} overlapping; held pile on the tray out {share:.0%}; canaries: " + ", ".join(f"{k} {v:.0f} mm³" for k, v in canaries.items()))
    return 1 if bad or min(canaries.values()) < 1 else 0


if __name__ == "__main__":
    sys.exit(main())
