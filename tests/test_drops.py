import copy

import pytest

from ragol.drops import (DropConfigError, DropRule, Replacement, SECTION_IDS, apply_drops, apply_test_drops, load_drop_config)
from ragol.items import load_packs

PACKS = load_packs()
MONO, DI, TRI = 0x031103, 0x031104, 0x031105
BADGE = 201217  # Weapons Silver Badge
EXP1, EXP2, EXP3 = "Rico's Blessing", "Elly's Grace", "Soul of Heathcliff"


def table(entries, episode="Episode1", difficulty="Ultimate"):
    """A tiny rare table in newserv's shape: mode Normal, one episode and difficulty, all ten section IDs."""
    return {"Normal": {episode: {difficulty: {sid: copy.deepcopy(entries) for sid in SECTION_IDS}}}}


def rule(**kw):
    base = dict(pack="mono", episode=1, difficulty="Ultimate", enemy="BOOMA", old_item="Weapons Silver Badge", rate="1/512")
    base.update(kw)
    return DropRule(**base)


def test_config_is_tovoxs_table():
    rules = load_drop_config()
    assert rules == [
        DropRule("mono", 1, "Ultimate", "BOOMA", "Weapons Silver Badge", "1/512", {"Whitill": "1/256"}),
        DropRule("di", 1, "Ultimate", "DELSABER", "DELSABER'S BUSTER", "1/512"),
        DropRule("tri", 2, "Ultimate", "SINOW_BERILL", "METEOR CUDGEL", "1/512", {"Oran": "1/256"}),
    ]
    assert {r.difficulty for r in rules} == {"Ultimate"}  # Ultimate only


def test_replaces_the_enemy_rare_in_every_section_id():
    rare = table({"BOOMA": [["1/512", BADGE, "Weapons Silver Badge"]], "Box-Cave1": [["1/8", 1, "box"]]})
    out, reps = apply_drops(rare, [rule()], PACKS)
    assert len(reps) == 10
    for sid in SECTION_IDS:
        assert out["Normal"]["Episode1"]["Ultimate"][sid]["BOOMA"] == [["1/512", MONO, EXP1]]
        assert out["Normal"]["Episode1"]["Ultimate"][sid]["Box-Cave1"] == [["1/8", 1, "box"]]
    assert {r.slot for r in reps} == {0} and {r.old_item for r in reps} == {"Weapons Silver Badge"}
    assert {r.new_item for r in reps} == {EXP1} and {r.enemy for r in reps} == {"BOOMA"}
    assert isinstance(reps[0], Replacement)


def test_a_section_id_can_have_its_own_rate():
    rare = table({"BOOMA": [["1/512", BADGE, "Weapons Silver Badge"]]})
    out, reps = apply_drops(rare, [rule(section_rates={"Whitill": "1/256"})], PACKS)
    sections = out["Normal"]["Episode1"]["Ultimate"]
    assert sections["Whitill"]["BOOMA"] == [["1/256", MONO, EXP1]]
    assert {sections[s]["BOOMA"][0][0] for s in SECTION_IDS if s != "Whitill"} == {"1/512"}
    assert {r.rate for r in reps if r.section_id == SECTION_IDS["Whitill"]} == {"1/256"}


def test_tovox_rate_wins_over_the_tables_rate_and_the_old_rate_is_reported():
    rare = table({"DELSABER": [["1/32", 6656, "DELSABER'S BUSTER"]]})
    out, reps = apply_drops(rare, [rule(pack="di", enemy="DELSABER", old_item="DELSABER'S BUSTER")], PACKS)
    assert out["Normal"]["Episode1"]["Ultimate"]["Viridia"]["DELSABER"] == [["1/512", DI, EXP2]]
    assert {r.rate for r in reps} == {"1/512"} and {r.old_rate for r in reps} == {"1/32"}


def test_input_is_not_modified():
    rare = table({"BOOMA": [["1/512", BADGE, "Weapons Silver Badge"]]})
    snapshot = copy.deepcopy(rare)
    apply_drops(rare, [rule()], PACKS)
    assert rare == snapshot


