import struct

import pytest

from ragol import memmap as m
from world import INV0, INV1, PART2, PLAYER0, setup_world

EXPORT_DST_BUF = 0x81500000
TIMESTAMP = 0x32683721
ORIG_WRITE_OK = 0x801D525C  # where the unhooked path continues (the call into the entry writer)
AFTER_ITEM = m.EXPORT_ENTRY_SKIP
LEVEL3 = ("mono", "di", "tri")


def record_addr(slot):
    return m.OVERFLOW_TABLE + slot * m.OVERFLOW_RECORD_SIZE


def activate(emu, active=True, slot=0):
    """Pretend h4a ran: export_active and the record of the slot."""
    emu.w32(m.EXPORT_ACTIVE, 1 if active else 0)
    emu.w32(m.EXPORT_RECORD, record_addr(slot))


class Writer:
    """Replaces the game's per-entry writer (0x801D4308): records (item, dst) and says it wrote an entry."""

    def __init__(self, emu, result=1):
        self.calls = []
        emu.trap(m.EXPORT_ENTRY_WRITE, lambda e: (self.calls.append((e.reg(3), e.reg(4))), e.set_reg(3, result)))


def at_walker_hook(emu, count, item=0x81700000):
    emu.w32(m.EXPORT_COUNT, count)
    emu.w32(m.EXPORT_DST, EXPORT_DST_BUF)
    return emu.call(0x801D5258, regs={3: item, 31: 0x81800000}, stop=[ORIG_WRITE_OK, AFTER_ITEM])


# ---- h4b: the per item hook in the walker ----

def test_h4b_below_30_normal(emu):
    setup_world(emu, *LEVEL3)
    activate(emu)
    w = Writer(emu)
    at_walker_hook(emu, 29)
    assert emu.pc == ORIG_WRITE_OK and emu.reg(4) == EXPORT_DST_BUF and emu.reg(3) == 0x81700000 and w.calls == []


def test_h4b_overflow_active(emu):
    setup_world(emu, *LEVEL3)
    activate(emu)
    w = Writer(emu)
    at_walker_hook(emu, 30)
    assert emu.pc == AFTER_ITEM
    assert w.calls == [(0x81700000, record_addr(0) + m.OVERFLOW_ITEMS)]
    assert emu.r32(m.EXPORT_COUNT) == 31 and emu.r32(m.EXPORT_DST) == EXPORT_DST_BUF  # dst does not move


def test_h4b_overflow_slot_44(emu):
    setup_world(emu, *LEVEL3, slot=2)
    activate(emu, slot=2)
    w = Writer(emu)
    at_walker_hook(emu, 44)
    assert w.calls == [(0x81700000, record_addr(2) + m.OVERFLOW_ITEMS + 14 * m.ITEM_SIZE)]
    assert emu.r32(m.EXPORT_COUNT) == 45


def test_h4b_full_active_skips(emu):
    setup_world(emu, *LEVEL3)
    activate(emu)
    w = Writer(emu)
    at_walker_hook(emu, 45)
    assert emu.pc == AFTER_ITEM and w.calls == [] and emu.r32(m.EXPORT_COUNT) == 45


def test_h4b_inactive_skips(emu):
    setup_world(emu, *LEVEL3)
    activate(emu, active=False)
    w = Writer(emu)
    at_walker_hook(emu, 30)
    assert emu.pc == AFTER_ITEM and w.calls == [] and emu.r32(m.EXPORT_COUNT) == 30


def test_h4b_a_failed_write_does_not_count(emu):
    setup_world(emu, *LEVEL3)
    activate(emu)
    Writer(emu, result=0)
    at_walker_hook(emu, 32)
    assert emu.pc == AFTER_ITEM and emu.r32(m.EXPORT_COUNT) == 32


# ---- h4c: where export_inventory returns the total in r3 ----

def run_h4c(emu, total, r0=0x817FFF00):
    emu.w32(m.EXPORT_COUNT, total)
    return emu.call(m.EXPORT_WALK_RETURN, regs={0: r0}, stop=[0x801D48EC])


def test_h4c_caps_and_records(emu):
    setup_world(emu, *LEVEL3)
    emu.w32(PART2 + 4, TIMESTAMP)
    emu.w32(m.PART2_PTR, PART2)
    activate(emu)
    assert run_h4c(emu, 37, r0=0x80123456) == 30
    rec = record_addr(0)
    assert emu.r32(rec) == m.OVERFLOW_MAGIC and emu.r32(rec + 4) == TIMESTAMP and emu.r8(rec + 8) == 7
    assert emu.reg(0) == 0x80123456  # r0 holds the return address here and must survive
    assert emu.r32(m.EXPORT_ACTIVE) == 0


