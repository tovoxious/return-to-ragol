"""Helpers that build a small fake game world in the emulator for the library and hook tests."""
from ragol import memmap as m

HC, FS = m.HOST_CLASS, m.FIRST_SUBTYPE
PLAYER0, PLAYER1 = 0x81000000, 0x81010000
INV0, INV1 = 0x81100000, 0x81110000
PART2 = 0x81200000

FLAG_MASKS = {"mono": (m.PACK_MONO_OFF, m.PACK_MONO_MASK), "di": (m.PACK_DI_OFF, m.PACK_DI_MASK), "tri": (m.PACK_TRI_OFF, m.PACK_TRI_MASK)}


def set_flags(emu, *names):
    """The pack flags are in the game's global quest flag array (memmap.QUEST_FLAGS), Normal difficulty first."""
    for off in {o for o, _ in FLAG_MASKS.values()}:
        emu.w8(m.QUEST_FLAGS + off, 0)
    for n in names:
        off, mask = FLAG_MASKS[n]
        emu.w8(m.QUEST_FLAGS + off, emu.r8(m.QUEST_FLAGS + off) | mask)


CONNECTION_OBJECT = 0x81600000


def setup_world(emu, *flags, slot=0, offline=True, client=0, connected=False):
    """Offline game, local player 0 with an inventory, part 2 with the given pack flags.

    offline=False puts 2 into the split screen player count (memmap.IS_ONLINE); connected=True sets the server
    connection object (memmap.CONNECTION), which is what an online game has."""
    emu.w32(m.CONNECTION, CONNECTION_OBJECT if connected else 0)
    emu.w32(m.LOCAL_CLIENT_ID, client)
    emu.w32(m.PLAYERS + 4 * client, PLAYER0)
    emu.w32(m.PLAYERS + 4 * 1, PLAYER1 if client != 1 else PLAYER0)
    emu.w32(PLAYER0 + m.PLAYER_INVENTORY, INV0)
    emu.w32(PLAYER1 + m.PLAYER_INVENTORY, INV1)
    emu.w32(m.CHAR_SLOT, slot)
    emu.w32(m.IS_ONLINE, m.OFFLINE_VALUE if offline else 2)
    set_flags(emu, *flags)


def make_item(emu, addr, code):
    emu.w8(addr + m.TITEM_DATA1, code[0])
    emu.w8(addr + m.TITEM_CLASS, code[1])
    emu.w8(addr + m.TITEM_SUBTYPE, code[2])
    return addr
