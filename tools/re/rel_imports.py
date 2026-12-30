"""List the words that point into our code region in every file of the ISO, with the .rel modules first.

The game loads relocatable modules (*.rel) at run time. Their import tables hold plain big-endian addresses of DOL
functions, which a static pass over the DOL cannot see. movie.rel imports 0x803C5E58 and 0x803C5E68; our region once
started at 0x803C5E60 and broke both (see docs/research/game-program.md, test M3a).

Usage: python tools/re/rel_imports.py [lo hi]   (default: the whole 0x803C5E58 to 0x803C84D0 island)
"""
from __future__ import annotations

import sys

from ragol.config import load_config
from ragol.iso import GcIso


def main() -> None:
    lo, hi = (int(a, 16) for a in sys.argv[1:3]) if len(sys.argv) >= 3 else (0x803C5E58, 0x803C84D0)
    iso = GcIso(load_config().iso)
    rows = []
    for e in iso.files():
        if e.size == 0 or e.size > 40_000_000:
            continue
        data = iso.read(e.path)
        hits = [(i, w) for i in range(0, len(data) - 3, 4) if lo <= (w := int.from_bytes(data[i:i + 4], "big")) < hi]
        if hits:
            rows.append((not e.path.lower().endswith((".rel", ".dol")), e.path, hits))
    for _, path, hits in sorted(rows):
        print(path, len(hits), [(hex(i), hex(w)) for i, w in hits[:8]])


if __name__ == "__main__":
    main()
