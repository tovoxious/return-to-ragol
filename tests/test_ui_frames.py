"""The eleven menu functions whose stack buffer (filled by the inventory listers) was 30 to 33 slots (gate G2)."""
import pytest

from ragol.emu import SENTINEL, STACK_TOP, Emu
from conftest import _section_dol

LISTERS = {0x801D4890, 0x801D4CB8, 0x801D4CEC}
FUNCS = [0x802788A8, 0x802789E0, 0x80278AB4, 0x80278BD8, 0x80278CCC, 0x80278DA4, 0x8027ABFC, 0x802D1F30,
         0x8021CF04, 0x80221440, 0x80221F08]
FAKE, VT, STUB = 0x81500000, 0x81501000, 0x81502000
CALLEE_SAVED = list(range(14, 32))


def callee_targets(dol, f):
    """Every bl target inside the function (it ends at the next stwu r1 prologue)."""
    out, a = set(), f + 4
    while not dol.read_word(a) >> 16 == 0x9421:
        w = dol.read_word(a)
        if w >> 26 == 18 and w & 1 and not w & 2:
            off = w & 0x03FFFFFC
            off -= 0x4000000 if off & 0x2000000 else 0
            out.add((a + off) & 0xFFFFFFFF)
        a += 4
    return out


def run(dol, f, items, patched=True):
    e = Emu()
    e.load_dol(dol)
    e.load(STUB, bytes.fromhex("4E800020"))
    for k in range(0x40):
        e.w32(VT + 4 * k, STUB)
    e.w32(FAKE + 0x18, VT)
    e.w32(FAKE + 0xD00, FAKE)
    e.w32(FAKE + 0x24, FAKE)
    called = {"lister": 0}

    def lister(pointers):
        def fn(emu):
            called["lister"] += 1
            for i in range(items):
                emu.w32(emu.reg(4) + 4 * i, FAKE if pointers else 0x06010000 + i)  # TItem pointers or item ids
            emu.set_reg(3, items)
        return fn

    for t in callee_targets(dol, f):
        if t in LISTERS:
            e.trap(t, lister(t != 0x801D4890))
        elif 0x80000000 <= t < 0x81800000 and t != f:
            e.trap(t, lambda emu: emu.set_reg(3, FAKE))
    regs = {r: 0x1000 + r for r in CALLEE_SAVED}
    regs[3] = FAKE
    e.call(f, regs=regs, max_insns=20000)
    return e, called


@pytest.mark.parametrize("f", FUNCS, ids=[f"{f:08X}" for f in FUNCS])
@pytest.mark.parametrize("items", [30, 36, 45])
def test_menu_buffers_hold_45_items_without_damaging_registers(real_dol_bytes, f, items):
    e, called = run(_section_dol(real_dol_bytes), f, items)
    assert called["lister"] >= 1, "the function never reached its lister: the harness is not testing it"
    assert e.pc == SENTINEL and e.reg(1) == STACK_TOP
    assert [e.reg(r) for r in CALLEE_SAVED] == [0x1000 + r for r in CALLEE_SAVED]


def test_the_unpatched_game_damages_registers_at_36_items(real_dol_bytes):
    """Control: the same harness on the original code shows the bug the patch fixes."""
    from ragol.dol import Dol

    e, called = run(Dol.parse(real_dol_bytes), 0x80278DA4, 36)
    assert called["lister"] >= 1
    assert [e.reg(r) for r in CALLEE_SAVED] != [0x1000 + r for r in CALLEE_SAVED]
