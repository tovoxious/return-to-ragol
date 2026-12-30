"""Print [[patch]] tables that move the fields behind a 30 entry array inside a menu object (gate G2, shop and bank).

Usage (project venv): python tools/re/fieldshift.py DOL SHIFT_HEX LOW_HEX HIGH_HEX FUNC [FUNC...]

Every load or store with a displacement from LOW to HIGH (inclusive) on a register other than r0, r1, r2 and r13, inside
the listed functions, gets SHIFT added. The functions are the methods of the object class (the ones the scan in the
session found touching those fields); the array stays where it is and simply gets SHIFT more bytes before the fields.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ragol.dol import Dol  # noqa: E402


def main() -> int:
    dol = Dol.parse(Path(sys.argv[1]).read_bytes())
    shift, low, high = (int(x, 16) for x in sys.argv[2:5])
    for arg in sys.argv[5:]:
        f = int(arg, 16)
        end = f + 4
        while dol.read_word(end) >> 16 != 0x9421:
            end += 4
        for a in range(f, end, 4):
            w = dol.read_word(a)
            op, ra, imm = w >> 26, (w >> 16) & 31, w & 0xFFFF
            if 32 <= op <= 55 and ra not in (0, 1, 2, 13) and low <= imm <= high:
                new = (w & 0xFFFF0000) | (imm + shift)
                print(f'[[patch]]\nname = "ui_{a:08x}"\naddress = 0x{a:08x}\noriginal = 0x{w:08x}\nnew = 0x{new:08x}\ngroup = "ui"  # field {imm:#x} -> {imm + shift:#x} in {f:08X}\n')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
