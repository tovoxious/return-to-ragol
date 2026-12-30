import pytest

from ragol import memmap as m
from world import INV0, INV1, PLAYER0, PLAYER1, setup_world

SITES = sorted(m.CAPACITY_SITES)
LEVEL_FLAGS = {0: (), 1: ("mono",), 2: ("mono", "di"), 3: ("mono", "di", "tri")}
CAP = {0: 30, 1: 35, 2: 40, 3: 45}


def branch_after(real_dol, site):
    """The conditional branch right after the compare, from the real game code: (predicate on cmp, target)."""
    w = real_dol.read_word(site + 4)
    assert w >> 26 == 16, f"{site:#x}+4 is not a conditional branch"
    bo, bi, bd = (w >> 21) & 31, (w >> 16) & 31, w & 0xFFFC
    target = site + 4 + (bd - 0x10000 if bd & 0x8000 else bd)
    which = {0: lambda c, cap: c < cap, 1: lambda c, cap: c > cap, 2: lambda c, cap: c == cap}[bi & 3]
    return (lambda c, cap: which(c, cap)) if bo & 8 else (lambda c, cap: not which(c, cap)), target


def run_site(emu, site, count, inv):
    """Execute from the (hooked) compare with r0 = count and the inventory in the site's register; say where it went."""
    reg = int(m.CAPACITY_SITES[site][0][1:])
    pred, target = BRANCHES[site]
    seeded = {reg: inv, 0: count, 11: 0xAAAA0011, 12: 0xAAAA0012}
    if reg != 3:
        seeded[3] = 0x12345678
    emu.call(site, regs=seeded, stop=[target, site + 8])
    return ("taken" if emu.pc == target else "fall"), seeded


BRANCHES = {}


@pytest.fixture(autouse=True)
def _branches(real_dol):
    BRANCHES.update({s: branch_after(real_dol, s) for s in SITES})


@pytest.mark.parametrize("site", SITES, ids=[f"{s:08X}" for s in SITES])
@pytest.mark.parametrize("level,count", [(0, 0), (0, 29), (0, 30), (0, 31), (1, 34), (1, 35), (2, 39), (2, 40), (3, 44), (3, 45), (3, 46)])
def test_every_site_compares_with_the_capacity(emu, site, level, count):
    setup_world(emu, *LEVEL_FLAGS[level])
    outcome, seeded = run_site(emu, site, count, INV0)
    pred, _ = BRANCHES[site]
    assert outcome == ("taken" if pred(count, CAP[level]) else "fall"), (hex(site), level, count)
    reg = int(m.CAPACITY_SITES[site][0][1:])
    assert emu.reg(0) == count and emu.reg(reg) == INV0  # r0 (the count) and the inventory register survive
    if reg != 3:
        assert emu.reg(3) == 0x12345678
    assert emu.reg(1) == 0x81700000  # the stub gave its frame back


@pytest.mark.parametrize("site", SITES, ids=[f"{s:08X}" for s in SITES])
def test_other_inventory_stays_30(emu, site):
    setup_world(emu, *LEVEL_FLAGS[3])
    pred, _ = BRANCHES[site]
    for count in (29, 30, 31):
        outcome, _ = run_site(emu, site, count, INV1)
        assert outcome == ("taken" if pred(count, 30) else "fall"), (hex(site), count)


@pytest.mark.parametrize("site", SITES, ids=[f"{s:08X}" for s in SITES])
@pytest.mark.parametrize("kw", [{"offline": False}, {"slot": 5}])
def test_inactive_stays_30(emu, site, kw):
    setup_world(emu, *LEVEL_FLAGS[3], **kw)
    pred, _ = BRANCHES[site]
    for count in (29, 30, 31):
        outcome, _ = run_site(emu, site, count, INV0)
        assert outcome == ("taken" if pred(count, 30) else "fall"), (hex(site), count, kw)


def test_the_snapshot_site_still_leaves_r0_for_the_next_compare(emu, real_dol):
    # 0x801D43A8 is followed by `cmpwi r0, 1` (the count must also be at least 1): r0 has to be the real count there
    assert real_dol.read_word(0x801D43A8 + 8) == 0x2C000001
    setup_world(emu, *LEVEL_FLAGS[3])
    for count, expect_pc in ((45, 0x801D43AC + 4), (0, 0x801D43AC + 4)):
        emu.call(0x801D43A8, regs={31: INV0, 0: count}, stop=[BRANCHES[0x801D43A8][1], 0x801D43AC + 4])
        assert emu.reg(0) == count


