"""S-Rank weapons of release 1.3.0c8 (ragol/srank.py; our work notes)."""
import pytest

from ragol import release, srank

BONUS = {"007503": (("ATA", 20),), "007803": (("ATA", 20),), "007A03": (("MST", 80),), "007C03": (("ATA", 20),),
         "007D04": (("ATA", 20),), "007F03": (("ATA", 15),)}
REACH = {"008702", "007C0F", "007B0B", "00A510", "007503"}
PLAIN = {"007B06": "007B05", "007F04": "007F0B", "00A50B": "00A504", "00A603": "00A601", "008204": "00820B", "00770D": "007701"}


def _raw(entries, **kw):
    raw = {"requirement": {t: ["ATP", 500] for t in srank.S_RANK_TYPES.values()}, "exceptions": {}, "untouched": [],
           "stars": {"base": 612, "new": 708}, "entries": entries}
    return {**raw, **kw}


def test_the_1_3_0c8_s_rank_entries():
    ch = release.load_changes("1.3.0c8").s_ranks
    makes = [e.make for e in ch.entries]
    assert (makes.count("new"), makes.count("keep"), makes.count("move"), makes.count("plain")) == (78, 13, 6, 6)
    assert len({e.code for e in ch.entries}) == 103
    with_text = sorted((e for e in ch.entries if e.text_id), key=lambda e: e.code)
    assert [e.text_id for e in with_text] == list(range(834, 855))  # code order
    assert {e.code: e.bonus for e in ch.entries if e.bonus} == BONUS
    assert {e.code for e in ch.entries if e.reach} == REACH
    assert {e.code: e.plain_from for e in ch.entries if e.make == "plain"} == PLAIN
    assert all(e.code[4:] in ("03", "04") for e in ch.entries if e.plus)
    assert set(ch.requirement) == set(srank.S_RANK_TYPES.values()) and ch.stars == (612, 708)
    assert all(1 <= len(e.description) <= 6 and max(map(len, e.description)) <= 20 for e in with_text)


def test_every_s_rank_type_has_its_original_classes():
    from ragol.gamedata import usable_by
    assert set(srank.ORIGINAL_TYPE_CLASSES) == set(srank.S_RANK_TYPES.values())
    assert all(usable_by(mask) for mask in srank.ORIGINAL_TYPE_CLASSES.values())
    assert usable_by(srank.ORIGINAL_TYPE_CLASSES["NEEDLE"]) == ["RAmar", "RAmarl", "RAcast", "RAcaseal"]  # GMK, 2026-12-06


def test_parse_refuses_a_plus_special_off_hp_and_tp_recovery():
    entry = {"code": "007105", "now": "SWORD", "make": "new", "original": "000207", "name": "DRAGON SLAYER", "plus": "Burning",
             "classes": "all"}
    with pytest.raises(ValueError):
        srank.parse_s_ranks(_raw([entry]))
    srank.parse_s_ranks(_raw([{**entry, "code": "007104"}]))  # the same on TP Recovery is fine


@pytest.mark.parametrize("bad", [
    {"make": "copy"}, {"classes": "HUnewm"}, {"plus": "Fire"}, {"code": "000207"}, {"text_id": 834},
])
def test_parse_refuses_unknown_values(bad):
    entry = {"code": "007104", "now": "SWORD", "make": "new", "original": "000207", "name": "DRAGON SLAYER", "classes": "all"}
    with pytest.raises(ValueError):
        srank.parse_s_ranks(_raw([{**entry, **bad}]))


def test_parse_refuses_a_duplicate_code_and_a_missing_type():
    entry = {"code": "007104", "now": "SWORD", "make": "new", "original": "000207", "name": "DRAGON SLAYER", "classes": "all"}
    with pytest.raises(ValueError):
        srank.parse_s_ranks(_raw([entry, entry]))
    with pytest.raises(ValueError):
        srank.parse_s_ranks(_raw([entry], requirement={"SABER": ["ATP", 400]}))


# ---- rows and requirements (apply_rows)

NAMES = [""] * 20
NAMES[10], NAMES[11], NAMES[12], NAMES[13], NAMES[14], NAMES[15], NAMES[16], NAMES[17] = (
    "SWORD", "DRAGON SLAYER", "RUBY BULLET", "ZANBA", "MAGICAL PIECE", "WAND", "GUN", "SABER")


