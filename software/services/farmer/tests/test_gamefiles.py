"""The game data out of the APKs on the phone (#144), on a zip served by a fake adb in dd blocks."""

import io
import lzma
import os
import zipfile

import pytest

from buddy_farmer import gamefiles
from buddy_farmer.gamefiles import PhoneFile, decode, refresh
from test_gamedata import CSV

PKG = "com.example.game"


def supercell(text: str) -> bytes:
    """Like the game's files: "Sig:" + 64 bytes, LZMA-alone with its size field cut to 4 bytes."""
    raw = text.encode()
    packed = lzma.compress(raw, format=lzma.FORMAT_ALONE)   # its size field: 8 bytes, "unknown"
    return b"Sig:" + b"\x01" * 64 + packed[:5] + len(raw).to_bytes(4, "little") + packed[13:]


def apk(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


class FakeAdb:
    def __init__(self, version: str, apks: dict[str, bytes]):
        self.version, self.apks, self.calls = version, apks, []

    def app_version(self, package):
        return self.version

    def shell(self, *args, timeout=20):
        if args[:2] == ("pm", "path"):
            return "".join(f"package:{p}\n" for p in self.apks)
        if args[0] == "stat":
            return f"{len(self.apks[args[-1].strip(chr(39))])}\n"
        raise AssertionError(args)

    def adb(self, *args, timeout=20):
        assert args[0] == "exec-out"
        self.calls.append(args[1])
        cmd = dict(kv.split("=", 1) for kv in args[1].split()[1:4])
        data, bs, k = self.apks[cmd["if"].strip("'")], int(cmd["bs"]), int(cmd["skip"])
        return data[k * bs:(k + 1) * bs]


def logic_apk(extra: int = 0) -> bytes:
    files = {f"assets/logic/{n}.csv": supercell("\n".join(lines) + "\n") for n, lines in CSV.items()}
    files["assets/csv/3d.csv"] = b"not ours"
    files["assets/logic/sub/x.csv"] = b"not ours either"
    files["assets/big.bin"] = os.urandom(extra)
    return apk(files)


def test_decode_takes_the_games_files_and_plain_ones():
    assert decode(supercell("Name,Level\nCannon,1\n")) == b"Name,Level\nCannon,1\n"
    assert decode(b"Name\nx\n") == b"Name\nx\n"


def test_phone_file_reads_across_blocks_and_caches_them(monkeypatch):
    monkeypatch.setattr(gamefiles, "BLOCK", 16)
    data = bytes(range(100))
    adb = FakeAdb("1", {"/a.apk": data})
    f = PhoneFile(adb, "/a.apk")
    assert f.size == 100
    f.seek(10)
    assert f.read(30) == data[10:40]
    f.seek(-5, io.SEEK_END)
    assert f.read(50) == data[95:]
    f.seek(12)
    f.read(4)
    assert f.reads == 5   # blocks 0, 1, 2, 5, 6: the second read of block 0 came from the cache


def test_refresh_writes_the_logic_csvs_of_the_installed_version_and_drops_the_old(tmp_path, monkeypatch):
    monkeypatch.setattr(gamefiles, "BLOCK", 4096)
    root = tmp_path / "gamedata"
    (root / "19.32.4" / "apk").mkdir(parents=True)
    (root / "19.32.4" / "apk" / "base.apk").write_bytes(b"old copy")
    big = logic_apk(extra=200_000)
    adb = FakeAdb("19.32.21", {"/data/app/x==/base.apk": b"PK not a zip", "/data/app/x==/split_asset.apk": big})
    got = refresh(adb, PKG, root)
    assert got.startswith(f"game data 19.32.21: {len(CSV)} CSVs") and "dropped 19.32.4" in got
    logic = root / "19.32.21" / "logic"
    assert sorted(p.stem for p in logic.iterdir()) == sorted(CSV)
    assert (logic / "buildings.csv").read_text().startswith("Name,GlobalID")
    assert [p.name for p in root.iterdir()] == ["19.32.21"]
    # only the zip index and the logic entries came over, not the big file in between
    assert len(adb.calls) < len(big) // 4096 // 2
    assert refresh(adb, PKG, root) is None   # up to date: nothing read
    assert all("x==/split" not in c for c in adb.calls[len(adb.calls):])


def test_refresh_keeps_the_old_data_when_the_new_doesnt_parse(tmp_path):
    root = tmp_path / "gamedata"
    (root / "1.0" / "logic").mkdir(parents=True)
    (root / "1.0" / "logic" / "buildings.csv").write_text("x")
    adb = FakeAdb("2.0", {"/b.apk": apk({"assets/logic/buildings.csv": b"Name\nString\n"})})
    with pytest.raises(Exception):
        refresh(adb, PKG, root)
    assert sorted(p.name for p in root.iterdir()) == ["1.0"]
