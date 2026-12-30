"""The S-Rank balance patch (ragol/balance.py, release 1.3.3c8)."""
import copy

import pytest

from ragol import balance, release, srank

LINE = {"requirement": ["ATP", 500], "atp": [10, 20], "ata": 60, "grind": 200, "stat": ["LCK", 15], "tech": 1, "targets": 2}


def _row(i, **kw):
    return {"ID": i, "ATPMin": 1, "ATPMax": 2, "ATA": 3, "MaxGrind": 4, "MST": 5, "ATPRequired": 6, "ATARequired": 7, "MSTRequired": 8,
            "StatBoostEntryIndex": 9, "TechBoostEntryIndex": 0, "Special": 12, "Photon": 17, "Skin": 77, **kw}


def _pmt():
    """A CANE type (0x79) that hits 1 target, an ordinary weapon, and the regular canes' range entry with 2 targets."""
    items = {f"0079{s:02X}": _row(1) for s in range(17)} | {"000A05": _row(0)}
    items["007903"]["ID"] = 2
    ranges = [{"UnknownA3": i, "UnknownA5": 1} for i in range(176)]
    ranges[0x0A]["UnknownA5"] = 2
    table = [{"Data1_1": 0x79, "Data1_2": 3, "UnknownA1": 0, "WeaponRangeIndex": 2}, {"Data1_1": 0x1D, "Data1_2": 0xFF, "UnknownA1": 0, "WeaponRangeIndex": 1}]
    return {"Items": items, "WeaponRanges": ranges, "RangedSpecials": table, "StatBoosts": [{"Amount1": 0, "Amount2": 0, "Stat1": 0, "Stat2": 0}],
            "TechBoosts": [{}, {}], "PhotonColors": [{}] * 24}


NAMES = ["CLUB", "CANE", "KALI'S FURY"]


def _balance(pmt, **kw):
    b = {"types": {"CANE": {**LINE, "range_like": 0x0A}}, "changed": 17, **kw}
    return balance.parse_balance({"base_rows_sha256": balance.rows_sha256(pmt), **b})


def test_a_type_line_goes_to_all_17_codes_and_nothing_else():
    pmt = _pmt()
    before = copy.deepcopy(pmt)
    new, problems = balance.apply_balance(pmt, NAMES, _balance(pmt))
    assert problems == [] and pmt == before  # the input is not changed
    for sub in range(17):
        assert new["Items"][f"0079{sub:02X}"] == {**before["Items"][f"0079{sub:02X}"], "ATPRequired": 500, "ATARequired": 0, "MSTRequired": 0,
                                                 "ATPMin": 10, "ATPMax": 20, "ATA": 60, "MaxGrind": 200, "StatBoostEntryIndex": 1, "TechBoostEntryIndex": 1}
    assert new["Items"]["000A05"] == before["Items"]["000A05"]
    assert new["StatBoosts"][1] == {"Amount1": 15, "Amount2": 0, "Stat1": 7, "Stat2": 0}  # added once, used by every row
    assert len(new["StatBoosts"]) == 2 and new["WeaponRanges"][0x79] == before["WeaponRanges"][0x0A]
    assert [i for i, (a, b) in enumerate(zip(before["WeaponRanges"], new["WeaponRanges"])) if a != b] == [0x79]


def test_single_weapons_photons_and_ranged_specials_on_top():
    pmt = _pmt()
    b = _balance(pmt, weapons={"007903": {"name": "KALI'S FURY", "atp": [125, 200], "grind": 190, "stat": None, "tech": 0, "special": 33}},
                 photons={"13": [["007903", "KALI'S FURY", 17]]},
                 ranged_specials={"remove": [["007903", "KALI'S FURY", 2]], "add": [{"code": "007902", "name": "CANE", "range": 5}]})
    new, problems = balance.apply_balance(pmt, NAMES, b)
    row = new["Items"]["007903"]
    assert problems == [] and (row["ATPMin"], row["ATPMax"], row["MaxGrind"], row["StatBoostEntryIndex"], row["Special"], row["Photon"]) == (125, 200, 190, 0, 33, 13)
    assert new["RangedSpecials"] == [pmt["RangedSpecials"][1], {"Data1_1": 0x79, "Data1_2": 2, "UnknownA1": 0, "WeaponRangeIndex": 5}]


@pytest.mark.parametrize("change", [
    {"photons": {"13": [["007903", "KALI'S FURY", 6]]}},  # another old color
    {"photons": {"24": [["007903", "KALI'S FURY", 17]]}},  # no such color
    {"weapons": {"007903": {"name": "CANE", "grind": 1}}},  # another name
    {"ranged_specials": {"remove": [["007903", "KALI'S FURY", 3]]}},  # another range
    {"ranged_specials": {"add": [{"code": "007903", "name": "KALI'S FURY", "range": 3}]}},  # has one already
    {"changed": 16},
    {"types": {"CANE": LINE}},  # the type hits 1 target, not 2
])
def test_what_does_not_fit_the_base_changes_nothing(change):
    pmt = _pmt()
    new, problems = balance.apply_balance(pmt, NAMES, _balance(pmt, **change))
    assert problems and new == pmt


