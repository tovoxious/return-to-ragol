import pytest

from ragol import memmap as m

BUF = 0x81500000
SENT = 0xEE
SAVE_END, LOAD_A_END, LOAD_B_END = m.SAVE_HOOK + 4, m.LOAD_A_HOOK + 4, m.LOAD_B_HOOK + 4
SIZE = m.OVERFLOW_TABLE_SIZE


def pattern(n=SIZE):
    return bytes((i * 7 + 3) & 0xFF for i in range(n))


def file_image(emu):
    emu.load(BUF, bytes([SENT]) * 0x16000)
    emu.w32(m.SAVE_BUFFER, BUF)
    emu.w32(m.FILE_BLOCKS, 11)


def test_save_copies_the_table_into_the_padding_and_nothing_else(emu):
    file_image(emu)
    emu.load(m.OVERFLOW_TABLE, pattern())
    emu.call(m.SAVE_HOOK, regs={30: 0x30, 31: 0x31}, stop=[SAVE_END])
    img = emu.read(BUF, 0x16000)
    assert emu.pc == SAVE_END and emu.reg(1) == 0x81700000 and (emu.reg(30), emu.reg(31)) == (0x30, 0x31)
    assert img[m.OVERFLOW_FILE_OFFSET:m.OVERFLOW_FILE_OFFSET + SIZE] == pattern()
    assert img[:m.OVERFLOW_FILE_OFFSET] == bytes([SENT]) * m.OVERFLOW_FILE_OFFSET  # header and character data untouched
    assert img[m.OVERFLOW_FILE_OFFSET + SIZE:] == bytes([SENT]) * (0x16000 - m.OVERFLOW_FILE_OFFSET - SIZE)
    assert m.OVERFLOW_FILE_OFFSET >= 0x135B4  # behind the data the game writes


def test_save_without_a_buffer_does_nothing(emu):
    emu.w32(m.SAVE_BUFFER, 0)
    emu.load(m.OVERFLOW_TABLE, pattern())
    emu.call(m.SAVE_HOOK, stop=[SAVE_END])
    assert emu.pc == SAVE_END


def other_pattern(n=SIZE):
    return bytes((i * 13 + 5) & 0xFF for i in range(n))


def test_save_of_the_second_object_writes_card_bs_table(emu):
    # 0x80200A44 keeps its argument in r30: 0 saves the second character file object, the split screen import from
    # memory card B (S3: the one table was written into both cards, so card A got card B's records).
    file_image(emu)
    emu.load(m.OVERFLOW_TABLE, pattern())
    emu.load(m.OVERFLOW_TABLE_B, other_pattern())
    emu.call(m.SAVE_HOOK, regs={30: 0, 31: 0x31}, stop=[SAVE_END])
    img = emu.read(BUF, 0x16000)
    assert emu.pc == SAVE_END and emu.reg(1) == 0x81700000 and (emu.reg(30), emu.reg(31)) == (0, 0x31)
    assert img[m.OVERFLOW_FILE_OFFSET:m.OVERFLOW_FILE_OFFSET + SIZE] == other_pattern()
    assert img[:m.OVERFLOW_FILE_OFFSET] == bytes([SENT]) * m.OVERFLOW_FILE_OFFSET


def test_save_of_the_main_object_writes_card_as_table_not_card_bs(emu):
    file_image(emu)
    emu.load(m.OVERFLOW_TABLE, pattern())
    emu.load(m.OVERFLOW_TABLE_B, other_pattern())
    emu.call(m.SAVE_HOOK, regs={30: 1}, stop=[SAVE_END])
    assert emu.read(BUF + m.OVERFLOW_FILE_OFFSET, SIZE) == pattern()


LOADS = [(m.LOAD_A_HOOK, LOAD_A_END, m.OVERFLOW_TABLE, m.OVERFLOW_TABLE_B),
         (m.LOAD_B_HOOK, LOAD_B_END, m.OVERFLOW_TABLE_B, m.OVERFLOW_TABLE)]  # hook, end, its table, the other card's table