def test_only_the_named_difficulty_and_episode_are_edited():
    rare = table({"BOOMA": [["1/512", BADGE, "Weapons Silver Badge"]]})
    rare["Normal"]["Episode1"]["Hard"] = copy.deepcopy(rare["Normal"]["Episode1"]["Ultimate"])
    rare["Normal"]["Episode2"] = copy.deepcopy(rare["Normal"]["Episode1"])
    out, _ = apply_drops(rare, [rule()], PACKS)
    assert out["Normal"]["Episode1"]["Hard"] == rare["Normal"]["Episode1"]["Hard"]
    assert out["Normal"]["Episode2"] == rare["Normal"]["Episode2"]


def test_other_enemies_and_other_items_are_untouched():
    rare = table({"BOOMA": [["1/512", BADGE, "Weapons Silver Badge"], ["1/8", 5, "other"]],
                  "GIGOBOOMA": [["1/512", BADGE, "Weapons Silver Badge"]]})
    out, reps = apply_drops(rare, [rule()], PACKS)
    v = out["Normal"]["Episode1"]["Ultimate"]["Viridia"]
    assert v["BOOMA"] == [["1/512", MONO, EXP1], ["1/8", 5, "other"]]
    assert v["GIGOBOOMA"] == [["1/512", BADGE, "Weapons Silver Badge"]]
    assert len(reps) == 10


def test_box_entries_are_never_matched():
    rare = table({"Box-Cave1": [["1/512", BADGE, "Weapons Silver Badge"]]})
    with pytest.raises(DropConfigError):
        apply_drops(rare, [rule()], PACKS)


def test_a_rule_that_misses_one_section_id_is_an_error_naming_it():
    rare = table({"BOOMA": [["1/512", BADGE, "Weapons Silver Badge"]]})
    rare["Normal"]["Episode1"]["Ultimate"]["Oran"]["BOOMA"] = [["1/512", 5, "something else"]]
    with pytest.raises(DropConfigError) as e:
        apply_drops(rare, [rule()], PACKS)
    assert "Oran" in str(e.value) and "Whitill" not in str(e.value)


def test_unmatched_rules_are_all_named():
    rare = table({"BOOMA": [["1/512", BADGE, "Weapons Silver Badge"]]})
    with pytest.raises(DropConfigError) as e:
        apply_drops(rare, [rule(), rule(enemy="DELSABER"), rule(difficulty="Hard")], PACKS)
    msg = str(e.value)
    assert "DELSABER" in msg and "Hard" in msg and msg.count("\n") == 2


def test_name_suffix_x0_is_ignored_when_matching():
    rare = table({"BOOMA": [["1/1024", 200705, "Photon Sphere x0"]]})
    out, _ = apply_drops(rare, [rule(old_item="Photon Sphere", rate="1/1024")], PACKS)
    assert out["Normal"]["Episode1"]["Ultimate"]["Viridia"]["BOOMA"] == [["1/1024", MONO, EXP1]]


def test_only_the_normal_mode_is_edited():
    rare = table({"BOOMA": [["1/512", BADGE, "Weapons Silver Badge"]]})
    rare["Challenge"] = copy.deepcopy(rare["Normal"])
    out, _ = apply_drops(rare, [rule()], PACKS)
    assert out["Challenge"] == rare["Challenge"]


def test_each_pack_maps_to_its_own_code():
    rare = table({"SINOW_BERILL": [["1/256", 11776, "METEOR CUDGEL"]]}, episode="Episode2")
    out, _ = apply_drops(rare, [rule(pack="tri", episode=2, enemy="SINOW_BERILL", old_item="METEOR CUDGEL")], PACKS)
    assert out["Normal"]["Episode2"]["Ultimate"]["Viridia"]["SINOW_BERILL"] == [["1/512", TRI, EXP3]]


def test_test_drops_only_forest_normal():
    box = lambda: {"Box-Forest1": [["5/512", 1, "a"], ["1/512", 2, "b"], ["1/128", 3, "c"]],
                   "Box-Forest2": [["1/8", 1, "a"], ["1/8", 2, "b"], ["1/8", 3, "c"]],
                   "Box-Cave1": [["1/8", 1, "a"]], "BOOMA": [["1/8", 1, "a"]]}
    rare = {"Normal": {"Episode1": {d: {"Viridia": box()} for d in ("Normal", "Hard")},
                       "Episode2": {"Normal": {"Viridia": {"Box-Forest1": [["1/8", 1, "a"]]}}}}}
    out = apply_test_drops(rare, PACKS)
    v = out["Normal"]["Episode1"]["Normal"]["Viridia"]
    assert [e[1] for e in v["Box-Forest1"]] == [MONO, DI, TRI] and [e[1] for e in v["Box-Forest2"]] == [MONO, DI, TRI]
    assert [e[0] for e in v["Box-Forest1"]] == ["3/8", "1/2", "7/8"]
    assert v["Box-Cave1"] == box()["Box-Cave1"] and v["BOOMA"] == box()["BOOMA"]
    assert out["Normal"]["Episode1"]["Hard"] == rare["Normal"]["Episode1"]["Hard"]
    assert out["Normal"]["Episode2"] == rare["Normal"]["Episode2"]


