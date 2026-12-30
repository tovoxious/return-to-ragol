"""Release 1.2.1c5 (our work notes, and the dated note of 1.2.1c5 in
our work notes): the 15 patch words that set the tech level of the technique series
weapons, and how they are checked and applied."""
import dataclasses

import pytest

from ragol import techlevels
from ragol.dol import Dol
from ragol.iso import GcIso
from ragol.techlevels import (TechLevel, TechLevelError, addi_word, as_patches, dest_register, li_word, load_levels, new_word, new_words,
                              next_call, patch_dol, source_register, verify)

BASE = 0x80120000
FACTORY = 0x80235638
NOP = 0x60000000
RANGE_AT = BASE + 0x40  # where the stand-in executable holds the roll range word of a "random_range" row

# (weapon, tech, shown level, address) in the order of data/tech_levels.json, and the word each row becomes (li rD,level-1; TWIN BLAZE,
# whose level is rolled between 7 and 10, becomes addi r5,r3,6 plus the roll range word below)
TABLE = [
    ("SOUL BANISH", "Megid", 25, 0x8012D31C, 0x38C00018),
    ("ELYSION", "Foie", 12, 0x80127ABC, 0x38C0000B),
    ("TECHNICAL CROZIER", "Barta", 20, 0x8012F528, 0x38C00013),
    ("CADUCEUS", "Foie", 25, 0x80122BB8, 0x38C00018),
    ("MAGICAL PIECE", "Zonde", 25, 0x80127778, 0x38C00018),
    ("S-RED'S BLADE", "Deband", 6, 0x8012EADC, 0x38A00005),
    ("S-RED'S BLADE", "Shifta", 6, 0x8012EAF0, 0x38A00005),
    ("KAMUI", "Jellen", 7, 0x80127928, 0x38C00006),
    ("KAMUI", "Zalure", 7, 0x80127940, 0x38C00006),
    ("HILDEBEAR'S CANE", "Foie", 15, 0x801219CC, 0x38C0000E),
    ("HILDEBLUE'S CANE", "Gibarta", 20, 0x80122648, 0x38C00013),
    ("TWIN BLAZE", "Gifoie", 7, 0x80125C38, 0x38A30006),
    ("DRAGON'S CLAW", "Foie", 20, 0x80125208, 0x38C00013),
    ("EVIL CURST", "Megid", 25, 0x80124338, 0x38C00018),
]
# TWIN BLAZE's second word: `li r4,10` (the roll runs over 0 to 9) becomes `li r4,4` (0 to 3, plus 6 at the cast: shown 7 to 10)
TWIN_BLAZE_RANGE = (0x80125E08, 0x3880000A, 0x38800004)


def bl(pc: int, target: int) -> int:
    return 0x48000001 | ((target - pc) & 0x03FFFFFC)


def row(**kw) -> TechLevel:
    base = dict(weapon="TEST", tech="Megid", level=25, kind="literal", address=BASE, register=6, original=0x38C00000, factory=FACTORY)
    base.update(kw)
    return TechLevel(**base)


def range_row(**kw) -> TechLevel:
    """TWIN BLAZE's shape: `mr r5,r3` after the getter, and a `li r4,10` whose next call is the range setter."""
    base = dict(weapon="TEST", tech="Gifoie", level=7, kind="random_range", address=BASE, register=5, original=0x7C651B78, factory=FACTORY,
                max_level=10, range_address=RANGE_AT, range_original=0x3880000A)
    base.update(kw)
    return TechLevel(**base)


def make_dol(r: TechLevel, call: int | None = FACTORY, range_call: int | None = techlevels.RANGE_SETTER) -> bytes:
    """A DOL with one text section at BASE holding the row's word, a nop and a `bl` to the factory (the shape of a real site), and for
    a row with a roll range word a second section with that word followed by a `bl` to `range_call`."""
    words = [r.original, NOP, bl(r.address + 8, call) if call is not None else NOP, NOP]
    dol = Dol.parse(bytes(0x100))
    dol.add_text_section(r.address, b"".join(w.to_bytes(4, "big") for w in words))
    if r.range_address is not None:
        rwords = [r.range_original, bl(r.range_address + 4, range_call) if range_call is not None else NOP, NOP]
        dol.add_text_section(r.range_address, b"".join(w.to_bytes(4, "big") for w in rwords))
    return dol.to_bytes()


