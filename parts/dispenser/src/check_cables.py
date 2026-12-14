"""Collision check of the cable parts (#113): the sled with the SKR Pico (parts + plugs as a block) seated and pulled
out through the right rail's window, the Pi bay with the Pi, and the camera on its mount, against the case and the motors.

    cd parts/tools && uv run python ../dispenser/src/check_cables.py

The sled is lifted 3.5 mm while it moves (over the window's 3 mm chord). Self-test: pulled out without lifting, it must
hit the chord. Exit 1 on any overlap.
"""

from __future__ import annotations

import itertools
import sys
import tempfile
from pathlib import Path

import manifold3d as m3
import numpy as np
import trimesh

from cad import scad

HERE = Path(__file__).resolve().parent
FIXED = ["case", "border-h", "border-b", "lift-motor", "lift-coupling", "lift-switch", "pusher-motor", "frame", "back-plate", "camera-mount", "camera", "motor", "hold-tray-servo", "hold-garage"]
OUTS = [0, 2, 10, 30, 60, 95]   # mm pulled out; 0 = seated


def solid(t: trimesh.Trimesh) -> m3.Manifold:
    return m3.Manifold(m3.Mesh(vert_properties=np.asarray(t.vertices, np.float32),
                               tri_verts=np.asarray(t.faces, np.uint32)))


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)

        def piece(name: str, **defs) -> m3.Manifold:
            out = tmp / f"{name}-{len(list(tmp.iterdir()))}.stl"
            scad.export_stl(HERE / "assembly.scad", out, {"part": name, **defs})
            mesh = trimesh.load_mesh(out)
            if not mesh.is_watertight:
                sys.exit(f"{name}: not watertight, can't check it")
            return solid(mesh)

        fixed = {n: piece(n) for n in FIXED}
        hits = []
        for out in OUTS:
            up = 0 if out == 0 else 3.5
            moving = {"sled": piece("sled", sled_out=out, sled_up=up), "skr": piece("skr", sled_out=out, sled_up=up)}
            for (a, ma), (b, mb) in itertools.product(moving.items(), fixed.items()):
                hits.append((f"out {out}: {a} x {b}", (ma ^ mb).volume()))
        bay = {"pi-bay": piece("pi-bay"), "pi": piece("pi")}
        for (a, ma), (b, mb) in itertools.product(bay.items(), fixed.items()):
            hits.append((f"{a} x {b}", (ma ^ mb).volume()))
        hits.append(("pi-bay x sled", (bay["pi-bay"] ^ piece("sled")).volume()))
        cam = fixed["camera-mount"] + fixed["camera"]
        for n in ["case", "border-h", "border-b", "frame", "back-plate", "lift-motor"]:
            hits.append((f"camera x {n}", (cam ^ fixed[n]).volume()))
        canary = (piece("sled", sled_out=10) ^ fixed["case"]).volume()
    bad = [(n, v) for n, v in hits if v > 1e-3]
    for n, v in bad:
        print(f"{n}: {v:.2f} mm³")
    print(f"{len(hits)} pairs, {len(bad)} overlapping; canary (pulled without lifting) {canary:.0f} mm³")
    return 1 if bad or canary < 1 else 0


if __name__ == "__main__":
    sys.exit(main())
