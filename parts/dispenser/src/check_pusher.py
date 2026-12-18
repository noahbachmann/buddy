"""Collision check of the pusher over its whole stroke, with the lift at push height.

    cd parts/tools && uv run python ../dispenser/check_pusher.py

Exports the placed pieces from assembly.scad, intersects the carriage and its nut (9 positions) with everything fixed
(case with the border inserts, lift at push height, roller, motor, screw, a full pile (pile_max) on the lift), and the lift with
its nut (lowest, 2 between, push height) and the pile with the box, the wall extension, motors, couplings, screw and
the carriage at home. The carriage at home also leans on its nut by the thread's radial gap (pu_rock, from nut_flank and nut_len) at the plate's lower
edge towards the lift, against the lift at every height (bench 2026-12-04: at 0.56 clearance the rising lift caught
it). Exit 1 on any overlap.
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
PUSHES = [0, 0.1, 0.25, 0.4, 0.5, 0.6, 0.75, 0.9, 1.0]
FIXED = ["case", "border-h", "border-b", "frame", "back-plate", "gate-left", "drive-drum", "idler-drum",
         "pusher-motor", "pusher-coupling", "pusher-screw"]
# what the lift passes: the pusher at home and the lift's own motor and coupling (its screw runs through the nut)
HOME = ["case", "border-h", "border-b", "pusher-motor", "pusher-coupling", "pusher-screw", "pusher", "pusher-nut", "lift-motor",
        "lift-coupling", "lift-switch"]
LIFT_BETWEEN = [50, 75]   # + lift_min and push_lift
LEAN_CANARY = 3.5         # mm, past the clearance (0.56 + push_clear): must hit


def param(tmp: Path, expr: str) -> float:
    src = tmp / "echo.scad"
    src.write_text(f'include <{HERE / "params.scad"}>\necho(v = {expr});\ncube(1);\n')
    log = scad.run(src, tmp / "echo.stl")
    return float(re.search(r"ECHO: v = ([-\d.e]+)", log).group(1))


def solid(t: trimesh.Trimesh) -> m3.Manifold:
    return m3.Manifold(m3.Mesh(vert_properties=np.asarray(t.vertices, np.float32),
                               tri_verts=np.asarray(t.faces, np.uint32)))


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        push_lift = param(tmp, "push_lift")
        lift_min = param(tmp, "lift_min")
        card_y = [param(tmp, "card_yc - card[1] / 2"), param(tmp, "card_yc + card[1] / 2")]
        screw_z = param(tmp, "pu_screw_z")
        nut_xc = param(tmp, "(nut_x[0] + nut_x[1]) / 2")
        # the plate's lower edge towards the lift (-X): the carriage rocks on its nut by the thread's radial gap
        # (nut_flank / sin 15° per side, tr8_thread), so the lean follows from the nut, not a picked number
        rock = param(tmp, "2 * (nut_flank / sin(15)) / nut_len")   # = lib's pu_rock
        LEAN = (screw_z - push_lift) * np.sin(rock)

        def piece(name: str, **defs) -> m3.Manifold:
            out = tmp / f"{name}-{len(list(tmp.iterdir()))}.stl"
            scad.export_stl(HERE / "assembly.scad", out, {"part": name, "lift_top": push_lift, **defs})
            mesh = trimesh.load_mesh(out)
            if not mesh.is_watertight:
                sys.exit(f"{name}: not watertight, can't check it")
            return solid(mesh)

        def leaned(lean: float) -> m3.Manifold:
            # carriage at home turned about a Y axis through its nut, lower edge `lean` towards -X
            out = tmp / f"lean-{len(list(tmp.iterdir()))}.stl"
            scad.export_stl(HERE / "assembly.scad", out, {"part": "pusher", "lift_top": push_lift})
            mesh = trimesh.load_mesh(out)
            angle = np.arcsin(lean / (screw_z - push_lift))
            mesh.apply_transform(trimesh.transformations.rotation_matrix(angle, [0, 1, 0], [nut_xc, 0, screw_z]))
            return solid(mesh)

        def lift(top: float) -> m3.Manifold:
            return piece("lift", lift_top=top) + piece("lift-nut", lift_top=top)

        fixed = {n: piece(n) for n in FIXED}
        fixed["lift"] = lift(push_lift)
        pile_max = param(tmp, "pile_max")
        rw = param(tmp, "right_wall[0]")
        pile = solid(trimesh.creation.box(bounds=[[rw - 63, card_y[0], push_lift], [rw, card_y[1], push_lift + pile_max]]))
        hits = []
        for push in PUSHES:
            moving = {"pusher": piece("pusher", push=push), "pusher-nut": piece("pusher-nut", push=push)}
            others = {**fixed, **({"pile": pile} if push == 0 else {})}   # later the pile moves with the plate
            for (a, ma), (b, mb) in itertools.product(moving.items(), others.items()):
                if (a, b) != ("pusher-nut", "pusher-screw"):
                    hits.append((f"push {push}: {a} x {b}", (ma ^ mb).volume()))
        home = {n: fixed[n] if n in fixed else piece(n) for n in HOME}
        lifts = [(f"lift at {t:.2f}", lift(t)) for t in [lift_min, *LIFT_BETWEEN, push_lift]]
        for (a, ma), (b, mb) in itertools.product([*lifts, ("pile", pile)], home.items()):
            hits.append((f"{a} x {b}", (ma ^ mb).volume()))
        lean = leaned(LEAN)
        for a, ma in lifts:
            hits.append((f"{a} x pusher leaning {LEAN:.2f} mm", (ma ^ lean).volume()))
        # self-tests: 1 mm too high a lift must hit the plate; so must the lift at push height under a plate leaning
        # past the clearance (the plate's lower edge is level with the lift's top only at push height)
        canary = (piece("pusher", push=0.5) ^ lift(push_lift + 1)).volume()
        lean_canary = (lifts[-1][1] ^ leaned(LEAN_CANARY)).volume()
    bad = [(n, v) for n, v in hits if v > 1e-3]
    for n, v in bad:
        print(f"{n}: {v:.2f} mm³")
    print(f"{len(hits)} pairs, {len(bad)} overlapping; lift at z {push_lift:.2f}, pusher leaning {LEAN:.2f} mm; canaries: lift +1 mm {canary:.0f} mm³, "
          f"pusher leaning {LEAN_CANARY} mm {lean_canary:.1f} mm³")
    return 1 if bad or canary < 1 or lean_canary < 1e-3 else 0


if __name__ == "__main__":
    sys.exit(main())