def test_li_word():
    assert li_word(6, 24) == 0x38C00018
    assert li_word(5, 5) == 0x38A00005


def test_addi_word_matches_the_words_in_ralfs_codes():
    """Ralf's Action Replay codes (docs/research/game-program.md) write `addi r6,r3,18` and `addi r5,r3,18` at two of our sites: the same
    instruction we use for TWIN BLAZE's lowest level."""
    assert addi_word(6, 3, 18) == 0x38C30012
    assert addi_word(5, 3, 18) == 0x38A30012
    assert addi_word(5, 3, 6) == 0x38A30006
    with pytest.raises(ValueError):
        addi_word(5, 3, 0x8000)


def test_source_register():
    assert source_register(0x7C651B78) == 3  # mr r5,r3
    assert source_register(0x7C661B78) == 3  # mr r6,r3
    assert source_register(0x7C852378) == 4  # mr r5,r4
    with pytest.raises(ValueError):
        source_register(0x38C00003)  # li r6,3: not an mr


def test_dest_register():
    assert dest_register(0x38C00000) == 6  # li r6,0
    assert dest_register(0x38A00002) == 5  # li r5,2
    assert dest_register(0x38C60002) == 6  # addi r6,r6,2
    assert dest_register(0x7C661B78) == 6  # mr r6,r3
    assert dest_register(0x7C651B78) == 5  # mr r5,r3
    with pytest.raises(ValueError):
        dest_register(0x4E800020)  # blr


def test_next_call_decodes_a_bl():
    dol = Dol.parse(make_dol(row()))
    assert next_call(dol, BASE) == (BASE + 8, FACTORY)


def test_next_call_ignores_a_plain_branch_and_a_bl_that_is_too_far():
    plain = Dol.parse(bytes(0x100))
    plain.add_text_section(BASE, (0x48000008).to_bytes(4, "big") * 2 + NOP.to_bytes(4, "big") * 2)  # `b`, no link
    with pytest.raises(ValueError):
        next_call(plain, BASE)
    far = Dol.parse(bytes(0x100))
    words = [NOP] * 5 + [bl(BASE + 20, FACTORY)]
    far.add_text_section(BASE, b"".join(w.to_bytes(4, "big") for w in words))
    with pytest.raises(ValueError):
        next_call(far, BASE, limit=3)
    assert next_call(far, BASE, limit=8) == (BASE + 20, FACTORY)


def test_the_table_is_tovoxs():
    rows = load_levels()
    assert [(r.weapon, r.tech, r.level, r.address) for r in rows] == [(w, t, lv, a) for w, t, lv, a, _ in TABLE]
    assert [new_words(r)[0][1] for r in rows] == [w for *_, w in TABLE]
    words = [a for r in rows for a, _ in new_words(r)]
    assert len(rows) == 14 and len(words) == 15 and len(set(words)) == 15
    assert {r.kind for r in rows} == {"literal", "random", "random_range"}
    assert [r.weapon for r in rows if r.kind == "random"] == ["HILDEBEAR'S CANE", "HILDEBLUE'S CANE", "DRAGON'S CLAW", "EVIL CURST"]
    assert [r.weapon for r in rows if r.kind == "random_range"] == ["TWIN BLAZE"]


def test_twin_blaze_rolls_between_7_and_10():
    (twin,) = [r for r in load_levels() if r.kind == "random_range"]
    assert (twin.level, twin.max_level) == (7, 10)
    address, original, new = TWIN_BLAZE_RANGE
    assert (twin.range_address, twin.range_original) == (address, original)
    assert new_words(twin) == [(0x80125C38, 0x38A30006), (address, new)]


def test_new_words_literal_and_random_rows_have_one_word():
    r = row()
    assert new_words(r) == [(BASE, 0x38C00018)] == [(BASE, new_word(r))]
    r = row(kind="random", original=0x7C661B78)
    assert new_words(r) == [(BASE, 0x38C00018)]


