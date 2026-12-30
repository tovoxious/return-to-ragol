"""The S-Rank part of the item name function (asm/s_rank_names.s, release 1.3.2c8), run on the real executables.

0x8010E59C(item, out) writes an item's name. Its S-Rank part decodes the typed name (a marker, then up to 8 letters, item bytes 6
to 11) and prints it before the row's name. Since 1.3.2c8 a named S-Rank shows only its own name, and no S-Rank starts with a space."""
import pytest

from ragol import release, srank
from ragol.asm import assemble
from ragol.config import ROOT
from ragol.dol import Dol
from ragol.emu import Emu

NAME_FUNC = 0x8010E59C
START, END = 0x8010E678, 0x8010E718  # the words asm/s_rank_names.s replaces
GET_ROW, GET_TEXT = 0x8010EA38, 0x8010EEDC  # (item) -> ItemPMT row or 0; (text id) -> string
FORMATS = 0x8043E368  # "%s %s +%d", then "%s %s" 12 bytes later
NOP = bytes.fromhex("60000000")
ITEM, ROW, OUT, TEXT = 0x81000000, 0x81000100, 0x81000200, 0x81010000
NAMED, PARTISAN = 834, srank.plain_text_id(0x73)


@pytest.fixture(scope="module", params=[False, True], ids=["Wide", "Native"])
def dols(cfg, request):
    """(PsoV3.dol of 1.3.1c8, the same with the change list's word patches)."""
    from ragol.iso import GcIso
    changes = release.load_changes("1.3.2c8")
    try:
        path = release.base_image(cfg, changes.base, request.param)
    except release.ReleaseError as e:
        pytest.skip(str(e))
    base = GcIso(path).read("PsoV3.dol")
    return base, release.apply_dol_patches(base, changes.dol_patches)


def typed(letters, marker="A"):
    """Item bytes 6 to 11: marker and letters as 5 bit values, three per big endian word, high bit set (none: zeros)."""
    if letters is None:
        return bytes(6)
    v = [ord(c) - 0x40 for c in marker + letters]
    v += [0] * (9 - len(v))
    return b"".join((0x8000 | v[i] << 10 | v[i + 1] << 5 | v[i + 2]).to_bytes(2, "big") for i in (0, 3, 6))


def shown(dol, text_id, text, letters=None, marker="A", grind=0, code="008008"):
    """The name the game writes for an S-Rank whose row has `text_id`, named `text`. text_id None: the item has no row."""
    e = Emu()
    e.load_dol(Dol.parse(dol))
    e.load(ITEM, bytes.fromhex(code) + bytes([grind, 0, 0]) + typed(letters, marker) + bytes(4))
    e.w32(ROW, text_id or 0)
    e.load(TEXT, text.encode("ascii") + b"\0")
    e.trap(GET_ROW, lambda em: em.set_reg(3, ROW if text_id is not None else 0))
    e.trap(GET_TEXT, lambda em: em.set_reg(3, TEXT))
    e.call(NAME_FUNC, ITEM, OUT)
    return e.read(OUT, 64).split(b"\0")[0].decode("ascii")


def test_the_base_shows_the_space_and_the_typed_name(dols):
    """What 1.3.1c8 does, so the tests below are known to run the right code."""
    assert shown(dols[0], NAMED, "KALADBOLG") == " KALADBOLG"
    assert shown(dols[0], NAMED, "KALADBOLG", "TOVOX", grind=5) == "TOVOX KALADBOLG +5"


@pytest.mark.parametrize("text_id,text,letters,marker,grind,expected", [
    (NAMED, "KALADBOLG", None, "A", 0, "KALADBOLG"),
    (NAMED, "KALADBOLG", None, "A", 5, "KALADBOLG +5"),
    (NAMED, "KALADBOLG", "TOVOX", "A", 0, "KALADBOLG"),
    (NAMED, "KALADBOLG", "TOVOX", "A", 5, "KALADBOLG +5"),
    (NAMED, "KALADBOLG", "TOVOX", "B", 0, "KALADBOLG"),
    (PARTISAN, "PARTISAN", "TOVOX", "A", 0, "TOVOX PARTISAN"),
    (PARTISAN, "PARTISAN", "ABCDEFGH", "A", 5, "ABCDEFGH PARTISAN +5"),
    (PARTISAN, "PARTISAN", None, "A", 0, "PARTISAN"),
    (PARTISAN, "PARTISAN", None, "A", 255, "PARTISAN +255"),
    (PARTISAN, "PARTISAN", "TOVOX", "B", 0, "TOVOX"),  # as before
    (PARTISAN, "PARTISAN", "TOVOX", "B", 3, "TOVOX +3"),
    (None, "????", "TOVOX", "A", 0, "TOVOX ????"),
])
def test_s_rank_names(dols, text_id, text, letters, marker, grind, expected):
    assert shown(dols[1], text_id, text, letters, marker, grind) == expected


def test_only_the_types_own_names_keep_the_typed_name(dols):
    for text_id in sorted(srank.PLAIN_TEXT_IDS):
        assert shown(dols[1], text_id, "SABER", "TOVOX") == "TOVOX SABER", text_id
    for text_id in (1, 356, 382, 454, 460, 854):
        assert shown(dols[1], text_id, "SABER", "TOVOX") == "SABER", text_id


def test_a_regular_weapon_does_not_reach_the_new_code(dols):
    e = Emu()
    e.load_dol(Dol.parse(dols[1]))
    e.load(ITEM, bytes.fromhex("005d00130000032801410432") + bytes(4))
    e.trap(GET_ROW, lambda em: em.set_reg(3, ROW))
    e.trap(GET_TEXT, lambda em: em.set_reg(3, TEXT))
    e.call(NAME_FUNC, ITEM, OUT, stop=(START, END))
    assert e.pc == END


def test_the_patches_are_the_source(dols):
    patches = release.load_changes("1.3.2c8").dol_patches
    code = assemble((ROOT / "asm" / "s_rank_names.s").read_text(encoding="utf-8"), START, {"FMT": FORMATS})
    assert len(code) <= END - START
    code += NOP * ((END - START - len(code)) // 4)
    assert {p.address: p.new for p in patches} == {START + i: int.from_bytes(code[i:i + 4], "big") for i in range(0, len(code), 4)}
    base = Dol.parse(dols[0])
    assert all(base.read_word(p.address) == p.old for p in patches)
