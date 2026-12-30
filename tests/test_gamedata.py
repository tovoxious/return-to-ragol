"""The game data model (ragol/gamedata.py)."""
import importlib.util
import json
import struct
from fractions import Fraction

import pytest

from ragol import gamedata
from ragol.config import ROOT, image_name


# ---------------------------------------------------------------------------------------------------------------- helpers

def test_item_key_uses_four_digits_for_mags_only():
    assert gamedata.item_key(0x000100) == "000100"
    assert gamedata.item_key(0x031103) == "031103"
    assert gamedata.item_key(0x022C00) == "022C"


def test_rate_text_keeps_the_stored_fraction_and_adds_one_in_n():
    assert gamedata.rate_text(Fraction(1, 512)) == "1/512"
    assert gamedata.rate_text(Fraction(5, 512)) == "5/512 (1/102.4)"
    assert gamedata.rate_text(Fraction(7, 8)) == "7/8"  # no percents (tovox, 2026-11-23)
    assert gamedata.rate_text(Fraction(0)) == "0"


def test_one_line_joins_the_wrapped_description():
    assert gamedata.one_line("A sword with\na Photon blade.\n") == "A sword with a Photon blade."


def test_usable_by_needs_role_race_and_gender_bits():
    assert gamedata.usable_by(0xFF) == list(gamedata.CLASS_NAMES)
    assert gamedata.usable_by(0xF9) == ["HUmar", "HUnewearl", "HUcast", "HUcaseal"]  # FLOWEN'S SWORD: hunters only
    assert gamedata.usable_by(0x8C | 0x20 | 0x04) == ["FOmarl", "FOnewearl"]  # force, human and newman, female


def test_a_launcher_shot_has_its_own_number_of_hits():
    """The word that sets the hits of a launcher's shot (tests/test_launcher_targets.py runs the code)."""
    assert gamedata.launcher_hits(0x38800004) == 4  # li r4, 4
    with pytest.raises(ValueError):
        gamedata.launcher_hits(0x809C0010)


def test_every_launcher_of_the_release_hits_four_enemies(model):
    got = {w["code"]: (w["targets"], w["special_targets"]) for w in model["weapons"] if w["group"] in (0x8B, 0xA6)}
    assert len(got) == 20 and set(got.values()) == {(4, None)}


def test_weapon_targets_follow_the_ranged_special_entries():
    """0x8011CB18: WeaponRanges[group], unless a RangedSpecials entry matches; UnknownA1 1 always, 0 only for the special attack."""
    ranges = [{"UnknownA5": n} for n in range(176)]   # entry i caps at i targets, so the result names the entry
    def special(group, sub, flag, index):
        return {"Data1_1": group, "Data1_2": sub, "UnknownA1": flag, "WeaponRangeIndex": index}
    table = [special(16, 0, 0, 0), special(78, 1, 1, 3), special(30, 0xFF, 0, 2), special(30, 0xFF, 1, 4), special(40, 0xFF, 2, 1)]
    assert gamedata.weapon_targets(ranges, table, 12, 0) == (12, None)        # no entry: the group's own
    assert gamedata.weapon_targets(ranges, table, 16, 0) == (16, 170)         # special attack only
    assert gamedata.weapon_targets(ranges, table, 16, 1) == (16, None)        # another sub-ID
    assert gamedata.weapon_targets(ranges, table, 78, 1) == (173, None)       # always
    assert gamedata.weapon_targets(ranges, table, 30, 5) == (174, 172)        # any sub-ID; the first match wins for the special
    assert gamedata.weapon_targets(ranges, table, 40, 0) == (40, None)        # a flag other than 0 and 1 never matches
    assert gamedata.weapon_targets(ranges, table, 0xAA, 0) == (None, None)    # groups from 0xAA on use another rule


def test_technique_disks_are_named_with_their_technique():
    """The name table holds only "Disk:" for every disk; the game adds the technique (the Sheet showed 19 rows of "Disk:")."""
    b = gamedata.Builder.__new__(gamedata.Builder)
    names = [""] * 8
    names[5], names[6] = "Disk:", "Monomate"
    techs = ["Foie", "Gifoie"] + [""] * 16 + ["Megid"]
    b.text = gamedata.Text({"collections": [names, [], [], [], techs]})
    assert b.display_name("030200", 5) == "Disk:Foie"
    assert b.display_name("030212", 5) == "Disk:Megid"
    assert b.display_name("030000", 6) == "Monomate"


