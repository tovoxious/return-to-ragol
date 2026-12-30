"""Simulate Dolphin's Action Replay engine (Core/ActionReplay.cpp semantics) on a DOL memory image.

Usage: python tools/re/ar_sim.py <GPOE8P.ini> <PsoV3.dol> [--all]
Prints, per code, which lines ran and which writes happened. Read only.
"""
from __future__ import annotations

import re
import struct
import sys
from pathlib import Path
from collections import OrderedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ragol.dol import Dol  # noqa: E402

MEM_BASE = 0x80000000
MEM_SIZE = 0x01800000


def load_mem(dol_path: str, game_id: bytes = b"GPOE8P") -> bytearray:
    data = open(dol_path, "rb").read()
    dol = Dol.parse(data)
    mem = bytearray(MEM_SIZE)
    for s in dol.sections:
        mem[s.address - MEM_BASE:s.address - MEM_BASE + s.size] = data[s.offset:s.offset + s.size]
    mem[0:6] = game_id
    return mem


def parse_ini(path: str):
    text = open(path, encoding="utf-8", errors="replace").read()
    parts = re.split(r"^\[(.+?)\]\s*$", text, flags=re.M)
    sec = {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}
    enabled = [l.strip()[1:] for l in sec.get("ActionReplay_Enabled", "").splitlines() if l.strip().startswith("$")]
    codes: "OrderedDict[str, list[tuple[int,int]]]" = OrderedDict()
    cur = None
    for line in sec.get("ActionReplay", "").splitlines():
        line = line.strip()
        if line.startswith("$"):
            cur = line[1:]
            codes[cur] = []
        elif cur and re.fullmatch(r"[0-9A-Fa-f]{8} [0-9A-Fa-f]{8}", line):
            a, v = (int(x, 16) for x in line.split())
            codes[cur].append((a, v))
    gecko = {}
    cur = None
    for line in sec.get("Gecko", "").splitlines():
        line = line.strip()
        if line.startswith("$"):
            cur = line[1:]
            gecko[cur] = []
        elif cur and line:
            gecko[cur].append(line)
    gecko_enabled = [l.strip()[1:] for l in sec.get("Gecko_Enabled", "").splitlines() if l.strip().startswith("$")]
    return codes, enabled, gecko, gecko_enabled


def rd(mem, addr, size):
    o = (addr | MEM_BASE) - MEM_BASE
    b = mem[o:o + size]
    return int.from_bytes(b, "big")


def wr(mem, addr, size, val):
    o = (addr | MEM_BASE) - MEM_BASE
    mem[o:o + size] = val.to_bytes(size, "big")


TYPES = {1: "==", 2: "!=", 3: "<s", 4: ">s", 5: "<u", 6: ">u", 7: "&"}


def compare(v1, v2, t, size):
    # Dolphin: CompareValues<T>(val1, val2, type) with T = u8/u16/u32 (float for size 3);
    # the signed compares cast to int, which for u8/u16 is still the unsigned value, and for u32 is signed.
    if size == 2 and t in (3, 4):
        v1s = v1 - (1 << 32) if v1 & 0x80000000 else v1
        v2s = v2 - (1 << 32) if v2 & 0x80000000 else v2
    else:
        v1s, v2s = v1, v2
    if t == 1:
        return v1 == v2
    if t == 2:
        return v1 != v2
    if t == 3:
        return v1s < v2s
    if t == 4:
        return v1s > v2s
    if t == 5:
        return v1 < v2
    if t == 6:
        return v1 > v2
    if t == 7:
        return bool(v1 & v2)
    raise ValueError(t)


def run_code(mem, ops, log):
    skip = 0  # >0: lines, -1: all, -2: until 00000000 40000000
    for a, v in ops:
        if skip:
            if skip > 0:
                skip -= 1
                log.append(("skip", a, v))
            elif skip == -1:
                log.append(("skip-all", a, v))
                continue
            elif skip == -2:
                log.append(("skip-until", a, v))
                if a == 0 and v == 0x40000000:
                    skip = 0
            continue
        if a == 0:
            z = v >> 29
            if z == 0:
                log.append(("end", a, v))
                return
            if z == 2:
                log.append(("zcode-norm", a, v))
                continue
            log.append(("zcode-other", a, v))
            return
        gcaddr = (a & 0x01FFFFFF) | MEM_BASE
        size = (a >> 25) & 3
        typ = (a >> 27) & 7
        sub = (a >> 30) & 3
        if typ == 0:
            if sub == 0:
                if size == 0:
                    cnt = (v >> 8) + 1
                    for i in range(cnt):
                        wr(mem, gcaddr + i, 1, v & 0xFF)
                    log.append(("write8x%d" % cnt, gcaddr, v & 0xFF))
                elif size == 1:
                    cnt = (v >> 16) + 1
                    for i in range(cnt):
                        wr(mem, gcaddr + 2 * i, 2, v & 0xFFFF)
                    log.append(("write16x%d" % cnt, gcaddr, v & 0xFFFF))
                else:
                    wr(mem, gcaddr, 4, v)
                    log.append(("write32", gcaddr, v))
            else:
                log.append(("normal-sub%d" % sub, gcaddr, v))
            continue
        # conditional
        nbytes = {0: 1, 1: 2, 2: 4, 3: 4}[size]
        mask = {0: 0xFF, 1: 0xFFFF, 2: 0xFFFFFFFF, 3: 0xFFFFFFFF}[size]
        cur = rd(mem, gcaddr, nbytes)
        ok = compare(cur, v & mask, typ, size)
        log.append(("if %s%d [%08X]=%X %s %X -> %s" % ("u" if size < 2 else "", 8 * nbytes, gcaddr, cur, TYPES[typ], v & mask, ok), a, v))
        if not ok:
            skip = {0: 1, 1: 2, 2: -2, 3: -1}[sub]


def main():
    ini, dol = sys.argv[1], sys.argv[2]
    show_all = "--all" in sys.argv
    codes, enabled, gecko, gecko_enabled = parse_ini(ini)
    mem = load_mem(dol)
    print("Gecko codes:", list(gecko), "enabled:", gecko_enabled)
    for name, ops in codes.items():
        on = name in enabled
        if not on and not show_all:
            continue
        log = []
        run_code(mem, ops, log)
        print(f"\n== {'ON ' if on else 'off'} {name}")
        for kind, a, v in log:
            print(f"   {kind:60s} {a:08X} {v:08X}")


if __name__ == "__main__":
    main()
