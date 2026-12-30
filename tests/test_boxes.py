"""Event boxes (ragol/boxes.py): whole UnwrapTables written from the change list."""

import pytest

from ragol import boxes, release


def test_the_1_3_0c8_boxes():
    ch = release.load_changes("1.3.0c8")
    by_box = {b.box: b for b in ch.boxes}
    assert {k: len(b.entries) for k, b in by_box.items()} == {"031502": 53, "031501": 61, "031500": 63}
    assert all(sum(w for _, _, w in b.entries) == 100 for b in ch.boxes)
    order = (by_box["031502"], by_box["031501"], by_box["031500"])
    assert [b.entries[-1][0] for b in order] == ["031000"] * 3
    assert [b.entries[-1][2] for b in order] == [33, 17, 17]
    weapons = {e.code for e in ch.s_ranks.entries if e.make != "plain"}
    in_boxes = [code for b in ch.boxes for code, _, _ in b.entries if code in weapons]
    assert sorted(in_boxes) == sorted(weapons)  # every S-Rank weapon in exactly one box


def test_the_1_3_0c8_boxes_as_tovox_changed_them():
    """tovox, 2026-12-05: 18 of the better Easter Egg S-Ranks move to the Christmas Present (8 of GMK's 12 class weapons, 4 picked
    at random stay, so both boxes have some), and everything the 1.2.3c7 Easter Egg and Christmas Present gave stays in them: the
    items with no other source at 2/100 each, the other regular Easter Egg weapons at 1/100, God/TP at 3/100 like the other God
    units, magic rock "Heart Key" at 2/100 like the other stones (it is in the Easter Egg too). Photon Drop 17/100 in both."""
    by_box = {b.box: {code: w for code, _, w in b.entries} for b in release.load_changes("1.3.0c8").boxes}
    egg, xmas = by_box["031501"], by_box["031500"]
    moved = {"007503", "007D04", "007803", "00A602", "007C03", "007C04", "007A03", "007F03",  # class weapons
             "00800D", "007903", "007D10", "007B0B", "00A60C", "007D0D", "007608", "00760D", "007D0A", "007A04"}
    assert len(moved) == 18 and all(xmas.get(c) == 1 for c in moved) and not moved & set(egg)
    assert all(egg.get(c) == 1 for c in ("007904", "007B04", "007102", "007202"))  # SUMMIT MOON, MAGICAL PIECE, ZANBA, S-RED'S BLADE
    back = ("001600", "002B00", "003100", "005200", "005500", "005900", "008A02", "00A400", "031210")
    assert all(egg.get(c) == 2 for c in back) and xmas["010231"] == xmas["010232"] == 2  # and RICO'S GLASSES, RICO'S EARRING
    kept = ("000F03", "003500", "003700", "004700", "004800", "004A00", "006100")  # SONIC KNUCKLE, CRAZY TUNE, WOK OF AKIKO'S SHOP, ...
    assert all(egg.get(c) == 1 for c in kept) and xmas["010317"] == 3 and xmas["030E07"] == egg["030E07"] == 2


def test_table_sha256_ignores_key_order():
    assert boxes.table_sha256([{"Item": 1, "Probability": 2}]) == boxes.table_sha256([{"Probability": 2, "Item": 1}])
    assert boxes.table_sha256([{"Item": 1, "Probability": 2}]) != boxes.table_sha256([{"Item": 1, "Probability": 3}])


NAMES = ["Saber", "Photon Drop", "ROBOCHAO", "DRAGON SLAYER"]


def _pmt():
    return {"Items": {"031000": {"ID": 1}, "0228": {"ID": 2}, "007104": {"ID": 3}},
            "UnwrapTables": [[{"Item": 0x031000, "Probability": 100}], [], []]}


def _change(entries, sha=None, box="031500"):
    return boxes.BoxChange(box=box, name="Christmas Present", base_sha256=sha or boxes.table_sha256(_pmt()["UnwrapTables"][0]),
                           entries=tuple(entries))


