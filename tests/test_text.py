import copy
import json

import pytest

from ragol.items import load_packs
from ragol.text import DESC_COLLECTION, LANGUAGE_FILES, MAX_DESC_LINE, NAME_COLLECTION, add_pack_text, display_name


def tiny_packs():
    return {"packs": [
        {"name": "Monopack", "id": 5, "description": ["Expands the Item Pack", "from 30 to 35 items."]},
        {"name": "Dipack", "id": 6, "description": ["Expands the Item Pack", "from 35 to 40 items."]},
        {"name": "Tripack", "id": 7, "description": ["Expands the Item Pack", "from 40 to 45 items."]},
    ]}


def tiny_text(names=5, descs=3):
    return {"keyboard_selector_width": 21, "keyboards": [[[1, 2]]],
            "collections": [[f"n{i}" for i in range(names)], [f"d{i}" for i in range(descs)], ["other", "text"]]}


def test_collection_indexes():
    assert (NAME_COLLECTION, DESC_COLLECTION) == (0, 1)
    assert LANGUAGE_FILES == ("TextJapanese.pr2", "TextEnglish.pr2", "TextGerman.pr2", "TextFrench.pr2", "TextSpanish.pr2")


def test_names_and_descriptions_written():
    out = add_pack_text(tiny_text(), tiny_packs())
    names, descs = out["collections"][0], out["collections"][1]
    assert names[5:8] == ["Monopack", "Dipack", "Tripack"] and len(names) == 8
    assert descs[5] == "Expands the Item Pack\nfrom 30 to 35 items." and len(descs) == 8
    assert descs[3:5] == ["", ""]  # the gap between the old end and our ids is padded with empty text


def test_collections_end_exactly_at_the_last_pack_id():
    out = add_pack_text(tiny_text(names=2, descs=0), tiny_packs())
    assert len(out["collections"][0]) == 8 and len(out["collections"][1]) == 8
    assert out["collections"][0][:2] == ["n0", "n1"] and out["collections"][0][2:5] == ["", "", ""]


def test_names_get_the_color_escape_only_when_packs_json_asks_for_one():
    out = add_pack_text(tiny_text(), dict(tiny_packs(), name_color=6))
    assert out["collections"][0][5:8] == ["\tC6Monopack\tC7", "\tC6Dipack\tC7", "\tC6Tripack\tC7"]
    assert display_name({"name": "X"}, {}) == "X"
    assert display_name({"name": "X"}, {"name_color": 7}) == "\tC7X\tC7"
    assert display_name({"name": "X"}, {"name_color": 7, "name_reset": False}) == "\tC7X"


def test_the_real_pack_names_are_plain():
    packs = load_packs()
    assert [display_name(p, packs) for p in packs["packs"]] == ["Rico's Blessing", "Elly's Grace", "Soul of Heathcliff"]


def test_other_text_unchanged():
    orig = tiny_text()
    snapshot = copy.deepcopy(orig)
    out = add_pack_text(orig, tiny_packs())
    assert orig == snapshot
    assert out["collections"][0][:5] == snapshot["collections"][0] and out["collections"][1][:3] == snapshot["collections"][1]
    assert out["collections"][2:] == snapshot["collections"][2:]
    assert {k: v for k, v in out.items() if k != "collections"} == {k: v for k, v in snapshot.items() if k != "collections"}


def test_occupied_slot_raises():
    text = tiny_text(names=7, descs=3)  # name slots 5 and 6 are taken
    with pytest.raises(ValueError):
        add_pack_text(text, tiny_packs())
    once = add_pack_text(tiny_text(), tiny_packs())
    with pytest.raises(ValueError):
        add_pack_text(once, tiny_packs())  # applying twice


def test_description_lines_fit():
    # In game (M1) the window wraps after 20 characters; the longest existing tool line is 20 as well.
    for pack in load_packs()["packs"]:
        for line in pack["description"]:
            assert len(line) <= MAX_DESC_LINE, line
    assert MAX_DESC_LINE == 20


@pytest.mark.needs_iso
@pytest.mark.needs_newserv
def test_existing_tool_descriptions_stay_within_the_known_width(decoded_texts):
    descs = decoded_texts["TextEnglish.pr2"]["collections"][1]
    assert max(len(line) for i in (13, 14, 15) for line in descs[i].split("\n")) == 17
    assert max(len(line) for d in descs for line in d.split("\n")) >= 20


@pytest.mark.needs_iso
@pytest.mark.needs_newserv
def test_all_languages_have_pack_text(ns, work, decoded_texts, tmp_path):
    packs = load_packs()
    ids = [p["id"] for p in packs["packs"]]
    for fname in LANGUAGE_FILES:
        out = add_pack_text(decoded_texts[fname], packs)
        j = tmp_path / (fname + ".json")
        j.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        ns.encode_text(j, tmp_path / fname)
        ns.decode_text(tmp_path / fname, tmp_path / (fname + ".back.json"))
        back = json.loads((tmp_path / (fname + ".back.json")).read_text(encoding="utf-8"))
        assert [back["collections"][0][i] for i in ids] == ["Rico's Blessing", "Elly's Grace", "Soul of Heathcliff"], fname
        assert back["collections"][1][ids[0]].startswith("Bestows additional\nspace to the item"), fname
        assert len(back["collections"][0]) == ids[-1] + 1 and len(back["collections"][1]) == ids[-1] + 1, fname
        # nothing else changed
        orig = decoded_texts[fname]["collections"]
        assert back["collections"][0][:ids[0]] == orig[0] and back["collections"][1][:len(orig[1])] == orig[1], fname
        assert back["collections"][2:] == orig[2:], fname


def test_add_item_text_extends_both_collections_and_refuses_an_occupied_slot():
    from ragol.text import add_item_text
    text = tiny_text(names=5, descs=3)
    out = add_item_text(text, [(6, "SRANK", "Line one\nline two"), (5, "OTHER", "x")])
    assert out["collections"][0] == ["n0", "n1", "n2", "n3", "n4", "OTHER", "SRANK"]
    assert out["collections"][1] == ["d0", "d1", "d2", "", "", "x", "Line one\nline two"]
    assert out["collections"][2:] == text["collections"][2:] and text["collections"][0] == [f"n{i}" for i in range(5)]
    with pytest.raises(ValueError):
        add_item_text(text, [(4, "TAKEN", "")])  # name slot 4 holds n4


def test_languages():
    from ragol.text import LANGUAGES
    assert LANGUAGES == tuple(f.removesuffix(".pr2") for f in LANGUAGE_FILES)
