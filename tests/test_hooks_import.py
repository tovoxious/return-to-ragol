import pytest

from ragol import memmap as m
from world import INV0, INV1, PART2, PLAYER0, PLAYER1, setup_world

TIMESTAMP = 0x32683721
LEVEL3 = ("mono", "di", "tri")
HOOK, AFTER = m.IMPORT_DONE_HOOK, m.IMPORT_DONE_HOOK + 4
FIRST_ID = 0x00210000


def record_addr(slot):
    return m.OVERFLOW_TABLE + slot * m.OVERFLOW_RECORD_SIZE


def put_record(emu, slot=0, count=7, magic=m.OVERFLOW_MAGIC, timestamp=TIMESTAMP):
    r = record_addr(slot)
    emu.w32(r, magic)
    emu.w32(r + 4, timestamp)
    emu.w8(r + 8, count)
    for i in range(15):
        emu.w32(r + m.OVERFLOW_ITEMS + i * m.ITEM_SIZE + 8, 0x1000 + i)  # a recognisable data1 word per entry
    return r


class Game:
    """The game's per entry routine, its id allocator and the client id getter, trapped."""

    def __init__(self, emu):
        self.created, self.ids = [], iter(range(FIRST_ID, FIRST_ID + 100))
        self.client_args = []
        emu.trap(m.IMPORT_CREATE_ONE, lambda e: self.created.append((e.reg(3), e.reg(4), e.r32(e.reg(4) + m.IMPORT_ENTRY_ID))))
        emu.trap(m.IMPORT_CLIENT_ID, lambda e: (self.client_args.append(e.reg(3)), e.set_reg(3, 0x5)))
        emu.trap(m.IMPORT_NEW_ITEM_ID, lambda e: e.set_reg(3, next(self.ids)))


def world(emu, *flags, **kw):
    setup_world(emu, *(flags or LEVEL3), **kw)
    emu.w32(PART2 + 4, TIMESTAMP)
    emu.w32(m.PART2_PTR, PART2)
    return Game(emu)


def run(emu, player=PLAYER0):
    emu.call(HOOK, regs={28: player, 3: 0x1234, 29: 0xA29, 30: 0xA30, 31: 0xA31}, stop=[AFTER])
    assert emu.pc == AFTER and emu.reg(3) == 0x1234 and emu.reg(28) == player and emu.reg(1) == 0x81700000


def test_import_appends_overflow(emu):
    g = world(emu)
    r = put_record(emu, count=7)
    run(emu)
    assert [(p, a) for p, a, _ in g.created] == [(PLAYER0, r + m.OVERFLOW_ITEMS + i * m.ITEM_SIZE) for i in range(7)]
    assert [i for _, _, i in g.created] == list(range(FIRST_ID, FIRST_ID + 7))  # a fresh id for each, in order
    assert g.client_args == [PLAYER0] * 7
    assert emu.r32(r) == m.OVERFLOW_MAGIC and emu.r8(r + 8) == 7  # the record stays valid until the next export


def test_import_full_record(emu):
    g = world(emu)
    put_record(emu, count=15)
    run(emu)
    assert len(g.created) == 15


def test_import_uses_the_selected_characters_record(emu):
    g = world(emu, slot=2)
    put_record(emu, slot=0, count=3)
    r = put_record(emu, slot=2, count=2)
    run(emu)
    assert [a for _, a, _ in g.created] == [r + m.OVERFLOW_ITEMS, r + m.OVERFLOW_ITEMS + m.ITEM_SIZE]


def test_import_count_zero_does_nothing(emu):
    g = world(emu)
    put_record(emu, count=0)
    run(emu)
    assert g.created == []


def test_import_ignores_stale_timestamp(emu):
    g = world(emu)
    r = put_record(emu, count=7, timestamp=TIMESTAMP + 1)
    run(emu)
    assert g.created == [] and (emu.r32(r), emu.r8(r + 8)) == (0, 0)  # and the stale record is cleared


def test_import_rejects_bad_count(emu):
    g = world(emu)
    r = put_record(emu, count=16)
    run(emu)
    assert g.created == [] and emu.r32(r) == 0