def test_new_words_of_a_random_range_row():
    r = range_row()
    # the roll gives 0 to 3 (range 4), the cast adds 6: stored 6 to 9, shown 7 to 10
    assert new_words(r) == [(BASE, 0x38A30006), (RANGE_AT, 0x38800004)]
    assert new_words(range_row(level=1, max_level=1)) == [(BASE, 0x38A30000), (RANGE_AT, 0x38800001)]
    assert new_words(range_row(level=10, max_level=30)) == [(BASE, 0x38A30009), (RANGE_AT, 0x38800015)]


def test_as_patches_lists_every_word_with_its_original():
    patches = as_patches([range_row(), row(address=BASE + 0x80)])
    assert [(p.address, p.original, p.new) for p in patches] == [
        (BASE, 0x7C651B78, 0x38A30006), (RANGE_AT, 0x3880000A, 0x38800004), (BASE + 0x80, 0x38C00000, 0x38C00018)]
    assert all(p.group == techlevels.GROUP for p in patches)


def test_verify_ok_on_a_matching_executable():
    r = row()
    assert verify(Dol.parse(make_dol(r)), [r]) == []


def test_verify_ok_on_a_random_range_row():
    r = range_row()
    assert verify(Dol.parse(make_dol(r)), [r]) == []


@pytest.mark.parametrize("change, range_call, text", [
    (dict(range_original=0x3880000B), techlevels.RANGE_SETTER, "range word"),  # the executable holds another range word
    (dict(range_original=0x38A0000A), techlevels.RANGE_SETTER, "range register"),  # `li r5,10`: the range lives in r4
    (dict(), 0x80121CB4, "range"),  # the call after the range word is not the range setter
    (dict(), None, "no call"),  # no bl after the range word at all
    (dict(max_level=6), techlevels.RANGE_SETTER, "max_level"),  # highest below the lowest
    (dict(max_level=31), techlevels.RANGE_SETTER, "max_level"),
    (dict(max_level=None), techlevels.RANGE_SETTER, "max_level"),
    (dict(range_address=None, range_original=None), techlevels.RANGE_SETTER, "range word"),  # a random_range row needs its range word
    (dict(range_address=BASE), techlevels.RANGE_SETTER, "twice"),  # the two words of one row are the same address
    (dict(original=0x7C852378), techlevels.RANGE_SETTER, "source"),  # `mr r5,r4`: the level must come from the getter result in r3
    (dict(range_address=0x80300000), techlevels.RANGE_SETTER, "executable"),  # the range word is outside every section
])
def test_verify_reports_each_problem_of_a_random_range_row(change, range_call, text):
    r = range_row()
    dol = Dol.parse(make_dol(r, range_call=range_call))
    problems = verify(dol, [dataclasses.replace(r, **change)])
    assert problems and all(p.startswith("TEST Gifoie: ") for p in problems) and any(text in p for p in problems), problems


@pytest.mark.parametrize("change", [dict(max_level=10), dict(range_address=RANGE_AT, range_original=0x3880000A)])
def test_verify_refuses_range_fields_on_a_row_that_is_not_a_random_range(change):
    r = row()
    problems = verify(Dol.parse(make_dol(r)), [dataclasses.replace(r, **change)])
    assert len(problems) == 1 and "random_range" in problems[0], problems


def test_verify_reports_a_range_word_that_another_row_uses():
    r = range_row()
    other = row(address=RANGE_AT, original=r.range_original, register=4, tech="Foie")
    problems = verify(Dol.parse(make_dol(r)), [r, other])
    assert any("twice" in p for p in problems), problems


@pytest.mark.parametrize("change, call, text", [
    (dict(original=0x38C00001), FACTORY, "word"),  # the executable holds another word than the table says
    (dict(register=5), FACTORY, "register"),  # the word writes r6, the row says r5
    (dict(factory=0x802355E0), FACTORY, "factory"),  # the next call goes somewhere else
    (dict(), None, "no call"),  # no bl after the site at all
    (dict(level=0), FACTORY, "level"),
    (dict(level=31), FACTORY, "level"),
    (dict(kind="weird"), FACTORY, "kind"),
    (dict(address=0x80300000), FACTORY, "executable"),  # outside every section
])
def test_verify_reports_each_kind_of_problem(change, call, text):
    r = row()
    dol = Dol.parse(make_dol(r, call))
    problems = verify(dol, [dataclasses.replace(r, **change)])
    assert len(problems) == 1 and problems[0].startswith("TEST Megid: ") and text in problems[0], problems


