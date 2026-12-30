import pytest
from capstone import CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN, Cs

from ragol import memmap
from ragol.dol import Dol
from ragol.patcher import Hook, PatchError, apply, build_section, load_hooks

SYMS = memmap.symbols()
LIB = ".long 0x4e800020\n"
cs = Cs(CS_ARCH_PPC, CS_MODE_32 | CS_MODE_BIG_ENDIAN)


def word_at(section: bytes, addr: int) -> bytes:
    return section[addr - memmap.SECTION_BASE: addr - memmap.SECTION_BASE + 4]


def disasm(word: bytes, addr: int):
    i = next(cs.disasm(word, addr))
    return i.mnemonic, i.op_str


def hook(**kw):
    base = dict(name="t", address=0x801B7F4C, original=0x9421FFE0, source="nop\n{ORIG}\n", returns="back", group="test")
    base.update(kw)
    return Hook(**base)


def test_hook_guard(real_dol):
    h = hook(original=0xDEADBEEF)
    section, stubs = build_section(LIB, [h], SYMS)
    with pytest.raises(PatchError):
        apply(real_dol, [h], section, stubs)


def test_forbidden_hook(real_dol):
    h = hook(address=0x80106688, original=real_dol.read_word(0x80106688), source="nop\n")
    section, stubs = build_section(LIB, [h], SYMS)
    with pytest.raises(PatchError):
        apply(real_dol, [h], section, stubs)


def test_instruction_before_an_ar_hook_is_forbidden_too(real_dol):
    h = hook(address=0x80106684, original=real_dol.read_word(0x80106684), source="nop\n")
    section, stubs = build_section(LIB, [h], SYMS)
    with pytest.raises(PatchError):
        apply(real_dol, [h], section, stubs)


def test_hook_site_and_return(real_dol):
    h = hook()
    next_word = real_dol.read_word(h.address + 4)
    section, stubs = build_section(LIB, [h], SYMS)
    apply(real_dol, [h], section, stubs)
    stub = stubs["t"]
    assert disasm(real_dol.read(h.address, 4), h.address) == ("b", f"0x{stub:x}")
    assert real_dol.read_word(h.address + 4) == next_word  # only the hooked instruction changed
    assert word_at(section, stub) == bytes.fromhex("60000000")  # nop
    assert word_at(section, stub + 4) == bytes.fromhex("9421FFE0")  # {ORIG} re-executed
    assert disasm(word_at(section, stub + 8), stub + 8) == ("b", f"0x{h.address + 4:x}")  # back to hook + 4


def test_returns_self_adds_no_branch_back(real_dol):
    h = hook(returns="self", source="li r3, 0\nblr\n")
    section, stubs = build_section(LIB, [h], SYMS)
    assert word_at(section, stubs["t"] + 8) == b"\0\0\0\0"


def test_marker(real_dol):
    h = hook()
    section, stubs = build_section(LIB, [h], SYMS)
    off = memmap.MARKER - memmap.SECTION_BASE
    assert int.from_bytes(section[off:off + 4], "big") == memmap.MARKER_VALUE
    assert len(section) == memmap.SECTION_SIZE
    apply(real_dol, [h], section, stubs)
    assert real_dol.read_word(memmap.MARKER) == memmap.MARKER_VALUE


def test_marker_build_without_hooks_leaves_game_code_alone(real_dol, real_dol_bytes):
    section, stubs = build_section(LIB, [], SYMS)
    apply(real_dol, [], section, stubs)
    out = real_dol.to_bytes()
    assert Dol.parse(out).read_word(memmap.MARKER) == memmap.MARKER_VALUE
    changed = [i for i in range(len(out)) if out[i] != real_dol_bytes[i]] if len(out) == len(real_dol_bytes) else None
    assert changed is not None, "apply must not grow or shrink the file"
    first = Dol.parse(real_dol_bytes)
    lo = next(s.offset for s in first.sections if s.address <= memmap.SECTION_BASE < s.address + s.size) + (
        memmap.SECTION_BASE - next(s.address for s in first.sections if s.address <= memmap.SECTION_BASE < s.address + s.size))
    assert changed and lo <= changed[0] and changed[-1] < lo + memmap.SECTION_SIZE  # only our region changed


def test_apply_writes_in_place_and_adds_no_section(real_dol):
    before = [(s.kind, s.slot, s.address, s.size) for s in real_dol.sections]
    section, stubs = build_section(LIB, [], SYMS)
    apply(real_dol, [], section, stubs)
    assert [(s.kind, s.slot, s.address, s.size) for s in Dol.parse(real_dol.to_bytes()).sections] == before


def test_apply_refuses_when_the_region_is_not_the_known_original(real_dol):
    real_dol.write(memmap.SECTION_BASE + 0x100, b"4Vx")  # someone else's bytes
    section, stubs = build_section(LIB, [], SYMS)
    with pytest.raises(PatchError):
        apply(real_dol, [], section, stubs)


