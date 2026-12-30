"""Builds tiny synthetic GameCube images for tests (header, FST, a few files)."""
from __future__ import annotations

import struct
from pathlib import Path

FST_OFFSET = 0x2000
DATA_START = 0x10000


def _align(n: int, a: int) -> int:
    return (n + a - 1) // a * a


def make_tiny_iso(path: Path, files: dict[str, bytes], game_id: str = "GPOE8P", disc_revision: int = 0) -> None:
    """Header at 0, FST offset and size at 0x424/0x428, files from DATA_START (0x20 aligned).

    Names may contain '/' to put a file in a directory.
    """
    tree: dict = {}
    for name, data in files.items():
        node = tree
        parts = name.split("/")
        for d in parts[:-1]:
            node = node.setdefault(d, {})
        node[parts[-1]] = data

    entries: list[tuple[int, int, int, int]] = []  # (is_dir, name_offset, a, b)
    strtab = bytearray()
    blobs: list[tuple[int, bytes]] = []
    cursor = [DATA_START]

    def add(node: dict, parent: int) -> None:
        for nm in sorted(node):
            off = len(strtab)
            strtab.extend(nm.encode("shift_jis") + b"\0")
            idx = len(entries) + 1
            if isinstance(node[nm], dict):
                entries.append((1, off, parent, 0))
                add(node[nm], idx)
                entries[idx - 1] = (1, off, parent, len(entries) + 1)
            else:
                data = node[nm]
                pos = _align(cursor[0], 0x20)
                entries.append((0, off, pos, len(data)))
                blobs.append((pos, data))
                cursor[0] = pos + len(data)

    add(tree, 0)
    fst = bytearray(struct.pack(">III", 1 << 24, 0, len(entries) + 1))
    for is_dir, off, a, b in entries:
        fst += struct.pack(">III", (is_dir << 24) | off, a, b)
    fst += strtab

    image = bytearray(_align(cursor[0], 0x20))
    image[0:6] = game_id.encode("ascii")
    image[7] = disc_revision
    image[0x1C:0x20] = bytes.fromhex("c2339f3d")
    image[0x20:0x30] = b"TINY TEST DISC\0\0"
    struct.pack_into(">III", image, 0x420, 0x1000, FST_OFFSET, len(fst))
    image[FST_OFFSET:FST_OFFSET + len(fst)] = fst
    for pos, data in blobs:
        image[pos:pos + len(data)] = data
    Path(path).write_bytes(bytes(image))
