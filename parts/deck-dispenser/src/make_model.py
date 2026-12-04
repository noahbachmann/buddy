"""assembly.scad -> deck-dispenser.stl: every placed piece as a separate body, deck at rest.

    cd parts/tools && uv run python ../deck-dispenser/src/make_model.py

The case and its front border, the bottom roller (the hand's, its drive drum necked, the bed grooved), the lift with
its motor, coupling, screw, nut and switch, the comb, the garage with the upper roller on it, the cross drive, the motors and the SKR
Pico as stand-ins.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import trimesh

from cad import scad

HERE = Path(__file__).resolve().parent
OUT = HERE / "deck-dispenser.stl"
PIECES = ["case", "border", "frame", "back-plate", "drive-drum", "idler-drum", "motor-gear", "gate-left", "motor", "pins",
          "belts", "lift", "lift-nut", "lift-motor", "lift-coupling", "lift-screw", "lift-switch", "comb", "garage",
          "comb-lever", "comb-servo", "up-inner-drum", "up-outer-drum", "up-belts", "up-pins", "x-pulleys", "x-stubs", "x-belt", "skr"]


def main() -> int:
    parts = []
    with tempfile.TemporaryDirectory() as tmp:
        for p in PIECES:
            out = Path(tmp) / f"{p}.stl"
            scad.export_stl(HERE / "assembly.scad", out, {"part": p})
            parts.append(trimesh.load_mesh(out))
            print(f"{p:14} {len(parts[-1].faces):7} faces")
    trimesh.util.concatenate(parts).export(OUT)
    print(OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