def test_the_region_is_not_already_patched(real_dol, real_dol_bytes):
    section, stubs = build_section(LIB, [], SYMS)
    apply(real_dol, [], section, stubs)
    again = Dol.parse(real_dol.to_bytes())
    with pytest.raises(PatchError):
        apply(again, [], section, stubs)


def test_layout_is_inside_the_region_and_ordered():
    m = memmap
    assert m.SECTION_BASE == m.JUMP_TABLE and m.JUMP_TABLE + 0x40 == m.LIB_BASE
    assert m.LIB_BASE < m.STUB_BASE < m.STUB_END <= m.VARS < m.OVERFLOW_TABLE
    assert m.OVERFLOW_TABLE + m.OVERFLOW_SLOTS * m.OVERFLOW_RECORD_SIZE <= m.SPARE < m.MARKER
    assert m.MARKER + 4 == m.SECTION_BASE + m.SECTION_SIZE
    assert m.OVERFLOW_TABLE % 0x20 == 0 and m.STUB_BASE % 0x10 == 0


# ---- replace_section: a release built from the previous release, whose executable already holds an earlier build ----

SITE_A, SITE_B, SITE_C = (0x801B7F4C, 0x9421FFE0), (0x8011626C, 0x9421FFF0), (0x801B9188, 0x2C00001E)


def _hooks(*sites, pad=0):
    return [hook(name=f"h{a:x}", address=a, original=o, source="nop\n" * (1 + pad) + "{ORIG}\n") for a, o in sites]


def _base(real_dol, *sites):
    """The real DOL with an earlier build of our section and hooks at `sites`; returns it and that section's SHA-256."""
    import hashlib

    hs = _hooks(*sites)
    section, stubs = build_section(LIB, hs, SYMS)
    apply(real_dol, hs, section, stubs)
    return Dol.parse(real_dol.to_bytes()), hashlib.sha256(section).hexdigest()


def _branch(site, stub):
    return 0x48000000 | ((stub - site) & 0x03FFFFFC)


def test_replace_section_swaps_an_earlier_build_in_place(real_dol):
    from ragol.patcher import replace_section

    base, sha = _base(real_dol, SITE_A, SITE_B)
    before = base.to_bytes()
    hs = _hooks(SITE_A, SITE_B, pad=3)  # bigger stubs: the second one moves
    section, stubs = build_section(LIB + "nop\n", hs, SYMS)
    replace_section(base, hs, section, stubs, base_sha256=sha)
    assert base.read(memmap.SECTION_BASE, memmap.SECTION_SIZE) == section
    assert all(base.read_word(h.address) == _branch(h.address, stubs[h.name]) for h in hs)
    check = Dol.parse(base.to_bytes())  # put the region and the sites back: the rest must be the base byte for byte
    old = Dol.parse(before)
    check.write(memmap.SECTION_BASE, old.read(memmap.SECTION_BASE, memmap.SECTION_SIZE))
    for h in hs:
        check.write(h.address, old.read(h.address, 4))
    assert check.to_bytes() == before


def test_replace_section_refuses_another_base_and_writes_nothing(real_dol):
    from ragol.patcher import replace_section

    base, _ = _base(real_dol, SITE_A)
    before = base.to_bytes()
    hs = _hooks(SITE_A)
    section, stubs = build_section(LIB, hs, SYMS)
    with pytest.raises(PatchError):
        replace_section(base, hs, section, stubs, base_sha256="0" * 64)
    assert base.to_bytes() == before


def test_replace_section_refuses_to_drop_a_hook_of_the_base(real_dol):
    # the dropped site would still branch into the new section, at whatever now sits there
    from ragol.patcher import replace_section

    base, sha = _base(real_dol, SITE_A, SITE_B)
    before = base.to_bytes()
    hs = _hooks(SITE_A)
    section, stubs = build_section(LIB, hs, SYMS)
    with pytest.raises(PatchError):
        replace_section(base, hs, section, stubs, base_sha256=sha)
    assert base.to_bytes() == before


def test_replace_section_takes_a_new_hook_at_its_original_word(real_dol):
    from ragol.patcher import replace_section

    base, sha = _base(real_dol, SITE_A)
    hs = _hooks(SITE_A, SITE_C)
    section, stubs = build_section(LIB, hs, SYMS)
    replace_section(base, hs, section, stubs, base_sha256=sha)
    assert base.read_word(SITE_C[0]) == _branch(SITE_C[0], stubs[hs[1].name])


def test_replace_section_refuses_a_new_site_that_holds_something_else(real_dol):
    from ragol.patcher import replace_section

    base, sha = _base(real_dol, SITE_A)
    before = base.to_bytes()
    hs = _hooks(SITE_A, (SITE_C[0], 0xDEADBEEF))
    section, stubs = build_section(LIB, hs, SYMS)
    with pytest.raises(PatchError):
        replace_section(base, hs, section, stubs, base_sha256=sha)
    assert base.to_bytes() == before