def test_h4c_small_inventory(emu):
    setup_world(emu, *LEVEL3)
    emu.w32(PART2 + 4, TIMESTAMP)
    emu.w32(m.PART2_PTR, PART2)
    activate(emu)
    assert run_h4c(emu, 12) == 12
    rec = record_addr(0)
    assert emu.r8(rec + 8) == 0 and emu.r32(rec) == m.OVERFLOW_MAGIC and emu.r32(rec + 4) == TIMESTAMP


def test_h4c_inactive_leaves_table(emu):
    setup_world(emu, *LEVEL3)
    activate(emu, active=False)
    for i in range(m.OVERFLOW_SLOTS * m.OVERFLOW_RECORD_SIZE):
        emu.w8(m.OVERFLOW_TABLE + i, (i * 7) & 0xFF)
    before = bytes(emu.read(m.OVERFLOW_TABLE, m.OVERFLOW_SLOTS * m.OVERFLOW_RECORD_SIZE))
    assert run_h4c(emu, 37) == 30 and run_h4c(emu, 12) == 12
    assert bytes(emu.read(m.OVERFLOW_TABLE, m.OVERFLOW_SLOTS * m.OVERFLOW_RECORD_SIZE)) == before


def test_h4c_without_a_record_pointer_does_not_write_through_null(emu):
    setup_world(emu, *LEVEL3)
    emu.w32(m.EXPORT_ACTIVE, 1)
    emu.w32(m.EXPORT_RECORD, 0)
    assert run_h4c(emu, 40) == 30  # no crash, still capped
    assert emu.r32(m.EXPORT_ACTIVE) == 0


# ---- h4a: the entry of export_inventory ----

def run_h4a(emu, inv):
    emu.w32(m.EXPORT_ACTIVE, 0xDEAD)
    emu.w32(m.EXPORT_RECORD, 0xBEEF)
    return emu.call(m.EXPORT_INVENTORY, inv, EXPORT_DST_BUF, stop=[m.EXPORT_INVENTORY + 4])


def test_h4a_sets_active_only_for_local(emu):
    setup_world(emu, slot=1)
    emu.w32(m.SESSION_RECORD, record_addr(1))  # this session's import used record 1
    run_h4a(emu, INV0)
    assert (emu.r32(m.EXPORT_ACTIVE), emu.r32(m.EXPORT_RECORD)) == (1, record_addr(1))
    assert (emu.reg(3), emu.reg(4)) == (INV0, EXPORT_DST_BUF)  # the game's own arguments untouched
    run_h4a(emu, INV1)  # another player's inventory
    assert emu.r32(m.EXPORT_ACTIVE) == 0


@pytest.mark.parametrize("kw", [{"offline": False}, {"connected": True}, {"slot": 5}],
                         ids=["split screen", "online", "temporary record"])
def test_h4a_inactive_in_split_screen_online_or_on_a_temporary_record(emu, kw):
    setup_world(emu, **kw)
    emu.w32(m.SESSION_RECORD, record_addr(0))
    run_h4a(emu, INV0)
    assert emu.r32(m.EXPORT_ACTIVE) == 0


@pytest.mark.parametrize("session", [0, 0 + 2 * m.OVERFLOW_RECORD_SIZE], ids=["no active import", "another record"])
def test_h4a_inactive_unless_this_sessions_import_used_the_record(emu, session):
    # an export that writes a record the import did not fill would empty it (30 items give count 0)
    setup_world(emu)
    emu.w32(m.SESSION_RECORD, session and m.OVERFLOW_TABLE + session)
    run_h4a(emu, INV0)
    assert (emu.r32(m.EXPORT_ACTIVE), emu.r32(m.EXPORT_RECORD)) == (0, 0)


def test_h4a_restores_sp_and_lr_before_the_original_code_runs(emu):
    setup_world(emu)
    run_h4a(emu, INV0)
    assert emu.reg(1) == 0x81700000 - 0x10 and emu.reg("lr") == 0x817FFF00  # only the game's own stwu is left


# ---- the real game walker end to end ----

def build_tree(emu, n):
    """Root node with n item children (a flat chain), every node its own fake TItem; the game's walker runs for real."""
    root, items = 0x81400000, []
    first = 0x81401000
    emu.w32(root + 0x14, first if n else 0)
    for i in range(n):
        node = first + i * 0x40
        items.append(node)
        emu.w32(node + 0x0C, node + 0x40 if i + 1 < n else 0)  # next sibling
        emu.w32(node + 0x14, 0)  # no children
    return root, items


