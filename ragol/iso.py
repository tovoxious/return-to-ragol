"""GameCube disc image reader and file replacer (FST walk as in tools/re/gcm_inspect.py)."""
from __future__ import annotations

import shutil
import struct
from dataclasses import dataclass
from pathlib import Path

DISC_CAPACITY = 0x57058000  # bytes on a GameCube mini-DVD
ALIGN = 0x8000
HEADER_SIZE = 0x440
_CHUNK = 8 << 20


@dataclass(frozen=True)
class FstEntry:
    index: int
    path: str
    offset: int
    size: int


def _align_up(n: int, a: int) -> int:
    return (n + a - 1) // a * a


class GcIso:
    """Reads the header and FST once. File data is read on demand; a handle is never kept open."""

    def __init__(self, path: Path, writable: bool = False):
        self.path = Path(path)
        self.writable = writable
        with open(self.path, "rb") as f:
            hdr = f.read(HEADER_SIZE)
            self.game_id = hdr[0:6].decode("ascii", "replace")
            self.disc_revision = hdr[7]
            _dol, self.fst_offset, self.fst_size = struct.unpack(">III", hdr[0x420:0x42C])
            f.seek(self.fst_offset)
            self._fst = bytearray(f.read(self.fst_size))
        self._entries = self._walk()
        self._end = max(self.path.stat().st_size, max((e.offset + e.size for e in self._entries.values()), default=0))

    def _walk(self) -> dict[int, FstEntry]:
        fst = self._fst
        n = struct.unpack(">I", fst[8:12])[0]
        strtab = fst[n * 12:]
        out: dict[int, FstEntry] = {}

        def name_at(o: int) -> str:
            return bytes(strtab[o:strtab.index(b"\0", o)]).decode("shift_jis", "replace")

        def walk(i: int, end: int, prefix: str) -> None:
            while i < end:
                flags_name, a, b = struct.unpack(">III", fst[i * 12:i * 12 + 12])
                nm = name_at(flags_name & 0xFFFFFF)
                if flags_name >> 24:
                    walk(i + 1, b, prefix + nm + "/")
                    i = b
                else:
                    out[i] = FstEntry(i, prefix + nm, a, b)
                    i += 1

        walk(1, n, "")
        return out

    def files(self) -> list[FstEntry]:
        return [self._entries[i] for i in sorted(self._entries)]

    def find(self, name: str) -> FstEntry:
        exact = [e for e in self._entries.values() if e.path == name]
        if exact:
            return exact[0]
        base = [e for e in self._entries.values() if e.path.rsplit("/", 1)[-1] == name]
        if len(base) == 1:
            return base[0]
        if base:
            raise KeyError(f"{name!r} is ambiguous: {sorted(e.path for e in base)}")
        raise KeyError(name)

    def read(self, name: str) -> bytes:
        e = self.find(name)
        with open(self.path, "rb") as f:
            f.seek(e.offset)
            return f.read(e.size)

    def replace(self, name: str, data: bytes) -> FstEntry:
        """Write `data` as the new content of `name` and rewrite its FST entry.

        Strictly smaller data goes in place. Anything else, including equal length, is appended at
        the end of the image (0x8000 aligned): that way every change shows up in the FST entry, which
        is what reset_working_copy relies on.
        """
        if not self.writable:
            raise PermissionError(f"{self.path} was opened read-only")
        e = self.find(name)
        if len(data) < e.size:
            offset = e.offset
        else:
            offset = _align_up(self._end, ALIGN)
            if offset + len(data) > DISC_CAPACITY:
                raise ValueError(f"{name}: image would end at {offset + len(data):#x}, past the disc capacity {DISC_CAPACITY:#x}")
        new = FstEntry(e.index, e.path, offset, len(data))
        with open(self.path, "r+b") as f:
            f.seek(0, 2)
            if f.tell() < offset:
                f.write(b"\0" * (offset - f.tell()))
            f.seek(offset)
            f.write(data)
            end = offset + len(data)
            if offset >= self._end:
                f.seek(0, 2)
                pad = _align_up(f.tell(), 0x20) - f.tell()
                f.write(b"\0" * pad)
                self._end = max(self._end, end + pad)
            struct.pack_into(">II", self._fst, e.index * 12 + 4, offset, len(data))
            f.seek(self.fst_offset + e.index * 12 + 4)
            f.write(struct.pack(">II", offset, len(data)))
        self._entries[e.index] = new
        return new


def _copy_range(src, dst, offset: int, size: int) -> None:
    src.seek(offset)
    dst.seek(offset)
    left = size
    while left > 0:
        chunk = src.read(min(_CHUNK, left))
        if not chunk:
            raise EOFError(f"source ended {left} bytes early")
        dst.write(chunk)
        left -= len(chunk)


def reset_working_copy(original: Path, work: Path) -> None:
    """Make `work` byte-identical to `original` without rewriting the whole 1.4 GB when possible.

    Missing, short or foreign-header work copies are copied in full. Otherwise only what replace() can
    have touched is restored: the data of every file whose FST entry differs, and the FST region.
    """
    original, work = Path(original), Path(work)
    osize = original.stat().st_size
    if not work.exists() or work.stat().st_size < osize:
        shutil.copyfile(original, work)
        return
    with open(original, "rb") as fo, open(work, "rb") as fw:
        same_header = fo.read(HEADER_SIZE) == fw.read(HEADER_SIZE)
    if not same_header:
        shutil.copyfile(original, work)
        return
    o, w = GcIso(original), GcIso(work)
    with open(original, "rb") as fo, open(work, "r+b") as fw:
        fw.truncate(osize)
        w_entries = {e.index: e for e in w.files()}
        for e in o.files():
            we = w_entries.get(e.index)
            if we is None or (we.offset, we.size) != (e.offset, e.size):
                _copy_range(fo, fw, e.offset, e.size)
        _copy_range(fo, fw, o.fst_offset, o.fst_size)