def test_the_library_must_end_below_card_bs_table():
    words = (memmap.OVERFLOW_TABLE_B - memmap.SECTION_BASE) // 4
    build_section("nop\n" * words, [], SYMS)  # exactly up to the table: fits
    with pytest.raises(PatchError):
        build_section("nop\n" * (words + 1), [], SYMS)


def test_stub_overflow():
    hooks = [hook(name=f"h{i}", address=0x801B7F4C + 4 * i, source="nop\n" * 8, returns="self") for i in range(200)]
    with pytest.raises(PatchError):
        build_section(LIB, hooks, SYMS)


def test_stubs_are_16_byte_aligned_and_start_at_stub_base():
    hooks = [hook(name="a", source="nop\nnop\nnop\n", returns="self"),
             hook(name="b", address=0x801B7F50, source="nop\n", returns="self")]
    _, stubs = build_section(LIB, hooks, SYMS)
    assert stubs["a"] == memmap.STUB_BASE and stubs["b"] == memmap.STUB_BASE + 0x10
    assert all(a % 0x10 == 0 for a in stubs.values())


def test_orig_that_is_a_relative_branch_is_refused():
    h = hook(original=0x4BE297B8)  # b rel
    with pytest.raises(PatchError):
        build_section(LIB, [h], SYMS)
    h = hook(original=0x41820010)  # beq rel
    with pytest.raises(PatchError):
        build_section(LIB, [h], SYMS)


def test_relative_branch_original_is_fine_when_the_stub_does_not_reuse_it():
    h = hook(original=0x41820010, source="nop\n")
    build_section(LIB, [h], SYMS)


def test_library_too_big_for_its_area():
    with pytest.raises(PatchError):
        build_section(".space 0xC04\n", [], SYMS)


def test_duplicate_hook_address_or_name_refused():
    with pytest.raises(PatchError):
        build_section(LIB, [hook(name="a"), hook(name="b")], SYMS)
    with pytest.raises(PatchError):
        build_section(LIB, [hook(name="a"), hook(name="a", address=0x801B7F50)], SYMS)


def test_unknown_return_mode_refused():
    with pytest.raises(PatchError):
        build_section(LIB, [hook(returns="sideways")], SYMS)


def test_stub_can_use_symbols_and_labels():
    h = hook(source="lis r12, {MARKER@ha}\nlwz r12, {MARKER@l}(r12)\n{ORIG}\n")
    section, stubs = build_section(LIB, [h], SYMS)
    ha = ((memmap.MARKER + 0x8000) >> 16) & 0xFFFF
    assert word_at(section, stubs["t"]).hex() == f"3d80{ha:04x}"  # lis r12, MARKER@ha
    assert disasm(word_at(section, stubs["t"] + 4), 0)[0] == "lwz"


def test_load_hooks_reads_toml_and_stub_files(tmp_path):
    (tmp_path / "hooks").mkdir()
    (tmp_path / "hooks" / "x.s").write_text("li r3, 0\nblr\n")
    toml = tmp_path / "hooks.toml"
    toml.write_text('[[hook]]\nname = "x"\naddress = 0x801B7F4C\noriginal = 0x9421FFE0\nfile = "x.s"\n'
                    'returns = "self"\ngroup = "use"\n')
    assert load_hooks(toml) == [Hook("x", 0x801B7F4C, 0x9421FFE0, "li r3, 0\nblr\n", "self", "use")]


def test_load_hooks_empty_file_is_no_hooks(tmp_path):
    toml = tmp_path / "hooks.toml"
    toml.write_text("")
    assert load_hooks(toml) == []


def test_apply_patches_refuses_a_reserved_word_unless_the_caller_supersedes_it():
    """0x8012F528 is a word one of Ralf's Action Replay codes writes (memmap.AR_PATCHES): a patch there is refused, except when the
    caller says it means to replace it (release 1.2.0c5)."""
    from ragol.patcher import WordPatch, apply_patches

    def dol():
        d = Dol.parse(bytes(0x100))
        d.add_text_section(0x8012F520, (0x38C00003).to_bytes(4, "big") * 8)
        return d

    pt = WordPatch("t", 0x8012F528, 0x38C00003, 0x38C00018, "tech")
    d = dol()
    with pytest.raises(PatchError, match="reserved"):
        apply_patches(d, [pt])
    assert d.read_word(0x8012F528) == 0x38C00003
    with pytest.raises(PatchError, match="reserved"):
        apply_patches(d, [pt], superseded={0x80100000})  # another address does not help
    apply_patches(d, [pt], superseded={0x8012F528})
    assert d.read_word(0x8012F528) == 0x38C00018
