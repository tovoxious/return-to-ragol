"""List every compare against 30 (and subfic ..., 30) in a DOL's text, with a first guess at what is compared.

For each `cmpwi/cmplwi rX, 30` it looks back up to 14 instructions for what wrote rX:
  inv+0x1C : lha/lhz/lwz rX, 0x1C(rY)   (an inventory item count: a capacity candidate)
  call     : rX came from a function call (r3)
  other    : anything else
Usage (project venv): python tools/re/capsites.py PsoV3.dol
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ragol.dol import Dol  # noqa: E402

LOOKBACK = 14


def func_start(code, i):
    for k in range(i, max(i - 4000, 0), -1):
        if code[k] & 0xFFFF8000 == 0x94218000:  # stwu r1, -N(r1)
            return k
    return None


def scan(dol: Dol):
    rows = []
    for s in dol.sections:
        if s.kind != "text":
            continue
        code = struct.unpack(f">{s.size // 4}I", dol.read(s.address, s.size))
        for i, w in enumerate(code):
            op = w >> 26
            kind = None
            if op in (11, 10) and (w & 0xFFFF) == 30:  # cmpi / cmpli
                kind, reg = ("cmpwi" if op == 11 else "cmplwi"), (w >> 16) & 31
            elif op == 8 and (w & 0xFFFF) == 30:  # subfic rD, rA, 30
                kind, reg = "subfic", (w >> 16) & 31
            if not kind:
                continue
            origin = "other"
            for j in range(i - 1, max(i - LOOKBACK, 0), -1):
                v = code[j]
                vop, rd = v >> 26, (v >> 21) & 31
                if vop in (40, 42, 32, 41) and rd == reg:  # lhz, lha, lwz, lhzu
                    origin = "inv+0x1C" if (v & 0xFFFF) == 0x1C else f"load +{v & 0xFFFF:#x}"
                    break
                if vop == 18 and v & 1 and reg == 3:
                    origin = "call"
                    break
                if vop in (14, 15, 24, 31, 21) and rd == reg:
                    origin = "computed"
                    break
            fs = func_start(code, i)
            rows.append((s.address + 4 * i, kind, reg, origin, s.address + 4 * fs if fs is not None else 0))
    return rows


def main():
    dol = Dol.parse(Path(sys.argv[1]).read_bytes())
    rows = scan(dol)
    print(f"{len(rows)} compares or subfic with 30")
    for addr, kind, reg, origin, fn in rows:
        print(f"{addr:08X} {kind:7s} r{reg:<2d} from {origin:14s} func {fn:08X}")


if __name__ == "__main__":
    main()
