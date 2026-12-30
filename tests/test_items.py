import copy
import json

import pytest

from ragol.items import add_pack_tools, load_packs


def entry(id_, cost=80000, flags=0xFA, skin=0, type_=0, amount=0):
    return {"Amount": amount, "Cost": cost, "ID": id_, "ItemFlags": flags, "Skin": skin, "TeamPoints": 0, "Tech": 0, "Type": type_}


def synthetic():
    return {"ArmorSaleDivisor": 0.8, "Items": {
        "000000": {"ATA": 10, "ATARequired": 60, "ATPMax": 7},
        "030A00": entry(13, 5000, 0x7B, 2, 2, 1),
        "031100": entry(38), "031101": entry(39), "031102": entry(40),
        "031300": entry(119),
    }}


def test_load_packs_converts_hex_strings():
    p = load_packs()
    assert p["host_class"] == 0x11 and p["first_subtype"] == 3 and p["item_flags"] == 0xBB
    assert [x["id"] for x in p["packs"]] == [0x33F, 0x340, 0x341]
    assert [x["cost"] for x in p["packs"]] == [16000, 32000, 48000]


def test_appends_three_entries():
    out = add_pack_tools(synthetic(), load_packs())
    keys = [k for k in out["Items"] if k.startswith("0311")]
    assert keys == ["031100", "031101", "031102", "031103", "031104", "031105"]
    assert out["Items"]["031103"] == {"Amount": 0, "Cost": 16000, "ID": 0x33F, "ItemFlags": 0xBB, "Skin": 0, "TeamPoints": 0, "Tech": 0, "Type": 0}  # model 0, texture 0: like a normal rare
    assert out["Items"]["031104"]["Cost"] == 32000 and out["Items"]["031104"]["ID"] == 0x340
    assert out["Items"]["031105"]["Cost"] == 48000 and out["Items"]["031105"]["ID"] == 0x341


def test_everything_else_unchanged():
    orig = synthetic()
    snapshot = copy.deepcopy(orig)
    out = add_pack_tools(orig, load_packs())
    assert orig == snapshot  # the input is not modified
    assert {k: v for k, v in out["Items"].items() if k not in ("031103", "031104", "031105")} == snapshot["Items"]
    assert {k: v for k, v in out.items() if k != "Items"} == {k: v for k, v in snapshot.items() if k != "Items"}


def test_new_entries_sit_in_code_order():
    keys = list(add_pack_tools(synthetic(), load_packs())["Items"])
    assert keys == sorted(keys)


def test_double_apply_raises():
    once = add_pack_tools(synthetic(), load_packs())
    with pytest.raises(ValueError):
        add_pack_tools(once, load_packs())


def test_wrong_class_size_raises():
    pmt = synthetic()
    del pmt["Items"]["031102"]
    with pytest.raises(ValueError):
        add_pack_tools(pmt, load_packs())


@pytest.mark.needs_iso
@pytest.mark.needs_newserv
def test_real_pmt_encodes(ns, work, decoded_pmt, tmp_path):
    packs = load_packs()
    modified = add_pack_tools(decoded_pmt, packs)
    (tmp_path / "m.json").write_text(json.dumps(modified), encoding="utf-8")
    ns.encode_pmt(tmp_path / "m.json", tmp_path / "m.prs")
    ns.decode_pmt(tmp_path / "m.prs", tmp_path / "m2.json")
    back = json.loads((tmp_path / "m2.json").read_text(encoding="utf-8"))
    for key, want in [("031103", 16000), ("031104", 32000), ("031105", 48000)]:
        assert back["Items"][key]["Cost"] == want and back["Items"][key]["ItemFlags"] == 0xBB
    others = {k: v for k, v in back["Items"].items() if k not in ("031103", "031104", "031105")}
    assert others == decoded_pmt["Items"]
    assert {k: v for k, v in back.items() if k != "Items"} == {k: v for k, v in decoded_pmt.items() if k != "Items"}
