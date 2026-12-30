import hashlib
from pathlib import Path

import pytest

from gcm_fixture import make_tiny_iso
from ragol import iso as iso_mod
from ragol.config import EXPECTED_SHA256
from ragol.iso import FstEntry, GcIso, reset_working_copy


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_path(p: Path) -> str:
    return sha256(p.read_bytes())


def tiny(tmp_path, name="t.iso", **kw):
    p = tmp_path / name
    make_tiny_iso(p, {"a.bin": b"A" * 100, "dir/b.bin": b"B" * 50, "dir/sub/c.bin": b"C" * 70}, **kw)
    return p


def test_tiny_read(tmp_path):
    p = tmp_path / "t.iso"
    make_tiny_iso(p, {"a.bin": b"A" * 100, "dir/b.bin": b"B" * 50})
    iso = GcIso(p)
    assert iso.read("dir/b.bin") == b"B" * 50 and iso.find("b.bin").size == 50


def test_header_fields_and_listing(tmp_path):
    iso = GcIso(tiny(tmp_path, disc_revision=2))
    assert (iso.game_id, iso.disc_revision) == ("GPOE8P", 2)
    assert [e.path for e in iso.files()] == ["a.bin", "dir/b.bin", "dir/sub/c.bin"]
    assert iso.find("dir/sub/c.bin").size == 70 and iso.find("c.bin").path == "dir/sub/c.bin"


def test_find_unknown_and_ambiguous(tmp_path):
    p = tmp_path / "t.iso"
    make_tiny_iso(p, {"x/same.bin": b"1", "y/same.bin": b"2"})
    iso = GcIso(p)
    with pytest.raises(KeyError):
        iso.find("nope.bin")
    with pytest.raises(KeyError):
        iso.find("same.bin")  # ambiguous basename
    assert iso.read("y/same.bin") == b"2"


def test_replace_smaller_in_place(tmp_path):
    p = tiny(tmp_path)
    before = GcIso(p).find("a.bin")
    iso = GcIso(p, writable=True)
    new = iso.replace("a.bin", b"N" * 40)
    assert new.offset == before.offset and new.size == 40
    again = GcIso(p)
    assert again.find("a.bin") == new and again.read("a.bin") == b"N" * 40
    assert again.read("dir/b.bin") == b"B" * 50


def test_replace_larger_appends_aligned(tmp_path):
    p = tiny(tmp_path)
    old_size = p.stat().st_size
    iso = GcIso(p, writable=True)
    new = iso.replace("a.bin", b"L" * 300)
    assert new.offset % 0x8000 == 0 and new.offset >= old_size and new.size == 300
    again = GcIso(p)
    assert again.read("a.bin") == b"L" * 300 and again.read("dir/sub/c.bin") == b"C" * 70


def test_second_append_goes_after_the_first(tmp_path):
    p = tiny(tmp_path)
    iso = GcIso(p, writable=True)
    a = iso.replace("a.bin", b"L" * 300)
    b = iso.replace("dir/b.bin", b"M" * 90)
    assert b.offset % 0x8000 == 0 and b.offset >= a.offset + a.size
    assert GcIso(p).read("a.bin") == b"L" * 300 and GcIso(p).read("dir/b.bin") == b"M" * 90


def test_replace_requires_writable(tmp_path):
    iso = GcIso(tiny(tmp_path))
    with pytest.raises(PermissionError):
        iso.replace("a.bin", b"x")


def test_replace_beyond_disc_capacity_raises(tmp_path, monkeypatch):
    p = tiny(tmp_path)
    monkeypatch.setattr(iso_mod, "DISC_CAPACITY", p.stat().st_size + 0x8000)
    iso = GcIso(p, writable=True)
    with pytest.raises(ValueError):
        iso.replace("a.bin", b"L" * 0x9000)
    assert GcIso(p).read("a.bin") == b"A" * 100  # nothing was written


def test_reset_working_copy_restores(tmp_path):
    orig = tiny(tmp_path, "orig.iso")
    work = tmp_path / "work.iso"
    reset_working_copy(orig, work)  # work missing: full copy
    assert sha256_path(work) == sha256_path(orig)
    iso = GcIso(work, writable=True)
    iso.replace("a.bin", b"N" * 40)  # in place, smaller
    iso.replace("dir/b.bin", b"M" * 500)  # appended
    assert sha256_path(work) != sha256_path(orig)
    reset_working_copy(orig, work)
    assert sha256_path(work) == sha256_path(orig)


def test_reset_restores_equal_size_replacement(tmp_path):
    orig = tiny(tmp_path, "orig.iso")
    work = tmp_path / "work.iso"
    reset_working_copy(orig, work)
    GcIso(work, writable=True).replace("a.bin", b"Z" * 100)  # same length as the original file
    assert sha256_path(work) != sha256_path(orig)
    reset_working_copy(orig, work)
    assert sha256_path(work) == sha256_path(orig)


def test_reset_recovers_from_a_truncated_work_copy(tmp_path):
    orig = tiny(tmp_path, "orig.iso")
    work = tmp_path / "work.iso"
    work.write_bytes(orig.read_bytes()[:0x400])
    reset_working_copy(orig, work)
    assert sha256_path(work) == sha256_path(orig)


@pytest.mark.needs_iso
def test_real_iso_layout(cfg):
    iso = GcIso(cfg.iso)
    assert (iso.game_id, iso.disc_revision) == ("GPOE8P", 2)
    assert iso.find("PsoV3.dol") == FstEntry(2017, "PsoV3.dol", 0x53AFEE58, 5236992)
    assert iso.find("ItemPMT.prs") == FstEntry(1278, "ItemPMT.prs", 0x251E1900, 17080)
    assert sha256(iso.read("PsoV3.dol")) == EXPECTED_SHA256["PsoV3.dol"]
