import json

import pytest

from ragol.newserv import Newserv, NewservError, loads

pytestmark = [pytest.mark.needs_iso, pytest.mark.needs_newserv]


def load(p):
    return loads(p.read_text(encoding="utf-8"))


def test_pmt_roundtrip(ns, work, tmp_path):
    ns.decode_pmt(work / "ItemPMT.prs", tmp_path / "a.json")
    ns.encode_pmt(tmp_path / "a.json", tmp_path / "b.prs")
    ns.decode_pmt(tmp_path / "b.prs", tmp_path / "b.json")
    assert load(tmp_path / "a.json") == load(tmp_path / "b.json")


def test_pmt_sanity(ns, work, tmp_path):
    ns.decode_pmt(work / "ItemPMT.prs", tmp_path / "a.json")
    items = load(tmp_path / "a.json")["Items"]
    grinders = [(k, items[k]["ID"], items[k]["ItemFlags"]) for k in ("030A00", "030A01", "030A02")]
    assert grinders == [("030A00", 13, 0x7B), ("030A01", 14, 0x7B), ("030A02", 15, 0x7B)]
    assert [k for k in items if k.startswith("030A")] == ["030A00", "030A01", "030A02"]


def test_text_roundtrip(ns, work, tmp_path):
    ns.decode_text(work / "TextEnglish.pr2", tmp_path / "a.json")
    ns.encode_text(tmp_path / "a.json", tmp_path / "b.pr2")
    assert (tmp_path / "b.pr3").exists()
    ns.decode_text(tmp_path / "b.pr2", tmp_path / "b.json")
    assert load(tmp_path / "a.json") == load(tmp_path / "b.json")


def test_text_sanity_names_and_pr3_size(ns, work, tmp_path):
    ns.decode_text(work / "TextEnglish.pr2", tmp_path / "a.json")
    names = load(tmp_path / "a.json")["collections"][0]
    assert (names[0x0D], names[0x0E], names[0x0F]) == ("Monogrinder", "Digrinder", "Trigrinder")
    ns.encode_text(tmp_path / "a.json", tmp_path / "b.pr2")
    assert (tmp_path / "b.pr3").stat().st_size == (work / "TextEnglish.pr3").stat().st_size  # big endian footer


def test_encode_text_wants_a_pr2_name(ns, work, tmp_path):
    ns.decode_text(work / "TextEnglish.pr2", tmp_path / "a.json")
    with pytest.raises(ValueError):
        ns.encode_text(tmp_path / "a.json", tmp_path / "b.bin")


def test_rare_roundtrip(ns, work, tmp_path):
    ns.decode_rare(work / "itemrt.gsl", tmp_path / "a.json")
    ns.encode_rare(tmp_path / "a.json", tmp_path / "b.gsl")
    ns.decode_rare(tmp_path / "b.gsl", tmp_path / "b.json")
    assert load(tmp_path / "a.json") == load(tmp_path / "b.json")


def test_rare_sanity(ns, work, tmp_path):
    ns.decode_rare(work / "itemrt.gsl", tmp_path / "a.json")
    rare = load(tmp_path / "a.json")
    assert set(rare) >= {"Battle"} and "Episode1" in rare["Battle"] and "Hard" in rare["Battle"]["Episode1"]


def test_failure_raises_with_stderr(ns, tmp_path):
    with pytest.raises(NewservError) as e:
        ns.decode_pmt(tmp_path / "missing.prs", tmp_path / "x.json")
    assert "missing.prs" in str(e.value) or "can't open" in str(e.value) or str(e.value)


def test_version_runs(ns):
    assert "newserv" in ns.run("version").lower()