def test_verify_reports_a_duplicate_address():
    r = row()
    problems = verify(Dol.parse(make_dol(r)), [r, dataclasses.replace(r, tech="Foie")])
    assert any("address" in p and "twice" in p for p in problems), problems


def test_patch_dol_changes_exactly_the_rows_word():
    r = row()
    before = make_dol(r)
    after = patch_dol(before, [r])
    assert len(after) == len(before)
    diff = [i for i in range(len(before)) if before[i] != after[i]]
    d = Dol.parse(after)
    assert d.read_word(BASE) == 0x38C00018 == new_word(r)
    assert all(Dol.parse(before).sections[0].offset <= i < Dol.parse(before).sections[0].offset + 4 for i in diff)
    assert Dol.parse(before).read_word(BASE) == 0x38C00000  # the input is not modified


def test_patch_dol_writes_both_words_of_a_random_range_row():
    r = range_row()
    before = make_dol(r)
    after = Dol.parse(patch_dol(before, [r]))
    assert (after.read_word(BASE), after.read_word(RANGE_AT)) == (0x38A30006, 0x38800004)
    assert after.read_word(BASE + 8) == Dol.parse(before).read_word(BASE + 8)  # the call after the site is not touched
    assert after.read_word(RANGE_AT + 4) == Dol.parse(before).read_word(RANGE_AT + 4)  # nor the call after the range word


def test_patching_twice_fails_and_changes_nothing():
    r = row()
    once = patch_dol(make_dol(r), [r])
    with pytest.raises(TechLevelError, match="TEST Megid"):
        patch_dol(once, [r])


def test_patch_dol_refuses_a_bad_row_before_writing_anything():
    r = row()
    with pytest.raises(TechLevelError, match="level"):
        patch_dol(make_dol(r), [dataclasses.replace(r, level=31)])


# --- the real executables: the newest release image (since 2026-11-23 releases are built from it; the unpatched v1.1.4c2 executable
# these tests used to patch is reference only now, in reference copies) ---

def _release_dol(cfg, native: bool) -> bytes:
    from ragol.config import RELEASE_LATEST, image_path

    path = image_path(cfg, RELEASE_LATEST, native)
    if not path.exists():
        pytest.skip(f"release image missing: {path}")
    return GcIso(path).read("PsoV3.dol")


@pytest.fixture(scope="module")
def wide_dol(cfg):
    return _release_dol(cfg, native=False)


@pytest.fixture(scope="module")
def native_dol_bytes(cfg):
    return _release_dol(cfg, native=True)


def _all_words(rows):
    return [(a, w) for r in rows for a, w in new_words(r)]


def test_both_release_executables_hold_the_15_words(wide_dol, native_dol_bytes):
    words = _all_words(load_levels())
    assert len(words) == 15
    for name, data in (("wide", wide_dol), ("native", native_dol_bytes)):
        dol = Dol.parse(data)
        assert [(a, dol.read_word(a)) for a, _ in words] == words, name


# --- Ralf's Action Replay codes write three of the 15 words as well (found 2026-11-15) ---

RALF = {0x80122648: "HILDEBLUE'S CANE", 0x80125C38: "TWIN BLAZE", 0x8012F528: "TECHNICAL CROZIER"}  # memmap.AR_PATCHES


def test_the_three_words_ralfs_codes_write_are_in_the_table():
    """"Improved Hildeblue's Cane / Twin Blaze / Technical Crozier Special [Ralf]" (tovox's Dolphin cheats) rewrite these words, so
    memmap reserves them for hooks. The release replaces them on the disc on purpose."""
    from ragol import memmap

    by_address = {r.address: r for r in load_levels()}
    for address, weapon in RALF.items():
        assert address in memmap.AR_PATCHES and by_address[address].weapon == weapon