def test_real_export_walk_with_40_items(emu):
    setup_world(emu, *LEVEL3, slot=1)
    emu.w32(PART2 + 4, TIMESTAMP)
    emu.w32(m.PART2_PTR, PART2)
    emu.w32(m.SESSION_RECORD, record_addr(1))
    root, items = build_tree(emu, 40)
    emu.w32(INV0 + 0x1C4, root)
    emu.trap(m.EXPORT_WALK_CHECK, lambda e: e.set_reg(3, 1))
    emu.trap(m.EXPORT_WALK_ITEM, lambda e: e.set_reg(3, e.reg(3)))  # the node is its own item
    emu.trap(m.EXPORT_ENTRY_WRITE, lambda e: (e.w32(e.reg(4), e.reg(3)), e.set_reg(3, 1)))  # entry = the item's address
    total = emu.call(m.EXPORT_INVENTORY, INV0, EXPORT_DST_BUF, max_insns=20000)
    assert total == 30
    assert [emu.r32(EXPORT_DST_BUF + 0x1C * i) for i in range(30)] == items[:30]  # the first 30 go where the game wants them
    rec = record_addr(1)
    assert emu.r8(rec + 8) == 10 and emu.r32(rec) == m.OVERFLOW_MAGIC and emu.r32(rec + 4) == TIMESTAMP
    assert [emu.r32(rec + m.OVERFLOW_ITEMS + 0x1C * i) for i in range(10)] == items[30:]  # items 31 to 40 in order
    assert emu.r32(EXPORT_DST_BUF + 0x1C * 30) == 0  # nothing written past the 30 slot struct


def test_a_save_after_an_online_session_keeps_the_record(emu):
    # Online the import adds nothing (30 items). If the game saves after the connection is gone, the export must not
    # write the record from those 30 items (count 0 would lose items 31 and up).
    setup_world(emu, *LEVEL3, connected=True)
    emu.w32(PART2 + 4, TIMESTAMP)
    emu.w32(m.PART2_PTR, PART2)
    rec = record_addr(0)
    emu.w32(rec, m.OVERFLOW_MAGIC)
    emu.w32(rec + 4, TIMESTAMP)
    emu.w8(rec + 8, 5)
    emu.w32(m.SESSION_RECORD, rec)  # an earlier single player session
    emu.call(m.IMPORT_DONE_HOOK, regs={28: PLAYER0, 3: 0}, stop=[m.IMPORT_DONE_HOOK + 4])  # the online import
    emu.w32(m.CONNECTION, 0)  # disconnected
    root, _ = build_tree(emu, 30)
    emu.w32(INV0 + 0x1C4, root)
    emu.trap(m.EXPORT_WALK_CHECK, lambda e: e.set_reg(3, 1))
    emu.trap(m.EXPORT_WALK_ITEM, lambda e: e.set_reg(3, e.reg(3)))
    emu.trap(m.EXPORT_ENTRY_WRITE, lambda e: (e.w32(e.reg(4), e.reg(3)), e.set_reg(3, 1)))
    assert emu.call(m.EXPORT_INVENTORY, INV0, EXPORT_DST_BUF, max_insns=20000) == 30
    assert emu.r32(rec) == m.OVERFLOW_MAGIC and emu.r8(rec + 8) == 5


def test_real_export_walk_of_another_inventory_drops_the_extra_items(emu):
    setup_world(emu, *LEVEL3)
    root, items = build_tree(emu, 40)
    emu.w32(INV1 + 0x1C4, root)
    emu.trap(m.EXPORT_WALK_CHECK, lambda e: e.set_reg(3, 1))
    emu.trap(m.EXPORT_WALK_ITEM, lambda e: e.set_reg(3, e.reg(3)))
    emu.trap(m.EXPORT_ENTRY_WRITE, lambda e: (e.w32(e.reg(4), e.reg(3)), e.set_reg(3, 1)))
    before = bytes(emu.read(m.OVERFLOW_TABLE, m.OVERFLOW_SLOTS * m.OVERFLOW_RECORD_SIZE))
    assert emu.call(m.EXPORT_INVENTORY, INV1, EXPORT_DST_BUF, max_insns=20000) == 30
    assert emu.r32(EXPORT_DST_BUF + 0x1C * 30) == 0
    assert bytes(emu.read(m.OVERFLOW_TABLE, m.OVERFLOW_SLOTS * m.OVERFLOW_RECORD_SIZE)) == before


def test_hooks_are_registered_in_group_export_cap():
    from ragol.config import ROOT
    from ragol.patcher import load_hooks

    hooks = {h.name: h for h in load_hooks(ROOT / "asm" / "hooks.toml")}
    expect = {"h4a_export_entry": (m.EXPORT_INVENTORY, 0x9421FFF0), "h4b_export_write": (0x801D5258, 0x808DB800),
              "h4c_export_return": (m.EXPORT_WALK_RETURN, 0x806DB7F4)}
    for name, (addr, word) in expect.items():
        h = hooks[name]
        assert (h.address, h.original, h.returns, h.group) == (addr, word, "back", "export_cap"), name
