"""Disassemble ranges of a DOL memory image, optionally with every AR/Gecko write of the INI applied (intent mode).

Usage: python tools/re/ar_dis.py <dol> <ini|-> addr[:count] ...   (count in instructions, default 16)
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ar_sim import load_mem, parse_ini, MEM_BASE  # noqa: E402
from capstone import Cs, CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN  # noqa: E402


def apply_intent(mem, ini):
    """Apply every write line of every code (Gecko 04 and AR 04 alike) as the author meant it, conditions ignored."""
    codes, enabled, *_ = parse_ini(ini)
    for name, ops in codes.items():
        for a, v in ops:
            if (a >> 24) in (0x04, 0x05):
                addr = (a & 0x01FFFFFF) | MEM_BASE
                mem[addr - MEM_BASE:addr - MEM_BASE + 4] = v.to_bytes(4, "big")
    return mem


def main():
    dol, ini = sys.argv[1], sys.argv[2]
    mem = load_mem(dol)
    orig = bytes(mem)
    if ini != "-":
        apply_intent(mem, ini)
    md = Cs(CS_ARCH_PPC, CS_MODE_32 | CS_MODE_BIG_ENDIAN)
    for spec in sys.argv[3:]:
        if ":" in spec:
            a, n = spec.split(":")
            a, n = int(a, 16), int(n)
        else:
            a, n = int(spec, 16), 16
        print(f"--- {a:08X}")
        for i in range(n):
            addr = a + 4 * i
            o = addr - MEM_BASE
            w = mem[o:o + 4]
            ins = list(md.disasm(bytes(w), addr))
            txt = f"{ins[0].mnemonic} {ins[0].op_str}" if ins else ".long"
            mark = " *" if w != orig[o:o + 4] else ""
            print(f"{addr:08X}  {w.hex().upper()}  {txt}{mark}")


if __name__ == "__main__":
    main()