def test_patch_dol_may_replace_a_word_an_action_replay_code_writes():
    r = row(address=0x8012F528, original=0x38C00003)
    assert Dol.parse(patch_dol(make_dol(r), [r])).read_word(0x8012F528) == 0x38C00018


def test_patch_dol_still_refuses_the_word_in_front_of_a_hook():
    from ragol import memmap

    address = 0x8012FB28 - 4  # the word before Ralf's Twin Psychogun hook, reserved but not a word the codes write
    assert address in memmap.FORBIDDEN_HOOKS and address not in memmap.AR_PATCHES
    r = row(address=address)
    with pytest.raises(TechLevelError, match="reserved"):
        patch_dol(make_dol(r), [r])


# --- test drops of the 1.2.1c5 test image (the same as the 1.2.0c5 one) ---

import copy  # noqa: E402

from ragol.drops import TEST_RATES  # noqa: E402
from ragol.techlevels import apply_test_drops, check_test_drop_names, load_test_drops  # noqa: E402

DROPS = {
    "Box-Forest1": [("001101", "SOUL BANISH"), ("001100", "SOUL EATER"), ("005400", "HILDEBLUE'S CANE")],
    "Box-Cave1": [("005E00", "TWIN BLAZE"), ("006200", "S-RED'S BLADE")],
    "Box-Forest2": [("002C00", "ELYSION"), ("002500", "TECHNICAL CROZIER"), ("002200", "CADUCEUS")],
    "Box-Cave2": [("002400", "MAGICAL PIECE"), ("005A00", "KAMUI"), ("005300", "HILDEBEAR'S CANE")],
    "Box-Cave3": [("006000", "DRAGON'S CLAW"), ("005100", "EVIL CURST")],
    "Box-Mine1": [("031103", "Rico's Blessing"), ("031104", "Elly's Grace"), ("031105", "Soul of Heathcliff")],
}
SECTIONS = ["Viridia", "Greennill", "Skyly", "Bluefull", "Purplenum", "Pinkal", "Redria", "Oran", "Yellowboze", "Whitill"]
ALL_AREAS = ["Box-Forest1", "Box-Forest2", "Box-Cave1", "Box-Cave2", "Box-Cave3", "Box-Mine1", "Box-Mine2", "Box-Ruins1", "Box-Ruins2",
             "Box-Ruins3"]


def make_rare():
    """A small stand-in for newserv's decoded rare table: every mode, episode, difficulty and section ID, three slots per box area."""
    def section(tag):
        tbl = {area: [[f"{k + 1}/512", 0x030000 + 16 * i + k, f"{tag} {area} {k}"] for k in range(3)] for i, area in enumerate(ALL_AREAS)}
        tbl["BOOMA"] = [["1/64", 0x030000, f"{tag} booma"]]
        return tbl
    return {mode: {ep: {diff: {sid: section(f"{mode} {ep} {diff} {sid}") for sid in SECTIONS}
                    for diff in ("Normal", "Hard", "VeryHard", "Ultimate")}
                   for ep in ("Episode1", "Episode2")}
            for mode in ("Normal", "Battle", "Solo", "Challenge")}


def test_test_drops_table_is_tovoxs():
    drops = load_test_drops()
    assert {area: [tuple(e) for e in entries] for area, entries in drops.items()} == DROPS
    assert sum(len(v) for v in drops.values()) == 16  # 13 weapons and the three item packs


def test_apply_test_drops_changes_only_the_listed_slots():
    rare = make_rare()
    before = copy.deepcopy(rare)
    out = apply_test_drops(rare, DROPS)
    assert rare == before  # the input is not modified
    changed = 0
    for mode in before:
        for ep in before[mode]:
            for diff in before[mode][ep]:
                for sid in SECTIONS:
                    for key, slots in before[mode][ep][diff][sid].items():
                        new = out[mode][ep][diff][sid][key]
                        if (mode, ep, diff) == ("Normal", "Episode1", "Normal") and key in DROPS:
                            assert len(new) == len(slots)
                            for k, entry in enumerate(new):
                                if k < len(DROPS[key]):
                                    code, name = DROPS[key][k]
                                    assert entry == [TEST_RATES[k], int(code, 16), name], (sid, key, k)
                                    changed += 1
                                else:
                                    assert entry == slots[k], (sid, key, k)  # Cave 1 and Cave 3 keep their third slot
                        else:
                            assert new == slots, (mode, ep, diff, sid, key)
    assert changed == 10 * 16