def _row(**kw):
    base = {"ATA": 65, "ATARequired": 0, "ATPMax": 240, "ATPMin": 230, "ATPRequired": 495, "BehaviorFlags": 8, "Color": 1, "ID": 10,
            "MST": 0, "MSTRequired": 0, "MaxGrind": 80, "Photon": 17, "Projectile": 0, "SaleDivisor": 100.0, "Skin": 0, "Special": 0,
            "StatBoostEntryIndex": 0, "TeamPoints": 0, "TechBoostEntryIndex": 0, "Trail1X": 1, "Trail1Y": 2, "Trail2X": -1,
            "Trail2Y": -1, "Type": 0, "UnknownA1": 131071, "UnknownA4": 0, "UnknownA5": 0, "UsabilityFlags": 0, "WeaponKind": 1}
    return {**base, **kw}


ORIGINAL = _row(Type=159, Skin=159, Color=-1, Trail1X=3, Trail1Y=4, UnknownA1=7, ATPMin=500, ATPMax=600, ATA=40, MST=5, MaxGrind=9,
                ID=11, StatBoostEntryIndex=3, TechBoostEntryIndex=2, Special=9, Photon=2, WeaponKind=2, BehaviorFlags=0, Projectile=5,
                SaleDivisor=1.5, TeamPoints=4, UsabilityFlags=0x4F, ATPRequired=300)


def _changes(*entries, untouched=(), exceptions=None):
    req = {t: ("ATP", 500) for t in srank.S_RANK_TYPES.values()}
    req.update({"SABER": ("ATP", 400), "GUN": ("ATA", 150), "WAND": ("MST", 500)})
    return srank.SRankChanges(entries=tuple(entries), requirement=req, exceptions=exceptions or {}, untouched=tuple(untouched),
                              stars=(612, 708))


def _new(code="007104", now="SWORD", **kw):
    return srank.SRank(code=code, now=now, make="new", original="000207", name="DRAGON SLAYER", classes="all", **kw)


def test_new_row_takes_look_and_stats_from_the_original_and_keeps_the_s_rank_fields():
    pmt = {"Items": {"000207": ORIGINAL, "007104": _row()}}
    new, problems = srank.apply_rows(pmt, NAMES, _changes(_new(plus="Burning")))
    assert problems == []
    row = new["Items"]["007104"]
    for k in srank.LOOK_FIELDS + srank.STAT_FIELDS:
        assert row[k] == ORIGINAL[k], k
    s_rank = _row()
    for k in ("Photon", "Projectile", "BehaviorFlags", "WeaponKind", "UnknownA4", "UnknownA5", "SaleDivisor", "TeamPoints"):
        assert row[k] == s_rank[k], k
    assert (row["Special"], row["UsabilityFlags"], row["ATPRequired"], row["ATARequired"], row["MSTRequired"]) == (26, 0xFF, 500, 0, 0)
    assert new["Items"]["000207"] == ORIGINAL and pmt["Items"]["007104"] == _row()  # nothing else, and not the input


def test_class_weapon_gets_its_bonus_and_mask_and_a_text_id():
    pmt = {"Items": {"000207": ORIGINAL, "007503": _row(ID=16)}}
    entry = _new("007503", "GUN", plus="Berserk", bonus=(("ATA", 20),), text_id=834, description=("A gun.",))
    entry = srank.SRank(**{**entry.__dict__, "classes": "RAmarl"})
    row = srank.apply_rows(pmt, NAMES, _changes(entry))[0]["Items"]["007503"]
    assert (row["ATA"], row["UsabilityFlags"], row["ATARequired"], row["ATPRequired"], row["Special"], row["ID"]) == (60, 0x8A, 150, 0, 14, 834)


def test_keep_row_changes_only_classes_special_and_id():
    zanba = _row(ID=13, ATPRequired=800, Photon=4, Type=180)
    pmt = {"Items": {"007102": zanba}}
    keep = srank.SRank(code="007102", now="ZANBA", make="keep", name="ZANBA", classes="HUcast")
    new, problems = srank.apply_rows(pmt, NAMES, _changes(keep))
    assert problems == [] and new["Items"]["007102"] == {**zanba, "UsabilityFlags": 0x51}


