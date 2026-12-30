import hashlib
import struct
import sys

import pytest

from ragol.config import ROOT

sys.path.insert(0, str(ROOT / "tools" / "editor"))
import patch_editor as pe  # noqa: E402

EDITOR_DIR = ROOT / "tools" / "editor"
TOKENS = {name: bytes([i, 0, 0, 0x0A]) for i, name in enumerate(["tool", "group", "item", "list", "id", "get_max_tool", "set_max_tool", "get_max_desc", "set_max_desc", "weapon", "get_max_weapon", "set_max_weapon"], 1)}


def synthetic_method() -> bytes:
    """A stand-in for the original method body: only the instructions the patch reads are real."""
    il = bytearray(pe.METHOD_LEN)
    il[0x38:0x3B] = bytes([0x16, 0x0B, 0x38])
    chain = (bytes([0x02, 0x28]) + TOKENS["tool"] + bytes([0x6F]) + TOKENS["group"] + bytes([0x06, 0x6F]) + TOKENS["item"]
             + bytes([0x6F]) + TOKENS["list"] + bytes([0x07, 0x6F]) + TOKENS["item"] + bytes([0x6F]) + TOKENS["id"])
    assert len(chain) == 0x21
    il[0x3F:0x60] = chain
    il[0x60:0x62] = bytes([0x02, 0x28])
    il[0x62:0x66] = TOKENS["get_max_tool"]
    il[0x66] = pe.BLE_S
    il[0x8A] = 0x28
    il[0x8B:0x8F] = TOKENS["set_max_tool"]
    il[0xB1] = 0x28
    il[0xB2:0xB6] = TOKENS["get_max_desc"]
    il[0xDA] = 0x28
    il[0xDB:0xDF] = TOKENS["set_max_desc"]
    il[pe.INCREMENT:pe.INCREMENT + 4] = bytes([0x07, 0x17, 0x58, 0x0B])
    w = pe.WEAPON_BODY_START  # the weapon loop: the same shape, locals 2 and 3, MaxWeapon instead of MaxTool
    wchain = (bytes([0x02, 0x28]) + TOKENS["weapon"] + bytes([0x6F]) + TOKENS["group"] + bytes([0x08, 0x6F]) + TOKENS["item"]
              + bytes([0x6F]) + TOKENS["list"] + bytes([0x09, 0x6F]) + TOKENS["item"] + bytes([0x6F]) + TOKENS["id"])
    il[w:w + 0x21] = wchain
    il[w + 0x21:w + 0x23] = bytes([0x02, 0x28])
    il[w + 0x23:w + 0x27] = TOKENS["get_max_weapon"]
    il[w + 0x27] = pe.BLE_S
    il[w + 0x4B] = 0x28
    il[w + 0x4C:w + 0x50] = TOKENS["set_max_weapon"]
    il[w + 0x72] = 0x28
    il[w + 0x73:w + 0x77] = TOKENS["get_max_desc"]
    il[w + 0x9B] = 0x28
    il[w + 0x9C:w + 0xA0] = TOKENS["set_max_desc"]
    il[pe.WEAPON_INCREMENT:pe.WEAPON_INCREMENT + 4] = bytes([0x09, 0x17, 0x58, 0x0D])
    return bytes(il)


def test_loop_body_has_the_same_length_and_keeps_the_original_call_targets():
    il = synthetic_method()
    body = pe.patched_loop_body(il)
    assert len(body) == pe.INCREMENT - pe.BODY_START
    assert body[:0x21] == il[0x3F:0x60]
    assert body.count(struct.pack("<i", pe.LIMIT)) == 1
    for name in ("get_max_tool", "set_max_tool", "get_max_desc", "set_max_desc"):
        assert body.count(TOKENS[name]) == 1
    assert body[0x21] == 0x0C and body.rstrip(b"\x00")[-5:] == bytes([0x28]) + TOKENS["set_max_desc"]


def test_every_branch_lands_on_an_instruction_or_the_loop_increment():
    body = pe.patched_loop_body(synthetic_method())
    starts, branches, i = set(), [], 0x21  # past the ID lookup, which holds no branches
    while i < len(body) and body[i:].strip(b"\x00"):
        starts.add(i)
        op = body[i]
        if op in (0x08, 0x02, 0x0C):
            i += 1
        elif op == 0x20:
            i += 5
        elif op == 0x28:
            i += 5
        elif op in (pe.BGE_S, pe.BLE_S):
            off = body[i + 1] - 256 if body[i + 1] > 127 else body[i + 1]
            branches.append(i + 2 + off)
            i += 2
        else:
            pytest.fail(f"unexpected opcode {op:#x} at {i:#x}")
    starts.add(i)  # the end of the code, followed by nops, then the increment
    increment = pe.INCREMENT - pe.BODY_START
    assert len(branches) == 3 and set(branches) <= starts | {increment}
    assert branches.count(increment) == 2  # "too big" and "not higher than MaxDesc" both skip to the increment


