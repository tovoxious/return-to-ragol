import pytest

from ragol import memmap

EXPECTED_WORDS = {
    0x801B7EB8: 0x9421FFE0, 0x801B7F4C: 0x9421FFE0, 0x8011626C: 0x9421FFF0, 0x801D48C4: 0x9421FFF0,
    0x801D5258: 0x808DB800, 0x801D48E8: 0x806DB7F4, 0x801B90C0: 0x9421FFE0, 0x801B91F0: 0x9421FFE0,
    0x801BA74C: 0x3C030000, 0x80101AB0: 0x808DADF0, 0x801B9188: 0x2C00001E, 0x801B9248: 0x2C00001E,
    0x8006ED00: 0x2C00001E, 0x801D43A8: 0x2C00001E, 0x801162F8: 0x7FE3FB78,
}


def test_anchor_words(real_dol):
    for addr, word in EXPECTED_WORDS.items():
        assert real_dol.read_word(addr) == word, hex(addr)


def test_memmap_game_addresses_point_at_what_the_spec_says(real_dol):
    m = memmap
    assert real_dol.read_word(m.SEND_USE_ITEM) == 0x9421FFE0
    assert real_dol.read_word(m.ITEMOBJECT_USE) == 0x9421FFF0
    assert real_dol.read_word(m.EXPORT_INVENTORY) == 0x9421FFF0
    assert real_dol.read_word(m.GET_PLAYER) == 0x3C030000
    assert real_dol.read_word(m.FIND_ITEM_BY_ID) == 0x808DADF0
    for addr in m.CAPACITY_SITES:
        assert real_dol.read_word(addr) == 0x2C00001E, hex(addr)  # cmpwi r0, 30


def test_memmap_constants_have_expected_values():
    m = memmap
    assert (m.R13, m.R2) == (0x805DA600, 0x805DFD00)
    assert m.PLAYERS == 0x8050EA10 and m.LOCAL_CLIENT_ID == 0x805D53A0
    assert (m.FILE_PTR, m.PART1_PTR, m.PART2_PTR, m.CHAR_SLOT) == (0x805D5F58, 0x805D5F60, 0x805D5F64, 0x805D5F74)
    assert (m.IS_ONLINE, m.OFFLINE_VALUE, m.GET_IS_OFFLINE) == (0x805D34B8, 1, 0x80019690)
    assert m.RECORD_SIZE == 0x2798 and m.PLAYER_INVENTORY == 0xD00 and m.INV_COUNT == 0x1C
    assert (m.HOST_CLASS, m.FIRST_SUBTYPE) == (0x11, 3)
    assert m.CAPACITY_SITES == {0x801B9188: ("r3", "cmpwi"), 0x801B9248: ("r3", "cmpwi"), 0x8006ED00: ("r3", "cmpwi"), 0x801D43A8: ("r31", "cmpwi")}


def test_quest_flag_array_is_the_games_global_store(real_dol):
    # 0x801F4950 loads it from part 2 + 0x44 (0x200 bytes), 0x801F43E0.. writes it back, 0x801F498C clears it
    assert real_dol.read_word(0x801F4968) == 0x3CA08051 and real_dol.read_word(0x801F4970) == 0x386527F8
    assert real_dol.read_word(0x801F496C) == 0x38830044 and real_dol.read_word(0x801F4974) == 0x38A00200
    assert real_dol.read_word(0x801F4994) == 0x3C608051 and real_dol.read_word(0x801F49A0) == 0x386327F8
    assert memmap.QUEST_FLAGS == 0x805127F8


def test_symbols_export_the_new_names():
    s = memmap.symbols()
    assert s["SEND_USE_ITEM"] == 0x801B7F4C and s["HOST_CLASS"] == 0x11 and "CAPACITY_SITES" not in s


def test_current_slot_getter_and_mode_getter_read_the_cells_memmap_names(real_dol):
    # 0x80202B7C: lwz r3, -0x468c(r13); blr    (r13 - 0x468C = CHAR_SLOT)
    assert real_dol.read_word(0x80202B7C) == 0x806DB974 and memmap.R13 - 0x468C == memmap.CHAR_SLOT
    # 0x80019690: lwz r0, -0x7148(r13); then "r0 == 1"  (r13 - 0x7148 = IS_ONLINE)
    assert real_dol.read_word(memmap.GET_IS_OFFLINE) == 0x800D8EB8 and memmap.R13 - 0x7148 == memmap.IS_ONLINE
    # the file accessors multiply that slot by 0x2798: part 1 at +4, part 2 at +0x420
    assert real_dol.read_word(0x801FCD1C) == 0x1C632798 and real_dol.read_word(0x801FCD20) == 0x38630004
    assert real_dol.read_word(0x801FCD54) == 0x1C632798 and real_dol.read_word(0x801FCD58) == 0x38630420


def test_the_connection_object_is_the_word_memmap_names(real_dol):
    assert memmap.R13 - 0x5080 == memmap.CONNECTION
    assert real_dol.read_word(0x80139D90) == 0x936DAF80  # stw r27, -0x5080(r13): the new connection object (0x80139C44)
    assert real_dol.read_word(0x80137B84) == 0x90ADAF80  # stw r5, -0x5080(r13) with r5 = 0: its destructor clears it
    assert real_dol.read_word(0x801E4584) == 0x808DAF80  # lwz r4, -0x5080(r13): the command sender sends to it if set


def test_the_save_builder_picks_the_file_object_by_its_argument(real_dol):
    # 0x80200A44 keeps its argument in r30 through SAVE_HOOK: nonzero saves [r13 - 0x46A8] (card A), 0 [r13 - 0x46A4]
    assert real_dol.read_word(0x80200A5C) == 0x7C7E1B78  # mr r30, r3
    assert real_dol.read_word(0x80200AC4) == 0x800DB958 and real_dol.read_word(0x80200AD0) == 0x800DB95C
    assert real_dol.read_word(0x80200500) == 0x38600000  # li r3, 0: the only caller that saves the second object
    # the card B load copies into the second object right before LOAD_B_HOOK, the card A load into the main one
    assert real_dol.read_word(0x80200448) == 0x806DB95C and real_dol.read_word(0x80200320) == 0x806DB958


# S-Rank weapons and event boxes (docs/research/game-program.md, 2026-12-04). None of these is inside our code section or a technique
# level word, so the original executable holds the same words as release 1.2.3c7.
S_RANK_WORDS = {
    0x8011C91C: 0x2C0302F7,  # cmpwi r3, 0x2F7: the star lookup 0x8011C914 answers IDs 148 to 758 only
    0x803501BC: 0x9421FFC0,  # the event box picker (rolls 0 to 99, walks the weights)
    0x8011C000: 0x808DAEF4,  # lwz r4, -0x510C(r13): UnwrapTables accessor, reads the ItemPMT root
    0x8012A884: 0x9421FFF0,  # every S-Rank weapon class: the S-Rank special (jump table 0x804A4A44)
    0x8012A78C: 0x9421FFF0,  # every S-Rank weapon class: HP or TP regeneration for yy 3 and 4
    0x8011CE60: 0x3CA00001,  # lis r5, 1: the ItemPMT loader asks for a 0x10000 byte buffer
    0x8011CE80: 0x906DAEF4,  # stw r3, -0x510C(r13): the loader stores the ItemPMT root
}


def test_s_rank_anchor_words(real_dol):
    for addr, word in S_RANK_WORDS.items():
        assert real_dol.read_word(addr) == word, hex(addr)
