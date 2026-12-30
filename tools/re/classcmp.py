"""Find code that tests an item's class byte (data1[1]) against constants.

Looks for a byte load that can read data1[1] (lbz rA, 0xED(rB) for a TItem, lbz rA, 1(rB) for an item-data struct)
followed within a few instructions by cmpwi/cmplwi rA, CONST (or subtract/addi tricks are not followed).
Usage (project venv): python tools/re/classcmp.py PsoV3.dol [HEX_CLASS ...]
"""
import struct
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ragol.dol import Dol  # noqa: E402

WINDOW = 8
LOAD_OFFSETS = (0xED, 1)  # TItem data1[1], item-data struct data1[1]


def scan(dol: Dol, classes):
    hits = defaultdict(list)
    for s in dol.sections:
        if s.kind != "text":
            continue
        code = struct.unpack(f">{s.size // 4}I", dol.read(s.address, s.size))
        for i, w in enumerate(code):
            if w >> 26 != 34:  # lbz
                continue
            ra_dst, off = (w >> 21) & 31, w & 0xFFFF
            if off not in LOAD_OFFSETS:
                continue
            for j in range(i + 1, min(i + 1 + WINDOW, len(code))):
                v = code[j]
                if (v >> 26) in (11, 10) and ((v >> 16) & 31) == ra_dst and (v & 0xFFFF) in classes:  # cmpi / cmpli
                    hits[v & 0xFFFF].append((s.address + 4 * i, off, s.address + 4 * j))
                if (v >> 26) in (32, 34, 40, 15) and ((v >> 21) & 31) == ra_dst:  # register overwritten: stop
                    break
    return hits


def main():
    dol = Dol.parse(Path(sys.argv[1]).read_bytes())
    wanted = [int(x, 16) for x in sys.argv[2:]] or [0x0D, 0x0E, 0x10, 0x11, 0x12, 0x13]
    hits = scan(dol, set(wanted))
    for c in wanted:
        print(f"class 0x{c:02X}: {len(hits[c])} compare(s)")
        for load, off, cmp_ in hits[c]:
            print(f"    load {load:#010x} (+{off:#x})  compare {cmp_:#010x}")


if __name__ == "__main__":
    main()