def test_armor_dfp_evp_and_resists_are_signed():
    """newserv's ItemPMT JSON gives armor and shield DFP and EVP as unsigned u16 (GRAVITON PLATE's EVP 0xFF38 came out as 65336);
    the game loads them with lha and the resists with lbz plus extsb (0x8010C0A4, 0x8010C1E0; game-program.md)."""
    b = gamedata.Builder.__new__(gamedata.Builder)
    b.pmt = {"StarValueBaseIndex": 0, "StarValues": [0] * 4}
    b.text = gamedata.Text({"collections": [["", "", "", "PLATE"], ["", "", "", "Heavy."]]})
    row = {"ID": 3, "DFP": 0x012C, "EVP": 0xFF38, "DFPRange": 30, "EVPRange": 0, "RequiredLevel": 120, "StatBoostEntryIndex": 0,
           "TechBoostEntryIndex": 0, "UsabilityFlags": 0xFF, "EFR": 0xF6, "EIC": 15, "ETH": 15, "ELT": 15, "EDK": 0x80}
    b.items = {"010124": row, "010200": {**row, "DFP": 0x8000, "EVP": 0x7FFF}}
    frame = b.armor("0101")[0]
    assert (frame["dfp"], frame["evp"], frame["efr"], frame["eic"], frame["edk"]) == (300, -200, -10, 15, -128)
    barrier = b.armor("0102")[0]
    assert (barrier["dfp"], barrier["evp"]) == (-32768, 32767)


class _Words:
    """A stand-in for ragol.dol.Dol: just read_word, from {address: word}; every other address reads as a nop."""
    def __init__(self, words):
        self.words = words

    def read_word(self, address):
        return self.words.get(address, 0x60000000)


def _bl(pc, target):
    return 0x48000001 | ((target - pc) & 0x03FFFFFC)


def test_tech_weapon_levels_are_read_from_the_level_word():
    from ragol.techlevels import levels_text, read_cast_levels
    a, f, r, setter = 0x80001000, 0x80009000, 0x80002000, 0x80121CB0
    cast = {"tech": "Gizonde", "address": f"{a:08X}", "register": 6, "factory": f"{f:08X}", "range_address": f"{r:08X}"}
    rng = {r: 0x38800005, r + 4: _bl(r + 4, setter)}  # li r4,5: the roll gives 0 to 4
    assert read_cast_levels(_Words({a: 0x38C0001A, a + 4: _bl(a + 4, f)}), cast) == ([27], "fixed")  # li r6,26
    assert read_cast_levels(_Words({a: 0x7C661B78, a + 4: _bl(a + 4, f), **rng}), cast) == ([1, 2, 3, 4, 5], "rolled")  # mr r6,r3
    assert read_cast_levels(_Words({a: 0x38C30006, a + 4: _bl(a + 4, f), **rng}), cast)[0] == [7, 8, 9, 10, 11]  # addi r6,r3,6
    maser = dict(cast, level_sources=["80003000", "80003004"])
    words = {a: 0x7FA6EB78, a + 4: _bl(a + 4, f), 0x80003000: 0x3BA00008, 0x80003004: 0x3BA00003}  # mr r6,r29; li r29,8; li r29,3
    assert read_cast_levels(_Words(words), maser) == ([4, 9], "by attacker")
    assert levels_text([4, 9], "by attacker") == "4 or 9" and levels_text([1, 2, 3, 4, 5], "rolled") == "1 to 5"
    with pytest.raises(Exception):  # the next call is not the factory
        read_cast_levels(_Words({a: 0x38C0001A, a + 4: _bl(a + 4, f + 8)}), cast)


def test_stats_and_resists_read_the_battle_param_layout():
    data = bytearray(0xF600)
    o = (1 * 0x60 + 0x4A) * 0x24
    struct.pack_into("<8H", data, o, 80, 1, 60, 300, 20, 90, 8, 5)
    struct.pack_into("<I", data, o + 0x1C, 42)
    struct.pack_into("<5H", data, 0x7E00 + (1 * 0x60 + 0x4A) * 0x20 + 2, 1, 2, 3, 4, 5)
    assert gamedata._stats(bytes(data), 1, 0x4A) == {"ATP": 80, "MST": 1, "EVP": 60, "HP": 300, "DFP": 20, "ATA": 90, "LCK": 8,
                                                     "ESP": 5, "EXP": 42}
    assert gamedata._resists(bytes(data), 1, 0x4A) == {"EFR": 1, "EIC": 2, "ETH": 3, "ELT": 4, "EDK": 5}


