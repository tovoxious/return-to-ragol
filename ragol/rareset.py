"""Direct, minimal edits of the game's rare drop archive (itemrt.gsl).

newserv can re-encode the whole archive, but it writes a different box layout (704 byte members instead of the
original 640, another member order and size). To change as little as possible we patch the original members in
place: only the probability byte and item code of the box and enemy slots that tovox's drop table changes.

Member layout (GameCube ItemRT*.rel, 640 bytes, found by hex dump and checked against newserv's decode of all
80 Episode 1 and 2 members, see tests): 101 enemy entries of 4 bytes (probability byte, 3 byte item code), then
30 box area numbers (bytes) and 30 box entries of 4 bytes; an offsets struct (enemy offset, box count, areas offset,
entries offset) whose position is stored in the last 16 bytes of the member's relocation footer.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from fractions import Fraction

SLOT = 0x800  # members sit in 0x800 byte sectors
ENTRY = 0x30  # archive table entry: name (0x20), sector offset, size, 8 bytes padding
BOX_COUNT = 30
MONSTER_COUNT = 101
_SUFFIX = {"Normal": "n", "Hard": "h", "VeryHard": "v", "Ultimate": "u"}
SECTION_NAMES = ["Viridia", "Greennill", "Skyly", "Bluefull", "Purplenum", "Pinkal", "Redria", "Oran", "Yellowboze", "Whitill"]
# Box area numbers inside a member, from the data: each key has exactly one number that matches in all 40 members of its episode.
BOX_AREA = {
    **{(1, k): n for n, k in enumerate(["Box-Forest1", "Box-Forest2", "Box-Cave1", "Box-Cave2", "Box-Cave3", "Box-Mine1",
                                         "Box-Mine2", "Box-Ruins1", "Box-Ruins2", "Box-Ruins3"], 1)},
    **{(2, k): n for n, k in enumerate(["Box-VRTempleAlpha", "Box-VRTempleBeta", "Box-VRSpaceshipAlpha", "Box-VRSpaceshipBeta",
                                         "Box-JungleNorth", "Box-JungleEast", "Box-Mountain", "Box-Seaside",
                                         "Box-SeabedUpper", "Box-SeabedLower"], 1)},
}


# Slot of an enemy inside a member's 101 enemy entries, derived from the data: each key has exactly one slot whose entry
# matches the decoded table in all 80 Episode 1 and 2 members (tests check this against the real archive). Only the
# enemies the drop table edits are listed.
MONSTER_INDEX = {"BOOMA": 9, "DELSABER": 30, "SINOW_BERILL": 62,
                 # release 1.2.3c7 (checked in all 80 members of the 1.2.2c6 archive; SINOW_ZOA is in the 40 Episode 2 ones only)
                 "RAG_RAPPY": 5, "SO_DIMENIAN": 43, "GILLCHIC": 50, "SINOW_ZOA": 69,
                 # release 1.3.3c8 (checked in all 40 Episode 1 members of the 1.3.2c8 archive)
                 "DRAGON": 44}


def prob_to_fraction(pc: int) -> Fraction:
    """The game's rare probability byte as a fraction (the same value newserv shows as, for example, 5/512)."""
    shift = max(0, ((pc >> 3) & 0x1F) - 4)
    return Fraction((2 << shift) * ((pc & 7) + 7), 1 << 32)


_GRID = sorted((prob_to_fraction(pc), pc) for pc in range(256))


def fraction_to_prob_floor(value: Fraction) -> int:
    """The probability byte for the largest storable rate not above `value` (newserv rounds down too)."""
    best = None
    for frac, pc in _GRID:  # ascending; first pc wins among equal values
        if frac <= value and (best is None or frac > best[0]):
            best = (frac, pc)
    return best[1] if best else 0


def member_name(episode: int, difficulty: str, section_id: int) -> str:
    return f"ItemRT{'l' if episode == 2 else ''}{_SUFFIX[difficulty]}{section_id}.rel"


@dataclass(frozen=True)
class Member:
    data: bytes
    monsters: list
    box_areas: list
    boxes: list
    rares_offset: int

    def with_monster(self, slot: int, prob: int, code: int) -> bytes:
        """The member with enemy entry `slot` set; every other byte unchanged."""
        out = bytearray(self.data)
        out[4 * slot:4 * slot + 4] = bytes([prob]) + code.to_bytes(3, "big")
        return bytes(out)

    def with_box(self, slot: int, prob: int, code: int) -> bytes:
        """The member with box entry `slot` set; every other byte unchanged."""
        at = self.rares_offset + 4 * slot
        out = bytearray(self.data)
        out[at:at + 4] = bytes([prob]) + code.to_bytes(3, "big")
        return bytes(out)


