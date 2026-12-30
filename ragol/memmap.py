"""Every game address and our memory layout: the single source of truth (spec sections 3 and D6).

Plain UPPERCASE int constants are exported to assembly as {NAME} symbols by symbols().
"""
from __future__ import annotations

import json
from pathlib import Path

# --- our region (spec D6, revised after gate G1) ---
# The game clears or owns low memory (0x80003240 to about 0x8000A000), so nothing of ours can live there.
# Everything goes into an island of game code in text1: the functions 0x803C5E78 to 0x803C84D0 have no callers in the
# DOL, no data pointers and no address pairs from live code (tools/re/deadcode.py). We overwrite 0x2658 bytes of it
# in place; no new DOL section is added. apply() refuses unless those bytes are the known original (sha256 below).
# NOT included: the two small functions at 0x803C5E58 (decrement) and 0x803C5E68 (increment of the word at r13 - 0x30B8).
# The DOL never calls them but the relocatable module movie.rel does (its import table lists both); overwriting them
# made the module call our library: found at test M3a, where it set the Dipack flag of every new character.
SECTION_BASE = 0x803C5E78
SECTION_SIZE = 0x2658
SECTION_ORIGINAL_SHA256 = "0c259263502aba980fb60e814c929c0241d43ce4b85e4768629983f0dfc12d64"
JUMP_TABLE = 0x803C5E78  # 16 entries, 4 bytes each
LIB_BASE = 0x803C5EB8
OVERFLOW_TABLE_B = 0x803C61A0  # the library ends below it; see OVERFLOW_TABLE below
STUB_BASE = 0x803C68A0
STUB_END = 0x803C7CA0
VARS = 0x803C7CA0
OVERFLOW_TABLE = 0x803C7D00
OVERFLOW_RECORD_SIZE = 0x1C0
OVERFLOW_SLOTS = 4
OVERFLOW_TABLE_SIZE = OVERFLOW_SLOTS * OVERFLOW_RECORD_SIZE  # 0x700, what persistence copies
OVERFLOW_FILE_OFFSET = 0x13600  # inside the 0x16000 byte card file of PSO_CHARACTER, behind the data that ends at 0x135B4
# OVERFLOW_TABLE belongs to the card file in the main character file object (memory card A), OVERFLOW_TABLE_B (same size,
# right below the stubs) to the one in the second object, which only the split screen import from memory card B loads
# (0x80200418). Each card keeps its own table: p_load_a and p_load_b fill one each, p_save writes the one of the object
# being saved (S3, docs/research/game-program.md "Split screen item loss").
MEMCPY = 0x8000E41C  # (dst, src, size)
SAVE_BUFFER = 0x805D5F94  # [r13 - 0x466C]: pointer to the card file image the save routine 0x80200A44 builds
FILE_BLOCKS = 0x805D5F84  # [r13 - 0x467C]: size of the card file in blocks of 0x2000 (11)
SAVE_HOOK = 0x80200AF0  # in 0x80200A44, right after 0x801E17F4 built the image (addi r3, r1, 8)
LOAD_A_HOOK = 0x80200328  # in 0x802002E8 right after the character data was copied out of the file buffer [r13 - 0x466C] (lwz r3, -0x46A8(r13))
LOAD_B_HOOK = 0x80200450  # in 0x80200418, the same for the second character object (lwz r3, -0x46A4(r13))
PERSIST_STATS = VARS + 0x58  # u32: byte 0 = p_load_a runs, byte 1 = p_load_b, byte 2 = p_save, byte 3 = loads that copied the table
SESSION_RECORD = VARS + 0x5C  # u32: the record the local player's last import used with the feature active, 0 after an inactive one; only that record may be written by an export
EXPORT_ACTIVE = VARS + 0x00  # u32: 1 while an export of the local feature-active inventory is running
EXPORT_RECORD = VARS + 0x04  # u32: the overflow record of the current slot for that export (0 if none)
OVERFLOW_MAGIC = 0x5252504B  # "RRPK", first word of a valid record
OVERFLOW_ITEMS = 0x10  # offset of the first item inside a record; items are 0x1C bytes each, at most 15
ITEM_SIZE = 0x1C
SPARE = 0x803C8400
DEBUG_BAD = VARS + 0x08  # debug builds: first bad object pointer seen by the tree walker (19 words, see dbg_walker_this.s)
DEBUG_RING = SPARE  # debug builds only (group debug): counter, then 8 entries of 16 bytes (LR, r4, r1, hook id)
MARKER = 0x803C84CC
MARKER_VALUE = 0x52525043  # "RRPC"

