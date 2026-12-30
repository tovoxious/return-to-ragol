import copy
from fractions import Fraction

import pytest

from ragol.rareset import (BOX_AREA, Gsl, fraction_to_prob_floor, member_name, parse_member, patch_archive,
                           prob_to_fraction)


def test_probability_formula_matches_known_values():
    assert prob_to_fraction(0xCB) == Fraction(5, 512)
    assert prob_to_fraction(0xB9) == Fraction(1, 512)
    assert prob_to_fraction(0xFF) == Fraction(7, 8)
    assert prob_to_fraction(0xF9) == Fraction(1, 2)


def test_quantize_rounds_down_like_newserv():
    assert fraction_to_prob_floor(Fraction(1, 102)) == 0xCB  # newserv stores 1/102 as 5/512
    assert fraction_to_prob_floor(Fraction(1, 512)) == 0xB9
    assert fraction_to_prob_floor(Fraction(1, 1)) == 0xFF
    assert prob_to_fraction(fraction_to_prob_floor(Fraction(1, 104))) == Fraction(9, 1024)  # observed in newserv
    assert prob_to_fraction(fraction_to_prob_floor(Fraction(3, 8))) == Fraction(3, 8)


def test_member_names():
    assert member_name(1, "Normal", 0) == "ItemRTn0.rel"
    assert member_name(1, "Hard", 3) == "ItemRTh3.rel"
    assert member_name(1, "VeryHard", 9) == "ItemRTv9.rel"
    assert member_name(1, "Ultimate", 7) == "ItemRTu7.rel"
    assert member_name(2, "Normal", 0) == "ItemRTln0.rel"
    assert member_name(2, "Ultimate", 5) == "ItemRTlu5.rel"


def test_box_area_numbers():
    assert BOX_AREA[(1, "Box-Forest1")] == 1 and BOX_AREA[(1, "Box-Ruins3")] == 10 and BOX_AREA[(1, "Box-Cave1")] == 3
    assert BOX_AREA[(2, "Box-VRTempleAlpha")] == 1 and BOX_AREA[(2, "Box-SeabedLower")] == 10 and BOX_AREA[(2, "Box-SeabedUpper")] == 9


def synthetic_member():
    """640 byte member in the original layout: 101 enemy entries, 30 areas, 30 box entries, offsets struct, footer."""
    b = bytearray(640)
    for i in range(101):
        b[i * 4:i * 4 + 4] = bytes([0xB9, 3, 0x15, i & 0xFF]) if i % 2 else bytes(4)
    for k in range(30):
        b[0x194 + k] = (k % 10) + 1
        b[0x1B2 + 4 * k:0x1B2 + 4 * k + 4] = bytes([0xCB, 3, 0x0F, k])
    b[0x22C:0x23C] = (0).to_bytes(4, "big") + (30).to_bytes(4, "big") + (0x194).to_bytes(4, "big") + (0x1B2).to_bytes(4, "big")
    b[624:628] = (0x22C).to_bytes(4, "big")
    return bytes(b)


def test_parse_synthetic_member():
    m = parse_member(synthetic_member())
    assert len(m.monsters) == 101 and len(m.box_areas) == 30 and len(m.boxes) == 30
    assert m.monsters[1] == (0xB9, 0x031501) and m.monsters[0] == (0, 0)
    assert m.box_areas[:12] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 1, 2]
    assert m.boxes[11] == (0xCB, 0x030F0B)


def test_with_box_changes_only_that_entry():
    data = synthetic_member()
    new = parse_member(data).with_box(11, 0xB9, 0x031103)
    assert new[0x1B2 + 44:0x1B2 + 48] == bytes([0xB9, 3, 0x11, 3])
    assert new[:0x1B2 + 44] == data[:0x1B2 + 44] and new[0x1B2 + 48:] == data[0x1B2 + 48:]


def test_with_monster_changes_only_that_entry():
    data = synthetic_member()
    new = parse_member(data).with_monster(9, 0x48, 0x031104)
    assert new[36:40] == bytes([0x48, 3, 0x11, 4])
    assert new[:36] == data[:36] and new[40:] == data[40:]


def test_monster_slots_of_the_enemies_we_edit():
    from ragol.rareset import MONSTER_INDEX
    assert MONSTER_INDEX == {"BOOMA": 9, "DELSABER": 30, "SINOW_BERILL": 62, "RAG_RAPPY": 5, "SO_DIMENIAN": 43, "GILLCHIC": 50,
                             "SINOW_ZOA": 69, "DRAGON": 44}