def test_another_base_is_refused():
    pmt = _pmt()
    b = _balance(pmt)
    pmt["Items"]["007900"]["ATA"] = 99
    new, problems = balance.apply_balance(pmt, NAMES, b)
    assert len(problems) == 1 and new == pmt


@pytest.mark.parametrize("raw", [
    {"types": {"KANE": LINE}}, {"types": {"CANE": {**LINE, "grind": 256}}}, {"types": {"CANE": {**LINE, "stat": ["STR", 1]}}},
    {"types": {"CANE": {k: v for k, v in LINE.items() if k != "ata"}}}, {"types": {}, "weapons": {"000A05": {"name": "CLUB"}}},
    {"types": {}, "weapons": {"007903": {"name": "KALI'S FURY", "ATA": 1}}}, {"types": {}, "photons": {"1": [["007903", "A", 1]], "2": [["007903", "A", 1]]}},
    {"types": {}, "ranged_specials": {"add": [{"code": "007903", "name": "A", "range": 6}]}},
])
def test_a_bad_section_is_refused(raw):
    with pytest.raises(ValueError):
        balance.parse_balance(raw)


# ---------------------------------------------------------------------------------------------------------------- texts

def _texts():
    return {lang: {"collections": [["CLUB", "CANE", "BAG"], ["a", "b", "shared"]]} for lang in release.LANGUAGES}


def test_an_own_text_entry_copies_the_names_and_the_star():
    pmt = {"Items": {"000A05": {"ID": 2}, "007903": {"ID": 2}, "007904": {"ID": 1}}, "StarValues": [1, 2, 9, 0], "StarValueBaseIndex": 0}
    entry = release.TextEntry("007903", "BAG", 3, ("A bag.", "Two lines."))
    new, texts, problems = release.apply_text_entries(pmt, _texts(), [entry], (4, 8))
    assert problems == [] and new["Items"]["007903"]["ID"] == 3 and new["Items"]["000A05"]["ID"] == 2 and new["StarValues"] == [1, 2, 9, 9, 0, 0, 0, 0]
    assert texts["TextEnglish"]["collections"] == [["CLUB", "CANE", "BAG", "BAG"], ["a", "b", "shared", "A bag.\nTwo lines."]]
    assert texts["TextGerman"]["collections"][1] == ["a", "b", "shared", "shared"]
    alone = release.TextEntry("007904", "CANE", 3, ("x",))
    assert release.apply_text_entries(pmt, _texts(), [alone], (4, 8))[2]  # its text is already its own
    assert release.apply_text_entries(pmt, _texts(), [entry], (5, 8))[2]  # another star table
    assert release.apply_text_entries(pmt, _texts(), [release.TextEntry("007903", "BAG", 4, ("x",))], (4, 8))[2]  # a gap


def test_a_text_change_checks_the_old_text_and_refuses_a_shared_one():
    pmt = {"Items": {"000A05": {"ID": 2}, "007903": {"ID": 2}, "007904": {"ID": 1}}}
    new, problems = release.apply_texts(pmt, _texts(), [release.TextChange("007904", "CANE", (("TextEnglish", "b", "new"),))])
    assert problems == [] and new["TextEnglish"]["collections"][1] == ["a", "new", "shared"] and new["TextFrench"] == _texts()["TextFrench"]
    assert release.apply_texts(pmt, _texts(), [release.TextChange("007904", "CANE", (("TextEnglish", "c", "new"),))])[1]
    assert release.apply_texts(pmt, _texts(), [release.TextChange("007903", "BAG", (("TextEnglish", "shared", "new"),))])[1]


# ---------------------------------------------------------------------------------------------------------------- the release

