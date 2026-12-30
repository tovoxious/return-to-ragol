import struct

import pytest

from ragol.dol import Dol, Section


def make_dol(text, data=(), bss=(0x80500000, 0x1000), entry=0x80001000, trailing=0):
    """Synthetic DOL: text and data are lists of (address, bytes); sections go in order from 0x100."""
    hdr = bytearray(0x100)
    body = bytearray()
    off = 0x100
    for kind, items, base_off, base_addr, base_size, nslots in (
        ("text", text, 0x00, 0x48, 0x90, 7),
        ("data", data, 0x1C, 0x64, 0xAC, 11),
    ):
        for i, (addr, blob) in enumerate(items):
            size = (len(blob) + 0x1F) // 0x20 * 0x20
            struct.pack_into(">I", hdr, base_off + 4 * i, off)
            struct.pack_into(">I", hdr, base_addr + 4 * i, addr)
            struct.pack_into(">I", hdr, base_size + 4 * i, size)
            body += blob + b"\0" * (size - len(blob))
            off += size
    struct.pack_into(">III", hdr, 0xD8, bss[0], bss[1], entry)
    return bytes(hdr + body) + b"\0" * trailing


@pytest.fixture
def small():
    return Dol.parse(make_dol(
        text=[(0x80001000, bytes.fromhex("60000000") * 8), (0x80002000, b"\xAA" * 0x40)],
        data=[(0x80400000, b"\x11" * 0x20)],
        trailing=0x20,
    ))


def test_parse_psov3(real_dol):
    text = [(s.slot, s.offset, s.address, s.size) for s in real_dol.sections if s.kind == "text"]
    assert text == [(0, 0x100, 0x8000C000, 0x2520), (1, 0x2620, 0x8000F740, 0x4247E0), (2, 0x4FD9C0, 0x804FE020, 0xF00)]
    assert len([s for s in real_dol.sections if s.kind == "data"]) == 8
    assert (real_dol.entry, real_dol.bss_address, real_dol.bss_size) == (0x804FE020, 0x804FE020, 0xE3204)


def test_known_words(real_dol):
    assert real_dol.read_word(0x801B7F4C) == 0x9421FFE0
    assert real_dol.read_word(0x801B9188) == 0x2C00001E


def test_add_text_section_roundtrip(real_dol):
    sec = real_dol.add_text_section(0x80006000, bytes.fromhex("60000000") * 4)
    again = Dol.parse(real_dol.to_bytes())
    assert sec.slot == 3 and sec.offset % 0x20 == 0
    assert again.read(0x80006000, 16) == bytes.fromhex("60000000") * 4
    assert again.read_word(0x801B7F4C) == 0x9421FFE0 and again.entry == 0x804FE020


def test_write_outside_sections_raises(real_dol):
    with pytest.raises(ValueError):
        real_dol.write(0x80006000, b"\0" * 4)


def test_add_overlapping_section_raises(real_dol):
    with pytest.raises(ValueError):
        real_dol.add_text_section(0x8000C100, b"\0" * 16)


def test_real_dol_roundtrips_unchanged(real_dol, real_dol_bytes):
    assert real_dol.to_bytes() == real_dol_bytes


def test_unmodified_roundtrip_is_identical(small):
    assert Dol.parse(small.to_bytes()).to_bytes() == small.to_bytes()


def test_sections_listed_without_empty_slots(small):
    assert [(s.kind, s.slot, s.address, s.size) for s in small.sections] == [
        ("text", 0, 0x80001000, 0x20), ("text", 1, 0x80002000, 0x40), ("data", 0, 0x80400000, 0x20)]


def test_read_write_inside_a_section(small):
    small.write(0x80002004, b"\x01\x02\x03\x04")
    assert small.read_word(0x80002004) == 0x01020304
    assert small.read(0x80002000, 8) == b"\xAA\xAA\xAA\xAA\x01\x02\x03\x04"
    assert Dol.parse(small.to_bytes()).read_word(0x80002004) == 0x01020304


def test_read_and_write_past_the_end_of_a_section_raise(small):
    with pytest.raises(ValueError):
        small.read(0x80002000 + 0x3E, 4)
    with pytest.raises(ValueError):
        small.write(0x80002000 + 0x3E, b"\0" * 4)
    assert small.contains(0x80002000) and not small.contains(0x80002040)


def test_new_section_is_padded_aligned_and_appended(small):
    size_before = len(small.to_bytes())
    sec = small.add_text_section(0x80006000, b"\xBB" * 0x30 + b"\xCC")
    assert sec == Section("text", 2, size_before, 0x80006000, 0x40)
    out = small.to_bytes()
    assert out[size_before:size_before + 0x31] == b"\xBB" * 0x30 + b"\xCC"
    assert len(out) == size_before + 0x40


def test_new_section_offset_is_aligned_when_file_end_is_not(small):
    raw = small.to_bytes() + b"\0" * 5
    sec = Dol.parse(raw).add_text_section(0x80006000, b"\0" * 4)
    assert sec.offset % 0x20 == 0 and sec.offset >= len(raw)


def test_overlap_with_data_section_and_bss_raises(small):
    with pytest.raises(ValueError):
        small.add_text_section(0x803FFFF0, b"\0" * 0x20)  # runs into the data section at 0x80400000
    with pytest.raises(ValueError):
        small.add_text_section(0x804FFFF0, b"\0" * 0x20)  # runs into BSS at 0x80500000
    with pytest.raises(ValueError):
        small.add_text_section(0x80001000, b"\0" * 4)  # same start as an existing section


def test_adjacent_section_is_allowed(small):
    small.add_text_section(0x80001020, b"\0" * 0x20)  # starts where text 0 ends, before text 1


def test_no_free_text_slot_raises():
    d = Dol.parse(make_dol(text=[(0x80001000 + 0x100 * i, b"\0" * 0x20) for i in range(7)]))
    with pytest.raises(ValueError):
        d.add_text_section(0x80006000, b"\0" * 4)


def test_add_data_section_uses_first_free_data_slot_and_roundtrips(small):
    sec = small.add_data_section(0x80005800, b"\xDD" * 0x30)
    assert (sec.kind, sec.slot, sec.address, sec.size) == ("data", 1, 0x80005800, 0x40)
    again = Dol.parse(small.to_bytes())
    assert again.read(0x80005800, 0x30) == b"\xDD" * 0x30 and again.read(0x80400000, 4) == b"\x11" * 4
    assert [s.slot for s in again.sections if s.kind == "data"] == [0, 1]


def test_new_text_and_data_sections_do_not_disturb_each_other(small):
    t = small.add_text_section(0x80006000, b"\xAA" * 4)
    d = small.add_data_section(0x80007000, b"\xBB" * 4)
    out = Dol.parse(small.to_bytes())
    assert (t.slot, d.slot) == (2, 1)
    assert out.read(0x80006000, 4) == b"\xAA" * 4 and out.read(0x80007000, 4) == b"\xBB" * 4


def test_no_free_data_slot_raises():
    d = Dol.parse(make_dol(text=[], data=[(0x80400000 + 0x100 * i, b"\0" * 0x20) for i in range(11)]))
    with pytest.raises(ValueError):
        d.add_data_section(0x80006000, b"\0" * 4)