def test_move_takes_the_whole_row_but_photon_and_weapon_kind_and_the_old_code_goes_plain():
    magical = _row(ID=14, Photon=0, WeaponKind=12, MSTRequired=800, ATPRequired=0, TechBoostEntryIndex=14, UsabilityFlags=0x4C, Type=35)
    pmt = {"Items": {"007B06": magical, "007B04": _row(ID=15, Photon=17, WeaponKind=3, UsabilityFlags=236),
                     "007B05": _row(ID=15, Photon=5, WeaponKind=3, UsabilityFlags=252)}}
    move = srank.SRank(code="007B04", now="WAND", make="move", from_code="007B06", name="MAGICAL PIECE", plus="Spirit", classes="FOmar",
                       tech_boost=19, text_id=844, description=("x",))
    plain = srank.SRank(code="007B06", now="MAGICAL PIECE", make="plain", plain_from="007B05")
    new, problems = srank.apply_rows(pmt, NAMES, _changes(move, plain))
    assert problems == []
    moved = new["Items"]["007B04"]
    assert moved == {**magical, "Photon": 17, "WeaponKind": 3, "Special": 13, "TechBoostEntryIndex": 19, "ID": 844}
    assert new["Items"]["007B06"] == {**pmt["Items"]["007B05"], "Photon": 0, "ATPRequired": 0, "MSTRequired": 500}
    assert new["Items"]["007B05"]["MSTRequired"] == 500 and new["Items"]["007B05"]["ATPRequired"] == 0  # a plain row: the rule


def test_requirement_rule_by_type_untouched_and_exceptions():
    pmt = {"Items": {"007000": _row(), "007703": _row(ATARequired=50, ATPRequired=0), "007A01": _row(ATPRequired=0, MSTRequired=99),
                     "000100": _row(ATPRequired=12)}}
    exc = {"007A01": ("ATP", 295)}
    new = srank.apply_rows(pmt, NAMES, _changes(untouched=("007703",), exceptions=exc))[0]["Items"]
    assert (new["007000"]["ATPRequired"], new["007000"]["ATARequired"], new["007000"]["MSTRequired"]) == (400, 0, 0)
    assert new["007703"] == pmt["Items"]["007703"] and new["000100"] == pmt["Items"]["000100"]
    assert (new["007A01"]["ATPRequired"], new["007A01"]["MSTRequired"]) == (295, 0)


def test_mismatches_are_problems_not_changes():
    pmt = {"Items": {"000207": ORIGINAL, "007104": _row(), "007105": _row(), "00710B": _row(), "007503": _row(ID=16)}}
    assert srank.apply_rows(pmt, NAMES, _changes(_new(now="BLADE")))[1]  # the code's name in the base
    assert srank.apply_rows(pmt, NAMES, _changes(srank.SRank(**{**_new().__dict__, "name": "AGITO"})))[1]  # the original's name
    plain = srank.SRank(code="007105", now="SWORD", make="plain", plain_from="00710B")  # 0B is a TP sub, 05 is not
    assert srank.apply_rows(pmt, NAMES, _changes(plain))[1]
    strong = srank.SRank(**{**_new("007503", "GUN").__dict__, "bonus": (("ATA", 230),)})  # 40 + 230 > 255
    assert srank.apply_rows(pmt, NAMES, _changes(strong))[1]


