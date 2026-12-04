"""assembly.scad -> playfield.stl: every placed piece as a separate body, the head at the hand dispenser's take.

    cd parts/tools && uv run python ../playfield/src/make_model.py

The field with its lane guides, the frame, the gantry and the head (bought parts as stand-ins). The dispensers are
not in it (19 MB): `dispenser/src/hand-dispenser.stl` lines up as it is (same frame), `deck-dispenser/src/
deck-dispenser.stl` moved by pf_deck_dy in y (154.4; 221 with the Pi bay between them).
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import trimesh

from cad import scad

HERE = Path(__file__).resolve().parent
OUT = HERE / "playfield.stl"
PIECES = ["field", "guides", "posts", "ybeams", "yrails", "yblocks", "bridge", "xrail", "xblock", "cplate", "zblock",
          "zmotor", "zscrew", "arm", "servo", "mount", "foot", "pin", "gservo", "rocker", "pad", "frame", "card"]


def main() -> int:
    parts = []
    with tempfile.TemporaryDirectory() as tmp:
        for p in PIECES:
            out = Path(tmp) / f"{p}.stl"
            scad.export_stl(HERE / "assembly.scad", out, {"part": p})
            parts.append(trimesh.load_mesh(out))
            print(f"{p:8} {len(parts[-1].faces):7} faces")
    trimesh.util.concatenate(parts).export(OUT)
    print(OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