@pytest.mark.parametrize("hook,end,table,other", LOADS, ids=["a", "b"])
def test_load_restores_the_table(emu, hook, end, table, other):
    file_image(emu)
    emu.load(BUF + m.OVERFLOW_FILE_OFFSET, pattern())
    emu.load(table, bytes(SIZE))
    emu.call(hook, regs={28: 0x28, 29: 0x29, 30: 0x30}, stop=[end])
    assert emu.read(table, SIZE) == pattern()
    assert emu.pc == end and (emu.reg(28), emu.reg(29), emu.reg(30)) == (0x28, 0x29, 0x30)
    assert emu.reg(1) == 0x81700000


@pytest.mark.parametrize("hook,end,table,other", LOADS, ids=["a", "b"])
def test_load_leaves_the_other_cards_table_alone(emu, hook, end, table, other):
    file_image(emu)
    emu.load(BUF + m.OVERFLOW_FILE_OFFSET, pattern())
    emu.load(other, other_pattern())
    emu.call(hook, stop=[end])
    assert emu.read(other, SIZE) == other_pattern()


@pytest.mark.parametrize("hook,end,table,other", LOADS, ids=["a", "b"])
def test_load_ignores_a_file_that_is_too_short(emu, hook, end, table, other):
    file_image(emu)
    emu.w32(m.FILE_BLOCKS, 9)  # a foreign or damaged file: the padding is not even inside it
    emu.load(BUF + m.OVERFLOW_FILE_OFFSET, pattern())
    emu.load(table, bytes([1]) * SIZE)
    emu.call(hook, stop=[end])
    assert emu.read(table, SIZE) == bytes([1]) * SIZE


@pytest.mark.parametrize("hook,end,table,other", LOADS, ids=["a", "b"])
def test_a_vanilla_file_with_zero_padding_gives_an_empty_table_and_nothing_to_import(emu, hook, end, table, other):
    file_image(emu)
    emu.load(BUF + m.OVERFLOW_FILE_OFFSET, bytes(SIZE))  # what an unmodified game wrote
    emu.load(table, pattern())
    emu.call(hook, stop=[end])
    assert emu.read(table, SIZE) == bytes(SIZE)
    for slot in range(m.OVERFLOW_SLOTS):
        assert emu.r32(table + slot * m.OVERFLOW_RECORD_SIZE) != m.OVERFLOW_MAGIC  # no magic: import skips it


def test_card_a_survives_a_split_screen_session_with_a_card_b_player(emu):
    # S3 in one run: card A loaded, card B loaded for player 2, card B written back at the import, card A saved.
    card_a, card_b = pattern(), other_pattern()
    file_image(emu)
    emu.load(BUF + m.OVERFLOW_FILE_OFFSET, card_a)
    emu.call(m.LOAD_A_HOOK, stop=[LOAD_A_END])
    emu.load(BUF + m.OVERFLOW_FILE_OFFSET, card_b)  # the same buffer now holds card B's file
    emu.call(m.LOAD_B_HOOK, stop=[LOAD_B_END])
    emu.call(m.SAVE_HOOK, regs={30: 0}, stop=[SAVE_END])
    assert emu.read(BUF + m.OVERFLOW_FILE_OFFSET, SIZE) == card_b
    emu.call(m.SAVE_HOOK, regs={30: 1}, stop=[SAVE_END])
    assert emu.read(BUF + m.OVERFLOW_FILE_OFFSET, SIZE) == card_a


def test_the_second_table_lies_between_the_library_and_the_stubs():
    assert m.OVERFLOW_TABLE_B % 0x20 == 0 and m.OVERFLOW_TABLE_B + SIZE <= m.STUB_BASE
    assert m.LIB_BASE < m.OVERFLOW_TABLE_B


def test_hooks_are_registered_in_group_persist():
    from ragol.config import ROOT
    from ragol.patcher import load_hooks

    hooks = {h.name: h for h in load_hooks(ROOT / "asm" / "hooks.toml")}
    for name, addr, word in (("p_save", m.SAVE_HOOK, 0x38610008), ("p_load_a", m.LOAD_A_HOOK, 0x806DB958), ("p_load_b", m.LOAD_B_HOOK, 0x806DB95C)):
        h = hooks[name]
        assert (h.address, h.original, h.returns, h.group) == (addr, word, "back", "persist")
