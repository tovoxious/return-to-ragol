"""Inspect a Dolphin MRAM dump (Memory panel, Export, Dump MRAM: 0x1800000 bytes starting at 0x80000000).

CLI: python -m ragol.memcheck DUMP   prints a JSON summary of the pack state, the local inventory and our overflow table.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

from ragol import memmap

BASE = 0x80000000
SIZE = 0x1800000
OVERFLOW_MAGIC = 0x5252504B  # "RRPK"
FLAGS = (("mono", memmap.PACK_FLAG_MONO), ("di", memmap.PACK_FLAG_DI), ("tri", memmap.PACK_FLAG_TRI))


class _Mem:
    def __init__(self, dump: bytes):
        if len(dump) != SIZE:
            raise ValueError(f"not an MRAM dump: {len(dump):#x} bytes, expected {SIZE:#x}")
        self.d = dump

    def ok(self, addr: int, n: int) -> bool:
        return BASE <= addr and addr + n <= BASE + SIZE

    def u8(self, a: int) -> int:
        return self.d[a - BASE]

    def u32(self, a: int) -> int:
        return struct.unpack_from(">I", self.d, a - BASE)[0]

    def s16(self, a: int) -> int:
        return struct.unpack_from(">h", self.d, a - BASE)[0]


def inspect(dump: bytes) -> dict:
    m = _Mem(dump)
    client = m.u32(memmap.LOCAL_CLIENT_ID)
    players = [m.u32(memmap.PLAYERS + 4 * i) for i in range(4)]

    count = None
    local = m.u32(memmap.PLAYERS + 4 * client) if client < 12 else 0
    if local and m.ok(local + memmap.PLAYER_INVENTORY, 4):
        inv = m.u32(local + memmap.PLAYER_INVENTORY)  # a pointer to the inventory object
        if inv and m.ok(inv + memmap.INV_COUNT, 2):
            count = m.s16(inv + memmap.INV_COUNT)

    flags = {name: False for name, _ in FLAGS}
    for name, n in FLAGS:  # the game's global quest flag array (Normal difficulty first), see memmap.QUEST_FLAGS
        flags[name] = bool(m.u8(memmap.QUEST_FLAGS + (n >> 3)) & (0x80 >> (n & 7)))
    level = 0
    for name, _ in FLAGS:  # in order, stopping at the first clear one
        if not flags[name]:
            break
        level += 1

    overflow = []
    for slot in range(memmap.OVERFLOW_SLOTS):
        rec = memmap.OVERFLOW_TABLE + slot * memmap.OVERFLOW_RECORD_SIZE
        n = min(m.u8(rec + 8), 15)
        items = [bytes(m.d[rec - BASE + 0x10 + i * 0x1C + 8: rec - BASE + 0x10 + i * 0x1C + 11]).hex() for i in range(n)]
        overflow.append({"magic_ok": m.u32(rec) == OVERFLOW_MAGIC, "creation_timestamp": m.u32(rec + 4),
                         "count": m.u8(rec + 8), "items": items})

    return {
        "local_client_id": client,
        "players": players,
        "offline": m.u32(memmap.IS_ONLINE) == memmap.OFFLINE_VALUE,
        "slot": m.u32(memmap.CHAR_SLOT),
        "local_inventory_count": count,
        "pack_flags": flags,
        "pack_level": level,
        "capacity": 30 + 5 * level,
        "marker_ok": m.u32(memmap.MARKER) == memmap.MARKER_VALUE,
        "overflow": overflow,
        "persist_stats": {"load_a_runs": m.u32(memmap.PERSIST_STATS) & 0xFF, "load_b_runs": (m.u32(memmap.PERSIST_STATS) >> 8) & 0xFF,
                          "saves": (m.u32(memmap.PERSIST_STATS) >> 16) & 0xFF, "loads_that_copied": m.u32(memmap.PERSIST_STATS) >> 24},
        "debug_bad": {"count": m.u32(memmap.DEBUG_BAD),
                      "regs": {n: hex(m.u32(memmap.DEBUG_BAD + 4 + 4 * i)) for i, n in
                               enumerate(["r27", "r28", "r29", "r30", "r31", "lr", "r1", "ret1", "ret2", "ret3", "ret4", "ret5", "r30+0xc", "r30+0x10", "r30+0x14", "r30_vtable", "vt+8", "vt+0xc"])}},
        "debug_ring": {"counter": m.u32(memmap.DEBUG_RING),
                       "entries": [[hex(m.u32(memmap.DEBUG_RING + 0x10 + 16 * i + 4 * k)) for k in range(4)] for i in range(8)]},
    }


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        raise SystemExit("usage: python -m ragol.memcheck DUMP")
    print(json.dumps(inspect(Path(args[0]).read_bytes()), indent=1))


if __name__ == "__main__":
    main()