# ---- the whole game function, not only the stub ----

STACKABLE_CHECK, FIND_STACK, NEXT_STACK_STEP = 0x8010CD6C, 0x801D4E10, 0x801D5764
ITEMDATA = 0x81500000


def hold_item(emu, count, stackable=False, stack_exists=False):
    emu.w16(INV0 + m.INV_COUNT, count)
    emu.w8(ITEMDATA, 1)  # item class byte that is not 4 (meseta)
    emu.trap(STACKABLE_CHECK, lambda e: e.set_reg(3, 1 if stackable else 0))
    emu.trap(FIND_STACK, lambda e: e.set_reg(3, 0x81600000 if stack_exists else 0))
    emu.trap(NEXT_STACK_STEP, lambda e: e.set_reg(3, 0))
    return emu.call(0x801B90C0, PLAYER0, ITEMDATA)


@pytest.mark.parametrize("level", [0, 1, 2, 3])
def test_can_player_hold_item_uses_the_capacity(emu, level):
    setup_world(emu, *LEVEL_FLAGS[level])
    cap = CAP[level]
    assert hold_item(emu, cap - 1) == 1
    assert hold_item(emu, cap) == 0
    assert hold_item(emu, cap + 1) == 0


def test_a_stackable_item_without_a_stack_is_a_normal_pickup_at_the_capacity(emu):
    setup_world(emu, *LEVEL_FLAGS[3])
    assert hold_item(emu, 44, stackable=True, stack_exists=False) == 1
    assert hold_item(emu, 45, stackable=True, stack_exists=False) == 0


def test_can_hold_stack_path_untouched(emu):
    # stackable with an existing stack at 45/45: the game answers from its stack code and never reaches the compare
    setup_world(emu, *LEVEL_FLAGS[3])
    calls = []
    emu.trap(m.LIB_PACK_CAPACITY, lambda e: calls.append(e.reg(3)))
    hold_item(emu, 45, stackable=True, stack_exists=True)
    assert calls == []


def test_the_capacity_routine_is_called_once_on_the_normal_path(emu):
    setup_world(emu, *LEVEL_FLAGS[3])
    calls = []
    emu.trap(m.LIB_PACK_CAPACITY, lambda e: (calls.append(e.reg(3)), e.set_reg(3, 45)))
    hold_item(emu, 10, stackable=False)
    assert calls == [INV0]


def test_hooks_are_registered_per_site_in_group_capacity():
    from ragol.config import ROOT
    from ragol.patcher import load_hooks

    hooks = {h.name: h for h in load_hooks(ROOT / "asm" / "hooks.toml")}
    for site in SITES:
        h = hooks[f"cap_{site:08X}"]
        assert (h.address, h.original, h.returns, h.group) == (site, 0x2C00001E, "back", "capacity")


# ---- the branchless compare in can_hold_item 0x801B91F0 (shop buy list, bank withdraw list) ----

@pytest.mark.parametrize("level,count", [(0, 29), (0, 30), (1, 34), (1, 35), (3, 44), (3, 45)])
def test_the_unclassified_item_path_of_can_hold_uses_the_capacity(emu, level, count):
    setup_world(emu, *LEVEL_FLAGS[level])
    emu.w16(INV0 + m.INV_COUNT, count)
    emu.w8(ITEMDATA, 1)
    emu.trap(0x8010CD6C, lambda e: e.set_reg(3, 0))  # the game cannot classify this item: the path with the idiom
    assert emu.call(0x801B91F0, PLAYER0, ITEMDATA) == (1 if count < CAP[level] else 0)


def test_the_unclassified_item_path_stays_30_for_another_inventory(emu):
    setup_world(emu, *LEVEL_FLAGS[3])
    emu.w16(INV1 + m.INV_COUNT, 31)  # player 1's inventory: not the local player's own, so the limit stays 30
    emu.w8(ITEMDATA, 1)
    emu.trap(0x8010CD6C, lambda e: e.set_reg(3, 0))
    assert emu.call(0x801B91F0, PLAYER1, ITEMDATA) == 0