def test_rows_on_the_1_2_3c7_base(base_1_2_3c7):
    pmt, names = base_1_2_3c7["pmt"], base_1_2_3c7["texts"]["TextEnglish"]["collections"][0]
    ch = release.load_changes("1.3.0c8").s_ranks
    new, problems = srank.apply_rows(pmt, names, ch)
    assert problems == []
    old, items = pmt["Items"], new["Items"]
    s_ranks = [c for c in old if srank.is_s_rank(c)]
    assert len(s_ranks) == 510 and all(items[c]["Photon"] == old[c]["Photon"] for c in s_ranks)
    assert {c: v for c, v in items.items() if not srank.is_s_rank(c)} == {c: v for c, v in old.items() if not srank.is_s_rank(c)}
    assert all(items[c] == old[c] for c in ch.untouched)
    fields = srank.LOOK_FIELDS + srank.STAT_FIELDS
    dragon = items["007104"]
    assert {k: dragon[k] for k in fields} == {k: old["000207"][k] for k in fields}
    assert (dragon["Special"], dragon["UsabilityFlags"], dragon["ATPRequired"], dragon["WeaponKind"]) == (26, 0xFF, 500, old["007104"]["WeaponKind"])
    assert items["007503"]["ATA"] == old["00A300"]["ATA"] + 20 and items["007503"]["UsabilityFlags"] == 0x8A
    assert items["007503"]["ATARequired"] == 150 and items["007503"]["Special"] == 14
    skip = ("Photon", "WeaponKind", "Special", "TechBoostEntryIndex", "ID")
    assert {k: v for k, v in items["007B04"].items() if k not in skip} == {k: v for k, v in old["007B06"].items() if k not in skip}
    assert (items["007B04"]["Special"], items["007B04"]["TechBoostEntryIndex"], items["007B04"]["ID"]) == (13, 19, 844)
    assert (items["007904"]["Special"], items["007904"]["TechBoostEntryIndex"], items["007904"]["ID"]) == (40, 18, 843)
    for old_code, sibling in PLAIN.items():
        same = {k: v for k, v in items[old_code].items() if not k.endswith("Required") and k != "Photon"}
        assert same == {k: v for k, v in old[sibling].items() if not k.endswith("Required") and k != "Photon"}, old_code
    assert items["007102"] == {**old["007102"], "UsabilityFlags": 0x51}  # ZANBA: classes only
    assert items["007C02"]["UsabilityFlags"] == 0xF9 and items["007C02"]["ID"] == 846  # TWIN BRAND: HU, own text
    assert (items["007A04"]["MSTRequired"], items["007F02"]["MSTRequired"], items["007A01"]["ATPRequired"]) == (250, 400, 295)
    assert (items["007000"]["ATPRequired"], items["007300"]["ATPRequired"], items["007E05"]["ATARequired"]) == (400, 500, 150)


# ---- special attack reach and stars (apply_reach, apply_stars)

def _rs(group, sub, index, flag=0):
    return {"Data1_1": group, "Data1_2": sub, "UnknownA1": flag, "WeaponRangeIndex": index}


def test_reach_moves_with_a_moved_row_and_copies_the_originals_entry_before_any_wider_match():
    pmt = {"RangedSpecials": [_rs(0x7B, 6, 3), _rs(0x10, 0, 0), _rs(0x87, 0xFF, 1)]}
    move = srank.SRank(code="007B04", now="WAND", make="move", from_code="007B06", name="MAGICAL PIECE", classes="FOmar")
    reach = srank.SRank(code="008702", now="KATANA", make="new", original="001000", name="OROTIAGITO", classes="all", reach=True)
    new, problems = srank.apply_reach(pmt, _changes(move, reach))
    assert problems == []
    assert new["RangedSpecials"] == [_rs(0x7B, 4, 3), _rs(0x10, 0, 0), _rs(0x87, 2, 0), _rs(0x87, 0xFF, 1)]
    assert pmt["RangedSpecials"][0] == _rs(0x7B, 6, 3)  # not the input


def test_reach_problems():
    pmt = {"RangedSpecials": [_rs(0x87, 2, 1)]}
    reach = srank.SRank(code="008702", now="KATANA", make="new", original="001000", name="OROTIAGITO", classes="all", reach=True)
    assert len(srank.apply_reach(pmt, _changes(reach))[1]) == 2  # the original has no entry, and the code already has one


def test_stars_grow_with_zeros_and_new_ids_take_the_source_star():
    base = {"StarValueBaseIndex": 148, "StarValues": [1, 2, 3, 4], "Items": {"000207": {"ID": 149}, "007104": {"ID": 10}}}
    rows = {"StarValueBaseIndex": 148, "StarValues": [1, 2, 3, 4], "Items": {"000207": {"ID": 149}, "007104": {"ID": 153}}}
    entry = _new(text_id=153, description=("x",))
    ch = srank.SRankChanges(entries=(entry,), requirement={}, exceptions={}, untouched=(), stars=(4, 8))
    new, problems = srank.apply_stars(rows, base, ch)
    assert problems == [] and new["StarValues"] == [1, 2, 3, 4, 0, 2, 0, 0]
    wrong = srank.SRankChanges(entries=(entry,), requirement={}, exceptions={}, untouched=(), stars=(5, 8))
    assert srank.apply_stars(rows, base, wrong)[1]