def stand_in_world():
    names = [f"item {i}" for i in range(900)]
    items = {}
    for i, (area_entries) in enumerate(DROPS.values()):
        for j, (code, name) in enumerate(area_entries):
            items[code] = {"ID": 10 + 3 * i + j}
            names[10 + 3 * i + j] = name
    return {"Items": items}, {"collections": [names, [], []]}


def test_check_test_drop_names_ok_and_wrong():
    pmt, text = stand_in_world()
    assert check_test_drop_names(pmt, text, DROPS) == []
    text["collections"][0][pmt["Items"]["001101"]["ID"]] = "SOMETHING ELSE"
    problems = check_test_drop_names(pmt, text, DROPS)
    assert len(problems) == 1 and "001101" in problems[0] and "SOUL BANISH" in problems[0] and "SOMETHING ELSE" in problems[0]


def test_check_test_drop_names_reports_an_unknown_code():
    pmt, text = stand_in_world()
    del pmt["Items"]["006200"]
    problems = check_test_drop_names(pmt, text, DROPS)
    assert len(problems) == 1 and "006200" in problems[0] and "no item" in problems[0]


@pytest.fixture(scope="module")
def real_pmt_and_text(cfg, ns, tmp_path_factory):
    """The item table and English text of the newest release image (the base test builds start from)."""
    from ragol.config import RELEASE_LATEST, image_path
    from ragol.newserv import loads

    path = image_path(cfg, RELEASE_LATEST, native=False)
    if not path.exists():
        pytest.skip(f"release image missing: {path}")
    w = tmp_path_factory.mktemp("techlevels-inputs")
    iso = GcIso(path)
    (w / "TextEnglish.pr2").write_bytes(iso.read("TextEnglish.pr2"))
    (w / "TextEnglish.pr3").write_bytes(iso.read("TextEnglish.pr3"))
    (w / "ItemPMT.prs").write_bytes(iso.read("ItemPMT.prs"))
    ns.decode_text(w / "TextEnglish.pr2", w / "text.json")
    ns.decode_pmt(w / "ItemPMT.prs", w / "pmt.json")
    return loads((w / "pmt.json").read_text(encoding="utf-8")), loads((w / "text.json").read_text(encoding="utf-8"))


def test_test_drop_names_real(real_pmt_and_text):
    pmt, text = real_pmt_and_text
    assert check_test_drop_names(pmt, text, load_test_drops()) == []


def test_a_test_drops_file_may_be_the_mapping_alone(tmp_path):
    f = tmp_path / "drops.json"
    f.write_text('{"_note": "x", "Box-Cave1": [["005E00", "TWIN BLAZE"]]}', encoding="utf-8")
    assert load_test_drops(f) == {"Box-Cave1": [("005E00", "TWIN BLAZE")]}


def test_a_box_area_takes_at_most_three_test_items(tmp_path):
    f = tmp_path / "drops.json"
    f.write_text('{"test_drops": {"Box-Forest1": [["1", "A"], ["2", "B"], ["3", "C"], ["4", "D"]]}}', encoding="utf-8")
    with pytest.raises(ValueError, match="Box-Forest1 lists 4 items"):
        load_test_drops(f)


def test_an_unknown_box_area_is_refused():
    with pytest.raises(ValueError, match="Box-Forest9"):
        apply_test_drops(make_rare(), {"Box-Forest9": [("002200", "CADUCEUS")]})


# --- checklists R3 (release 1.2.0c5, a record) and R4 (release 1.2.1c5), our work notes ---


def _expected(r: TechLevel) -> str:
    """The value the register must hold at the call: the shown level minus 1, or for a rolled level the span of values."""
    return f"{r.level - 1} to {r.max_level - 1}" if r.kind == "random_range" else str(r.level - 1)


