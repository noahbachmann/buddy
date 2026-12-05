"""Reach and collision check of the playfield, gantry and head (#125) against both dispensers as built.

    cd parts/tools && uv run python ../playfield/src/check_reach.py [-D pf_pi_bay=true]

The moving pieces are exported once at the origin pose and moved here: the bridge with ay, the carriage with ax and
ay, the head with ax, ay and hz (one export per turn: 0°, 45°, 90°; the gripper's sliders and rocker per state too:
pick with a card, release without). A move from one pose to the next is swept as the
convex hull of each piece at both ends (the pieces are boxes and cylinders, so that's tight).

Checked (any overlap > 0.001 mm³ fails):
- the frame and the field against both dispensers (every body of their models);
- each job as the head does it: take (both lanes: out of the tunnel with the card), put back (deck), recycle (deck,
  down between the upper roller's shelves); every move of it swept, the card lifted pf_lift over what it lies on;
- travel at pf_hz_high with a card (0° and 90°) along X at both lanes and the ends of y, along Y at the ends of x;
- the bridge and the carriage over their whole travel;
- the head low on the mat at its corners, turned 0, 45 and 90.
Bury needs the hold's roof open (#125): reported, not counted; it's checked against everything but the hold's garage.
Also the head against its own carriage over the stroke, the stop pin (free from 0° to 90° in the mount) and the
gripper's own motion (rocker, pad and frame against each other, the foot and the grip servo from release to pick).
Canaries (must overlap): the foot 0.5 into the hand's garage floor at the take, the rocker 1 lower at release (onto
the pad's block), the head 1 past the deck's garage at
the put back, the recycled card 1 off centre (shelves), the pin 3° past either stop (the servo's overdrive), travel 5
lower (the deck's upper frame).
"""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

import manifold3d as m3
import numpy as np
import trimesh

from cad import scad

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FIXED = ["field", "guides", "posts", "ybeams", "yrails"]
BRIDGE = ["yblocks", "bridge", "xrail"]
CARRIAGE = ["xblock", "cplate", "zblock", "zmotor", "zscrew"]
HEAD = ["arm", "servo", "mount", "foot", "pin", "gservo"]
GRIP = ["rocker", "pad", "frame"]
WRAPS = {"yblocks": {"yrails"}}   # a block round its rail
NAMES = ["pf_deck_dy", "pf_lanes[0]", "pf_lanes[1]", "pf_garage[0]", "pf_garage[1]", "pf_reach", "pf_tip", "pf_grip_pick", "pf_grip_rel",
         "pf_hz_low", "pf_hz_high", "pf_lift", "pf_top", "pf_take_x", "pf_put_x", "pf_recyc_x", "pf_bury_x",
         "pf_bury_dx", "pf_cx[0][0]", "pf_cx[0][1]", "pf_cx[1][0]", "pf_cx[1][1]", "pf_cy[0][0]", "pf_cy[0][1]",
         "pf_cy[1][0]", "pf_cy[1][1]", "pf_mat_x[0]", "pf_mat_x[1]", "pf_mat_y[0]",
         "pf_mat_y[1]", "pf_foot_top", "belt_top", "card_t", "card[0]", "card[1]", "dk_up_belt", "tray_top", "gar_floor[0]",
         "pf_obst", "pf_head_px"]


def solid(t: trimesh.Trimesh) -> m3.Manifold:
    return m3.Manifold(m3.Mesh(vert_properties=np.asarray(t.vertices, np.float32),
                               tri_verts=np.asarray(t.faces, np.uint32)))


def bodies(path: Path, dy: float, tag: str) -> dict[str, m3.Manifold]:
    """Every closed body of a dispenser's model (open ones as their hull), named by tag and bounds."""
    out, flat = {}, 0
    for i, b in enumerate(trimesh.load_mesh(path).split(only_watertight=False)):
        if len(b.vertices) < 4 or np.ptp(b.vertices, axis=0).min() < 1e-3:
            flat += 1   # float32 slivers of the model: no volume to hit
            continue
        b.apply_translation([0, dy, 0])
        lo, hi = b.bounds.round(0)
        m = solid(b) if b.is_watertight else solid(b.convex_hull)
        out[f"{tag}#{i} [{lo[0]:.0f}..{hi[0]:.0f}, {lo[1]:.0f}..{hi[1]:.0f}, {lo[2]:.0f}..{hi[2]:.0f}]"] = m
    print(f"{tag}: {len(out)} bodies" + (f" ({flat} flat slivers skipped)" if flat else ""))
    return out