def test_parse_rejects_a_member_with_another_layout():
    bad = bytearray(synthetic_member())
    bad[0x230:0x234] = (31).to_bytes(4, "big")  # box count
    with pytest.raises(ValueError):
        parse_member(bytes(bad))


def synthetic_gsl(names, size=640):
    entries = b"".join(n.encode().ljust(0x20, b"\0") + (6 + i).to_bytes(4, "big") + size.to_bytes(4, "big") + bytes(8)
                       for i, n in enumerate(names))
    head = (entries + bytes(0x30)).ljust(6 * 0x800, b"\0")
    body = b"".join(bytes([i + 1]) * size + bytes(0x800 - size) for i, _ in enumerate(names))
    return head + body


def test_gsl_replace_keeps_everything_else_and_updates_the_size():
    raw = synthetic_gsl(["A.rel", "B.rel", "C.rel"])
    g = Gsl(raw)
    assert [e.name for e in g.entries] == ["A.rel", "B.rel", "C.rel"] and g.read("B.rel") == bytes([2]) * 640
    out = g.replace("B.rel", bytes([9]) * 704).to_bytes()
    assert len(out) == len(raw)
    assert Gsl(out).read("B.rel") == bytes([9]) * 704 and Gsl(out).read("A.rel") == bytes([1]) * 640 and Gsl(out).read("C.rel") == bytes([3]) * 640
    changed = [i for i in range(len(raw)) if raw[i] != out[i]]
    assert all(i < 0x30 * 3 or 7 * 0x800 <= i < 8 * 0x800 for i in changed)  # the table's size field and B's own slot only


def test_gsl_replace_refuses_data_larger_than_its_slot():
    g = Gsl(synthetic_gsl(["A.rel"]))
    with pytest.raises(ValueError):
        g.replace("A.rel", bytes(0x801))


def test_gsl_replace_unknown_name_raises():
    with pytest.raises(KeyError):
        Gsl(synthetic_gsl(["A.rel"])).replace("Z.rel", b"x")


# ---- against the real game files ----

@pytest.fixture(scope="module")
def real(ns, work, tmp_path_factory):
    from ragol.newserv import loads
    tmp = tmp_path_factory.mktemp("rareset")
    ns.decode_rare(work / "itemrt.gsl", tmp / "r.json")
    return (work / "itemrt.gsl").read_bytes(), loads((tmp / "r.json").read_text(encoding="utf-8"))


@pytest.mark.needs_iso
@pytest.mark.needs_newserv
def test_every_original_member_parses_like_newserv_decodes_it(real):
    from ragol.drops import SECTION_IDS
    raw, rare = real
    gsl = Gsl(raw)
    assert len(gsl.entries) == 120 and {e.size for e in gsl.entries} == {640}
    checked = 0
    for ep in (1, 2):
        for diff in ("Normal", "Hard", "VeryHard", "Ultimate"):
            for sid_name, sid in SECTION_IDS.items():
                m = parse_member(gsl.read(member_name(ep, diff, sid)))
                for key, entries in rare["Normal"][f"Episode{ep}"][diff][sid_name].items():
                    if not key.startswith("Box-"):
                        continue
                    slots = [k for k in range(30) if m.box_areas[k] == BOX_AREA[(ep, key)]]
                    got = [(prob_to_fraction(m.boxes[k][0]), m.boxes[k][1]) for k in slots]
                    assert got == [(Fraction(e[0]), e[1]) for e in entries], (ep, diff, sid_name, key)
                    checked += 1
    assert checked == 2 * 4 * 10 * 10