def test_reach_and_stars_on_the_1_2_3c7_base(base_1_2_3c7):
    from ragol.gamedata import weapon_targets
    ch = release.load_changes("1.3.0c8").s_ranks
    names = base_1_2_3c7["texts"]["TextEnglish"]["collections"][0]
    rows, _ = srank.apply_rows(base_1_2_3c7["pmt"], names, ch)
    new, problems = srank.apply_reach(rows, ch)
    assert problems == [] and len(new["RangedSpecials"]) == len(base_1_2_3c7["pmt"]["RangedSpecials"]) + 5 == 42

    def special(code):
        return weapon_targets(new["WeaponRanges"], new["RangedSpecials"], int(code[2:4], 16), int(code[4:6], 16))

    assert {c: special(c)[1] for c in ("008702", "007C0F", "007B0B", "00A510", "007503", "007B04", "007102", "007202")} == {
        "008702": 12, "007C0F": 4, "007B0B": 12, "00A510": 12, "007503": 12, "007B04": 12, "007102": 12, "007202": 12}
    for old_code in PLAIN:  # no special reach of its own left on an old code
        assert special(old_code)[1] is None, old_code
    stars, problems = srank.apply_stars(new, base_1_2_3c7["pmt"], ch)
    sv, base_sv = stars["StarValues"], base_1_2_3c7["pmt"]["StarValues"]
    assert problems == [] and len(sv) == 708 and sv[:612] == base_sv
    assert all(sv[i - 148] == 0 for i in list(range(759, 834)) + [855])  # mags, pack tools, the spare entry
    assert [sv[i - 148] for i in range(834, 855)] == [10, 10, 10, 10, 10, 10, 10, 10, 10, 11, 11, 11, 10, 10, 10, 10, 10, 11, 11, 10, 10]


# ---- own name and description entries (apply_texts)

def test_texts_copy_names_in_every_language_and_write_the_english_description():
    base = {"Items": {"000207": {"ID": 1}, "007104": {"ID": 0}}}
    texts = {lang: {"collections": [["SWORD", f"DRAGON SLAYER ({lang})", "x"], ["", f"desc ({lang})", "y"], ["other"]]}
             for lang in ("TextJapanese", "TextEnglish", "TextGerman", "TextFrench", "TextSpanish")}
    texts["TextEnglish"]["collections"][0][1] = "DRAGON SLAYER"
    entry = _new(text_id=4, description=("Its special", "attack burns."))
    out, problems = srank.apply_texts(texts, base, _changes(entry))
    assert problems == []
    assert out["TextEnglish"]["collections"][0][3:] == ["", "DRAGON SLAYER"]
    assert out["TextEnglish"]["collections"][1][4] == "Its special\nattack burns."
    assert out["TextGerman"]["collections"][0][4] == "DRAGON SLAYER (TextGerman)" and out["TextGerman"]["collections"][1][4] == "desc (TextGerman)"
    bad = srank.SRank(**{**entry.__dict__, "name": "AGITO"})
    assert srank.apply_texts(texts, base, _changes(bad))[1]


def test_texts_on_the_1_2_3c7_base(base_1_2_3c7):
    from ragol.text import LANGUAGES
    ch = release.load_changes("1.3.0c8").s_ranks
    texts, problems = srank.apply_texts(base_1_2_3c7["texts"], base_1_2_3c7["pmt"], ch)
    assert problems == []
    entries = sorted((e for e in ch.entries if e.text_id), key=lambda e: e.text_id)
    items = base_1_2_3c7["pmt"]["Items"]
    sources = [items[e.from_code if e.make == "move" else e.code if e.make == "keep" else e.original]["ID"] for e in entries]
    assert sources == [343, 169, 170, 299, 187, 193, 219, 203, 210, 324, 278, 336, 246, 244, 264, 261, 179, 384, 249, 250, 248]
    for lang in LANGUAGES:
        old, new = base_1_2_3c7["texts"][lang]["collections"], texts[lang]["collections"]
        assert len(new[0]) == len(new[1]) == 855, lang
        assert new[0][:834] == old[0] and new[1][:len(old[1])] == old[1] and new[2:] == old[2:], lang
        assert new[0][834:] == [old[0][s] for s in sources], lang
        if lang != "TextEnglish":
            assert new[1][834:] == [old[1][s] for s in sources], lang
    english = texts["TextEnglish"]["collections"][1]
    assert english[844] == "\n".join(next(e for e in entries if e.text_id == 844).description)
    assert all(len(d.split("\n")) <= 6 and max(len(line) for line in d.split("\n")) <= 20 for d in english[834:])