def test_common_tables_inherit_from_the_previous_id_and_difficulty():
    b = gamedata.Builder.__new__(gamedata.Builder)
    b._common_cache = {}
    b.common = {
        "Ep1:Normal:Normal:Viridia": {"EnemyTypeDropProbs": {"BOOMA": 70}, "EnemyMesetaRanges": {"BOOMA": [1, 2]}},
        "Ep1:Normal:Normal:Skyly": {"EnemyMesetaRanges": {"BOOMA": [3, 4]}},
        "Ep1:Normal:Hard:Viridia": {"EnemyMesetaRanges": {"BOOMA": [5, 6]}},
    }
    assert b.common_table(1, "Normal", 1)["EnemyTypeDropProbs"] == {"BOOMA": 70}  # Greenill: everything from Viridia
    assert b.common_table(1, "Normal", 2)["EnemyMesetaRanges"] == {"BOOMA": [3, 4]}
    assert b.common_table(1, "Normal", 9)["EnemyMesetaRanges"] == {"BOOMA": [3, 4]}  # Whitill inherits from Skyly onwards
    assert b.common_table(1, "Hard", 0) == {"EnemyTypeDropProbs": {"BOOMA": 70}, "EnemyMesetaRanges": {"BOOMA": [5, 6]}}


# ---------------------------------------------------------------------------------------------------------------- drop views

def _drop(sid, item="RED SABER", code="000101", rate="1/256", where="Hildelt", slot=0, rt=1):
    v = float(Fraction(rate))
    return {"episode": 1, "difficulty": "Ultimate", "section_id": sid, "source": "enemy", "key": where.upper(), "where": where,
            "rt_index": rt, "slot": slot, "code": code, "item": item, "rate": rate, "rate_value": v, "dar": 50, "chance": v / 2}


# ---------------------------------------------------------------------------------------------------------------- GMK's sheet


# ---------------------------------------------------------------------------------------------------------------- enemy table

def test_enemy_table_converter_reads_newserv_rows():
    spec = importlib.util.spec_from_file_location("net", ROOT / "tools" / "re" / "newserv_enemy_types.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    src = ('    {EnemyType::BOOMA,                   EP1,                           0x09, 0x09, {0x4B},       {0x4E},'
           '                         {0x4A},       {0x4A},                         "BOOMA",                   "Booma", "Bartle"},\n'
           '    {EnemyType::BEE_L,                   EP1 | EP2,                     NONE, NONE, {0x0C},       {0x0C},'
           '                         {0x0C},       {0x0C},                         "BEE_L",                   "Bee L", "Gee L"},\n')
    rows = mod.parse(src)
    assert rows[0] == {"type": "BOOMA", "episodes": [1], "rare": False, "boss": False, "rt_index": 9, "stats_slots": [0x4B],
                       "resist_slots": [0x4A], "newserv_name": "Booma", "newserv_ultimate_name": "Bartle"}
    assert rows[1]["rt_index"] is None and rows[1]["episodes"] == [1, 2]


def test_committed_enemy_table_covers_both_episodes():
    types = json.loads(gamedata.ENEMY_TYPES_FILE.read_text(encoding="utf-8"))["types"]
    by_type = {t["type"]: t for t in types}
    assert by_type["BOOMA"]["resist_slots"] == [0x4A] and by_type["BOOMA"]["stats_slots"] == [0x4B]
    assert by_type["DEL_LILY"]["rt_index"] == 0x53 and by_type["DEL_LILY"]["episodes"] == [2]
    assert all(1 in t["episodes"] or 2 in t["episodes"] for t in types)


# ---------------------------------------------------------------------------------------------------------------- the real image