# --- addresses other code already uses (spec 2 and 3.8) ---
# Hooks placed by RtR's GeckoLoader codelist (12 widescreen C2 hooks).
RTR_HOOKS = (
    0x803D6850, 0x8038ED48, 0x8038ED60, 0x801E5CCC, 0x801E605C, 0x8001C4F0,
    0x8001C520, 0x80291090, 0x800841C0, 0x800A3DDC, 0x8023D1B0, 0x80376B94,
)
# Branch hooks placed by tovox's enabled Action Replay codes (GameSettings/GPOE8P.ini).
AR_HOOKS = (
    0x800F9648, 0x8004B710, 0x80106688, 0x8010668C, 0x801E1858, 0x80218430, 0x8021898C,
    0x80218F08, 0x80219524, 0x80262F5C, 0x8026360C, 0x80263630, 0x80263654, 0x80263940,
    0x802888A0, 0x8028893C, 0x802AB548, 0x80355BE0, 0x8012FB28,
)
# Single-word code patches written by the same AR codes (tools/re/ar_map.py, code range only).
AR_PATCHES = (
    0x8000E0A8, 0x8000E0AC, 0x8000E0B0, 0x8000E0B4, 0x8000E0B8, 0x8000E0BC, 0x8000E0C0, 0x8000E0C4,
    0x8000E0C8, 0x8000E0CC, 0x8000E0D0, 0x8000E0D8, 0x8000E0E4, 0x8000E0E8, 0x8000E0EC, 0x8000E0F0,
    0x8000E19C, 0x8000E1A0, 0x8000E1A4, 0x8000E1A8, 0x8000E1B0, 0x8000E1B4, 0x8000E1B8, 0x8000E1BC,
    0x8000E1C0, 0x8000E1C4, 0x8000E1CC, 0x8004B700, 0x80122648, 0x80124974, 0x80125C38, 0x8012F528,
    0x8012F980, 0x801304C0, 0x8013F420, 0x8013F46C, 0x8013F4B8, 0x801D0584, 0x80218990, 0x80218F0C,
    0x802192A0, 0x80219528, 0x80298C34, 0x802AB538,
)
# Never hook these, nor the instruction right before a hook (spec 3.8).
FORBIDDEN_HOOKS = frozenset(
    {a for h in AR_HOOKS + RTR_HOOKS for a in (h, h - 4)} | set(AR_PATCHES)
)


