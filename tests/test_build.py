"""The item packs code (ragol/build.py): marker build, hook groups, code_dol on the original v1.1.0 BETA executables (read from the
reference copies in reference copies through local.json "iso" and "iso_native")."""

import pytest

from ragol import memmap
from ragol.build import check_groups, code_dol, marker_dol
from ragol.dol import Dol
from ragol.iso import GcIso
from ragol.patcher import Hook, PatchError


def test_marker_dol_changes_only_our_region(real_dol_bytes):
    out_bytes = marker_dol(real_dol_bytes)
    out, orig = Dol.parse(out_bytes), Dol.parse(real_dol_bytes)
    assert out.read_word(memmap.MARKER) == memmap.MARKER_VALUE
    table = [out.read_word(memmap.JUMP_TABLE + 4 * i) for i in range(16)]
    assert all(w >> 26 == 18 and not w & 3 for w in table[:10])  # ten library routines: plain branches (b)
    assert table[10:] == [0x4E800020] * 6  # six spare slots: blr
    assert len(out_bytes) == len(real_dol_bytes) and out.sections == orig.sections
    assert (out.entry, out.bss_address, out.bss_size) == (orig.entry, orig.bss_address, orig.bss_size)
    lo = memmap.SECTION_BASE
    for s in orig.sections:
        a, b = out.read(s.address, s.size), orig.read(s.address, s.size)
        if not s.address <= lo < s.address + s.size:
            assert a == b
        else:
            k = lo - s.address
            assert a[:k] == b[:k] and a[k + memmap.SECTION_SIZE:] == b[k + memmap.SECTION_SIZE:]


def hook(group, name="h"):
    return Hook(name, 0x801B7F4C, 0x9421FFE0, "nop\n", "back", group)


def test_group_rule():
    with pytest.raises(PatchError):
        check_groups([hook("capacity")])  # capacity with no export cap and no import
    with pytest.raises(PatchError):
        check_groups([hook("capacity", "a"), hook("export_cap", "b")])  # no import
    with pytest.raises(PatchError):
        check_groups([hook("capacity", "a"), hook("export_cap", "b"), hook("import", "c")])  # no persistence
    check_groups([hook("capacity", "a"), hook("export_cap", "b"), hook("import", "c"), hook("persist", "d")])
    check_groups([hook("use")])  # use hooks alone are fine (milestone M2)
    check_groups([])


def test_code_dol_patches_the_two_use_hooks_and_nothing_else_outside_the_region(real_dol_bytes):
    out, orig = Dol.parse(code_dol(real_dol_bytes, groups={"use"})), Dol.parse(real_dol_bytes)
    for addr in (memmap.SEND_USE_ITEM, memmap.ITEMOBJECT_USE):
        word = out.read_word(addr)
        assert word >> 26 == 18 and not word & 3  # b stub
        target = (addr + ((word & 0x03FFFFFC) - (0x4000000 if word & 0x2000000 else 0))) & 0xFFFFFFFF
        assert memmap.STUB_BASE <= target < memmap.STUB_END
    lo, hi = memmap.SECTION_BASE, memmap.SECTION_BASE + memmap.SECTION_SIZE
    changed = [a for s in orig.sections if s.kind == "text" for a in range(s.address, s.address + s.size, 4)
               if out.read_word(a) != orig.read_word(a) and not lo <= a < hi]
    assert changed == [memmap.ITEMOBJECT_USE, memmap.SEND_USE_ITEM]


def test_the_full_code_build_has_every_group_the_capacity_rule_needs(real_dol_bytes):
    out = Dol.parse(code_dol(real_dol_bytes))
    for site in (0x801B9188, memmap.EXPORT_INVENTORY, memmap.IMPORT_DONE_HOOK):
        assert out.read_word(site) >> 26 == 18, hex(site)  # each is now a branch into our stubs


def test_a_group_filter_builds_only_those_hooks(real_dol_bytes):
    out = Dol.parse(code_dol(real_dol_bytes, groups={"use"}))
    assert out.read_word(0x801B9188) == 0x2C00001E and out.read_word(memmap.SEND_USE_ITEM) >> 26 == 18  # capacity hooks left out
    for groups in ({"use", "capacity"}, {"use", "capacity", "export_cap"}, {"use", "capacity", "import"}, {"use", "capacity", "export_cap", "import"}):
        with pytest.raises(PatchError):  # the safety rule still applies after filtering: capacity needs all three other groups
            code_dol(real_dol_bytes, groups=groups)
    code_dol(real_dol_bytes, groups={"use", "capacity", "export_cap", "import", "persist"})


def test_debug_hooks_are_only_built_when_asked_for(real_dol_bytes):
    release = Dol.parse(code_dol(real_dol_bytes))
    debug = Dol.parse(code_dol(real_dol_bytes, groups={"use", "capacity", "export_cap", "import", "persist", "debug"}))
    assert release.read_word(0x801D4CB8) == 0x9421FFF0  # the listing helper is untouched in a release build
    assert debug.read_word(0x801D4CB8) >> 26 == 18


