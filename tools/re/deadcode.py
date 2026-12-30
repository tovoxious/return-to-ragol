"""Static reachability over a DOL's text sections: finds code nothing can reach (candidate space for our code).

Nodes are chunks of code split at branch targets and after unconditional terminators. Edges:
branch (b, bl, bc with absolute target), fallthrough, and address pairs (lis + addi/ori) that form a code address.
Roots: the DOL entry and every aligned data word, anywhere in the DOL, whose value points into text
(function pointers, vtables, jump tables). Conservative: false roots only hide dead code, never invent it.

Usage (project venv): python tools/re/deadcode.py PsoV3.dol [MIN_BYTES]
"""
import bisect
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ragol.dol import Dol  # noqa: E402


def analyse(dol: Dol):
    text = [s for s in dol.sections if s.kind == "text"]
    lo, hi = min(s.address for s in text), max(s.address + s.size for s in text)

    def in_text(a):
        return any(s.address <= a < s.address + s.size for s in text)

    words = {}  # address -> instruction word
    for s in text:
        blob = dol.read(s.address, s.size)
        for i, w in enumerate(struct.unpack(f">{s.size // 4}I", blob)):
            words[s.address + 4 * i] = w
    addrs = sorted(words)

    starts, refs = {dol.entry}, []  # refs: (source address, target address)
    for a in addrs:
        w = words[a]
        op = w >> 26
        if op in (18, 16):
            if op == 18:
                off = w & 0x03FFFFFC
                off = off - 0x4000000 if off & 0x2000000 else off
            else:
                off = w & 0xFFFC
                off = off - 0x10000 if off & 0x8000 else off
            t = off if w & 2 else (a + off) & 0xFFFFFFFF
            if in_text(t):
                refs.append((a, t))
                starts.add(t)
        if w == 0x4E800020 or (op == 18 and not w & 1) or w == 0x4E800420:  # blr, b, bctr end a block
            if a + 4 in words:
                starts.add(a + 4)
    # address formation: lis rD,hi ... addi/ori rX,rD,lo
    lis = {}
    for a in addrs:
        w = words[a]
        op, rd, ra, imm = w >> 26, (w >> 21) & 31, (w >> 16) & 31, w & 0xFFFF
        if op == 15 and ra == 0:
            lis[rd] = imm << 16
        elif op in (14, 24) and ra in lis:
            simm = imm - 0x10000 if (imm & 0x8000 and op == 14) else imm
            t = (lis[ra] + simm) & 0xFFFFFFFF
            if lo <= t < hi and in_text(t) and t % 4 == 0:
                refs.append((a, t))
                starts.add(t)
    roots = {dol.entry}
    for s in dol.sections:
        blob = dol.read(s.address, s.size)
        for i in range(0, s.size - 3, 4):
            v = struct.unpack_from(">I", blob, i)[0]
            if lo <= v < hi and v % 4 == 0 and v in words:
                roots.add(v)
                starts.add(v)
    # NOTE: text sections also hold data words; they were scanned above as well, which only adds roots.
    sl = sorted(starts)

    def node(a):
        return bisect.bisect_right(sl, a) - 1

    edges = {i: set() for i in range(len(sl))}
    for a, t in refs:
        edges[node(a)].add(node(t))
    for i, st in enumerate(sl):  # fallthrough from the last instruction of a node
        end = sl[i + 1] if i + 1 < len(sl) else hi
        last = words.get(end - 4)
        if last is not None and not (last == 0x4E800020 or last == 0x4E800420 or ((last >> 26) == 18 and not last & 1)) and i + 1 < len(sl):
            edges[i].add(i + 1)
    live, stack = set(), [node(r) for r in roots]
    while stack:
        n = stack.pop()
        if n in live:
            continue
        live.add(n)
        stack.extend(edges[n] - live)
    dead = []
    for i, st in enumerate(sl):
        if i not in live:
            end = sl[i + 1] if i + 1 < len(sl) else hi
            dead.append((st, end))
    return dead


def merge(spans):
    out = []
    for a, b in sorted(spans):
        if out and out[-1][1] == a:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def main():
    dol = Dol.parse(Path(sys.argv[1]).read_bytes())
    minimum = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x400
    runs = merge(analyse(dol))
    total = sum(b - a for a, b in runs)
    print(f"unreachable code: {total:#x} bytes in {len(runs)} runs; runs >= {minimum:#x}:")
    for a, b in sorted(runs, key=lambda r: r[0] - r[1])[:40]:
        if b - a >= minimum:
            print(f"  {a:#010x}-{b:#010x}  {b - a:#7x}")


if __name__ == "__main__":
    main()