@pytest.fixture(scope="module")
def model(cfg, tmp_path_factory):
    image = cfg.releases / image_name(gamedata.RELEASE_LATEST, native=False)
    if not image.exists():
        pytest.skip(f"release image missing: {image}")
    if not cfg.newserv.exists():
        pytest.skip(f"newserv missing: {cfg.newserv}")
    out = tmp_path_factory.mktemp("gamedata")
    ns = gamedata.Newserv(cfg.newserv)
    gamedata.decode_image(image, out, ns)
    return gamedata.build_model(out, gamedata.RELEASE_LATEST, image, "test", "test")


@pytest.fixture(scope="module")
def base_model(cfg, tmp_path_factory):
    """The game data of the release the newest one was built from (the \"base\" of its change list)."""
    base = json.loads((ROOT / "data" / "changes" / f"{gamedata.RELEASE_LATEST}.json").read_text(encoding="utf-8"))["base"]
    image = cfg.releases / image_name(base, native=False)
    if not image.exists():
        pytest.skip(f"release image missing: {image}")
    if not cfg.newserv.exists():
        pytest.skip(f"newserv missing: {cfg.newserv}")
    out = tmp_path_factory.mktemp("gamedata-base")
    gamedata.decode_image(image, out, gamedata.Newserv(cfg.newserv))
    return gamedata.build_model(out, base, image, "test", "test")


def test_every_item_of_a_base_release_box_stays_in_that_box(model, base_model):
    """tovox, 2026-12-05: \"Items shouldn't be leaving the boxes\", even items that drop elsewhere. A new box list adds to what the
    base release's box gave (the second 1.3.0c8 lists left out 9 items that still dropped elsewhere)."""
    after = {b["code"]: {e["code"] for e in b["entries"]} for b in model["event_boxes"]}
    left = [(b["name"], e["code"], e["name"]) for b in base_model["event_boxes"] for e in b["entries"] if e["code"] not in after[b["code"]]]
    assert left == []


def test_model_of_the_release_image(model):
    assert len(model["weapons"]) == 790
    targets = {w["name"]: (w["targets"], w["special_targets"]) for w in model["weapons"] if not w["s_rank"]}
    assert targets["FLOWER BOUQUET"] == (5, None) and targets["Saber"] == (2, None)   # tovox: 5 instead of a saber's usual 2
    assert targets["IRON FAUST"] == (12, None) and targets["POWER MASER"] == (12, None) and targets["MASER BEAM"] == (1, None)
    assert targets["HEAVEN PUNISHER"] == (1, 12) and targets["S-RED'S BLADE"] == (2, 0)
    assert [p["name"] for p in model["item_packs"]] == ["Rico's Blessing", "Elly's Grace", "Soul of Heathcliff"]
    assert model["item_packs"][0]["drops"] == ["Episode 1 Ultimate: Bartle"]
    tech = {w["weapon"]: w for w in model["tech_weapons"]}
    assert len(tech) == 16 and tech["TWIN BLAZE"]["kind"] == "Double Saber" and tech["POWER MASER"]["tech"] == "Gizonde"
    for row in gamedata.techlevels.load_levels():  # every level a release patched reads back from the image's PsoV3.dol
        t = next(t for t in tech[row.weapon]["techs"] if t["tech"] == row.tech)
        assert t["levels"] == list(range(row.level, (row.max_level or row.level) + 1)), (row.weapon, row.tech)
    assert tech["MASER BEAM"]["level"] == "4 or 9" and tech["MASER BEAM"]["how"] == "by attacker"
    mothmant = next(e for e in model["enemies"] if e["episode"] == 1 and e["difficulty"] == "Normal" and e["type"] == "MOTHMANT")
    assert mothmant["offline_resist"] == {"EFR": 0, "EIC": 25, "ETH": 0, "ELT": 20, "EDK": 10}
    el_rappy = [d for d in model["drops"] if d["episode"] == 1 and d["difficulty"] == "Ultimate" and d["where"] == "El Rappy"]
    assert {d["item"] for d in el_rappy} == {"Easter Egg"} and {d["rate"] for d in el_rappy} == {"1/32"}  # 1/16 up to 1.2.2c6


