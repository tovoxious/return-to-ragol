import pytest

from ragol import memmap as m

from world import (FLAG_MASKS, HC, FS, INV0, INV1, PART2, PLAYER0, PLAYER1, make_item, set_flags, setup_world)


@pytest.mark.parametrize("flags,level", [((), 0), (("mono",), 1), (("mono", "di"), 2), (("mono", "di", "tri"), 3),
                                          (("di",), 0), (("di", "tri"), 0), (("tri",), 0), (("mono", "tri"), 1)])
def test_pack_level(emu, flags, level):
    set_flags(emu, *flags)
    assert emu.call(m.LIB_PACK_LEVEL) == level


def test_pack_level_reads_the_global_array_not_part_2(emu):
    set_flags(emu)
    emu.w32(m.PART2_PTR, PART2)  # a part 2 with every flag set must not count: the game overwrites it from the global array
    for i in range(0x100):
        emu.w8(PART2 + i, 0xFF)
    assert emu.call(m.LIB_PACK_LEVEL) == 0


@pytest.mark.parametrize("code,tier", [((3, HC, FS), 1), ((3, HC, FS + 1), 2), ((3, HC, FS + 2), 3), ((3, HC, FS + 3), 0),
                                       ((3, HC, FS - 1), 0), ((3, 0x0A, 0), 0), ((3, 0x0A, FS), 0), ((0, HC, FS), 0), ((2, HC, FS), 0)])
def test_pack_tier(emu, code, tier):
    item = make_item(emu, 0x81300000, code)
    assert emu.call(m.LIB_PACK_TIER, item) == tier


def test_pack_tier_null(emu):
    assert emu.call(m.LIB_PACK_TIER, 0) == 0


@pytest.mark.parametrize("tier,expect", [(1, "mono"), (2, "di"), (3, "tri")])
def test_set_flag_sets_only_that_bit(emu, tier, expect):
    set_flags(emu)
    for i in range(0x200):  # a recognisable pattern in the whole 0x200 byte array (4 difficulties)
        emu.w8(m.QUEST_FLAGS + i, 0x11 if i != 0x7E else 0)
    before = bytes(emu.read(m.QUEST_FLAGS, 0x200))
    emu.call(m.LIB_PACK_SET_FLAG, tier)
    after = bytes(emu.read(m.QUEST_FLAGS, 0x200))
    changed = [i for i in range(0x200) if before[i] != after[i]]
    off, mask = FLAG_MASKS[expect]
    assert changed == [off] and after[off] == before[off] | mask


@pytest.mark.parametrize("tier", [0, 4, 99, 0xFFFFFFFF])
def test_set_flag_ignores_other_tiers(emu, tier):
    set_flags(emu, "mono")
    before = bytes(emu.read(m.QUEST_FLAGS, 0x200))
    emu.call(m.LIB_PACK_SET_FLAG, tier)
    assert bytes(emu.read(m.QUEST_FLAGS, 0x200)) == before


def test_set_flag_never_touches_part_2(emu):
    set_flags(emu)
    emu.w32(m.PART2_PTR, PART2)
    before = bytes(emu.read(PART2, 0x300))
    emu.call(m.LIB_PACK_SET_FLAG, 1)
    assert bytes(emu.read(PART2, 0x300)) == before


def test_set_flag_then_level_in_order(emu):
    set_flags(emu)
    for tier, level in ((1, 1), (2, 2), (3, 3)):
        emu.call(m.LIB_PACK_SET_FLAG, tier)
        assert emu.call(m.LIB_PACK_LEVEL) == level


def test_is_local_main_player(emu):
    setup_world(emu)
    assert emu.call(m.LIB_IS_LOCAL_MAIN_PLAYER, PLAYER0) == 1
    assert emu.call(m.LIB_IS_LOCAL_MAIN_PLAYER, PLAYER1) == 0
    assert emu.call(m.LIB_IS_LOCAL_MAIN_PLAYER, 0) == 0


def test_is_local_main_player_bad_client_id(emu):
    setup_world(emu)
    emu.w32(m.LOCAL_CLIENT_ID, 12)
    assert emu.call(m.LIB_IS_LOCAL_MAIN_PLAYER, PLAYER0) == 0


def test_feature_active(emu):
    setup_world(emu)
    assert emu.call(m.LIB_FEATURE_ACTIVE, PLAYER0) == 1
    assert emu.call(m.LIB_FEATURE_ACTIVE, PLAYER1) == 0
    assert emu.call(m.LIB_FEATURE_ACTIVE, 0) == 0


@pytest.mark.parametrize("slot,active", [(0, 1), (1, 1), (2, 1), (3, 1), (4, 0), (6, 0), (7, 0), (0xFFFFFFFF, 0)])
def test_feature_active_needs_a_main_slot(emu, slot, active):
    setup_world(emu, slot=slot)
    assert emu.call(m.LIB_FEATURE_ACTIVE, PLAYER0) == active


@pytest.mark.parametrize("mode", [0, 2, 3, 0xFFFFFFFF])
def test_feature_inactive_when_not_offline(emu, mode):
    setup_world(emu)
    emu.w32(m.IS_ONLINE, mode)
    assert emu.call(m.LIB_FEATURE_ACTIVE, PLAYER0) == 0


def test_feature_inactive_when_connected_to_a_server(emu):
    setup_world(emu, connected=True)  # online: the split screen count is 1 there, as in single player
    assert emu.call(m.LIB_FEATURE_ACTIVE, PLAYER0) == 0


