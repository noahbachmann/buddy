"""Real screenshots with what they show, checked by Dev or Claude by eye: the screen model's acceptance set (#103:
≥ 50 screens named and every number read). Host only: `fixtures/expected.json` + the PNGs (they show the player
name). `--cmd fixtures` and the host test run `check()`; `--cmd fixture <name> <kind> [number=text …]` adds the
live frame once its values are confirmed."""

import json
from pathlib import Path

import cv2

from .digits import Reader
from .layout import NUMBERS
from .screens import classify
from .templates import Templates


def check(fixtures: Path, templates: Path) -> tuple[int, list[str]]:
    """(screens checked, what was wrong)."""
    tpl, reader = Templates(templates), Reader(templates / "glyphs")
    time_reader = Reader(templates / "glyphs-time", fallback=templates / "glyphs")   # the window's time (#117)
    expected = json.loads((fixtures / "expected.json").read_text())
    wrong = []
    for name, want in sorted(expected.items()):
        img = cv2.imread(str(fixtures / name))
        if img is None:
            wrong.append(f"{name}: missing")
            continue
        kind = classify(img, tpl).kind.value
        if kind != want["kind"]:
            wrong.append(f"{name}: {kind} != {want['kind']}")
        for k, text in want.get("numbers", {}).items():
            got = (time_reader if k == "window_time" else reader).read(img, NUMBERS[k])
            if got != text:
                wrong.append(f"{name}: {k} {got!r} != {text!r}")
    return len(expected), wrong


def add(fixtures: Path, name: str, frame, kind: str, numbers: dict[str, str]) -> Path:
    fixtures.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = fixtures / f"{name}.png"
    cv2.imwrite(str(path), frame)
    exp_file = fixtures / "expected.json"
    try:
        expected = json.loads(exp_file.read_text())
    except (OSError, ValueError):
        expected = {}
    expected[path.name] = {"kind": kind, "numbers": numbers}
    exp_file.write_text(json.dumps(expected, indent=1, sort_keys=True))
    return path