def test_word_patches_are_applied_checked_and_grouped(real_dol_bytes):
    from ragol.patcher import WordPatch, apply_patches

    assert Dol.parse(code_dol(real_dol_bytes, groups={"use"})).read_word(0x80278DA4) == 0x9421FF60  # not asked for
    out = Dol.parse(code_dol(real_dol_bytes, groups={"use", "ui"}))
    assert out.read_word(0x80278DA4) == 0x9421FF00
    dol = Dol.parse(real_dol_bytes)
    with pytest.raises(PatchError):
        apply_patches(dol, [WordPatch("x", 0x80278DA4, 0x12345678, 0, "ui")])  # wrong original word
    assert dol.read_word(0x80278DA4) == 0x9421FF60


def test_the_walker_debug_hook_survives_a_bad_node_and_logs_it(real_dol_bytes):
    from ragol.emu import Emu
    from ragol.dol import Dol as D
    from conftest import _section_dol

    e = Emu()
    e.load_dol(_section_dol(real_dol_bytes))
    e.w32(0x81500000 + 0x14, 0xDEAD)
    # good node: the game's own load runs
    e.call(0x8022A9AC, regs={29: 0x81500000, 31: 0}, stop=[0x8022A9B0])
    assert e.reg(0) == 0xDEAD
    # bad node (an item id): no fault, r0 = 0, first occurrence logged
    e.w32(memmap.DEBUG_BAD, 0)
    e.call(0x8022A9AC, regs={29: 0x0601017E, 31: 0, 30: 0x1234}, stop=[0x8022A9B0])
    assert e.reg(0) == 0 and e.r32(memmap.DEBUG_BAD) == 1
    assert e.r32(memmap.DEBUG_BAD + 12) == 0x0601017E and e.r32(memmap.DEBUG_BAD + 16) == 0x1234


def test_the_walker_debug_hook_names_the_childs_class(real_dol_bytes):
    from ragol.emu import Emu
    from conftest import _section_dol

    e = Emu()
    e.load_dol(_section_dol(real_dol_bytes))
    child, vt = 0x81500000, 0x81501000
    e.w32(child + 0x18, vt)
    e.w32(vt + 8, 0x80111111)
    e.w32(vt + 0xC, 0x80222222)
    e.w32(memmap.DEBUG_BAD, 0)
    e.call(0x8022A9AC, regs={29: 0x0601017E, 31: 0, 30: child}, stop=[0x8022A9B0])
    base = memmap.DEBUG_BAD
    assert (e.r32(base + 68), e.r32(base + 72), e.r32(base + 76)) == (vt, 0x80111111, 0x80222222)
    assert base + 0x4C <= memmap.OVERFLOW_TABLE  # the log fits before the overflow table


def test_the_two_functions_movie_rel_calls_are_left_alone(real_dol_bytes):
    """movie.rel imports 0x803C5E58 (decrement) and 0x803C5E68 (increment) from the DOL. Our region must not touch them:
    overwriting them made the movie module call our pack_set_flag and set the Dipack flag of new characters (test M3a)."""
    assert memmap.SECTION_BASE >= 0x803C5E78
    out, orig = Dol.parse(code_dol(real_dol_bytes)), Dol.parse(real_dol_bytes)
    assert out.read(0x803C5E58, 0x20) == orig.read(0x803C5E58, 0x20)
    assert orig.read_word(0x803C5E58) == 0x806DCF48 and orig.read_word(0x803C5E68) == 0x806DCF48  # lwz r3, -0x30B8(r13)


# ---- the Native (4:3) disc ----

@pytest.fixture(scope="module")
def native_dol_bytes(cfg):
    if cfg.iso_native is None or not cfg.iso_native.exists():
        pytest.skip('needs "iso_native" in local.json')
    return GcIso(cfg.iso_native).read("PsoV3.dol")


def test_native_hashes_are_pinned():
    from ragol.config import EXPECTED_SHA256
    assert len(EXPECTED_SHA256["iso_native"]) == 64 and len(EXPECTED_SHA256["PsoV3.dol_native"]) == 64
    assert EXPECTED_SHA256["iso_native"] != EXPECTED_SHA256["iso"]


def test_native_dol_takes_the_same_code(native_dol_bytes, real_dol_bytes):
    """Every hook site, every word patch and the whole code region hold the same original code in the native
    executable (the widescreen one differs from it in RtR's own widescreen patches elsewhere), so the unchanged hooks
    and patches apply. code_dol itself refuses a site whose original word differs."""
    import hashlib
    native, wide = Dol.parse(native_dol_bytes), Dol.parse(real_dol_bytes)
    region = lambda d: hashlib.sha256(d.read(memmap.SECTION_BASE, memmap.SECTION_SIZE)).hexdigest()
    assert region(native) == region(wide) == memmap.SECTION_ORIGINAL_SHA256
    out, orig = Dol.parse(code_dol(native_dol_bytes)), native
    lo, hi = memmap.SECTION_BASE, memmap.SECTION_BASE + memmap.SECTION_SIZE
    assert out.read(0x803C5E58, 0x20) == orig.read(0x803C5E58, 0x20)  # movie.rel's two functions
    assert out.read_word(memmap.MARKER) == memmap.MARKER_VALUE
    changed = [a for s in orig.sections if s.kind == "text" for a in range(s.address, s.address + s.size, 4)
               if out.read_word(a) != orig.read_word(a) and not lo <= a < hi]
    assert len(changed) == 15 + 307  # 15 hooks and 307 word patches, nothing else outside our region
