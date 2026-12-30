"""The shop sell and bank deposit menu objects hold 45 entries (gate G2): fields moved behind a bigger array."""
import pytest

from ragol.dol import Dol
from ragol.emu import Emu
from conftest import _section_dol
from test_ui_frames import STUB, VT, FAKE, callee_targets

OBJ = 0x81600000
SHIFT = 0x1A4
SELL_CTOR, SELL_FILL = 0x8021D478, 0x8021CF04
BANK_CTOR, BANK_FILL = 0x802222D4, 0x80221F08
MEMSET, BASE_CTOR = 0x8000E334, 0x80223B34


def make(dol):
    e = Emu()
    e.load_dol(dol)
    e.load(STUB, bytes.fromhex("4E800020"))
    for k in range(0x40):
        e.w32(VT + 4 * k, STUB)
    e.w32(FAKE + 0x18, VT)
    e.w32(FAKE + 0xD00, FAKE)
    e.load(OBJ, b"\xAA" * 0x600)  # poison: anything the constructor does not set stays recognisable
    e.trap(BASE_CTOR, lambda emu: None)
    e.trap(MEMSET, lambda emu: emu.load(emu.reg(3), bytes([emu.reg(4) & 0xFF]) * emu.reg(5)))
    return e


def construct(e, ctor, size_arg_reg_values):
    e.call(ctor, OBJ, 0, FAKE, FAKE, 0x3333, max_insns=5000)


def fill(e, fill_fn, count, dol):
    e.w32(OBJ + 0x24, FAKE)
    lister_ptrs = {0x801D4CB8, 0x801D4CEC}

    def lister(emu):
        for i in range(count):
            emu.w32(emu.reg(4) + 4 * i, FAKE)
        emu.set_reg(3, count)

    for t in callee_targets(dol, fill_fn):
        if t in lister_ptrs:
            e.trap(t, lister)
        elif 0x80000000 <= t < 0x81800000 and t not in (fill_fn,):
            e.trap(t, lambda emu: emu.set_reg(3, 1))
    e.call(fill_fn, OBJ, max_insns=50000)


@pytest.mark.parametrize("ctor,fields", [(SELL_CTOR, (0x370, 0x374, 0x378, 0x37C, 0x3A8)), (BANK_CTOR, (0x370, 0x374, 0x378, 0x398))])
def test_constructor_clears_45_entries_and_uses_the_moved_fields(real_dol_bytes, ctor, fields):
    e = make(_section_dol(real_dol_bytes))
    construct(e, ctor, None)
    assert e.read(OBJ + 0x28, 0x4EC) == bytes(0x4EC)  # 45 entries cleared
    for f in fields:
        assert e.r32(OBJ + f + SHIFT) != 0xAAAAAAAA, hex(f)  # every field was set at its new place
    assert e.r32(OBJ + 0x370) == 0 and e.r32(OBJ + 0x374) == 0  # ... and the old places are the cleared array


@pytest.mark.parametrize("ctor,fill_fn,count_field,arg_field,arg_value",
                         [(SELL_CTOR, SELL_FILL, 0x374, 0x388, FAKE), (BANK_CTOR, BANK_FILL, 0x374, 0x380, FAKE)])
def test_filling_45_entries_leaves_the_fields_alone(real_dol_bytes, ctor, fill_fn, count_field, arg_field, arg_value):
    dol = _section_dol(real_dol_bytes)
    e = make(dol)
    construct(e, ctor, None)
    fill(e, fill_fn, 45, dol)
    assert e.r32(OBJ + count_field + SHIFT) == 45  # the count lives behind the 45 entries now
    assert e.r32(OBJ + arg_field + SHIFT) == arg_value  # a constructor argument stored behind the array is intact
    entry = lambda i: OBJ + 0x28 + 0x1C * i
    assert e.r32(entry(44)) == FAKE  # the last entry is stored where the array now ends, below the fields
    assert entry(44) + 0x1C <= OBJ + 0x370 + SHIFT


def test_the_unpatched_game_overwrites_fields_at_31_entries(real_dol_bytes):
    dol = Dol.parse(real_dol_bytes)
    e = make(dol)
    construct(e, SELL_CTOR, None)
    try:
        fill(e, SELL_FILL, 31, dol)
    except RuntimeError:
        pass  # the damaged fields send the menu into invalid memory: the crash you saw in the shop
    assert e.r32(OBJ + 0x388) != FAKE  # entry 31 landed on the owner pointer field (+0x388) and its neighbours
