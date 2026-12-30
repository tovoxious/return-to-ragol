import pytest

from ragol import memmap as m
from world import HC, FS, INV0, PLAYER0, PLAYER1, make_item, setup_world

# item ids and TItem addresses for the fake registry
ITEM_ID = 0x00010005
ITEM = 0x81300000
ORIGINAL_SEND = 0x801B7F50  # the instruction after send_use_item's stwu
ORIGINAL_USE = 0x80116270  # the instruction after TItemObject::use's stwu
MONO, DI, TRI = (3, HC, FS), (3, HC, FS + 1), (3, HC, FS + 2)
MONOMATE = (3, 0, 0)


def register_item(emu, code, owner=PLAYER0, item_id=ITEM_ID, addr=ITEM):
    """One TItem in the global registry so the game's real find_item_by_id finds it."""
    make_item(emu, addr, code)
    emu.w32(addr + m.TITEM_ID, item_id)
    emu.w32(addr + m.TITEM_OWNER, owner)
    emu.w32(0x81400000, addr)
    emu.w32(m.ITEM_REGISTRY_ARRAY, 0x81400000)
    emu.w32(m.ITEM_REGISTRY_COUNT, 1)
    return addr


class Calls:
    """Records calls to the game functions a stub is allowed to make; the real bodies never run."""

    def __init__(self, emu):
        self.log = []
        for name in ("SHOW_MESSAGE", "TITEM_PLAY_SFX", "TITEM_PLAY_EFFECT", "TITEM_DELETE_A", "TITEM_DELETE_B"):
            emu.trap(getattr(m, name), self._recorder(name))
        emu.trap(m.TITEM_USE_GUARD, self._recorder("TITEM_USE_GUARD", result=0))

    def _recorder(self, name, result=None):
        def fn(e):
            self.log.append((name, e.reg(3), e.reg(4)))
            if result is not None:
                e.set_reg(3, result)
        return fn

    def names(self):
        return [c[0] for c in self.log if c[0] != "TITEM_USE_GUARD"]


@pytest.fixture
def use(emu):
    return emu, Calls(emu)


def check_original_entered_with_frame(e, sp_before):
    """The stub re-ran the replaced stwu, so SP is one frame down and the back chain points at the old SP."""
    assert e.r32(e.reg(1)) == sp_before


# ---- H1: send_use_item(player r3, item id r4) ----

def test_h1_non_pack_reaches_original(use):
    emu, calls = use
    setup_world(emu)
    register_item(emu, MONOMATE)
    emu.call(m.SEND_USE_ITEM, PLAYER0, ITEM_ID, stop=ORIGINAL_SEND)
    assert emu.pc == ORIGINAL_SEND and (emu.reg(3), emu.reg(4)) == (PLAYER0, ITEM_ID)
    assert emu.reg(1) == 0x81700000 - 0x20 and calls.names() == []
    check_original_entered_with_frame(emu, 0x81700000)


def test_h1_unknown_item_id_reaches_original(use):
    emu, calls = use
    setup_world(emu)
    register_item(emu, MONO)
    emu.call(m.SEND_USE_ITEM, PLAYER0, 0x7777, stop=ORIGINAL_SEND)
    assert emu.pc == ORIGINAL_SEND and calls.names() == []


def test_h1_in_order_reaches_original(use):
    emu, calls = use
    setup_world(emu)  # level 0
    register_item(emu, MONO)
    emu.call(m.SEND_USE_ITEM, PLAYER0, ITEM_ID, stop=ORIGINAL_SEND)
    assert emu.pc == ORIGINAL_SEND and (emu.reg(3), emu.reg(4)) == (PLAYER0, ITEM_ID) and calls.names() == []


@pytest.mark.parametrize("flags,code", [((), DI), ((), TRI), (("mono",), TRI), (("mono", "di"), MONO), (("mono",), MONO), (("mono", "di", "tri"), TRI)])
def test_h1_wrong_tier_is_refused(use, flags, code):
    emu, calls = use
    setup_world(emu, *flags)
    register_item(emu, code)
    assert emu.call(m.SEND_USE_ITEM, PLAYER0, ITEM_ID, stop=ORIGINAL_SEND) == 0
    assert emu.pc != ORIGINAL_SEND
    assert calls.log == [("SHOW_MESSAGE", m.REFUSE_MSG, 0)]
    assert emu.reg(1) == 0x81700000  # the stub gave its frame back


def test_h1_inactive_is_refused(use):
    emu, calls = use
    setup_world(emu, offline=False)
    register_item(emu, MONO)
    assert emu.call(m.SEND_USE_ITEM, PLAYER0, ITEM_ID, stop=ORIGINAL_SEND) == 0
    assert calls.log == [("SHOW_MESSAGE", m.REFUSE_MSG, 0)]


def test_h1_other_players_pack_is_refused(use):
    emu, calls = use
    setup_world(emu)
    register_item(emu, MONO, owner=PLAYER1)
    assert emu.call(m.SEND_USE_ITEM, PLAYER1, ITEM_ID, stop=ORIGINAL_SEND) == 0
    assert calls.names() == ["SHOW_MESSAGE"]