def test_gmks_1_2_3c7_changes_read_back_from_the_image(model):
    """GMK's requests for release 1.2.3c7 (data/changes/1.2.3c7.json), as the model reads them from the release image."""
    def rates(episode, where, item):
        return {d["section_id"]: d["rate"] for d in model["drops"] if d["episode"] == episode and d["difficulty"] == "Ultimate"
                and d["where"] == where and d["item"] == item}

    el_rappy_ep2 = {d["rate"] for d in model["drops"] if d["episode"] == 2 and d["difficulty"] == "Ultimate" and d["where"] == "El Rappy"}
    assert el_rappy_ep2 == {"1/16"}
    electro = rates(2, "Gillchich", "ELECTRO FRAME")
    # 1.3.3c8 (GMK and tovox, 2026-12-22): back to storable halves of the boosted rate, and one boosted Section ID each
    assert {s for s, r in electro.items() if r == "1/256"} == {"Greenill"} and set(electro.values()) == {"1/256", "1/512"}
    katana = rates(2, "Sinow Zoa", "Book of KATANA3")
    assert {s for s, r in katana.items() if r == "1/128"} == {"Viridia"} and set(katana.values()) == {"1/128", "1/256"}
    motav = rates(1, "Del-D", "PROPHETS OF MOTAV")
    assert motav["Oran"] == "1/256" and {r for s, r in motav.items() if s != "Oran"} == {"1/512"}
    tech = {w["weapon"]: w for w in model["tech_weapons"]}
    assert tech["PSYCHO WAND"]["level"] == "27" and tech["THE SIGH OF A GOD"]["level"] == "20"
    names = {b["code"]: b["name"] for b in model["barriers"]}  # the rings are barriers (class 0x0102)
    assert (names["010273"], names["01027B"]) == ("ANTI-DARK RING", "ANTI-LIGHT RING")
    assert {d["dar"] for d in model["drops"] if d["source"] == "enemy"} - {None}  # every chart has a drop-anything rate


def test_game_magazine_is_spelled_right(model):
    """tovox, 2026-12-05 (R6b): the game's English text said GAME MAGAZNE. 1.3.0c8 renames the regular weapon and the S-Rank made
    from it, and no other item had the misspelling."""
    names = {w["code"]: w["name"] for w in model["weapons"]}
    assert names["008A02"] == names["007B08"] == "GAME MAGAZINE"
    assert [n for n in names.values() if "MAGAZNE" in n] == []


def test_s_ranks_read_back_from_the_image(model):
    """GMK's S-Rank overhaul for release 1.3.0c8 (data/changes/1.3.0c8.json), as the model reads it from the release image."""
    changes = json.loads((ROOT / "data" / "changes" / "1.3.0c8.json").read_text(encoding="utf-8"))
    entries = changes["s_ranks"]["entries"]
    weapons = {w["code"]: w for w in model["weapons"]}
    made = [e for e in entries if e["make"] != "plain"]
    assert len(made) == 97 and all(weapons[e["code"]]["s_rank"] for e in entries)
    # a rename (tovox, R6b: GAME MAGAZINE) also names a new S-Rank that uses the original's text entry (one without its own text id)
    renamed = {r["code"]: r["new_name"] for r in changes["renames"]}
    shares = {e["code"] for e in made if e["make"] == "new" and "text_id" not in e}
    expected = {e["code"]: renamed.get(e["original"], e["name"]) if e["code"] in shares else e["name"] for e in made}
    assert {e["code"]: weapons[e["code"]]["name"] for e in made} == expected
    for e in entries:  # the old codes of the moved weapons are plain copies of their sibling again (007B06 is a WAND)
        if e["make"] == "plain":
            assert weapons[e["code"]]["name"] == weapons[e["plain_from"]]["name"], e["code"]
    texts = {e["code"]: e["text_id"] for e in made if "text_id" in e}
    assert len(texts) == 21 and {c: weapons[c]["id"] for c in texts} == texts
    own = {e["code"]: e["text_id"] for e in json.loads((ROOT / "data" / "changes" / "1.3.3c8.json").read_text(encoding="utf-8"))["text_entries"]["entries"]}
    assert {c: weapons[c]["id"] for c in own} == own and not set(own) & set(texts)
    assert {c for c in texts if weapons[c]["rarity"] == 11} == {"007904", "007B04", "007B0B", "00A50A", "00A80A"}
    assert {weapons[c]["rarity"] for c in texts} == {10, 11}
    for e in made:  # a new row without its own text has the name, description and stars of the weapon it copies
        if e["make"] == "new" and e["code"] not in texts:
            assert weapons[e["code"]]["rarity"] == weapons[e["original"]]["rarity"], e["code"]
    boxes = {b["code"]: b for b in model["event_boxes"]}
    for box in changes["boxes"]:
        got = boxes[box["box"]]["entries"]
        want = [(gamedata.item_key(int(code, 16)), weight) for code, _, weight in box["entries"]]  # mags are keyed by 4 digits
        assert [(e["code"], e["percent"]) for e in got] == want
        assert sum(e["percent"] for e in got) == 100
    assert [len(boxes[b]["entries"]) for b in ("031500", "031501", "031502")] == [63, 61, 53]
    assert "DRAGON SLAYER (S-Rank)" in {e["name"] for e in boxes["031502"]["entries"]}


