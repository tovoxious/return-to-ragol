from pathlib import Path

import pytest

from ragol.config import (EXPECTED_SHA256, RELEASE_BASES, RELEASE_LATEST, RELEASE_PACKS, ROOT, Config, image_name, image_path,
                          load_config, remove_test_images, sha256_file)


def test_iso_hash_matches(cfg):
    assert sha256_file(cfg.iso) == EXPECTED_SHA256["iso"]


def test_missing_local_json(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "missing.json")


def test_relative_paths_resolve_against_root(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(
        '{"iso": "x.iso", "newserv": "tools/newserv/newserv.exe", "dolphin_exe": "D:/d.exe",'
        ' "dolphin_user": "D:/u", "test_user": "build/dolphin-user",'
        ' "test_card": "build/dolphin-user/GC/USA/Card A", "build": "build"}'
    )
    c = load_config(p)
    assert c.newserv == ROOT / "tools/newserv/newserv.exe"
    assert c.test_card == ROOT / "build/dolphin-user/GC/USA/Card A"
    assert c.build == ROOT / "build"
    assert c.dolphin_exe.is_absolute()


def test_expected_hash_keys():
    assert set(EXPECTED_SHA256) == {
        "iso", "PsoV3.dol", "iso_native", "PsoV3.dol_native", "ItemPMT.prs", "TextEnglish.pr2", "TextEnglish.pr3",
        "itemrt.gsl", "itempt.gsl", "ItemRTT.prs",
    }


def test_retired_keys_are_ignored(tmp_path):
    """local.json keys no longer read: those of the release build retired on 2026-11-23 ("iso_rtr114c2", "gmk_dir") and of the
    one before it (until 2026-11-16: "rtr118c2_dir", "itempmt_tech")."""
    p = tmp_path / "c.json"
    p.write_text('{"iso": "x.iso", "newserv": "n.exe", "dolphin_exe": "D:/d.exe", "dolphin_user": "D:/u", "test_user": "t",'
                 ' "test_card": "t/c", "build": "build", "iso_rtr114c2": "isos/114.iso", "gmk_dir": "isos/gmk-latest",'
                 ' "rtr118c2_dir": "isos/118c2", "itempmt_tech": "isos/121c5/ItemPMT.prs"}')
    c = load_config(p)
    assert not any(hasattr(c, k) for k in ("iso_rtr114c2", "gmk_dir", "rtr118c2_dir", "itempmt_tech"))


def test_release_base_images_match_their_pins(cfg):
    """The images a release may be built from (config.RELEASE_BASES) are the ones kept in releases/."""
    found = 0
    for release, pins in RELEASE_BASES.items():
        for kind, digest in pins.items():
            path = image_path(cfg, release, native=kind == "Native")
            if path.exists():
                assert sha256_file(path) == digest, path
                found += 1
    if not found:
        pytest.skip("no base release image in releases/")


def test_releases_folder_defaults_to_releases_and_can_be_set(tmp_path):
    base = ('{"iso": "x.iso", "newserv": "n.exe", "dolphin_exe": "D:/d.exe", "dolphin_user": "D:/u",'
            ' "test_user": "t", "test_card": "t/c", "build": "build"%s}')
    (tmp_path / "a.json").write_text(base % "")
    (tmp_path / "b.json").write_text(base % ', "releases": "D:/kept"')
    assert load_config(tmp_path / "a.json").releases == ROOT / "releases"
    assert load_config(tmp_path / "b.json").releases == Path("D:/kept")


def test_release_and_test_image_names():
    assert (RELEASE_PACKS, RELEASE_LATEST) == ("1.1.0c1", "1.3.4c8")
    assert image_name("1.2.1c5", native=False) == "RtR-1.2.1c5-Wide.iso"
    assert image_name("1.2.1c5", native=True) == "RtR-1.2.1c5-Native.iso"
    assert image_name("1.1.0c1", native=False, test=True) == "RtR-1.1.0c1-Wide-TEST.iso"


def test_test_images_go_to_build_and_releases_to_releases(tmp_path):
    cfg = _cfg(tmp_path)
    assert image_path(cfg, "1.2.1c5", native=True) == tmp_path / "r" / "RtR-1.2.1c5-Native.iso"
    assert image_path(cfg, "1.2.1c5", native=True, test=True) == tmp_path / "b" / "RtR-1.2.1c5-Native-TEST.iso"


def test_remove_test_images_deletes_only_that_releases_test_images(tmp_path):
    cfg = _cfg(tmp_path)
    cfg.build.mkdir()
    cfg.releases.mkdir()
    keep = [cfg.build / "RtR-1.1.0c1-Wide-TEST.iso", cfg.releases / "RtR-1.2.1c5-Wide.iso", cfg.build / "other.iso"]
    gone = [cfg.build / "RtR-1.2.1c5-Wide-TEST.iso", cfg.build / "RtR-1.2.1c5-Native-TEST.iso"]
    for p in keep + gone:
        p.write_bytes(b"x")
    assert remove_test_images(cfg, "1.2.1c5") == gone
    assert all(p.exists() for p in keep) and not any(p.exists() for p in gone)
    assert remove_test_images(cfg, "1.2.1c5") == []  # nothing left to delete


def _cfg(tmp_path):
    return Config(iso=tmp_path / "o.iso", newserv=tmp_path / "n.exe", dolphin_exe=tmp_path / "d.exe", dolphin_user=tmp_path / "u",
                  test_user=tmp_path / "t", test_card=tmp_path / "t/c", build=tmp_path / "b", releases=tmp_path / "r")


def test_native_iso_is_optional_and_resolved_when_given(tmp_path):
    base = ('{"iso": "x.iso", "newserv": "n.exe", "dolphin_exe": "D:/d.exe", "dolphin_user": "D:/u",'
            ' "test_user": "t", "test_card": "t/c", "build": "build"%s}')
    (tmp_path / "a.json").write_text(base % "")
    (tmp_path / "b.json").write_text(base % ', "iso_native": "nat.iso"')
    assert load_config(tmp_path / "a.json").iso_native is None
    assert load_config(tmp_path / "b.json").iso_native == ROOT / "nat.iso"