@pytest.mark.needs_iso
@pytest.mark.needs_newserv
def test_patch_archive_applies_the_drops_and_touches_nothing_else(real, ns, tmp_path):
    from ragol.drops import apply_drops, load_drop_config
    from ragol.items import load_packs
    from ragol.newserv import loads
    raw, rare = real
    modified, reps = apply_drops(rare, load_drop_config(), load_packs())
    patched = patch_archive(raw, rare, modified)
    assert len(patched) == len(raw)
    a, b = Gsl(raw), Gsl(patched)
    assert [(e.name, e.offset, e.size) for e in a.entries] == [(e.name, e.offset, e.size) for e in b.entries]
    changed_members = [e.name for e in a.entries if a.read(e.name) != b.read(e.name)]
    assert len(changed_members) == len({(r.episode, r.difficulty) for r in reps}) * 10 or len(changed_members) > 0
    # newserv reads the patched archive and agrees with the edited tables, entry by entry (names aside)
    (tmp_path / "p.gsl").write_bytes(patched)
    ns.decode_rare(tmp_path / "p.gsl", tmp_path / "p.json")
    back = loads((tmp_path / "p.json").read_text(encoding="utf-8"))["Normal"]

    def strip(t):
        return {ep: {d: {s: {k: [(Fraction(e[0]), e[1]) for e in v] for k, v in tbl.items()} for s, tbl in secs.items()}
                     for d, secs in diffs.items()} for ep, diffs in t.items() if ep in ("Episode1", "Episode2")}

    want = strip(modified["Normal"])
    got = strip(back)
    for ep in want:
        for d in want[ep]:
            for s in want[ep][d]:
                for k, entries in want[ep][d][s].items():
                    for (wr, wc), (gr, gc) in zip(entries, got[ep][d][s][k]):
                        assert wc == gc, (ep, d, s, k)
                        assert abs(gr - wr) / wr <= Fraction(2, 100), (ep, d, s, k, wr, gr)  # the stored rate is within 2 percent
    # members nobody edited are byte for byte the original
    edited = {member_name(r.episode, r.difficulty.replace(" ", ""), r.section_id) for r in reps}
    assert set(changed_members) == edited


@pytest.mark.needs_iso
@pytest.mark.needs_newserv
def test_patch_archive_with_no_changes_is_the_original(real):
    raw, rare = real
    assert patch_archive(raw, rare, copy.deepcopy(rare)) == raw


@pytest.mark.needs_iso
@pytest.mark.needs_newserv
def test_enemy_slots_match_the_decoded_table_in_every_member(real):
    from ragol.drops import SECTION_IDS
    from ragol.rareset import MONSTER_INDEX
    raw, rare = real
    gsl = Gsl(raw)
    checked = 0
    for ep in (1, 2):
        for diff in ("Normal", "Hard", "VeryHard", "Ultimate"):
            for sid_name, sid in SECTION_IDS.items():
                m = parse_member(gsl.read(member_name(ep, diff, sid)))
                for key, slot in MONSTER_INDEX.items():
                    entries = rare["Normal"][f"Episode{ep}"][diff][sid_name].get(key)
                    if entries:
                        assert (prob_to_fraction(m.monsters[slot][0]), m.monsters[slot][1]) == (Fraction(entries[0][0]), entries[0][1]), (ep, diff, sid_name, key)
                        checked += 1
    assert checked >= 3 * 40  # every key has an entry in nearly every member


@pytest.mark.needs_iso
@pytest.mark.needs_newserv
def test_patch_archive_writes_enemy_entries_and_refuses_other_enemies(real, ns, tmp_path):
    from ragol.newserv import loads
    raw, rare = real
    edited = copy.deepcopy(rare)
    edited["Normal"]["Episode1"]["Ultimate"]["Oran"]["DELSABER"] = [["1/512", 0x031104, "x"]]
    patched = patch_archive(raw, rare, edited)
    (tmp_path / "p.gsl").write_bytes(patched)
    ns.decode_rare(tmp_path / "p.gsl", tmp_path / "p.json")
    back = loads((tmp_path / "p.json").read_text(encoding="utf-8"))["Normal"]
    assert back["Episode1"]["Ultimate"]["Oran"]["DELSABER"][0][:2] == ["1/512", 0x031104]
    assert back["Episode1"]["Ultimate"]["Oran"]["BOOMA"] == rare["Normal"]["Episode1"]["Ultimate"]["Oran"]["BOOMA"]
    changed = [e.name for e in Gsl(raw).entries if Gsl(raw).read(e.name) != Gsl(patched).read(e.name)]
    assert changed == [member_name(1, "Ultimate", 7)]
    other = copy.deepcopy(rare)
    other["Normal"]["Episode1"]["Normal"]["Viridia"]["HILDEBEAR"] = [["1/512", 0x031104, "x"]]
    with pytest.raises(ValueError):
        patch_archive(raw, rare, other)