# ---- against the real Return to Ragol tables ----

@pytest.fixture(scope="module")
def real_rare(ns, work, tmp_path_factory):
    from ragol.newserv import loads
    tmp = tmp_path_factory.mktemp("drops")
    ns.decode_rare(work / "itemrt.gsl", tmp / "r.json")
    return loads((tmp / "r.json").read_text(encoding="utf-8"))


@pytest.mark.needs_iso
@pytest.mark.needs_newserv
def test_real_tables_hold_the_three_rares_tovox_named(real_rare):
    n = real_rare["Normal"]
    for sid in SECTION_IDS:
        assert n["Episode1"]["Ultimate"][sid]["BOOMA"][0][2] == "Weapons Silver Badge"
        assert n["Episode1"]["Ultimate"][sid]["DELSABER"][0][2] == "DELSABER'S BUSTER"
        assert n["Episode2"]["Ultimate"][sid]["SINOW_BERILL"][0][2] == "METEOR CUDGEL"
    assert n["Episode1"]["Ultimate"]["Whitill"]["BOOMA"][0][0] == "1/256"  # the table already doubles it for Whitill


@pytest.mark.needs_iso
@pytest.mark.needs_newserv
def test_real_tables_change_only_the_three_enemies_on_ultimate(real_rare):
    out, reps = apply_drops(real_rare, load_drop_config(), PACKS)
    assert len(reps) == 30
    diff = []
    for mode, eps in out.items():
        for ep, diffs in eps.items():
            for d, secs in diffs.items():
                for sid, tbl in secs.items():
                    for key, ents in tbl.items():
                        if ents != real_rare[mode][ep][d][sid][key]:
                            diff.append((mode, ep, d, key))
    assert {(m, e, d, k) for m, e, d, k in diff} == {("Normal", "Episode1", "Ultimate", "BOOMA"),
                                                      ("Normal", "Episode1", "Ultimate", "DELSABER"),
                                                      ("Normal", "Episode2", "Ultimate", "SINOW_BERILL")}
    assert len(diff) == 30


@pytest.mark.needs_iso
@pytest.mark.needs_newserv
def test_real_rates_are_the_ones_tovox_asked_for(real_rare):
    out, _ = apply_drops(real_rare, load_drop_config(), PACKS)
    u1, u2 = out["Normal"]["Episode1"]["Ultimate"], out["Normal"]["Episode2"]["Ultimate"]
    for sid in SECTION_IDS:
        assert u1[sid]["BOOMA"] == [["1/256" if sid == "Whitill" else "1/512", MONO, EXP1]], sid
        assert u1[sid]["DELSABER"] == [["1/512", DI, EXP2]], sid
        assert u2[sid]["SINOW_BERILL"] == [["1/256" if sid == "Oran" else "1/512", TRI, EXP3]], sid


@pytest.mark.needs_iso
@pytest.mark.needs_newserv
def test_real_encode_keeps_the_rates_exactly(ns, work, tmp_path, real_rare):
    from fractions import Fraction
    from ragol.newserv import dumps_for_newserv, loads
    out, _ = apply_drops(real_rare, load_drop_config(), PACKS)
    (tmp_path / "m.json").write_text(dumps_for_newserv(out), encoding="utf-8")
    ns.encode_rare(tmp_path / "m.json", tmp_path / "m.gsl")
    ns.decode_rare(tmp_path / "m.gsl", tmp_path / "back.json")
    back = loads((tmp_path / "back.json").read_text(encoding="utf-8"))["Normal"]
    for r in load_drop_config():
        for sid, tbl in back[f"Episode{r.episode}"]["Ultimate"].items():
            stored = tbl[r.enemy][0]
            assert Fraction(stored[0]) == Fraction(r.section_rates.get(sid, r.rate)), (r, sid, stored)