# --- game addresses (spec section 3; every one checked against the real DOL by tests/test_anchors.py) ---
R13 = 0x805DA600  # small data base
R2 = 0x805DFD00
PLAYERS = 0x8050EA10  # TObjPlayer* players[12]
GET_PLAYER = 0x801BA74C  # (id) -> TObjPlayer* or 0
LOCAL_CLIENT_ID = 0x805D53A0  # u32, 0 offline (confirmed in RAM dumps, game-program.md)
FILE_PTR = 0x805D5F58  # the PSO_CHARACTER file object (0x1156C bytes): 4 byte checksum, then 7 records of 0x2798
CHAR_SLOT = 0x805D5F74  # u32, the selected record 0 to 6 (the game's getter is 0x80202B7C); main characters are 0 to 3
PART1_PTR = 0x805D5F60  # live part 1 (0x41C bytes: inventory and disp data), a copy of file + 4 + slot * 0x2798
PART2_PTR = 0x805D5F64  # live part 2 (0x2370 bytes: quest flags, bank, battle record), file + 0x420 + slot * 0x2798
# IS_ONLINE is a misnomer kept for the old code: the word (r13 - 0x7148) counts the local players of split screen (2 to 4)
# and is 1 in single player AND online (game-program.md, "Correction to Online flag"). CONNECTION tells online apart.
IS_ONLINE = 0x805D34B8
OFFLINE_VALUE = 1
GET_IS_OFFLINE = 0x80019690  # the game's own getter: returns (IS_ONLINE != 1), "is split screen"; 329 callers
CONNECTION = 0x805D5580  # [r13 - 0x5080]: the server connection object, 0 when not connected (set at 0x80139D90, cleared at 0x80137B84)
PART2_CREATION_TIMESTAMP = 0x04
PART2_QUEST_FLAGS = 0x44  # 4 difficulties x 0x80 bytes; a save-time copy of QUEST_FLAGS, never edit it
RECORD_SIZE = 0x2798
FIND_ITEM_BY_ID = 0x80101AB0  # (item id) -> TItem*, clobbers r0, r3 to r8
TITEM_ID = 0xD8
TITEM_DATA1 = 0xEC
TITEM_OWNER = 0xF0
PLAYER_INVENTORY = 0xD00  # TObjPlayer + 0xD00 holds the inventory object
INV_COUNT = 0x1C  # s16 item count inside the inventory object
SEND_USE_ITEM = 0x801B7F4C  # (player, item id) -> 1 sent, 0 refused
ITEMOBJECT_USE = 0x8011626C  # TItemObject::use(this)
TITEM_PLAY_SFX = 0x80100564
TITEM_PLAY_EFFECT = 0x80100508
TITEM_DELETE_A = 0x80099EF8  # (TItem) -> its item id (lwz r3, 0xd8(r3))
TITEM_DELETE_B = 0x80100824  # (item id) deletes that item
TITEM_USE_GUARD = 0x800FFE1C  # (TItem) -> nonzero when the item is already being used; use() then bails out
ITEM_REGISTRY_COUNT = 0x805D53F0  # u32 count of every TItem, sorted by id
ITEM_REGISTRY_ARRAY = 0x805D53F4  # TItem*[count]
SHOW_MESSAGE = 0x8022675C  # (message id, 0, 0, 0)
EXPORT_INVENTORY = 0x801D48C4  # (inventory, dst) -> count
EXPORT_ENTRY_WRITE = 0x801D4308  # (TItem, dst) -> nonzero when it wrote an entry
EXPORT_DST = 0x805D5E00
EXPORT_COUNT = 0x805D5DF4
EXPORT_WALK_RETURN = 0x801D48E8  # lwz r3, -0x480c(r13): the total goes into r3 here
EXPORT_WALKER = 0x801D5220  # recursive tree walk
EXPORT_WALK_ITEM = 0x801D5764  # (node) -> TItem or 0
EXPORT_WALK_CHECK = 0x801D5ABC  # (node) -> nonzero when the node counts
EXPORT_ENTRY_SKIP = 0x801D5280  # after an item: recurse into its children
IMPORT_FUNC = 0x801B81E8  # (player, PlayerInventoryItem* entries, count): creates the TItems; callers 0x801BCF04 (part 1), 0x801BCE1C, 0x801B802C
IMPORT_DONE_HOOK = 0x801B8240  # cmpwi r3, 0 right after the loop (r28 = player); not a bl, so it can be re-executed
IMPORT_CREATE_ONE = 0x801B811C  # (player, entry): one PlayerInventoryItem to a TItem in the player's inventory
IMPORT_CLIENT_ID = 0x800195B0  # (player) -> client id (lhz 0x1c(r3))
IMPORT_NEW_ITEM_ID = 0x8011AF58  # (client id) -> a fresh item id, as the game gives to every imported entry
IMPORT_ENTRY_ID = 0x14  # offset of the item id inside a PlayerInventoryItem
# compare address -> (inventory register, compare kind); Task 14 adds the sites it confirms
CAPACITY_SITES = {
    0x801B9188: ("r3", "cmpwi"),
    0x801B9248: ("r3", "cmpwi"),
    0x8006ED00: ("r3", "cmpwi"),
    0x801D43A8: ("r31", "cmpwi"),
}