# ---- the class rule of release 1.3.2c8: only the named S-Ranks and the open types can be equipped (close_unnamed)

def _rule_pmt(**rows):
    """One named SABER (from a box, its own text id), two plain SABERs, a PARTISAN and a regular weapon."""
    items = {"007004": _row(ID=834, UsabilityFlags=0xEF), "007005": _row(ID=357, UsabilityFlags=0xFF), "007006": _row(ID=357),
             "007300": _row(ID=360, UsabilityFlags=0xFF), "000100": _row(ID=1, UsabilityFlags=0xFF)}
    items.update(rows.pop("items", {}))
    boxes = rows.pop("boxes", [[{"Item": 0x007004, "Probability": 60}, {"Item": 0x031000, "Probability": 40}], []])
    return {"Items": items, "UnwrapTables": boxes}


def _rule(**kw):
    return srank.SRankRule(**{**dict(open_types=("PARTISAN",), named=1, closed=2, changed=1), **kw})


def test_plain_text_ids_are_the_names_of_the_types():
    assert [srank.plain_text_id(t) for t in (0x70, 0x73, 0x88, 0xA5, 0xA9)] == [357, 360, 381, 455, 459]
    assert srank.PLAIN_TEXT_IDS == frozenset(range(357, 382)) | frozenset(range(455, 460))
    with pytest.raises(ValueError):
        srank.plain_text_id(0x89)


def test_close_unnamed_closes_every_plain_s_rank_but_the_open_types():
    pmt = _rule_pmt()
    out, problems = srank.close_unnamed(pmt, _rule())
    assert problems == []
    assert {c: r["UsabilityFlags"] for c, r in out["Items"].items()} == {
        "007004": 0xEF, "007005": 0, "007006": 0, "007300": 0xFF, "000100": 0xFF}
    assert pmt["Items"]["007005"]["UsabilityFlags"] == 0xFF  # the input is not changed
    assert {c: {**r, "UsabilityFlags": 0} for c, r in out["Items"].items()} == {
        c: {**r, "UsabilityFlags": 0} for c, r in pmt["Items"].items()}  # no other field changes


@pytest.mark.parametrize("pmt_args,rule_args,words", [
    ({}, {"named": 2}, ["1", "2", "named"]),
    ({}, {"closed": 3}, ["2", "3", "closed"]),
    ({}, {"changed": 2}, ["1", "2", "changed"]),
    ({"items": {"007004": _row(ID=357, UsabilityFlags=0xEF)}}, {"named": 0, "closed": 3, "changed": 2}, ["007004", "box"]),
    ({"boxes": [[], []]}, {}, ["007004", "box"]),
    ({"items": {"007300": _row(ID=360, UsabilityFlags=0xF9)}}, {}, ["007300", "F9"]),
    ({"items": {"007301": _row(ID=835, UsabilityFlags=0xFF)},
      "boxes": [[{"Item": 0x007004, "Probability": 50}, {"Item": 0x007301, "Probability": 50}]]}, {"named": 2}, ["007301", "PARTISAN"]),
], ids=["named", "closed", "changed", "plain-in-box", "named-in-no-box", "open-type-not-open", "open-type-named"])
def test_close_unnamed_reports_what_does_not_fit_and_changes_nothing(pmt_args, rule_args, words):
    pmt = _rule_pmt(**pmt_args)
    out, problems = srank.close_unnamed(pmt, _rule(**rule_args))
    assert len(problems) == 1 and all(w in problems[0] for w in words), problems
    assert out == pmt