def test_box_s_ranks_follow_the_classes_of_their_type(model):
    """tovox, 2026-12-06 (GMK: S-Rank needles are for rangers): an S-Rank from an event box can be equipped only by classes its type
    allows in the original game. tovox kept MUSASHI, YAMATO and ASUKA open to everyone, as in 1.2.3c7."""
    from ragol import srank
    weapons = {w["code"]: w for w in model["weapons"]}
    kept = {"00A507", "00A50A", "00A510"}
    wider = []
    for box in model["event_boxes"]:
        for e in box["entries"]:
            if not srank.is_s_rank(e["code"]) or e["code"] in kept:
                continue
            allowed = set(gamedata.usable_by(srank.ORIGINAL_TYPE_CLASSES[srank.S_RANK_TYPES[int(e["code"][2:4], 16)]]))
            usable = set(weapons[e["code"]]["usable_by"])
            assert usable, e["code"]
            if usable - allowed:
                wider.append((e["code"], e["name"], sorted(usable - allowed)))
    assert wider == []


def test_only_the_named_s_ranks_and_partisan_can_be_equipped(model):
    """tovox, 2026-12-18 (release 1.3.2c8): every other S-Rank is for no class; PARTISAN is for all."""
    from ragol import srank
    usable = {w["code"]: w["usable_by"] for w in model["weapons"] if w["s_rank"] and w["usable_by"]}
    named = {e["code"] for box in model["event_boxes"] for e in box["entries"] if srank.is_s_rank(e["code"])}
    partisans = {f"0073{sub:02X}" for sub in range(17)}
    assert len(named) == 97 and set(usable) == named | partisans
    assert all(usable[c] == list(gamedata.CLASS_NAMES) for c in partisans)


def test_classes_level_table_and_section_weapon_types(model):
    assert [c["class"] for c in model["classes"]] == list(gamedata.CLASS_NAMES)
    assert len(model["level_table"]) == 12 * 199  # levels 2 to 200 of every class
    hucast = next(c for c in model["classes"] if c["class"] == "HUcast")
    assert hucast["gains_to_200"]["MST"] == 0  # androids have no MST (the check that the class offsets are right)
    assert len({c["exp_to_200"] for c in model["classes"]}) == 1  # the EXP thresholds are the same for every class
    for r in model["section_weapon_types"]:
        assert sum(r["weights"].values()) == 100
    ult = {r["section_id"]: r["weights"] for r in model["section_weapon_types"] if r["episode"] == 1 and r["difficulty"] == "Ultimate"}
    assert max(ult["Viridia"], key=ult["Viridia"].get) == "Shot" and max(ult["Skyly"], key=ult["Skyly"].get) == "Sword"


def test_enemies_know_their_free_play_areas(model):
    """The Sheet's Enemy DB Location column (2026-12-28): areas from the image's free-play maps, rares where their normal type is."""
    by = {(e["episode"], e["type"]): e["areas"] for e in model["enemies"]}
    assert by[(1, "HILDEBEAR")] == ["Forest"] == by[(1, "HILDEBLUE")]
    assert by[(1, "DRAGON")] == ["BOSS"] and by[(2, "HILDEBEAR")] == ["VR Temple"]
    assert by[(2, "MERICUS")] == by[(2, "MERICAROL")]
    assert by[(2, "EPSILON")] == []


def _rgb(color) -> str:
    return (color.rgb if color is not None and color.type == "rgb" else "") or ""


DROP_TABS = [f"{d} {kind}" for d in ("N", "H", "VH", "Ult") for kind in ("Drop Chart", "Boxes")]


