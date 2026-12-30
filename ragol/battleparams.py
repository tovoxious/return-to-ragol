"""Enemy stat files (BattleParamEntry.dat, _on.dat, _lab.dat, _lab_on.dat): the online EXP (release 1.1.9c4) and the online
resistances (release 1.2.2c6).

The four files have the same size and layout (docs/research/game-program.md, "Enemy stat files"). The first 4 * 0x60 * 0x24 bytes are the
stat table: for each of the 4 difficulties 0x60 enemy slots of 0x24 bytes (eight u16 stats, two floats, three u32, little endian even
on the GameCube). The u32 at +0x1C is the EXP an enemy gives. The attack table follows (0x30 per slot), then at 0x7E00 the resistance
table (0x20 per slot: an s16 evp bonus, then the u16 resistances EFR EIC ETH ELT EDK, fire, ice, thunder, light and dark, then four
u32 and an s32 dfp bonus; newserv BattleParamsIndex.hh), then movement data, which is not touched.

The game loads the _on file when it is online (and in one other game mode), the plain file otherwise. Online enemies give about half
the EXP; 1.1.9c4 makes them give what they give offline. Since 1.2.2c6 the online resistances are the offline ones plus 15%, never
above 80 (dark: 100), and a value that is already at or above that cap offline is kept as it is (tovox, 2026-11-16).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

DIFFICULTIES = 4
SLOTS = 0x60
ENTRY_SIZE = 0x24
EXP_OFFSET = 0x1C
FILE_SIZE = 0xF600  # 62,976 bytes, all four files


@dataclass(frozen=True)
class LeftAlone:
    """A slot whose EXP differs online and offline, but where one side has none: nothing to match, so it was not touched."""
    difficulty: int
    slot: int
    offline_exp: int
    online_exp: int


@dataclass
class Report:
    changed: int = 0  # entries whose online EXP was set to the offline EXP
    left_alone: list[LeftAlone] = field(default_factory=list)


def _at(difficulty: int, slot: int) -> int:
    return (difficulty * SLOTS + slot) * ENTRY_SIZE + EXP_OFFSET


def exp_at(data: bytes | bytearray, difficulty: int, slot: int) -> int:
    return struct.unpack_from("<I", data, _at(difficulty, slot))[0]


def set_exp(data: bytearray, difficulty: int, slot: int, value: int) -> None:
    struct.pack_into("<I", data, _at(difficulty, slot), value)


def match_online_exp(offline: bytes, online: bytes) -> tuple[bytes, Report]:
    """A copy of the online file in which every entry that has EXP in both files gets the offline value.

    An entry where only one side has EXP is not the same enemy in both files (an online-only enemy, or a slot that is empty
    online), so there is nothing to match and it keeps its value; the report lists those. Everything else in the file is
    byte for byte the input. Raises ValueError for a file of the wrong size."""
    for label, data in (("offline", offline), ("online", online)):
        if len(data) != FILE_SIZE:
            raise ValueError(f"the {label} stat file is {len(data):,} bytes, expected {FILE_SIZE:,} (62976)")
    out = bytearray(online)
    report = Report()
    for difficulty in range(DIFFICULTIES):
        for slot in range(SLOTS):
            off, on = exp_at(offline, difficulty, slot), exp_at(online, difficulty, slot)
            if off == on:
                continue
            if off == 0 or on == 0:
                report.left_alone.append(LeftAlone(difficulty, slot, off, on))
                continue
            set_exp(out, difficulty, slot, off)
            report.changed += 1
    return bytes(out), report


# --- resistances (release 1.2.2c6) ---

RESIST_TABLE = 0x7E00
RESIST_SIZE = 0x20
RESIST_FIELDS = ("EFR", "EIC", "ETH", "ELT", "EDK")  # fire, ice, thunder, light, dark: u16 at +2 to +0xA of an entry
RESIST_RAISE_PERCENT = 15
RESIST_CAP = 80  # fire, ice, thunder and light online never pass 80 ...
DARK_CAP = 100  # ... and dark (EDK) never passes 100, unless the offline value is already at or above the cap


@dataclass
class ResistReport:
    raised: int = 0  # online values that went up
    lowered: int = 0  # online values that went down (the online file had more than offline + 15%)
    kept_above_cap: int = 0  # offline values at or above the cap, copied as they are
    left_alone: list[tuple[int, int]] = field(default_factory=list)  # (difficulty, slot) without resistances offline


def _resist_at(difficulty: int, slot: int) -> int:
    return RESIST_TABLE + (difficulty * SLOTS + slot) * RESIST_SIZE + 2


def resists_at(data: bytes | bytearray, difficulty: int, slot: int) -> tuple[int, ...]:
    return struct.unpack_from("<5H", data, _resist_at(difficulty, slot))


def set_resists(data: bytearray, difficulty: int, slot: int, values) -> None:
    struct.pack_into("<5H", data, _resist_at(difficulty, slot), *values)


def online_resist(offline_value: int, name: str) -> int:
    """The online value of one resistance: the offline value plus 15%, rounded to the nearest whole number (halves up), at most 80
    (EDK: 100). An offline value already at or above the cap is kept as it is."""
    if name not in RESIST_FIELDS:
        raise ValueError(f"{name} is not a resistance ({', '.join(RESIST_FIELDS)})")
    cap = DARK_CAP if name == "EDK" else RESIST_CAP
    if offline_value >= cap:
        return offline_value
    return min((offline_value * (100 + RESIST_RAISE_PERCENT) + 50) // 100, cap)


def match_online_resists(offline: bytes, online: bytes) -> tuple[bytes, ResistReport]:
    """A copy of the online file whose five resistances in every slot are online_resist() of the offline ones, also where that is
    lower than the online value before (tovox's choice, 2026-11-16).

    A slot with no resistance at all offline but some online is not the same enemy in both files (Episode 2 slots 0x34 to 0x39), so
    it keeps its online values; the report lists those. Every other byte, including the evp and dfp bonus of each entry, stays as it
    was. Raises ValueError for a file of the wrong size."""
    for label, data in (("offline", offline), ("online", online)):
        if len(data) != FILE_SIZE:
            raise ValueError(f"the {label} stat file is {len(data):,} bytes, expected {FILE_SIZE:,} (62976)")
    out = bytearray(online)
    report = ResistReport()
    for difficulty in range(DIFFICULTIES):
        for slot in range(SLOTS):
            off, on = resists_at(offline, difficulty, slot), resists_at(online, difficulty, slot)
            if not any(off):
                if any(on):
                    report.left_alone.append((difficulty, slot))
                continue
            new = tuple(online_resist(v, name) for v, name in zip(off, RESIST_FIELDS))
            for v, name, before, after in zip(off, RESIST_FIELDS, on, new):
                report.kept_above_cap += v >= (DARK_CAP if name == "EDK" else RESIST_CAP)
                report.raised += after > before
                report.lowered += after < before
            set_resists(out, difficulty, slot, new)
    return bytes(out), report
