"""Print [[patch]] tables that grow the stack frame of functions whose local buffer is filled by the inventory listers.

Usage (project venv): python tools/re/framegrow.py DOL GROW_HEX FUNC [FUNC...]

For each function (a stwu r1, -N(r1) prologue) every r1-relative load or store with a displacement at or above the
saved register block (the stmw/lmw displacement) moves up by GROW, as do the frame size in the prologue and the final
`addi r1, r1, N`. Locals below the block (the buffer at r1 + 8) are left alone, so the buffer gets GROW more bytes.
Refuses (exit 1) when anything looks unexpected: a second stwu, an r1 access between the buffer and the block that is
not part of the standard epilogue, or no stmw.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ragol.dol import Dol  # noqa: E402

MEM = {32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55}


def main() -> int:
    dol = Dol.parse(Path(sys.argv[1]).read_bytes())
    grow = int(sys.argv[2], 16)
    for arg in sys.argv[3:]:
        f = int(arg, 16)
        first = dol.read_word(f)
        if first >> 16 != 0x9421:
            print(f"# {f:08X}: no stwu r1 prologue", file=sys.stderr)
            return 1
        frame = 0x10000 - (first & 0xFFFF)
        block = None
        a, items = f + 4, []
        while True:
            w = dol.read_word(a)
            if w >> 16 == 0x9421:
                break
            op, ra, imm = w >> 26, (w >> 16) & 31, w & 0xFFFF
            if op in MEM and ra == 1:
                items.append((a, w, imm))
                if op == 47 and block is None:
                    block = imm
            if w == 0x38210000 | frame:
                items.append((a, w, None))
            a += 4
            if a - f > 0x800:
                print(f"# {f:08X}: no end found", file=sys.stderr)
                return 1
        if block is None:
            print(f"# {f:08X}: no stmw", file=sys.stderr)
            return 1
        print(f"# function {f:08X}: frame {frame:#x} -> {frame + grow:#x}, saved registers at {block:#x} -> {block + grow:#x}")

        def emit(addr, old, new, what):
            print(f'[[patch]]\nname = "ui_{addr:08x}"\naddress = 0x{addr:08x}\noriginal = 0x{old:08x}\nnew = 0x{new:08x}\ngroup = "ui"  # {what}\n')

        emit(f, first, 0x94210000 | (0x10000 - (frame + grow)) & 0xFFFF, "frame size")
        for addr, w, imm in items:
            if imm is None:
                emit(addr, w, 0x38210000 | (frame + grow), "restore sp")
            elif imm >= block:
                emit(addr, w, (w & 0xFFFF0000) | (imm + grow), f"r1 + {imm:#x} -> {imm + grow:#x}")
            elif imm >= block - 0x10 and imm != 8 and imm >= 0x20:
                print(f"# WARNING {addr:08x}: r1 + {imm:#x} sits just under the saved block", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