def main() -> int:
    extra = {}
    args = sys.argv[1:]
    while args:
        if args[0] == "-D" and len(args) > 1:
            k, v = scad.parse_define(args[1])
            extra[k] = v
            args = args[2:]
        else:
            sys.exit(__doc__)
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        src = tmp / "echo.scad"
        src.write_text(f'include <{HERE / "playfield.scad"}>\n' + "".join(f'echo(k = "{n}", v = {n});\n' for n in NAMES)
                       + "cube(1);\n")
        log = scad.run(src, tmp / "echo.stl", extra)
        p = {k: float(v) for k, v in re.findall(r'ECHO: k = "([^"]+)", v = ([-\d.e]+)', log)}
        n = 0

        def piece(name: str, **defs) -> m3.Manifold:
            nonlocal n
            n += 1
            out = tmp / f"{n}.stl"
            scad.export_stl(HERE / "assembly.scad", out, {"part": name, "ax": 0, "ay": 0, "hz": 0, **extra, **defs})
            mesh = trimesh.load_mesh(out)
            if not mesh.is_watertight:
                sys.exit(f"{name} {defs}: not watertight, can't check it")
            return solid(mesh)

        fixed = {k: piece(k) for k in FIXED}
        bridge = {k: piece(k) for k in BRIDGE}
        carriage = {k: piece(k) for k in CARRIAGE}
        head = {t: {k: piece(k, turn=t) for k in HEAD} for t in (0, 45, 90)}
        pick, rel = p["pf_grip_pick"], p["pf_grip_rel"]
        grip = {(t, c): {k: piece(k, turn=t, grip=g) for k in GRIP} for t in (0, 45, 90) for c, g in ((True, pick), (False, rel))}
        steps = [float(g) for g in np.linspace(rel, pick, 9)]   # the gripper's own motion, release .. pick
        motion = {g: {k: piece(k, grip=g) for k in GRIP} for g in steps}
        rocker_low = piece("rocker", grip=rel, hz=-1)
        cards = {t: piece("card", turn=t) for t in (0, 45, 90)}
        pins_past = {t: piece("pin", turn=t) for t in (-3, 93)}   # the servo's overdrive
        hand = bodies(ROOT / "dispenser/src/hand-dispenser.stl", 0, "hand")
        deck = bodies(ROOT / "deck-dispenser/src/deck-dispenser.stl", p["pf_deck_dy"], "deck")
        disp = {**hand, **deck}
        everything = {**fixed, **disp}

    hits: list[tuple[str, float]] = []

    def check(a: str, ma: m3.Manifold, others: dict[str, m3.Manifold]) -> None:
        for b, mb in others.items():
            hits.append((f"{a} x {b}", (ma ^ mb).volume()))

    def moved(pose: tuple) -> dict[str, m3.Manifold]:
        ax, ay, hz, t, carry = pose
        out = {f"{k}": m.translate([0, ay, 0]) for k, m in bridge.items()}
        out |= {k: m.translate([ax, ay, 0]) for k, m in carriage.items()}
        out |= {k: m.translate([ax, ay, hz]) for k, m in head[t].items()}
        out |= {k: m.translate([ax, ay, hz]) for k, m in grip[(t, carry)].items()}
        if carry:
            out["card"] = cards[t].translate([ax, ay, hz])
        return out

    def swept(a: tuple, b: tuple) -> dict[str, m3.Manifold]:
        ma, mb = moved(a), moved(b)
        return {k: (ma[k] + mb[k]).hull() for k in ma}

    def path(name: str, poses: list[tuple], ignore: dict[str, set[str]] | None = None,
             against: dict[str, m3.Manifold] | None = None) -> None:
        """Every move of a job swept, each moving piece against the obstacles (minus what it may touch)."""
        for i, (a, b) in enumerate(zip(poses, poses[1:])):
            for k, m in swept(a, b).items():
                skip = (ignore or {}).get(k, set()) | WRAPS.get(k, set())
                check(f"{name} move {i + 1} {k}", m, {o: v for o, v in (against or everything).items()
                                                       if not any(o.startswith(s) for s in skip)})

    # 1. fixed against fixed: the frame and the field against both dispensers, the field against the frame
    for k, m in fixed.items():
        check(k, m, disp)
    check("field", fixed["field"] + fixed["guides"], {k: fixed[k] for k in ("posts", "ybeams", "yrails")})

    R, tip, lift, ct = p["pf_reach"], p["pf_tip"], p["pf_lift"], p["card_t"]
    low, high = p["pf_hz_low"], p["pf_hz_high"]
    lanes = [p["pf_lanes[0]"], p["pf_lanes[1]"]]
    garages = [p["pf_garage[0]"], p["pf_garage[1]"]]

    # 2. take: down outside the garage, in at lift height, pick, back out with the card, up
    half = p["card[0]"] / 2
    for lane, gar, tag in zip(lanes, garages, ["hand", "deck"]):
        out_x = gar - 2 - R - tip                    # foot tip clear of the garage
        out_card = gar - 2 - R - max(tip, half)      # and a card on it
        ax = p["pf_take_x"] - R
        path(f"take {tag}", [(out_x, lane, high, 0, False), (out_x, lane, low + lift, 0, False),
                             (ax, lane, low + lift, 0, False), (ax, lane, low, 0, False)])
        path(f"take {tag} (card)", [(ax, lane, low + lift, 0, True), (out_card, lane, low + lift, 0, True),
                                    (out_card, lane, high, 0, True)])

    # 3. put back (deck): in with the card at lift height, set it down on the belts, back out empty
    lane, gar = lanes[1], garages[1]
    out_x, ax = gar - 2 - R - tip, p["pf_put_x"] - R
    out_card = gar - 2 - R - max(tip, half)
    set_hz = p["belt_top"] + ct
    path("put back (card)", [(out_card, lane, high, 0, True), (out_card, lane, set_hz + lift, 0, True),
                             (ax, lane, set_hz + lift, 0, True), (ax, lane, set_hz + 0.01, 0, True)])
    path("put back", [(ax, lane, set_hz, 0, False), (ax, lane, set_hz + lift, 0, False),
                      (out_x, lane, set_hz + lift, 0, False), (out_x, lane, high, 0, False)])

    # 4. recycle (deck): over the upper roller at travel height, down until the card is 1 over its belts
    ax = p["pf_recyc_x"] - R
    rec_hz = p["dk_up_belt"] + 1 + ct
    path("recycle (card)", [(ax, lane, high, 0, True), (ax, lane, rec_hz, 0, True)])
    path("recycle", [(ax, lane, rec_hz, 0, False), (ax, lane, high, 0, False)])

    # 5. travel at height with a card: per turn, the axis over the card centres it serves (0°: mat and docks, 90°: mat)
    for t in (0, 90):
        dx, dy = R * np.cos(np.radians(t)), R * np.sin(np.radians(t))
        x0, x1 = p[f"pf_cx[{t // 90}][0]"] - dx, p[f"pf_cx[{t // 90}][1]"] - dx
        y0, y1 = p[f"pf_cy[{t // 90}][0]"] - dy, p[f"pf_cy[{t // 90}][1]"] - dy
        for y in [y0, *(ln for ln in lanes if t == 0), y1]:
            path(f"travel {t}° y {y:.0f}", [(x0, y, high, t, True), (x1, y, high, t, True)])
        for x in [x0, x1]:
            path(f"travel {t}° x {x:.0f}", [(x, y0, high, t, True), (x, y1, high, t, True)])

    # 6. low on the mat: a card at each corner of the mat, the foot turned 0, 45, 90 (the head over it at lift height)
    edge = p["card[1]"] / 2
    for t in (0, 45, 90):
        for cx in [p["pf_mat_x[0]"] + edge, p["pf_mat_x[1]"] - edge]:
            for cy in [p["pf_mat_y[0]"] + edge, p["pf_mat_y[1]"] - edge]:
                x, y = cx - R * np.cos(np.radians(t)), cy - R * np.sin(np.radians(t))
                for k, m in moved((x, y, low + lift, t, True)).items():
                    check(f"mat {t}° card ({cx:.0f}, {cy:.0f}) {k}", m,
                          {o: v for o, v in everything.items() if o not in WRAPS.get(k, set())})

    # bury (proposal): down onto the empty hold in its garage, slid into line; everything but the hold's garage
    gar_body = [k for k in hand if f"[{p['pf_garage[0]']:.0f}..-3," in k]   # the hold's garage, by its x range
    ax = p["pf_bury_x"] - R
    bury_hz = p["tray_top"] + 0.5 + ct
    without = {k: v for k, v in everything.items() if k not in gar_body}
    nb = len(hits)
    path("bury (card)", [(ax, lanes[0], high, 0, True), (ax, lanes[0], bury_hz, 0, True),
                         (ax + p["pf_bury_dx"], lanes[0], bury_hz, 0, True)], against=without)
    roof = sum(v for v in (((m ^ hand[g]).volume() for g in gar_body
                            for m in swept((ax, lanes[0], high, 0, True), (ax, lanes[0], bury_hz, 0, True)).values())))

    # the head against its own carriage and bridge, over the whole stroke and both turns (the arm runs in its block)
    for t in (0, 90):
        for a, b in [(low, high)]:
            for k, m in swept((0, 0, a, t, True), (0, 0, b, t, True)).items():
                if k in HEAD or k in GRIP or k == "card":
                    own = {o: v for o, v in moved((0, 0, a, t, False)).items() if o in BRIDGE + CARRIAGE}
                    check(f"stroke {t}° {k}", m, {o: v for o, v in own.items() if not (k == "arm" and o == "zblock")})

    # the stops: the pin swings free from 0° to 90° and meets the mount's walls just past either end
    for t in (0, 45, 90):
        check(f"pin {t}°", head[t]["pin"], {"mount": head[0]["mount"]})
    past = {t: (m ^ head[0]["mount"]).volume() for t, m in pins_past.items()}

    # the gripper's own motion: rocker, pad and frame against each other, the foot and the grip servo
    for g, ms in motion.items():
        own = {"foot": head[0]["foot"], "gservo": head[0]["gservo"]}
        for i, k in enumerate(GRIP):
            check(f"grip {g:.0f}° {k}", ms[k], {**own, **{o: ms[o] for o in GRIP[i + 1:]}})

    # canaries
    take_ax = p["pf_take_x"] - R
    into_floor = p["gar_floor[0]"] - p["pf_foot_top"] + 0.5
    canaries = {
        "foot 0.5 into the hand's garage floor (take)":
            sum((m ^ hand[g]).volume() for g in gar_body for m in moved((take_ax, lanes[0], into_floor, 0, False)).values()),
        "head 1 past the deck's garage (put back)":
            sum((m ^ v).volume() for k, v in deck.items()
                for m in moved((p["pf_put_x"] - R + 3, lanes[1], set_hz + lift, 0, False)).values()),
        "recycled card 1 off centre (shelves)":
            sum((moved((p["pf_recyc_x"] - R, lanes[1] + 1, rec_hz, 0, True))["card"] ^ v).volume() for v in deck.values()),
        "rocker 1 lower at release (the pad's block)": (rocker_low ^ motion[rel]["pad"]).volume(),
        "pin 3° past 0° (left wall)": past[-3],
        "pin 3° past 90° (right wall)": past[93],
        "travel 5 lower (the deck's upper frame)":
            sum((m ^ v).volume() for v in deck.values()
                for m in swept((p["pf_cx[0][1]"] - R, p["pf_cy[0][0]"], high - 5, 0, True),
                               (p["pf_cx[0][1]"] - R, p["pf_cy[0][1]"], high - 5, 0, True)).values()),
    }

    bad = [(k, v) for k, v in hits if v > 1e-3]
    for k, v in bad:
        print(f"{k}: {v:.2f} mm³")
    bury_bad = [k for k, v in hits[nb:] if v > 1e-3]
    for k in bury_bad:
        print(f"  bury: {k}")
    print(f"bury (proposal): {'clear' if not bury_bad else 'blocked'} but for the hold's garage, "
          f"{roof:.0f} mm³ into it (its roof, #125)")
    print(f"{len(hits)} pairs, {len(bad)} overlapping; canaries: " + ", ".join(f"{k} {v:.0f} mm³" for k, v in canaries.items()))
    return 1 if bad or min(canaries.values()) < 1 else 0


if __name__ == "__main__":
    sys.exit(main())
