"""Research only: build candidate PsoV3.dol files with tovox's kept Action Replay codes made permanent.

- One-word writes go in place (exactly the words Dolphin's AR engine writes, see arsim.py).
- Code blocks the codes keep in low memory (0x80005000, 0x8000AFD0) or in text0 padding (0x8000E0A8, 0x8000E19C) move into
  the free part of RtR's own code island (0x803C6F20 to 0x803C7CA0); branches are re-aimed, the Stat Display block's two
  variables and two floats move with it.
Usage: python tools/re/ar_candidate.py <in.dol> <ini> <out.dol>
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ar_sim import load_mem, parse_ini, run_code, MEM_BASE  # noqa: E402
from ragol.dol import Dol  # noqa: E402

KEEP = [
    "01 - Download Quests: Decryption Key Saver [Ralf]",
    "02 - Download Quests: Decryption Key Enabler [Ralf]",
    "03 - Download Quests: PRS Compression Enabler [Ralf]",
    "Dark Falz Drop Items [Ralf]",
    "Extended Dressing Room [Ralf]",
    "Olga Flow Drop Items [Ralf]",
    "Improved Orochi-Agito Special [Ralf]",
    "Lock On Window: Show Enemy HP Bar [Ralf]",
    "Newmans: Improved TP Regeneration [Ralf]",
    "Improved Lavis Cannon Special [Ralf]",
    "Improved Lavis Blade Special [Ralf]",
    "Improved Drill Launcher Special [Ralf]",
    "Improved Berdysh Special [Ralf]",
    "Improved Twin Psychogun Special [Ralf]",
    "Improved Windmill Special [Ralf]",
    "VR spaceship item drop bugfix",
    "Improved Belra Cannon Special [Ralf]",
    "Stat Display",
    "Disable Logo Screens [Ralf]",
]
DROP = [
    "Improved Hildeblue's Cane Special [Ralf]",
    "Improved Twin Blaze Special [Ralf]",
    "Improved Technical Crozier Special [Ralf]",
    "Improved The Sigh of a God Special [Ralf]",
]

# old cave range (start, end) -> new start, all in the island's free stub space
CAVES = {
    (0x80005000, 0x80005194): 0x803C7000,  # Stat Display: vars 0x00/0x04, floats 0x08/0x0C, code from 0x10
    (0x8000E0A8, 0x8000E0F8): 0x803C7200,  # Dark Falz
    (0x8000E19C, 0x8000E1D8): 0x803C7260,  # Olga Flow
    (0x8000AFD0, 0x8000B004): 0x803C72A0,  # PRS enabler (0x34 bytes)
    (0x8000B010, 0x8000B038): 0x803C72E0,  # key saver (0x28)
    (0x8000B040, 0x8000B05C): 0x803C7320,  # key enabler (0x1C)
}
FREE = (0x803C6F20, 0x803C7CA0)


def reloc(addr: int) -> int | None:
    for (s, e), n in CAVES.items():
        if s <= addr < e:
            return n + (addr - s)
    return None


def branch_target(word: int, addr: int) -> int | None:
    op = word >> 26
    if op == 18:
        li = word & 0x03FFFFFC
        if li & 0x02000000:
            li -= 0x04000000
        return (li if word & 2 else addr + li) & 0xFFFFFFFF
    if op == 16:
        bd = word & 0xFFFC
        if bd & 0x8000:
            bd -= 0x10000
        return (bd if word & 2 else addr + bd) & 0xFFFFFFFF
    return None


def set_branch(word: int, addr: int, target: int) -> int:
    op = word >> 26
    d = target - addr
    if op == 18:
        assert -0x02000000 <= d < 0x02000000, (hex(addr), hex(target))
        return (word & 0xFC000003) | (d & 0x03FFFFFC)
    if op == 16:
        assert -0x8000 <= d < 0x8000, (hex(addr), hex(target))
        return (word & 0xFFFF0003) | (d & 0xFFFC)
    raise ValueError(hex(word))


def statdisplay_fix(word: int) -> int:
    """Re-base the Stat Display block's own references to 0x80005000..0x8000500C onto 0x803C7000.."""
    op = word >> 26
    if op == 15 and (word & 0xFFFF) == 0x8000 and ((word >> 16) & 31) == 0:  # lis rD, 0x8000
        return (word & 0xFFFF0000) | 0x803C
    if op in (32, 36) and 0x5000 <= (word & 0xFFFF) <= 0x500C:  # lwz/stw rX, 0x500n(rY)
        return (word & 0xFFFF0000) | ((word & 0xFFFF) - 0x5000 + 0x7000)
    if op == 24 and (word & 0xFFFF) == 0x5008:  # ori rA, rS, 0x5008
        return (word & 0xFFFF0000) | 0x7008
    return word


def dolphin_writes(ini: str, dol_path: str) -> dict[str, list[tuple[int, int]]]:
    codes, enabled, *_ = parse_ini(ini)
    out = {}
    for name in KEEP + DROP:
        mem = load_mem(dol_path)
        log = []
        run_code(mem, codes[name], log)
        out[name] = [(a, v) for kind, a, v in log if kind == "write32"]
    return out


def build(dol_in: str, ini: str, dol_out: str) -> list[str]:
    data = open(dol_in, "rb").read()
    dol = Dol.parse(data)
    report = []
    writes = dolphin_writes(ini, dol_in)
    for name in KEEP:
        for a, v in writes[name]:
            new_a = reloc(a)
            if new_a is not None:  # a word of a moved code block
                w = v
                t = branch_target(w, a)
                if t is not None:
                    nt = reloc(t)
                    w = set_branch(w, new_a, nt if nt is not None else t)
                if (0x80005000, 0x80005194) and 0x80005000 <= a < 0x80005194:
                    w = statdisplay_fix(w)
                assert FREE[0] <= new_a < FREE[1]
                assert dol.read_word(new_a) == 0, hex(new_a)
                dol.write(new_a, w.to_bytes(4, "big"))
                report.append(f"{name[:40]:40s} cave {a:08X} -> {new_a:08X} {w:08X}")
            else:
                if not dol.contains(a):
                    raise SystemExit(f"{name}: {a:08X} is outside the DOL and not a known code block")
                w = v
                t = branch_target(w, a)
                if t is not None and reloc(t) is not None:
                    w = set_branch(w, a, reloc(t))
                old = dol.read_word(a)
                dol.write(a, w.to_bytes(4, "big"))
                report.append(f"{name[:40]:40s} word {a:08X} {old:08X} -> {w:08X}")
    open(dol_out, "wb").write(dol.to_bytes())
    return report


if __name__ == "__main__":
    for line in build(sys.argv[1], sys.argv[2], sys.argv[3]):
        print(line)