def test_import_no_magic(emu):
    g = world(emu)
    r = put_record(emu, count=7, magic=0)
    run(emu)
    assert g.created == [] and emu.r8(r + 8) == 7  # a fresh save: left alone


def test_import_without_part2_clears_instead_of_crashing(emu):
    g = world(emu)
    r = put_record(emu, count=7)
    emu.w32(m.PART2_PTR, 0)
    run(emu)
    assert g.created == [] and emu.r32(r) == 0


@pytest.mark.parametrize("kw", [{"offline": False}, {"slot": 5}])
def test_import_inactive(emu, kw):
    g = world(emu, **kw)
    r = put_record(emu, count=7)
    if kw.get("slot") == 5:
        r = put_record(emu, slot=0, count=7)
    run(emu)
    assert g.created == [] and emu.r32(r) == m.OVERFLOW_MAGIC and emu.r8(r + 8) == 7


def test_import_for_another_player_is_ignored(emu):
    g = world(emu)
    r = put_record(emu, count=7)
    run(emu, player=PLAYER1)
    assert g.created == [] and emu.r8(r + 8) == 7


def test_import_without_feature_flags_still_follows_the_record(emu):
    # the record is only ever written by an export of an active inventory, so it is the source of truth
    g = world(emu, "mono")
    put_record(emu, count=5)
    run(emu)
    assert len(g.created) == 5


def test_import_while_connected_to_a_server_adds_nothing(emu):
    # online the server only knows 30 items (S2: acting on item 31 or up disconnected the player)
    g = world(emu, connected=True)
    r = put_record(emu, count=7)
    run(emu)
    assert g.created == [] and emu.r32(r) == m.OVERFLOW_MAGIC and emu.r8(r + 8) == 7


# ---- the session record: the one record this session's exports may write ----

JUNK = 0xDEADBEE0


def test_an_active_import_names_the_record_for_this_sessions_exports(emu):
    world(emu, slot=2)
    put_record(emu, slot=2, count=3)
    emu.w32(m.SESSION_RECORD, JUNK)
    run(emu)
    assert emu.r32(m.SESSION_RECORD) == record_addr(2)


@pytest.mark.parametrize("magic,count", [(0, 7), (m.OVERFLOW_MAGIC, 0)], ids=["fresh save", "empty record"])
def test_an_active_import_with_nothing_to_add_still_names_the_record(emu, magic, count):
    world(emu)
    put_record(emu, count=count, magic=magic)
    emu.w32(m.SESSION_RECORD, JUNK)
    run(emu)
    assert emu.r32(m.SESSION_RECORD) == record_addr(0)


def test_an_import_that_clears_a_stale_record_still_names_it(emu):
    world(emu)
    put_record(emu, count=7, timestamp=TIMESTAMP + 1)
    emu.w32(m.SESSION_RECORD, JUNK)
    run(emu)
    assert emu.r32(m.SESSION_RECORD) == record_addr(0)


@pytest.mark.parametrize("kw", [{"offline": False}, {"connected": True}, {"slot": 5}],
                         ids=["split screen", "online", "temporary record"])
def test_an_inactive_import_of_the_local_player_forgets_the_record(emu, kw):
    g = world(emu, **kw)
    put_record(emu, count=7)
    emu.w32(m.SESSION_RECORD, record_addr(0))
    run(emu)
    assert g.created == [] and emu.r32(m.SESSION_RECORD) == 0


def test_another_players_import_leaves_the_session_record(emu):
    world(emu)
    emu.w32(m.SESSION_RECORD, record_addr(0))
    run(emu, player=PLAYER1)
    assert emu.r32(m.SESSION_RECORD) == record_addr(0)


# ---- the whole game function, with the per entry work trapped ----