FAVORITES = {"Viridia": "Shot", "Greenill": "Rifle", "Skyly": "Sword", "Bluefull": "Partisan", "Purplenum": "Mechgun",
             "Pinkal": "Wand", "Redria": "Slicer", "Oran": "Dagger", "Yellowboze": None, "Whitill": "Slicer"}


def _tech_tables(ws) -> list[tuple[int, int]]:
    """(header row, last row) of the WEAPONS and BARRIERS tables of Tech Boosts."""
    heads = [c.row for c in ws["B"] if c.value == "No."]
    out = []
    for h in heads:
        last = h
        while ws.cell(last + 1, 7).value:
            last += 1
        out.append((h, last))
    return out


def test_only_quest_and_unplaced_enemies_have_no_area(model):
    """The Location column's "-" (review fix, 2026-12-28): only the Control Tower's quest enemies and the Bees, which no offline
    free-play map places. A new name here fails so it gets looked at; bosses without a spawn of their own show BOSS."""
    empty = {(e["episode"], e["type"]) for e in model["enemies"] if not e["areas"] and not e["boss"]}
    assert empty == {(1, "BEE_L"), (1, "BEE_R"), (2, "BEE_L"), (2, "BEE_R"), (2, "DEL_LILY"), (2, "EPSIGARD"), (2, "EPSILON"),
                     (2, "GAEL_OR_GIEL"), (2, "ILL_GILL")}


def test_tools_name_every_technique_disk(model):
    disks = [t for t in model["tools"] if t["code"].startswith("0302")]
    assert len(disks) == 19
    assert (disks[0]["name"], disks[15]["name"], disks[-1]["name"]) == ("Disk:Foie", "Disk:Resta", "Disk:Megid")


def test_s_rank_special_names():
    """The special attack of an S-Rank comes from the last byte of its code; HP and TP Recovery add the table's special."""
    assert gamedata.s_rank_special(3, "Berserk") == "HP Recovery + Berserk"
    assert gamedata.s_rank_special(4, "") == "TP Recovery"
    assert gamedata.s_rank_special(10, "Fill") == "Hell"  # the table's special does nothing on the other codes
    assert gamedata.s_rank_special(16, "") == "King's" and gamedata.s_rank_special(2, "") == "Zalure"
    assert gamedata.s_rank_special(0, "") == ""


def test_weapon_kinds_by_name_skip_s_ranks():
    """An S-Rank may share its name with the weapon it copies (1.3.0c8: CADUCEUS on a TWIN code); names point at the regular one."""
    weapons = [{"name": "CADUCEUS", "kind": "Rod", "s_rank": False}, {"name": "CADUCEUS", "kind": "Double Saber", "s_rank": True}]
    assert gamedata.weapon_kinds(weapons) == {"CADUCEUS": "Rod"}


def test_tools_and_mags_have_no_rarity_even_inside_the_star_table():
    """1.3.0c8 grows StarValues past the mags (759 to 830) and the pack tools (831 to 833) with zeros; they still have no stars."""
    b = gamedata.Builder.__new__(gamedata.Builder)
    b.pmt = {"StarValueBaseIndex": 148, "StarValues": [7] * 708}
    b.text = gamedata.Text({"collections": [[""] * 900, [""] * 900, [], [], []]})
    assert b._common({"ID": 831}, "031103")["rarity"] is None
    assert b._common({"ID": 805}, "0228")["rarity"] is None
    assert b._common({"ID": 844}, "007B04")["rarity"] == 7


def test_event_boxes_mark_s_ranks():
    """Since 1.3.0c8 the boxes give S-Ranks that share the name of the weapon they copy; the lists must not read as the regular one."""
    b = gamedata.Builder.__new__(gamedata.Builder)
    names = [""] * 10
    names[3], names[4], names[5] = "DRAGON SLAYER", "Photon Drop", "Jack-O'-Lantern"
    b.text = gamedata.Text({"collections": [names, [""] * 10, [], [], []]})
    b.items = {"007104": {"ID": 3}, "031000": {"ID": 4}, "031500": {"ID": 5}, "031501": {"ID": 5}, "031502": {"ID": 5}}
    b.pmt = {"UnwrapTables": [[{"Item": 0x007104, "Probability": 40}, {"Item": 0x031000, "Probability": 60}], [], []]}
    entries = b.event_boxes()[0]["entries"]
    assert [e["name"] for e in entries] == ["DRAGON SLAYER (S-Rank)", "Photon Drop"]
