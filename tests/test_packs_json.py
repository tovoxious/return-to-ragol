import json

import pytest

from ragol.config import ROOT


def packs():
    return json.loads((ROOT / "data/packs.json").read_text())


def test_packs_json_fields():
    p = packs()
    assert [x["name"] for x in p["packs"]] == ["Rico's Blessing", "Elly's Grace", "Soul of Heathcliff"]
    assert [x["tier"] for x in p["packs"]] == [1, 2, 3]
    assert [x["cost"] for x in p["packs"]] == [16000, 32000, 48000]  # the shop pays one eighth: 2000, 4000, 6000
    assert int(p["item_flags"], 16) == 0xBB and (p["type"], p["skin"]) == (0, 0)  # model 0 and texture 0 in the ItemPMT: they look like a normal rare
    # No color escape in the names: the game colors an item yellow and draws its box red on its own when bit 0x80 of the
    # item flags is set (Magic Water 0xFA, Photon Drop 0xFA; Monomate 0x7F has it clear). Escapes in the name also widen the
    # item pickup popup, which sizes its box from the raw string.
    assert "name_color" not in p and p["item_flags"] and int(p["item_flags"], 16) & 0x80
    ids = [int(x["id"], 16) for x in p["packs"]]
    assert ids == [ids[0], ids[0] + 1, ids[0] + 2]
    assert int(p["host_class"], 16) in (0x0D, 0x0E, 0x10, 0x11, 0x12, 0x13)


def test_descriptions_fit_the_window():
    # M1 in game: the description window wraps after 20 characters ("Expands the Item Pac" + "k" overflowed)
    d = {x["key"]: x["description"] for x in packs()["packs"]}
    assert d["mono"] == ["Bestows additional", "space to the item", "pack. Can only be", "used once per", "character."]
    assert d["di"] == ["Further enhances", "your item pack.", "Receive Rico's", "Blessing first.", "Once per character."]
    assert d["tri"] == ["Maximizes the void.", "Accept Elly's Grace", "first. Once per", "character."]
    assert max(len(line) for v in d.values() for line in v) <= 20


@pytest.mark.needs_iso
@pytest.mark.needs_newserv
def test_codes_and_ids_unused(decoded_pmt, decoded_texts):
    p = packs()
    items = decoded_pmt["Items"]
    cls = int(p["host_class"], 16)
    host = [k for k in items if k.startswith(f"03{cls:02X}")]
    assert len(host) == p["first_subtype"]
    ids = [int(x["id"], 16) for x in p["packs"]]
    assert min(ids) > max(v["ID"] for v in items.values() if "ID" in v)
    for name, text in decoded_texts.items():
        assert len(text["collections"][0]) == min(ids), name  # the name collection ends right before our ids
        assert len(text["collections"][1]) <= min(ids), name
    for tier, x in enumerate(p["packs"]):
        assert f"03{cls:02X}{p['first_subtype'] + tier:02X}" not in items


def test_shop_payout_is_one_eighth_of_the_table_cost():
    # tovox's decision (2026-10-26): shops pay 2000 / 4000 / 6000. Measured in game (M1): a tool sells for Cost / 8.
    assert [x["cost"] // 8 for x in packs()["packs"]] == [2000, 4000, 6000]
    assert all(x["cost"] % 8 == 0 for x in packs()["packs"])


def test_names_fit_the_item_name_field():
    for x in packs()["packs"]:
        assert len(x["name"]) <= 18  # the longest existing item names are about this wide; checked in game