def test_the_real_import_function_runs_the_hook_after_the_game_loop(emu):
    g = world(emu)
    r = put_record(emu, count=4)
    entries = 0x81500000
    order = []
    emu.trap(0x801C2114, lambda e: e.set_reg(3, 7))
    emu.trap(0x801AFCF4, lambda e: None)
    emu.trap(0x802034EC, lambda e: e.set_reg(3, 1))
    emu.trap(m.IMPORT_CREATE_ONE, lambda e: (order.append(e.reg(4)), g.created.append((e.reg(3), e.reg(4), 0))))
    emu.call(m.IMPORT_FUNC, PLAYER0, entries, 30, regs={29: 0x29, 30: 0x30, 31: 0x31})
    first30 = [entries + i * m.ITEM_SIZE for i in range(30)]
    assert order == first30 + [r + m.OVERFLOW_ITEMS + i * m.ITEM_SIZE for i in range(4)]  # the game's 30 first, then ours
    assert [emu.reg(n) for n in (29, 30, 31)] == [0x29, 0x30, 0x31]  # the caller's registers come back


def test_the_real_import_function_with_no_entries_does_not_reach_the_hook(emu):
    g = world(emu)
    put_record(emu, count=4)
    emu.call(m.IMPORT_FUNC, PLAYER0, 0, 0)
    assert g.created == []


def test_hook_is_registered_in_group_import():
    from ragol.config import ROOT
    from ragol.patcher import load_hooks

    h = {x.name: x for x in load_hooks(ROOT / "asm" / "hooks.toml")}["h5_import"]
    assert (h.address, h.original, h.returns, h.group) == (m.IMPORT_DONE_HOOK, 0x2C030000, "back", "import")


# ---- the debug variant that tops the inventory up (group debugfill, tests only) ----

def test_debugfill_tops_the_pack_up_to_its_capacity(real_dol_bytes):
    from ragol.build import code_dol
    from ragol.dol import Dol
    from ragol.emu import Emu

    groups = {"use", "capacity", "export_cap", "import", "persist", "debugfill"}
    e = Emu()
    e.load_dol(Dol.parse(code_dol(real_dol_bytes, groups)))
    setup_world(e, *LEVEL3)
    e.w32(PART2 + 4, TIMESTAMP)
    e.w32(m.PART2_PTR, PART2)
    e.w16(INV0 + m.INV_COUNT, 14)
    made = []

    def create_one(emu):
        made.append((emu.reg(4), emu.r32(emu.reg(4) + 8), emu.r32(emu.reg(4) + m.IMPORT_ENTRY_ID)))
        emu.w16(INV0 + m.INV_COUNT, emu.r16(INV0 + m.INV_COUNT) + 1)

    ids = iter(range(0x500000, 0x500100))
    e.trap(m.IMPORT_CREATE_ONE, create_one)
    e.trap(m.IMPORT_CLIENT_ID, lambda emu: emu.set_reg(3, 5))
    e.trap(m.IMPORT_NEW_ITEM_ID, lambda emu: emu.set_reg(3, next(ids)))
    e.call(HOOK, regs={28: PLAYER0, 3: 0x1234, 29: 0xA29, 30: 0xA30, 31: 0xA31}, stop=[AFTER])
    assert e.pc == AFTER and e.reg(3) == 0x1234 and e.reg(28) == PLAYER0 and e.reg(1) == 0x81700000
    assert len(made) == 31 and e.r16(INV0 + m.INV_COUNT) == 45
    assert {w for _, w, _ in made} == {0x00010000} and len({i for _, _, i in made}) == 31  # Sabers with fresh ids
    assert e.r32(m.SESSION_RECORD) == record_addr(0)  # like h5_import: this session's exports may write record 0


def test_debugfill_does_nothing_for_an_inactive_session(real_dol_bytes):
    from ragol.build import code_dol
    from ragol.dol import Dol
    from ragol.emu import Emu

    e = Emu()
    e.load_dol(Dol.parse(code_dol(real_dol_bytes, {"use", "capacity", "export_cap", "import", "persist", "debugfill"})))
    setup_world(e, *LEVEL3, offline=False)
    e.w16(INV0 + m.INV_COUNT, 14)
    e.w32(m.SESSION_RECORD, record_addr(0))
    e.trap(m.IMPORT_CREATE_ONE, lambda emu: (_ for _ in ()).throw(AssertionError("must not create anything")))
    e.call(HOOK, regs={28: PLAYER0, 3: 0x1234}, stop=[AFTER])
    assert e.r16(INV0 + m.INV_COUNT) == 14
    assert e.r32(m.SESSION_RECORD) == 0
