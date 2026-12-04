"""assembly.scad -> hand-dispenser.stl: every placed piece as a separate body.

    cd parts/tools && uv run python ../dispenser/src/make_model.py

The case (Dev's box with every change), the roller (frame, drums, gears, gates, turned 4023, pins, O-rings), the
pusher at home (carriage, 17HS4401, coupling, cut screw, nut), the lift with its motor under the floor, the cable
parts and the hold. Dev's Onshape model is gone from the repo; what the pieces need of it is in `ref/` (box, lift,
4023), cut out of it once and frozen.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import trimesh

from cad import scad

HERE = Path(__file__).resolve().parent
OUT = HERE / "hand-dispenser.stl"
PIECES = ["case", "border-h", "border-b", "frame", "back-plate", "drive-drum", "idler-drum", "motor-gear", "gate-left", "motor",
          "pins", "belts", "pusher", "pusher-motor", "pusher-coupling", "pusher-screw", "pusher-nut",
          "lift", "lift-nut", "lift-motor", "lift-coupling", "lift-screw", "sled", "skr", "pi-bay", "pi", "camera-mount", "camera",
          "hold-tray", "hold-stop", "hold-lever", "hold-garage", "hold-tray-servo", "hold-servo"]


def main() -> int:
    parts = []
    with tempfile.TemporaryDirectory() as tmp:
        for p in PIECES:
            out = Path(tmp) / f"{p}.stl"
            scad.export_stl(HERE / "assembly.scad", out, {"part": p})
            parts.append(trimesh.load_mesh(out))
            print(f"{p:12} {len(parts[-1].faces):7} faces")
    trimesh.util.concatenate(parts).export(OUT)
    print(OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
