"""The game's data straight from the phone (#144): the installed version's `assets/logic/*.csv`, decoded into
`<data>/gamedata/<version>/logic` (what `gamedata.GameData` reads).

The APKs never leave the phone: the asset pack alone is ~730 MB, the logic CSVs a few MB of it. A zip is read from
its end (the central directory) and then entry by entry, so `PhoneFile` serves `zipfile` 1 MB blocks over adb
(`dd bs=1M skip=k`, ~0.1 s a block on the P20 Lite; `tail -c +N` reads from the start: 5 s for the same MB).

Supercell's CSVs: "Sig:" + a 64-byte signature, then LZMA-alone whose 8-byte size field is cut to 4 (#102).
Supercell's files: host only, never in Git."""

import io
import lzma
import shutil
import zipfile
from pathlib import Path

from .gamedata import GameData

BLOCK = 1 << 20
CACHE = 16            # blocks kept: the central directory and the entries being read
LOGIC = "assets/logic/"


class PhoneFile(io.RawIOBase):
    """A file on the phone as a read-only, seekable file (adb `exec-out dd`, whole blocks, cached)."""

    def __init__(self, adb, path: str, size: int | None = None):
        super().__init__()
        if "'" in path:
            raise ValueError(f"odd path {path!r}")
        self.adb, self.path = adb, path
        self.size = size if size is not None else int(adb.shell("stat", "-c", "%s", f"'{path}'").strip())
        self.pos = 0
        self._blocks: dict[int, bytes] = {}
        self.reads = 0   # adb calls: what a refresh cost

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self.pos, io.SEEK_END: self.size}[whence]
        self.pos = max(0, base + offset)
        return self.pos

    def _block(self, k: int) -> bytes:
        b = self._blocks.pop(k, None)
        if b is None:
            b = self.adb.adb("exec-out", f"dd if='{self.path}' bs={BLOCK} skip={k} count=1 2>/dev/null",
                             timeout=30)
            self.reads += 1
            want = min(BLOCK, self.size - k * BLOCK)
            if len(b) != want:
                raise OSError(f"{self.path}: block {k} came {len(b)} bytes, not {want}")
        self._blocks[k] = b   # most recent last
        while len(self._blocks) > CACHE:
            self._blocks.pop(next(iter(self._blocks)))
        return b

    def readinto(self, buf) -> int:
        n = min(len(buf), self.size - self.pos)
        done = 0
        while done < n:
            k, off = divmod(self.pos + done, BLOCK)
            chunk = self._block(k)[off:off + n - done]
            buf[done:done + len(chunk)] = chunk
            done += len(chunk)
        self.pos += n
        return n


def decode(raw: bytes) -> bytes:
    """A Supercell CSV's bytes → the plain CSV (plain ones pass through)."""
    if raw.startswith(b"Sig:"):
        raw = raw[68:]
    if raw[:1] == b"\x5d":   # LZMA-alone properties byte: the 4-byte size widened to 8 (unknown size: decoder reads on)
        return lzma.LZMADecompressor(lzma.FORMAT_ALONE).decompress(raw[:9] + b"\0" * 4 + raw[9:])
    return raw


def apk_paths(adb, package: str) -> list[str]:
    return [line.split(":", 1)[1].strip() for line in adb.shell("pm", "path", package).splitlines()
            if line.startswith("package:")]


def have(root: Path, version: str) -> bool:
    d = root / version / "logic"
    return d.is_dir() and any(d.glob("*.csv"))


def refresh(adb, package: str, root: Path) -> str | None:
    """The installed version's logic CSVs into `root/<version>/logic` unless they're there; then every other
    version's folder removed (the newest data is the only one read). What was done, or None (nothing to do)."""
    version = adb.app_version(package)
    if not version:
        return None
    if have(root, version):
        return _drop_others(root, version)
    tmp = root / f".{version}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    (tmp / "logic").mkdir(parents=True, mode=0o700)
    n, reads, bad = 0, 0, []
    for path in apk_paths(adb, package):
        f = PhoneFile(adb, path)
        try:
            with zipfile.ZipFile(io.BufferedReader(f, BLOCK)) as z:
                for e in z.infolist():
                    rest = e.filename[len(LOGIC):] if e.filename.startswith(LOGIC) else ""
                    if not rest.endswith(".csv") or "/" in rest:
                        continue
                    try:
                        data = decode(z.read(e))
                    except (lzma.LZMAError, EOFError) as err:
                        bad.append(f"{e.filename}: {err}")
                        continue
                    (tmp / "logic" / Path(e.filename).name).write_bytes(data)
                    n += 1
        except zipfile.BadZipFile:
            continue   # a split without a zip index: nothing of ours
        finally:
            reads += f.reads
    try:
        if not n:
            raise OSError(f"no {LOGIC}*.csv in {package} {version}'s APKs")
        GameData(tmp / "logic")   # parses, or the old data stays
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    final = root / version
    shutil.rmtree(final, ignore_errors=True)
    tmp.rename(final)
    out = (f"game data {version}: {n} CSVs ({reads} MB read on the phone)"
           + (f", {len(bad)} failed ({'; '.join(bad[:3])})" if bad else ""))
    dropped = _drop_others(root, version)
    return out + (f"; {dropped}" if dropped else "")


def _drop_others(root: Path, version: str) -> str | None:
    """Every other version's folder (and leftovers) under `root` removed: the APK copies of 11-29 too."""
    old = [p for p in root.iterdir() if p.name != version] if root.is_dir() else []
    for p in old:
        shutil.rmtree(p) if p.is_dir() else p.unlink()
    return f"dropped {', '.join(sorted(p.name for p in old))}" if old else None
