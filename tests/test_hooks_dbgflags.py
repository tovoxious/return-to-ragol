import pytest

from ragol import memmap as m
from ragol.config import ROOT
from ragol.emu import R13
from ragol.patcher import load_hooks, select_hooks

SET_DIFF, SET_CUR, CLEAR, COPY, CREATE = 0x801F469C, 0x801F4790, 0x801F498C, 0x801F494C, 0x80201354
WRITE_BACK, AFTER_CLEAR, CREATE_END, RETURNED = 0x801F43B4, 0x80201424, 0x80201468, 0x802A1280


def ring(emu):
    count = emu.r32(m.DEBUG_RING)
    return count, [tuple(emu.r32(m.DEBUG_RING + 0x10 + 16 * i + 4 * k) for k in range(4)) for i in range(8)]


def test_the_group_is_left_out_of_a_default_build():
    hooks = load_hooks(ROOT / "asm" / "hooks.toml")
    assert {h.address for h in hooks if h.group == "dbgflags"} == {SET_DIFF, SET_CUR, CLEAR, COPY, CREATE, WRITE_BACK, AFTER_CLEAR, CREATE_END, RETURNED, 0x8000E41C, 0x8000E334}
    assert not {h.name for h in select_hooks(hooks) if h.group == "dbgflags"}


@pytest.mark.parametrize("addr,reg,hid", [(SET_DIFF, 4, 11), (SET_CUR, 3, 12)])
def test_a_pack_flag_set_is_logged_with_the_caller_and_the_flag_byte(emu, addr, reg, hid):
    emu.w8(m.PACK_FLAG_BYTE, 0x40)
    emu.call(addr, regs={3: 0 if reg == 4 else 0x3F1, reg: 0x3F1, "lr": 0x80123456}, stop=[addr + 4])
    count, entries = ring(emu)
    assert count == 1 and entries[0] == (0x80123456, 0 if reg == 4 else 0x3F1, 0x40, hid)


@pytest.mark.parametrize("addr,reg", [(SET_DIFF, 4), (SET_CUR, 3)])
def test_other_flags_are_not_logged(emu, addr, reg):
    for flag in (0x3EF, 0x3F3, 5):
        emu.call(addr, regs={reg: flag}, stop=[addr + 4])
    assert ring(emu)[0] == 0


@pytest.mark.parametrize("addr,hid", [(CLEAR, 13), (CREATE, 15), (WRITE_BACK, 16), (AFTER_CLEAR, 17), (CREATE_END, 18), (RETURNED, 19)])
def test_the_clear_the_creation_and_the_save_write_back_are_always_logged(emu, addr, hid):
    emu.call(addr, regs={3: 2, "lr": 0x80654321}, stop=[addr + 4])
    count, entries = ring(emu)
    assert count == 1 and (entries[0][0], entries[0][3]) == (0x80654321, hid)


def test_the_slot_load_is_logged_with_the_current_slot_variable(emu):
    emu.w32(R13 - 0x468C, 2)
    emu.call(COPY, regs={3: 0, "lr": 0x8020026C}, stop=[COPY + 4])
    count, entries = ring(emu)
    assert count == 1 and entries[0][0] == 0x8020026C and entries[0][1] == 2 and entries[0][3] == 14


def test_memcpy_and_memset_are_logged_only_when_they_cover_the_flag_byte(emu):
    for entry, hid in ((0x8000E41C, 21), (0x8000E334, 22)):
        emu.w32(m.DEBUG_RING, 0)
        near = m.PACK_FLAG_BYTE - 0x10
        emu.call(entry, regs={3: near + 0x20, 4: 0x81000000, 5: 0x10, "lr": 0x80111111}, stop=[entry + 4])  # ends before the byte
        emu.call(entry, regs={3: m.PACK_FLAG_BYTE + 1, 4: 0x81000000, 5: 0x10, "lr": 0x80111111}, stop=[entry + 4])  # starts after it
        assert ring(emu)[0] == 0
        emu.load(0x81000000, bytes(range(0x40, 0x60)))
        emu.call(entry, regs={3: near, 4: 0x81000000, 5: 0x20, "lr": 0x80123456}, stop=[entry + 4])
        count, entries = ring(emu)
        byte = 0x50 if entry == 0x8000E41C else 0x00
        assert count == 1 and entries[0] == (0x80123456, near, byte, hid)