# The game's real quest flags live in a global array of 0x200 bytes (4 difficulties of 0x80): the game loads it from
# part 2 + 0x44 when a character is loaded (0x801F4950), clears it for a new character (0x801F498C) and writes it BACK
# into part 2 before every save (0x801F43E0), so part 2 itself is overwritten at save time and must not be edited (M2).
QUEST_FLAGS = 0x805127F8
# Pack level lives in three quest flags of the Normal difficulty array (spec D2). Byte (flag >> 3) of the array,
# mask 0x80 >> (flag & 7). Checked free (game-program.md, Task 11): no quest script touches flags
# above 392, the DOL has no use of them, and all 7 records of tovox's save have the bits clear in all 4 difficulties.
PACK_FLAG_MONO = 0x3F0
PACK_FLAG_DI = 0x3F1
PACK_FLAG_TRI = 0x3F2
TITEM_CLASS = 0xED  # data1[1]
TITEM_SUBTYPE = 0xEE  # data1[2]
# byte offset (from part 2) and mask of each pack flag, so the assembly needs no arithmetic
PACK_MONO_OFF = PACK_FLAG_MONO >> 3
PACK_FLAG_BYTE = QUEST_FLAGS + PACK_MONO_OFF  # the byte of the global array that holds the three pack flags (0x80512876)
PACK_MONO_MASK = 0x80 >> (PACK_FLAG_MONO & 7)
PACK_DI_OFF = PACK_FLAG_DI >> 3
PACK_DI_MASK = 0x80 >> (PACK_FLAG_DI & 7)
PACK_TRI_OFF = PACK_FLAG_TRI >> 3
PACK_TRI_MASK = 0x80 >> (PACK_FLAG_TRI & 7)
# library jump table slots (asm/lib.s): slot i at JUMP_TABLE + 4 * i
LIB_PACK_TIER = JUMP_TABLE + 0x00
LIB_PACK_LEVEL = JUMP_TABLE + 0x04
LIB_PACK_SET_FLAG = JUMP_TABLE + 0x08
LIB_IS_LOCAL_MAIN_PLAYER = JUMP_TABLE + 0x0C
LIB_FEATURE_ACTIVE = JUMP_TABLE + 0x10
LIB_PACK_CAPACITY = JUMP_TABLE + 0x14
LIB_CURRENT_SLOT = JUMP_TABLE + 0x18
LIB_OVERFLOW_RECORD = JUMP_TABLE + 0x1C
LIB_INVENTORY_ACTIVE = JUMP_TABLE + 0x20
LIB_LOCAL_CAPACITY = JUMP_TABLE + 0x24
REFUSE_MSG = 0x3816  # the game's own "cannot use an item now" message from send_use_item; wording confirmed in M2

# host class and first subtype of the packs come from data/packs.json (the single source for the item codes)
_packs = json.loads((Path(__file__).resolve().parent.parent / "data" / "packs.json").read_text(encoding="utf-8"))
HOST_CLASS = int(_packs["host_class"], 16)
FIRST_SUBTYPE = _packs["first_subtype"]


def symbols() -> dict[str, int]:
    """Every UPPERCASE int constant in this module, for {NAME} substitution in assembly."""
    return {k: v for k, v in globals().items() if k.isupper() and isinstance(v, int) and not isinstance(v, bool)}