def parse_member(data: bytes) -> Member:
    if len(data) < 32:
        raise ValueError("member too short")
    root = struct.unpack(">I", data[-16:-12])[0]
    if not 0 < root <= len(data) - 16:
        raise ValueError("unexpected member footer")
    monsters_off, count, areas_off, rares_off = struct.unpack(">IIII", data[root:root + 16])
    if count != BOX_COUNT or monsters_off != 0 or areas_off + count > len(data) or rares_off + 4 * count > len(data):
        raise ValueError(f"unexpected member layout: {monsters_off=} {count=} {areas_off=} {rares_off=}")
    monsters = [(data[4 * i], int.from_bytes(data[4 * i + 1:4 * i + 4], "big")) for i in range(MONSTER_COUNT)]
    areas = list(data[areas_off:areas_off + count])
    boxes = [(data[rares_off + 4 * k], int.from_bytes(data[rares_off + 4 * k + 1:rares_off + 4 * k + 4], "big")) for k in range(count)]
    return Member(bytes(data), monsters, areas, boxes, rares_off)


@dataclass
class GslEntry:
    name: str
    offset: int  # in sectors
    size: int
    table_pos: int


class Gsl:
    """A big endian GSL archive. replace() only ever rewrites one member's slot and its size field."""

    def __init__(self, data: bytes):
        self._data = bytearray(data)
        self.entries: list[GslEntry] = []
        pos = 0
        while pos + ENTRY <= len(data) and data[pos:pos + 0x20].strip(b"\0"):
            off, size = struct.unpack(">II", data[pos + 0x20:pos + 0x28])
            self.entries.append(GslEntry(data[pos:pos + 0x20].split(b"\0")[0].decode(), off, size, pos))
            pos += ENTRY

    def _entry(self, name: str) -> GslEntry:
        for e in self.entries:
            if e.name == name:
                return e
        raise KeyError(name)

    def _capacity(self, e: GslEntry) -> int:
        later = [x.offset for x in self.entries if x.offset > e.offset]
        end = min(later) * SLOT if later else len(self._data)
        return end - e.offset * SLOT

    def read(self, name: str) -> bytes:
        e = self._entry(name)
        return bytes(self._data[e.offset * SLOT:e.offset * SLOT + e.size])

    def replace(self, name: str, data: bytes) -> "Gsl":
        e = self._entry(name)
        if len(data) > self._capacity(e):
            raise ValueError(f"{name}: {len(data)} bytes do not fit the {self._capacity(e)} byte slot")
        start = e.offset * SLOT
        self._data[start:start + len(data)] = data
        struct.pack_into(">I", self._data, e.table_pos + 0x24, len(data))
        e.size = len(data)
        return self

    def to_bytes(self) -> bytes:
        return bytes(self._data)


def patch_archive(archive: bytes, original: dict, modified: dict) -> bytes:
    """Apply the box and enemy rare changes between two decoded rare tables (newserv JSON, mode Normal) to the archive.

    Only entries that differ are written (probability byte kept as it was when the rate string is unchanged).
    Raises ValueError for any other kind of change (enemies not in MONSTER_INDEX, entry counts), which this patcher
    does not do.
    """
    gsl = Gsl(archive)
    orig_modes, new_modes = original["Normal"], modified["Normal"]
    for ep in (1, 2):
        for diff in _SUFFIX:
            for sid, sid_name in enumerate(SECTION_NAMES):
                before = orig_modes[f"Episode{ep}"][diff][sid_name]
                after = new_modes[f"Episode{ep}"][diff][sid_name]
                if before == after:
                    continue
                name = member_name(ep, diff, sid)
                member = parse_member(gsl.read(name))
                data = member.data
                for key in after:
                    if before[key] == after[key]:
                        continue
                    if len(before[key]) != len(after[key]):
                        raise ValueError(f"{name} {key}: only same-length rare changes can be patched")
                    if key.startswith("Box-"):
                        slots = [k for k in range(BOX_COUNT) if member.box_areas[k] == BOX_AREA[(ep, key)]]
                        if len(slots) != len(after[key]):
                            raise ValueError(f"{name} {key}: member has {len(slots)} slots, table has {len(after[key])}")
                        for slot, old, new in zip(slots, before[key], after[key]):
                            if old == new:
                                continue
                            prob = member.boxes[slot][0] if old[0] == new[0] else fraction_to_prob_floor(Fraction(new[0]))
                            data = parse_member(data).with_box(slot, prob, new[1])
                    elif key in MONSTER_INDEX and len(after[key]) == 1:
                        slot, (old, new) = MONSTER_INDEX[key], (before[key][0], after[key][0])
                        prob = member.monsters[slot][0] if old[0] == new[0] else fraction_to_prob_floor(Fraction(new[0]))
                        data = parse_member(data).with_monster(slot, prob, new[1])
                    else:
                        raise ValueError(f"{name} {key}: only box rares and the enemies {sorted(MONSTER_INDEX)} can be patched")
                gsl.replace(name, data)
    return gsl.to_bytes()
