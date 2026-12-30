"""The list of what RtR changed in the game program (ragol.dolchanges)."""
import struct
from pathlib import Path

import pytest

from ragol.dolchanges import (OWN_END, OWN_START, Change, Symbol, changes, classify, in_own_region, load_notes,
                              load_symbols, report, unexplained)

BASE = 0x80003100
TWO_FUNCTIONS = [Symbol(BASE, 0x40, "first"), Symbol(BASE + 0x40, 0xC0, "second")]


def make_dol(body: bytes, address: int = BASE) -> bytes:
    header = bytearray(0x100)
    for at, value in ((0x00, 0x100), (0x48, address), (0x90, len(body))):
        struct.pack_into(">I", header, at, value)
    return bytes(header) + body


def patch(dol: bytes, words: dict[int, int]) -> bytes:
    out = bytearray(dol)
    for at, value in words.items():
        struct.pack_into(">I", out, 0x100 + at, value)
    return bytes(out)


def test_changes_are_grouped_by_function():
    a = make_dol(b"\0" * 256)
    b = patch(a, {0x10: 1, 0x14: 1, 0x80: 1})
    found = changes(a, b, TWO_FUNCTIONS)
    assert [c.words for c in found] == [2, 1]
    assert [c.function for c in found] == ["first", "second"]
    assert [c.address for c in found] == [BASE + 0x10, BASE + 0x80]


def test_no_change_gives_an_empty_list():
    a = make_dol(b"\0" * 256)
    assert changes(a, a, TWO_FUNCTIONS) == []


def test_a_word_no_symbol_covers_is_listed_by_address():
    a = make_dol(b"\0" * 256)
    found = changes(a, patch(a, {0x20: 1, 0x80: 1}), TWO_FUNCTIONS[:1] + [Symbol(BASE + 0x40, 0x10, "short")])
    assert [c.function for c in found] == ["first", f"{BASE + 0x80:#010x}"]


def test_our_words_and_others_in_one_function_stay_apart():
    a = make_dol(b"\0" * 256, 0x801B7F00)
    b = patch(a, {0x4C: 1, 0x50: 1})  # 0x801B7F4C is our hook, 0x801B7F50 is not
    found = changes(a, b, [Symbol(0x801B7F00, 0x100, "f")])
    assert [(c.words, c.category) for c in found] == [(1, "packs"), (1, "unknown")]


def test_known_hook_is_ours():
    assert classify(Change(0x801B7F4C, 1, "", "")) == "packs"


def test_our_region_has_sharp_ends():
    assert [in_own_region(Change(a, 1, "", "")) for a in (OWN_START - 4, OWN_START, OWN_END - 4, OWN_END)] == [
        False, True, True, False]


def test_release_words_are_known():
    assert classify(Change(0x8012B980, 1, "", "")) == "release"  # PSYCHO WAND Foie, data/changes/1.2.3c7.json
    assert classify(Change(0x8010E678, 1, "", "")) == "release"  # S-Rank names, data/changes/1.3.2c8.json
    assert classify(Change(0x80010408, 1, "", "")) == "unknown"


def test_words_for_one_disc_need_an_explanation():
    # data/changes/1.3.4c8.json copies these from the other disc, so they are Return to Ragol's own changes
    assert classify(Change(0x80353220, 1, "", "")) == "unknown"  # Decoction, now on the Native disc too
    assert classify(Change(0x8043EDA0, 1, "", "")) == "unknown"  # ragol.org, now on the Widescreen disc too


def test_symbols_file(tmp_path):
    f = tmp_path / "symbols.txt"
    f.write_text("b = .text:0x80000010; // type:function size:0x20 scope:global\n"
                 "a = .data:0x80000000; // type:object size:0x8 scope:local\nnot a symbol\n", encoding="utf-8")
    assert load_symbols(f) == [Symbol(0x80000000, 8, "a"), Symbol(0x80000010, 0x20, "b")]


NOTE = {"title": "Freeze", "what": "Changes the freeze chance.", "pc": "port it", "addresses": ["80010408"]}


def test_report_names_what_nobody_explained():
    found = [Change(0x80010408, 2, "freeze", "unknown"), Change(0x80010500, 1, "other", "unknown")]
    text = report(found, [NOTE])
    assert "Changes the freeze chance." in text
    assert "1 of them not explained" in text
    assert "0x80010500" in text.split("### Not explained yet")[1]
    assert "Not explained yet" not in report(found[:1], [NOTE])


def test_report_adds_what_the_other_disc_changes():
    note = {**NOTE, "title": "Decoction", "what": "Resets materials.", "addresses": ["80010500"]}
    text = report([], [NOTE], [Change(0x80010500, 3, "effect", "unknown"), Change(0x80010600, 1, "x", "unknown")], [note])
    wide = text.split("## Where the Widescreen disc differs from the Native disc")[1]
    assert "4 words in 2 places, 1 of them not explained" in wide
    assert "Resets materials." in wide
    assert "0x80010600" in wide.split("### Not explained yet")[1]
    assert "Widescreen disc differs" not in report([], [NOTE])


@pytest.mark.parametrize("key", ["groups", "wide_groups"])
def test_no_address_is_explained_twice(key):
    addresses = [a for g in load_notes(key=key) for a in g["addresses"]]
    assert addresses and len(addresses) == len(set(addresses))


ROOT = Path(__file__).resolve().parent.parent


ORIGINAL = ROOT / "build/orig-disc/PSO-Plus-USA-Rev2.iso"
NATIVE, WIDE = ROOT / "releases/RtR-1.3.4c8-Native.iso", ROOT / "releases/RtR-1.3.4c8-Wide.iso"


def real_changes(old: Path, new: Path) -> list[Change]:
    from ragol.iso import GcIso

    symbols = ROOT / "build/pc-spike-tools/psov3-symbols.txt"
    for p in (old, new, symbols):
        if not p.exists():
            pytest.skip(f"missing: {p}")
    return changes(GcIso(old).read("PsoV3.dol"), GcIso(new).read("PsoV3.dol"), load_symbols(symbols))


def test_the_widescreen_disc_is_listed_too():
    found = real_changes(NATIVE, WIDE)
    assert (sum(c.words for c in found), len(found)) == (1772, 334)
    assert {int(a, 16) for g in load_notes(key="wide_groups") for a in g["addresses"]} == {c.address for c in found}


def test_totals_match_the_design():
    found = real_changes(ORIGINAL, NATIVE)
    assert sum(c.words for c in found) == 3275
    assert sum(c.words for c in found if c.category == "packs" and in_own_region(c)) == 2451
    assert len([c for c in found if not in_own_region(c)]) == 207  # two data items share the name @87
    assert unexplained(found, load_notes()) == []
    listed = {int(a, 16) for g in load_notes() for a in g["addresses"]}
    assert listed == {c.address for c in found if c.category == "unknown"}  # no note is out of date