def test_inventory_inactive_and_capacity_30_when_connected_to_a_server(emu):
    setup_world(emu, "mono", "di", "tri", connected=True)
    assert emu.call(m.LIB_INVENTORY_ACTIVE, INV0) == 0
    assert emu.call(m.LIB_PACK_CAPACITY, INV0) == 30
    assert emu.call(m.LIB_LOCAL_CAPACITY) == 30


@pytest.mark.parametrize("level,cap", [(0, 30), (1, 35), (2, 40), (3, 45)])
def test_capacity_local(emu, level, cap):
    setup_world(emu, *("mono", "di", "tri")[:level])
    assert emu.call(m.LIB_PACK_CAPACITY, INV0) == cap


def test_capacity_other_inventory(emu):
    setup_world(emu, "mono", "di", "tri")
    assert emu.call(m.LIB_PACK_CAPACITY, INV1) == 30  # the second player's inventory stays at 30
    assert emu.call(m.LIB_PACK_CAPACITY, 0) == 30
    assert emu.call(m.LIB_PACK_CAPACITY, INV0 + 4) == 30


def test_capacity_online(emu):
    setup_world(emu, "mono", "di", "tri", offline=False)
    assert emu.call(m.LIB_PACK_CAPACITY, INV0) == 30


def test_capacity_temp_slot(emu):
    setup_world(emu, "mono", "di", "tri", slot=4)
    assert emu.call(m.LIB_PACK_CAPACITY, INV0) == 30


def test_capacity_no_local_player(emu):
    setup_world(emu, "mono")
    emu.w32(m.PLAYERS, 0)
    assert emu.call(m.LIB_PACK_CAPACITY, INV0) == 30


def test_capacity_flags_out_of_order_do_not_count(emu):
    setup_world(emu, "di", "tri")
    assert emu.call(m.LIB_PACK_CAPACITY, INV0) == 30


@pytest.mark.parametrize("slot", [0, 1, 2, 3])
def test_current_slot_and_record(emu, slot):
    setup_world(emu, slot=slot)
    assert emu.call(m.LIB_CURRENT_SLOT) == slot
    assert emu.call(m.LIB_OVERFLOW_RECORD) == m.OVERFLOW_TABLE + slot * m.OVERFLOW_RECORD_SIZE


@pytest.mark.parametrize("slot", [4, 5, 6, 7, 0xFFFFFFFF])
def test_no_slot_for_temp_records(emu, slot):
    setup_world(emu, slot=slot)
    assert emu.call(m.LIB_CURRENT_SLOT) == 0xFFFFFFFF  # -1
    assert emu.call(m.LIB_OVERFLOW_RECORD) == 0


def test_the_overflow_table_fits_between_the_variables_and_the_spare_area():
    assert m.OVERFLOW_TABLE + m.OVERFLOW_SLOTS * m.OVERFLOW_RECORD_SIZE <= m.SPARE


# every library routine changes only r0, r3, r11, r12 and cr0 (LR comes back as it was)
CALLS = [("pack_tier", m.LIB_PACK_TIER, 0x81300000), ("pack_level", m.LIB_PACK_LEVEL, 0), ("pack_set_flag", m.LIB_PACK_SET_FLAG, 2),
         ("is_local_main_player", m.LIB_IS_LOCAL_MAIN_PLAYER, PLAYER0), ("feature_active", m.LIB_FEATURE_ACTIVE, PLAYER0),
         ("pack_capacity", m.LIB_PACK_CAPACITY, INV0), ("current_slot", m.LIB_CURRENT_SLOT, 0), ("overflow_record", m.LIB_OVERFLOW_RECORD, 0)]


@pytest.mark.parametrize("name,addr,arg", CALLS, ids=[c[0] for c in CALLS])
def test_leaf_discipline(emu, name, addr, arg):
    setup_world(emu, "mono", "di")
    make_item(emu, 0x81300000, (3, HC, FS))
    seeded = {1: 0x81600000, 2: 0x805DFD00, 13: 0x805DA600, **{r: 0x11110000 + r for r in (4, 5, 6, 7, 8, 9, 10, *range(14, 32))}}
    emu.call(addr, arg, regs=seeded | {"lr": 0x817FFF00}, max_insns=200)
    for r, v in seeded.items():
        assert emu.reg(r) == v, f"{name} changed r{r}"
    assert emu.reg("lr") == 0x817FFF00


# ---- local_capacity (Item List counter) ----

@pytest.mark.parametrize("flags,expect", [((), 30), (("mono",), 35), (("mono", "di"), 40), (("mono", "di", "tri"), 45)])
def test_local_capacity_follows_the_pack_level(emu, flags, expect):
    setup_world(emu, *flags)
    assert emu.call(m.LIB_LOCAL_CAPACITY) == expect


def test_local_capacity_is_30_online_or_without_a_local_player(emu):
    setup_world(emu, "mono", "di", "tri", offline=False)
    assert emu.call(m.LIB_LOCAL_CAPACITY) == 30
    setup_world(emu, "mono", "di", "tri")
    emu.w32(m.PLAYERS, 0)
    assert emu.call(m.LIB_LOCAL_CAPACITY) == 30


def test_item_list_counter_hook_hands_the_capacity_to_the_drawing_routine(emu):
    setup_world(emu, "mono", "di", "tri")
    seen = []
    emu.trap(0x80267714, lambda e: seen.append((e.reg(3), e.reg(4), e.reg(5), e.reg(6))))
    emu.call(0x8027AE1C, regs={3: 0x11, 4: 0x22, 5: 45, 6: 0xBAD}, stop=[0x8027AE20])
    assert (emu.reg(3), emu.reg(4), emu.reg(5), emu.reg(6)) == (0x11, 0x22, 45, 45) and emu.reg(1) == 0x81700000