def _branches(body: bytes) -> tuple[set[int], list[int]]:
    """Instruction starts and branch targets of a patched loop body (past the ID lookup, up to the nops)."""
    starts, branches, i = set(), [], 0x21
    while i < len(body) and body[i:].strip(b"\x00"):
        starts.add(i)
        op = body[i]
        if op in (0x06, 0x08, 0x02, 0x0A, 0x0C):
            i += 1
        elif op in (0x20, 0x28):
            i += 5
        elif op in (pe.BGE_S, pe.BLE_S):
            off = body[i + 1] - 256 if body[i + 1] > 127 else body[i + 1]
            branches.append(i + 2 + off)
            i += 2
        else:
            pytest.fail(f"unexpected opcode {op:#x} at {i:#x}")
    starts.add(i)
    return starts, branches


def test_weapon_loop_ignores_big_ids_for_max_weapon_but_not_for_max_desc():
    il = synthetic_method()
    body = pe.patched_weapon_loop_body(il)
    w = pe.WEAPON_BODY_START
    assert len(body) == pe.WEAPON_INCREMENT - w and body[:0x21] == il[w:w + 0x21]
    assert body.count(struct.pack("<i", pe.LIMIT)) == 1
    for name in ("get_max_weapon", "set_max_weapon", "get_max_desc", "set_max_desc"):
        assert body.count(TOKENS[name]) == 1
    assert body[0x21] == 0x0A  # stloc.0: local 0 is dead after the tool loop
    starts, branches = _branches(body)
    desc_check = body.index(bytes([0x06, 0x02, 0x28]) + TOKENS["get_max_desc"])
    increment = pe.WEAPON_INCREMENT - w
    assert len(branches) == 3 and set(branches) <= starts | {increment}
    assert branches.count(desc_check) == 2  # "too big" and "not higher than MaxWeapon" skip only the MaxWeapon update
    assert branches.count(increment) == 1


def test_patch_refuses_any_other_executable():
    with pytest.raises(SystemExit):
        pe.patch(b"not the editor")


EDITOR = EDITOR_DIR / "ItemPMT Editor (RtR).exe"


def test_committed_patched_editor_is_the_documented_build():
    exe = EDITOR.read_bytes()
    assert hashlib.sha256(exe).hexdigest() == pe.PATCHED_SHA256
    at = pe.METHOD_AT + pe.HEADER_GROWTH  # every section starts 0x200 bytes later since v3
    assert struct.pack("<i", pe.LIMIT) in exe[at + pe.BODY_START:at + pe.INCREMENT]  # the ID limit is in the new tool loop
    assert struct.pack("<i", pe.LIMIT) in exe[at + pe.WEAPON_BODY_START:at + pe.WEAPON_INCREMENT]  # and in the weapon loop


def test_built_in_names_name_the_packs_and_the_s_ranks():
    names = pe.built_in_names(EDITOR.read_bytes())
    assert len(names) == 855  # one per ID 0 to 854
    assert names[13] == "Monogrinder" and names[172] == "Partisan" and names[830] == "Nidra"
    assert names[831:834] == ["Rico's Blessing", "Elly's Grace", "Soul of Heathcliff"]
    assert names[834:] == [names[i] + " (S-Rank)" for i in pe.SRANK_SOURCE_IDS]  # lines 0 to 830 are the original's
    assert len(pe.SRANK_SOURCE_IDS) == 21 and names[844] == names[278] + " (S-Rank)"