def test_the_1_3_3c8_change_list():
    ch = release.load_changes("1.3.3c8")
    assert ch.base == "1.3.2c8" and not (ch.renames or ch.dol_words or ch.code or ch.s_ranks or ch.boxes or ch.classes or ch.s_rank_rule or ch.stats)
    b = ch.s_rank_balance
    assert len(b["types"]) == 20 and set(srank.S_RANK_TYPES.values()) - set(b["types"]) == {
        "BAZOOKA", "HAMMER", "MOON", "PSYCHOGUN", "PUNCH", "WINDMILL", "HARISEN", "J-CUTTER", "CARDS", "AXE"}  # no usable S-Rank
    assert {t: line["mst"] for t, line in b["types"].items() if "mst" in line} == {"CANE": 50, "ROD": 50, "WAND": 50}
    assert sum(1 for w in b["weapons"].values() if w.get("stat") == ["LCK", 15]) == 12  # one per class
    assert sum(len(w) for w in b["photons"].values()) == 59
    # tovox, 2026-12-23 (screenshots of the editor's Ranged Special tab): the five rows 1.3.0c8 copied from the regular weapons go
    assert b["ranged_specials"]["remove"] == [["007503", "RUBY BULLET", 2], ["007B0B", "THE SIGH OF A GOD", 3], ["007C0F", "CADUCEUS", 5],
                                              ["008702", "OROTIAGITO", 0], ["00A510", "ASUKA", 2]]
    assert b["ranged_specials"]["add"] == [{"code": "00A602", "name": "GUILTY LIGHT", "range": 2}]
    assert b["weapons"]["007503"]["grind"] * 2 + b["types"]["GUN"]["atp"][1] == 400  # RUBY BULLET, tovox 2026-12-23
    assert [e.text_id for e in ch.text_entries] == [855, 856, 857] and [(p.address, p.new) for p in ch.dol_patches] == [(0x8011C91C, 0x2C03035A)]
    assert {x.name: len(x.texts) for x in ch.texts} == {"Wizard/Technique": 5, "Devil/Technique": 5, "God/Technique": 5, "MAGICAL PIECE": 1, "THE SIGH OF A GOD": 1}


@pytest.mark.parametrize("native", [False, True], ids=["Wide", "Native"])
def test_the_1_3_3c8_plan_on_the_1_3_2c8_images(cfg, native, tmp_path):
    from fractions import Fraction

    from ragol.dol import Dol
    from ragol.gamedata import SECTION_IDS
    from ragol.iso import GcIso
    from ragol.newserv import Newserv
    from ragol.rareset import SECTION_NAMES
    try:
        path = release.base_image(cfg, "1.3.2c8", native)
    except release.ReleaseError as e:
        pytest.skip(str(e))
    dec, iso = release._Decoder(Newserv(cfg.newserv), tmp_path), GcIso(path)
    ch = release.load_changes("1.3.3c8")
    p = release.plan(ch, iso, dec)
    texts = {f"{lang}.{ext}" for lang in release.LANGUAGES for ext in ("pr2", "pr3")}
    assert set(p.files) == {"ItemPMT.prs", "itemrt.gsl", "PsoV3.dol"} | texts
    assert dec.pmt(p.files["ItemPMT.prs"], "back") == p.pmt
    old = dec.pmt(iso.read("ItemPMT.prs"), "old")
    tables = {k for k in old if old[k] != p.pmt[k]}
    assert tables <= {"Items", "StatBoosts", "WeaponRanges", "StarValues", "RangedSpecials"} and p.pmt["StatBoosts"][:56] == old["StatBoosts"]
    changed = {c for c in old["Items"] if old["Items"][c] != p.pmt["Items"][c]}
    assert all(srank.is_s_rank(c) for c in changed)  # no normal weapon, armor, unit, mag or tool
    flags = lambda pmt: {c: r["UsabilityFlags"] for c, r in pmt["Items"].items() if srank.is_s_rank(c)}  # noqa: E731
    assert flags(old) == flags(p.pmt) and old["UnwrapTables"] == p.pmt["UnwrapTables"] and old["PhotonColors"] == p.pmt["PhotonColors"]
    assert p.pmt["StarValues"][:707] == old["StarValues"][:707] and len(p.pmt["StarValues"]) == 712
    rows = lambda pmt: [(f"{r['Data1_1']:02X}{r['Data1_2']:02X}", r["WeaponRangeIndex"], r["UnknownA1"]) for r in pmt["RangedSpecials"]]  # noqa: E731
    gone = [("7503", 2, 0), ("7B0B", 3, 0), ("7C0F", 5, 0), ("8702", 0, 0), ("A510", 2, 0)]
    assert set(gone) <= set(rows(old)) and rows(p.pmt) == [r for r in rows(old) if r not in gone] + [("A602", 2, 0)]
    # the drop table: only the listed rates differ
    a, b = release.rates_and_codes(dec.rare(iso.read("itemrt.gsl"), "a")), release.rates_and_codes(dec.rare(p.files["itemrt.gsl"], "b"))
    diff = {(ep, d, s, k) for ep in a for d in a[ep] for s in a[ep][d] for k in a[ep][d][s] if a[ep][d][s][k] != b[ep][d][s][k]}
    want = {(f"Episode{c.episode}", c.difficulty, SECTION_NAMES[SECTION_IDS.index(s)], c.enemy) for c in ch.drops for s in c.section_ids}
    assert diff == want
    for c in ch.drops:
        for s in c.section_ids:
            assert b[f"Episode{c.episode}"][c.difficulty][SECTION_NAMES[SECTION_IDS.index(s)]][c.enemy] == [(Fraction(c.new_rate), c.item)]
    before, after = Dol.parse(iso.read("PsoV3.dol")), Dol.parse(p.dol)
    after.write(0x8011C91C, before.read(0x8011C91C, 4))
    assert after.to_bytes() == iso.read("PsoV3.dol")