def test_h1_temp_slot_is_refused(use):
    emu, calls = use
    setup_world(emu, slot=5)
    register_item(emu, MONO)
    assert emu.call(m.SEND_USE_ITEM, PLAYER0, ITEM_ID, stop=ORIGINAL_SEND) == 0
    assert calls.names() == ["SHOW_MESSAGE"]


# ---- H2: TItemObject::use(this) ----

def test_h2_applies(use):
    emu, calls = use
    setup_world(emu)  # level 0
    item = register_item(emu, MONO)
    emu.call(m.ITEMOBJECT_USE, item, stop=ORIGINAL_USE)
    assert emu.pc != ORIGINAL_USE  # the original use() never runs for a pack
    assert emu.call(m.LIB_PACK_LEVEL) == 1
    assert calls.names() == ["TITEM_PLAY_SFX", "TITEM_PLAY_EFFECT", "TITEM_DELETE_A", "TITEM_DELETE_B"]
    sfx = next(c for c in calls.log if c[0] == "TITEM_PLAY_SFX")
    effect = next(c for c in calls.log if c[0] == "TITEM_PLAY_EFFECT")
    assert sfx[1:] == (item, 0x1AF) and effect[1:] == (item, 0x5B211)
    assert next(c for c in calls.log if c[0] == "TITEM_DELETE_A")[1] == item
    assert emu.reg(1) == 0x81700000


@pytest.mark.parametrize("flags,code,level_after", [((), DI, 0), ((), TRI, 0), (("mono",), TRI, 1), (("mono",), MONO, 1),
                                                    (("mono", "di", "tri"), TRI, 3), (("mono", "di"), DI, 2)])
def test_h2_wrong_tier_has_no_effect_and_keeps_the_item(use, flags, code, level_after):
    emu, calls = use
    setup_world(emu, *flags)
    item = register_item(emu, code)
    emu.call(m.ITEMOBJECT_USE, item, stop=ORIGINAL_USE)
    assert emu.pc != ORIGINAL_USE
    assert calls.names() == [] and emu.call(m.LIB_PACK_LEVEL) == level_after


def test_h2_in_order_chain(use):
    emu, calls = use
    setup_world(emu)
    for code, level in ((MONO, 1), (DI, 2), (TRI, 3)):
        item = register_item(emu, code)
        emu.call(m.ITEMOBJECT_USE, item, stop=ORIGINAL_USE)
        assert emu.call(m.LIB_PACK_LEVEL) == level
    assert calls.names().count("TITEM_DELETE_B") == 3


def test_h2_remote_owner_no_effect(use):
    emu, calls = use
    setup_world(emu)
    item = register_item(emu, MONO, owner=PLAYER1)
    emu.call(m.ITEMOBJECT_USE, item, stop=ORIGINAL_USE)
    assert emu.pc != ORIGINAL_USE and calls.names() == [] and emu.call(m.LIB_PACK_LEVEL) == 0


def test_h2_no_owner_no_effect(use):
    emu, calls = use
    setup_world(emu)
    item = register_item(emu, MONO, owner=0)
    emu.call(m.ITEMOBJECT_USE, item, stop=ORIGINAL_USE)
    assert emu.pc != ORIGINAL_USE and calls.names() == [] and emu.call(m.LIB_PACK_LEVEL) == 0


def test_h2_online_no_effect(use):
    emu, calls = use
    setup_world(emu, offline=False)
    item = register_item(emu, MONO)
    emu.call(m.ITEMOBJECT_USE, item, stop=ORIGINAL_USE)
    assert calls.names() == [] and emu.call(m.LIB_PACK_LEVEL) == 0


def test_h2_non_pack_reaches_original(use):
    emu, calls = use
    setup_world(emu)
    item = register_item(emu, MONOMATE)
    emu.call(m.ITEMOBJECT_USE, item, stop=ORIGINAL_USE)
    assert emu.pc == ORIGINAL_USE and emu.reg(3) == item and calls.names() == []
    check_original_entered_with_frame(emu, 0x81700000)


def test_h2_pack_with_the_use_guard_set_defers_to_the_original(emu):
    setup_world(emu)
    item = register_item(emu, MONO)
    log = []
    emu.trap(m.TITEM_USE_GUARD, lambda e: (log.append(1), e.set_reg(3, 1)))
    emu.call(m.ITEMOBJECT_USE, item, stop=ORIGINAL_USE)
    assert emu.pc == ORIGINAL_USE and emu.reg(3) == item and log  # the game's own guard path handles it
    assert emu.call(m.LIB_PACK_LEVEL) == 0


def test_hooks_are_registered_in_group_use():
    from ragol.config import ROOT
    from ragol.patcher import load_hooks

    hooks = {h.name: h for h in load_hooks(ROOT / "asm" / "hooks.toml")}
    assert (hooks["h1_send_use_item"].address, hooks["h1_send_use_item"].original, hooks["h1_send_use_item"].returns, hooks["h1_send_use_item"].group) == (
        m.SEND_USE_ITEM, 0x9421FFE0, "back", "use")
    assert (hooks["h2_itemobject_use"].address, hooks["h2_itemobject_use"].original, hooks["h2_itemobject_use"].returns, hooks["h2_itemobject_use"].group) == (
        m.ITEMOBJECT_USE, 0x9421FFF0, "back", "use")