def test_managed_resources_follow_each_other_in_the_new_section():
    exe = EDITOR.read_bytes()
    p = pe._Pe(exe)
    assert [s[0].rstrip(b"\0") for s in p.sections] == [b".text", b".rsrc", b".reloc", pe.NEW_SECTION]
    res_rva, res_size = struct.unpack_from("<II", exe, p.cli + 24)
    assert res_rva == p.sections[-1][2]
    rows = p.offset(pe.MANIFEST_ROWS_RVA)
    offsets = [pe._u32(exe, rows + pe.MANIFEST_ROW * i) for i in range(len(pe.MANIFEST_OFFSETS))]
    grow = len("\n".join(pe.built_in_names(exe)).encode("utf-8")) - 10270  # the original's list is 10,270 bytes
    assert offsets == [o + (grow if i > pe.PROPERTIES_ROW else 0) for i, o in enumerate(pe.MANIFEST_OFFSETS)]
    res_at = p.offset(res_rva)
    for this, following in zip(offsets, offsets[1:] + [res_size - 2]):  # 2 bytes of padding after the last one
        assert this + 4 + pe._u32(exe, res_at + this) == following


def test_seven_bit_numbers_round_trip():
    for value in (0, 1, 0x7F, 0x80, 10270, 10296, 0x3FFF, 0x4000, 2**31 - 1):
        encoded = pe._write7(value)
        assert pe._read7(encoded + b"\xff", 0) == (value, len(encoded))
    assert pe._write7(10296) == bytes([0xB8, 0x50])


@pytest.mark.needs_newserv
def test_restore_stars_puts_back_only_the_star_table(ns, work, decoded_pmt, tmp_path):
    import json

    import restore_stars as rs
    from ragol.newserv import dumps_for_newserv, loads

    broken = json.loads(json.dumps(decoded_pmt))
    broken["StarValues"] = [0, 0, 0, 0]
    broken["Items"]["000400"]["ATPMax"] = 321  # an edit that must survive
    (tmp_path / "broken.json").write_text(dumps_for_newserv(broken), encoding="utf-8")
    ns.encode_pmt(tmp_path / "broken.json", tmp_path / "broken.prs")

    count = rs.restore_stars(ns, tmp_path / "broken.prs", work / "ItemPMT.prs", tmp_path / "fixed.prs")
    ns.decode_pmt(tmp_path / "fixed.prs", tmp_path / "fixed.json")
    fixed = loads((tmp_path / "fixed.json").read_text(encoding="utf-8"))
    assert count == 612 and fixed["StarValues"] == decoded_pmt["StarValues"]
    assert fixed["Items"]["000400"]["ATPMax"] == 321
    assert {k: v for k, v in fixed.items() if k != "StarValues"} == {k: v for k, v in broken.items() if k != "StarValues"}
    with pytest.raises(rs.RestoreError):  # a file that already has its stars is refused
        rs.restore_stars(ns, work / "ItemPMT.prs", work / "ItemPMT.prs", tmp_path / "again.prs")


def _run_check(exe, pmt, out):
    import shutil
    import subprocess
    if not shutil.which("powershell"):
        pytest.skip("Windows PowerShell missing")
    proc = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(EDITOR_DIR / "check_editor.ps1"),
                           "-Exe", str(exe), "-Pmt", str(pmt), "-Out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip().splitlines()[-1]


@pytest.mark.needs_newserv
def test_the_editor_saves_the_1_3_0c8_pmt_unchanged(cfg, ns, tmp_path):
    """The editor's own load and save code (tools/editor/check_editor.ps1) on the ItemPMT release.plan makes for 1.3.0c8, and on
    the 1.2.3c7 one: both come back with the same content."""
    from ragol import release
    from ragol.iso import GcIso
    from ragol.newserv import loads
    try:
        base = release.base_image(cfg, "1.2.3c7", False)
    except release.ReleaseError as e:
        pytest.skip(str(e))
    p = release.plan(release.load_changes("1.3.0c8"), GcIso(base), release._Decoder(ns, tmp_path / "work"))
    files = {"1.3.0c8": p.files["ItemPMT.prs"], "1.2.3c7": GcIso(base).read("ItemPMT.prs")}
    lines = {}
    for name, data in files.items():
        (tmp_path / f"{name}.prs").write_bytes(data)
        lines[name] = _run_check(EDITOR, tmp_path / f"{name}.prs", tmp_path / f"{name}.saved.prs")
        for f in (f"{name}.prs", f"{name}.saved.prs"):
            ns.decode_pmt(tmp_path / f, tmp_path / f"{f}.json")
        before = loads((tmp_path / f"{name}.prs.json").read_text(encoding="utf-8"))
        after = loads((tmp_path / f"{name}.saved.prs.json").read_text(encoding="utf-8"))
        assert after == before, name
    assert lines["1.3.0c8"] == "MaxTool=148 MaxDesc=855 Stars=708 Names=855"
