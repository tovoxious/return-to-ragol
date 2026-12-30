import pytest

from ragol.asm import assemble
from ragol.emu import Emu, EmuTimeout


def test_emu_simple():
    e = Emu()
    e.load(0x80006000, assemble("li r3, 35\nblr", 0x80006000))
    assert e.call(0x80006000) == 35


def test_emu_runs_game_leaf(real_dol, emu_with_dol):
    emu_with_dol.w32(0x8050EA10, 0x81000000)  # players[0]
    assert emu_with_dol.call(0x801BA74C, 0) == 0x81000000
    assert emu_with_dol.call(0x801BA74C, 12) == 0


def test_args_land_in_r3_to_r10_and_registers_are_set_up():
    e = Emu()
    e.load(0x80006000, assemble("add r3, r3, r10\nadd r3, r3, r13\nadd r3, r3, r2\nblr", 0x80006000))
    assert e.call(0x80006000, 1, 0, 0, 0, 0, 0, 0, 2) == (1 + 2 + 0x805DA600 + 0x805DFD00) & 0xFFFFFFFF


def test_memory_accessors_are_big_endian():
    e = Emu()
    e.w32(0x81000000, 0x11223344)
    assert (e.r8(0x81000000), e.r16(0x81000000), e.r32(0x81000000)) == (0x11, 0x1122, 0x11223344)
    e.w16(0x81000010, 0xAABB)
    e.w8(0x81000012, 0xCC)
    assert e.r32(0x81000010) == 0xAABBCC00


def test_regs_argument_and_reg_accessor():
    e = Emu()
    e.load(0x80006000, assemble("mr r3, r31\nblr", 0x80006000))
    assert e.call(0x80006000, regs={31: 0x1234}) == 0x1234 and e.reg(31) == 0x1234


def test_stop_address_ends_the_run_before_executing_it():
    e = Emu()
    e.load(0x80006000, assemble("li r3, 1\nli r4, 2\nli r5, 3\nblr", 0x80006000))
    e.call(0x80006000, stop=0x80006008)
    assert (e.reg(3), e.reg(4), e.reg(5), e.pc) == (1, 2, 0, 0x80006008)


def test_trap_replaces_a_function_and_sees_its_arguments():
    e = Emu()
    seen = []
    e.load(0x80006000, assemble("mflr r31\nli r3, 7\nbl 0x80006100\nmtlr r31\nblr", 0x80006000))
    e.load(0x80006100, assemble("li r3, 99\nblr", 0x80006100))  # the real body must never run
    e.trap(0x80006100, lambda emu: (seen.append(emu.reg(3)), emu.set_reg(3, 42)))
    assert e.call(0x80006000) == 42 and seen == [7]


def test_cr0_reports_lt_gt_eq():
    for value, expect in ((1, "lt"), (5, "eq"), (9, "gt")):
        e = Emu()
        e.load(0x80006000, assemble("cmpwi r3, 5\nblr", 0x80006000))
        e.call(0x80006000, value)
        assert e.cr0() == expect


def test_runaway_loop_times_out():
    e = Emu()
    e.load(0x80006000, assemble("loop:\nb loop", 0x80006000))
    with pytest.raises(EmuTimeout):
        e.call(0x80006000, max_insns=1000)


def test_stop_can_be_several_addresses_and_pc_tells_which_one_was_hit():
    e = Emu()
    src = "cmpwi r3, 5\nblt low\nli r4, 1\nb done\nlow:\nli r4, 2\ndone:\nblr"
    e.load(0x80006000, assemble(src, 0x80006000))
    low, high = 0x80006010, 0x8000600C  # the `li r4, 2` and the `li r4, 1`
    e.call(0x80006000, 3, stop=[low, high])
    assert e.pc == low
    e.call(0x80006000, 9, stop=(low, high))
    assert e.pc == high


def test_stop_hooks_do_not_pile_up_between_calls():
    e = Emu()
    e.load(0x80006000, assemble("li r4, 1\nli r4, 2\nblr", 0x80006000))
    e.call(0x80006000, stop=[0x80006004])
    assert e.pc == 0x80006004
    assert e.call(0x80006000, 7) == 7 and e.pc == 0x817FFF00  # no stop this time: runs to the return