def test_a_box_is_replaced_whole():
    new, problems = boxes.apply_boxes(_pmt(), NAMES, (_change([("007104", "DRAGON SLAYER", 40), ("031000", "Photon Drop", 60)]),))
    assert problems == []
    assert new["UnwrapTables"][0] == [{"Item": 0x007104, "Probability": 40}, {"Item": 0x031000, "Probability": 60}]
    assert _pmt()["UnwrapTables"][0] == [{"Item": 0x031000, "Probability": 100}]


def test_a_changed_base_table_is_a_problem():
    assert boxes.apply_boxes(_pmt(), NAMES, (_change([("031000", "Photon Drop", 100)], sha="0" * 64),))[1]


def test_weights_must_add_up_to_100_and_fit_a_byte():
    assert boxes.apply_boxes(_pmt(), NAMES, (_change([("031000", "Photon Drop", 99)]),))[1]
    assert boxes.apply_boxes(_pmt(), NAMES, (_change([("031000", "Photon Drop", 300), ("007104", "DRAGON SLAYER", -200)]),))[1]


def test_names_are_checked_and_mags_use_the_four_digit_key():
    assert boxes.item_name(_pmt(), NAMES, "022800") == "ROBOCHAO" and boxes.item_name(_pmt(), NAMES, "0102FF") is None
    assert boxes.apply_boxes(_pmt(), NAMES, (_change([("022800", "ROBOCHAO", 50), ("031000", "Photon Drop", 50)]),))[1] == []
    assert boxes.apply_boxes(_pmt(), NAMES, (_change([("022800", "CHAO", 50), ("031000", "Photon Drop", 50)]),))[1]
    assert boxes.apply_boxes(_pmt(), NAMES, (_change([("0102FF", "X", 50), ("031000", "Photon Drop", 50)]),))[1]


def test_boxes_on_the_1_2_3c7_base(base_1_2_3c7):
    from ragol import srank
    ch = release.load_changes("1.3.0c8")
    names = base_1_2_3c7["texts"]["TextEnglish"]["collections"][0]
    rows, _ = srank.apply_rows(base_1_2_3c7["pmt"], names, ch.s_ranks)
    texts, _ = srank.apply_texts(base_1_2_3c7["texts"], base_1_2_3c7["pmt"], ch.s_ranks)
    new, problems = boxes.apply_boxes(rows, texts["TextEnglish"]["collections"][0], ch.boxes)
    assert problems == []
    tables = new["UnwrapTables"]
    assert [len(t) for t in tables] == [63, 61, 53] and all(sum(e["Probability"] for e in t) == 100 for t in tables)
    assert [t[-1] for t in tables] == [{"Item": 0x031000, "Probability": p} for p in (17, 17, 33)]


def test_even_weights_add_up_to_100():
    assert boxes.even_weights(7) == [15, 15, 14, 14, 14, 14, 14]
    assert boxes.even_weights(1) == [100] and boxes.even_weights(3) == [34, 33, 33]
    assert all(sum(boxes.even_weights(n)) == 100 for n in range(1, 101))
    for bad in (0, 101):
        with pytest.raises(ValueError):
            boxes.even_weights(bad)


def test_test_box_changes_replace_the_box_as_it_stands_with_even_weights():
    pmt, names = _pmt(), NAMES + ["Christmas Present"]
    pmt["Items"]["031500"] = {"ID": 4}
    changes = boxes.test_box_changes(pmt, names, {"031500": [("007104", "DRAGON SLAYER"), ("022800", "ROBOCHAO")]})
    assert changes == (boxes.BoxChange("031500", "Christmas Present", boxes.table_sha256(pmt["UnwrapTables"][0]),
                                       (("007104", "DRAGON SLAYER", 50), ("022800", "ROBOCHAO", 50))),)
    new, problems = boxes.apply_boxes(pmt, names, changes)
    assert problems == [] and new["UnwrapTables"][0] == [{"Item": 0x007104, "Probability": 50}, {"Item": 0x022800, "Probability": 50}]
    wrong = boxes.test_box_changes(pmt, names, {"031500": [("007104", "GOD HAND")]})
    assert boxes.apply_boxes(pmt, names, wrong)[1]  # names are checked as for a release box


