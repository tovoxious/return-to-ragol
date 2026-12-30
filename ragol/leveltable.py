"""The game's level table (PlyLevelTbl.cpt): per class and level, the stats gained and the EXP needed."""
from __future__ import annotations

import struct
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .iso import GcIso
from .newserv import Newserv

# --- PlyLevelTbl.cpt, decoded (big endian PR2): 12 blocks of 200 entries, found through a class to block offset list ---
TABLE_FILE = "PlyLevelTbl.cpt"
TABLE_SIZE = 0x7100
OFFSETS_AT = 0x7080  # 12 big endian u32, indexed by the character class number
ENTRY_SIZE = 12  # atp mst evp hp dfp ata lck tp (u8 each, tp is always 0), then the EXP needed to reach the level (u32)
LEVELS = 200
CLASSES = 12
STAT_NAMES = ("ATP", "MST", "EVP", "HP", "DFP", "ATA", "LCK")


class LevelTableError(Exception):
    pass


@dataclass(frozen=True)
class Entry:
    gains: tuple[int, ...]  # ATP MST EVP HP DFP ATA LCK, added when this level is reached
    exp: int  # EXP needed to reach this level


class LevelTable:
    def __init__(self, data: bytes):
        if len(data) != TABLE_SIZE:
            raise LevelTableError(f"level table is {len(data)} bytes, expected {TABLE_SIZE}")
        self.data = data
        self.offsets = struct.unpack_from(">12I", data, OFFSETS_AT)
        block = ENTRY_SIZE * LEVELS
        if any(o % block or o + block > OFFSETS_AT for o in self.offsets) or len(set(self.offsets)) != CLASSES:
            raise LevelTableError(f"unexpected class block offsets {self.offsets}")

    def entry(self, char_class: int, level: int) -> Entry:
        """`level` is the stored level, one less than the number shown in game."""
        if not (0 <= char_class < CLASSES and 0 <= level < LEVELS):
            raise LevelTableError(f"no table entry for class {char_class} level {level}")
        atp, mst, evp, hp, dfp, ata, lck, _tp, exp = struct.unpack_from(
            ">8BI", self.data, self.offsets[char_class] + level * ENTRY_SIZE)
        return Entry((atp, mst, evp, hp, dfp, ata, lck), exp)


def load_level_table(iso: Path, newserv: Newserv) -> LevelTable:
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / TABLE_FILE, Path(tmp) / "PlyLevelTbl.bin"
        src.write_bytes(GcIso(iso).read(TABLE_FILE))
        newserv.decompress_pr2_big_endian(src, out)
        return LevelTable(out.read_bytes())
