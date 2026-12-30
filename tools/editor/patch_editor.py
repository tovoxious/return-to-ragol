"""Make "ItemPMT Editor (RtR).exe" from the original ItemPMT Editor.exe (version 1.3.3.0).

Usage: python tools/editor/patch_editor.py "<original ItemPMT Editor.exe>" "<output exe>"

Three changes (docs/item-pmt-editor.md explains them). The RtR editor (2026-12-04, release 1.3.0c8) replaces v3, which had the
first two; v2 had the first one only. It has no version number: 1.3.0c8 is meant as the last content release apart from fixes.

1. Stars (since v2). The editor assumes the star table starts at (highest tool ID + 1) and reads and writes every star at
`item ID - that number`. The pack tools have IDs 831 to 833, so the highest tool ID jumps and every star is read and
written in the wrong place; saving then throws the star table away. The patch rewrites the tool loop of
ItemPMT.CalculateMaxValues in place (same length, the spare bytes are nops) so that tools with an ID of 760 or more are
ignored when MaxTool and MaxDesc are worked out. 760 is just past the end of the star table (IDs 148 to 759). 100 bytes
change, all inside that one method.

2. Names (since v3). The editor's built-in item name list (the string resource item_names: one name per line, line
number = item ID) stops at ID 832, so without an item_names.txt next to the PMT the pack tools showed as "Geung-si",
"Unused Mag01" and "Out of bounds". v3 has Rico's Blessing, Elly's Grace and Soul of Heathcliff on IDs 831 to 833;
every other line is unchanged. The longer list does not fit where the managed resources are (the metadata follows them
directly), so the patch writes all managed resources, with the longer list, into a new section ".mres" at the end of
the file and points the CLI header there. The three resources after the list move by the extra length, so their
ManifestResource offsets move too. To make room for the fourth section header, the headers grow from 0x200 to 0x400
bytes and every section starts 0x200 bytes later in the file (nothing moves in memory). The old copy of the resources
stays in .text, unused. Since the RtR editor the list also names the 21 S-Rank text IDs of 1.3.0c8 (834 to 854) as
"<the editor's name of the weapon it copies> (S-Rank)".

3. S-Rank weapons (since the RtR editor). Release 1.3.0c8 gives 21 S-Rank weapons their own text IDs 834 to 854. The
editor numbers the special attacks' star entries right after the highest weapon ID (MaxWeapon), so those weapons moved
the specials' stars to IDs 854 and up: they showed as 0 and a save wrote zeros over the real ones (IDs 459 to 499). The
patch rewrites the weapon loop of CalculateMaxValues like the tool loop: weapons with an ID of 760 or more are ignored for
MaxWeapon but still count for MaxDesc, so the star table still reaches them.
"""
from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

ORIGINAL_SHA256 = "392fcb7943ad40600ed375e14fdfa1818c648cbec98aadda04cd17bf21b43b3c"
V2_SHA256 = "164109dd674ef23e06b402148b36c48697723f126431893c2f18107530f80393"  # stars only (2026-11-01), replaced by v3
V3_SHA256 = "bda01ab2f6df69dc6cac91a3e426550fcc38942525a238791aed6f9c5b29130f"  # stars and pack names (2026-11-26), replaced by RtR
PATCHED_SHA256 = "fca40b50cfc04116f9457636fe2a276cfd6ddd8e49a6ccee79939e9dc9d1d3ad"  # ItemPMT Editor (RtR).exe, 1,300,480 bytes

# 1. Stars
METHOD_AT = 0x223C        # file offset (in the original) of the IL body of ItemPMT.CalculateMaxValues
METHOD_LEN = 0x517
LIMIT = 760               # tools with an ID at or above this are ignored

BODY_START = 0x3F         # inside the method: first instruction of the inner (per tool) loop body
INCREMENT = 0xDF          # inside the method: the loop counter increment, where "skip" branches go
BGE_S, BLE_S = 0x2F, 0x31

# 3. S-Rank weapons: the weapon loop of the same method (locals 2 and 3; local 0 is dead after the tool loop)
WEAPON_BODY_START = 0x13C
WEAPON_INCREMENT = 0x1DC

# 2. Names
OLD_NAMES = {831: "Geung-si", 832: "Unused Mag01"}  # the built-in list ends at 832
PACK_NAMES = ["Rico's Blessing", "Elly's Grace", "Soul of Heathcliff"]  # IDs 831, 832, 833
FIRST_PACK_ID = 831
# Release 1.3.0c8: text IDs 834 to 854 copy the names of these IDs (our work notes, appendix B)
SRANK_SOURCE_IDS = (343, 169, 170, 299, 187, 193, 219, 203, 210, 324, 278, 336, 246, 244, 264, 261, 179, 384, 249, 250, 248)
CLI_RESOURCES = (0x10F40, 0x86E78)  # RVA and size of the managed resources in the original
MANIFEST_ROWS_RVA = 0xA1592  # the ManifestResource table: rows of Offset, Flags, Name, Implementation
MANIFEST_ROW = 12
MANIFEST_OFFSETS = (0x0, 0x21030, 0x35E87, 0x369CC, 0x37585)  # g.resources, Properties.Resources, three LibZ libraries
PROPERTIES_ROW = 1  # ItemPMT_Editor.Properties.Resources.resources (Itempmt, icon, item_names)
HEADER_GROWTH = 0x200
NEW_SECTION = b".mres"
READ_ONLY_DATA = 0x40000040  # initialized data, readable


def patched_loop_body(il: bytes) -> bytes:
    """New code for il[BODY_START:INCREMENT], built from the instructions and call targets already in the method."""
    chain = il[0x3F:0x60]  # ldarg.0, get_ToolVM, get_Group, ldloc.0, get_Item, get_List, ldloc.1, get_Item, get_ID
    assert len(chain) == 0x21 and chain[0] == 0x02 and chain[1] == 0x28 and chain[-5] == 0x6F
    assert il[0x60] == 0x02 and il[0x61] == 0x28 and il[0x66] == BLE_S  # ldarg.0, call get_MaxTool, ble.s
    assert il[0x8A] == 0x28 and il[0xB1] == 0x28 and il[0xDA] == 0x28   # the three other calls
    assert il[0x38:0x3B] == bytes([0x16, 0x0B, 0x38])                   # ldc.i4.0, stloc.1, br (to the loop test)
    assert il[INCREMENT:INCREMENT + 4] == bytes([0x07, 0x17, 0x58, 0x0B])  # ldloc.1, ldc.i4.1, add, stloc.1
    get_maxtool, set_maxtool = il[0x62:0x66], il[0x8B:0x8F]
    get_maxdesc, set_maxdesc = il[0xB2:0xB6], il[0xDB:0xDF]

    body = bytearray()

    def branch(opcode: int) -> int:
        body.extend((opcode, 0))
        return len(body) - 1

    def fill(pos: int, target: int) -> None:
        offset = target - (BODY_START + pos + 1)
        assert -128 <= offset <= 127
        body[pos] = offset & 0xFF

    body += chain                                       # the tool's ID on the stack
    body.append(0x0C)                                   # stloc.2 (local 2 is only used by the weapon loop below, which resets it)
    body.append(0x08)                                   # ldloc.2
    body += bytes([0x20]) + struct.pack("<i", LIMIT)    # ldc.i4 LIMIT
    skip_big = branch(BGE_S)                            # ID >= LIMIT: ignore this tool
    body += bytes([0x08, 0x02, 0x28]) + get_maxtool     # ldloc.2, ldarg.0, call get_MaxTool
    skip_tool = branch(BLE_S)                           # ID <= MaxTool: nothing to do
    body += bytes([0x02, 0x08, 0x28]) + set_maxtool     # this.MaxTool = ID
    fill(skip_tool, BODY_START + len(body))
    body += bytes([0x08, 0x02, 0x28]) + get_maxdesc     # ldloc.2, ldarg.0, call get_MaxDesc
    skip_desc = branch(BLE_S)
    body += bytes([0x02, 0x08, 0x28]) + set_maxdesc     # this.MaxDesc = ID
    fill(skip_desc, INCREMENT)
    fill(skip_big, INCREMENT)
    assert len(body) <= INCREMENT - BODY_START
    body += bytes(INCREMENT - BODY_START - len(body))   # nops up to the loop increment
    return bytes(body)


def patched_weapon_loop_body(il: bytes) -> bytes:
    """New code for il[WEAPON_BODY_START:WEAPON_INCREMENT] (change 3): a weapon with an ID of LIMIT or more does not raise
    MaxWeapon, but still raises MaxDesc. Built from the instructions and call targets already in the method."""
    w = WEAPON_BODY_START
    chain = il[w:w + 0x21]  # ldarg.0, get_WeaponVM, get_Group, ldloc.2, get_Item, get_List, ldloc.3, get_Item, get_ID
    assert chain[0] == 0x02 and chain[1] == 0x28 and chain[11] == 0x08 and chain[22] == 0x09 and chain[-5] == 0x6F
    assert il[w + 0x21] == 0x02 and il[w + 0x22] == 0x28 and il[w + 0x27] == BLE_S  # ldarg.0, call get_MaxWeapon, ble.s
    assert il[w + 0x4B] == 0x28 and il[w + 0x72] == 0x28 and il[w + 0x9B] == 0x28  # set_MaxWeapon, get_MaxDesc, set_MaxDesc
    assert il[WEAPON_INCREMENT:WEAPON_INCREMENT + 4] == bytes([0x09, 0x17, 0x58, 0x0D])  # ldloc.3, ldc.i4.1, add, stloc.3
    get_max, set_max = il[w + 0x23:w + 0x27], il[w + 0x4C:w + 0x50]
    get_desc, set_desc = il[w + 0x73:w + 0x77], il[w + 0x9C:w + 0xA0]

    body = bytearray()

    def branch(opcode: int) -> int:
        body.extend((opcode, 0))
        return len(body) - 1

    def fill(pos: int, target: int) -> None:
        offset = target - (pos + 1)
        assert -128 <= offset <= 127
        body[pos] = offset & 0xFF

    body += chain                                       # the weapon's ID on the stack
    body.append(0x0A)                                   # stloc.0 (local 0 is not read after the tool loop)
    body.append(0x06)                                   # ldloc.0
    body += bytes([0x20]) + struct.pack("<i", LIMIT)    # ldc.i4 LIMIT
    skip_big = branch(BGE_S)                            # ID >= LIMIT: leave MaxWeapon alone
    body += bytes([0x06, 0x02, 0x28]) + get_max         # ldloc.0, ldarg.0, call get_MaxWeapon
    skip_weapon = branch(BLE_S)
    body += bytes([0x02, 0x06, 0x28]) + set_max         # this.MaxWeapon = ID
    desc = len(body)
    fill(skip_big, desc)
    fill(skip_weapon, desc)
    body += bytes([0x06, 0x02, 0x28]) + get_desc        # ldloc.0, ldarg.0, call get_MaxDesc
    skip_desc = branch(BLE_S)
    body += bytes([0x02, 0x06, 0x28]) + set_desc        # this.MaxDesc = ID
    fill(skip_desc, WEAPON_INCREMENT - w)
    assert len(body) <= WEAPON_INCREMENT - w
    body += bytes(WEAPON_INCREMENT - w - len(body))     # nops up to the loop increment
    return bytes(body)


def _u32(data: bytes, at: int) -> int:
    return struct.unpack_from("<I", data, at)[0]


def _align(value: int, alignment: int) -> int:
    return -(-value // alignment) * alignment


def _read7(data: bytes, at: int) -> tuple[int, int]:
    """A .NET 7 bit encoded number: (value, position after it)."""
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 0x7F) << shift
        shift += 7
        if byte < 0x80:
            return value, at


def _write7(value: int) -> bytes:
    out = bytearray()
    while value >= 0x80:
        out.append(value & 0x7F | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


class _Pe:
    """The few parts of a 32 bit PE file the names patch needs."""

    def __init__(self, exe: bytes):
        self.pe = _u32(exe, 0x3C)
        assert exe[self.pe:self.pe + 4] == b"PE\0\0"
        self.count = struct.unpack_from("<H", exe, self.pe + 6)[0]
        self.opt = self.pe + 24
        assert struct.unpack_from("<H", exe, self.opt)[0] == 0x10B  # PE32
        self.headers_at = self.opt + struct.unpack_from("<H", exe, self.pe + 20)[0]
        # (name, virtual size, virtual address, raw size, raw position)
        self.sections = [struct.unpack_from("<8sIIII", exe, self.headers_at + 40 * i) for i in range(self.count)]
        self.cli = self.offset(_u32(exe, self.opt + 96 + 14 * 8))  # data directory 14: the CLI header

    def offset(self, rva: int) -> int:
        for _, vsize, va, rawsize, rawptr in self.sections:
            if va <= rva < va + min(vsize, rawsize):
                return rva - va + rawptr
        raise ValueError(f"RVA {rva:#x} is in no section")


def string_resource(res: bytes, name: str) -> tuple[int, int, int]:
    """Where the string `name` is in a .resources file: (position of its type code, first byte of the text, end)."""
    magic, _, header_len = struct.unpack_from("<III", res, 0)
    assert magic == 0xBEEFCACE
    at = 12 + header_len
    version, count, types = struct.unpack_from("<III", res, at)
    assert version == 2
    at += 12
    for _ in range(types):
        length, at = _read7(res, at)
        at += length
    at += -at % 8 + 4 * count  # padding, then the name hashes
    positions = struct.unpack_from(f"<{count}I", res, at)
    at += 4 * count
    data_section, names = _u32(res, at), at + 4
    for pos in positions:
        length, at = _read7(res, names + pos)
        if res[at:at + length].decode("utf-16-le") == name:
            code_at = data_section + _u32(res, at + length)
            code, at = _read7(res, code_at)
            assert code == 1, f"{name} is not a string"
            length, at = _read7(res, at)
            return code_at, at, at + length
    raise KeyError(name)


def _properties_resources(exe: bytes, pe: _Pe) -> bytes:
    res_rva = _u32(exe, pe.cli + 24)
    blob_at = pe.offset(res_rva) + _u32(exe, pe.offset(MANIFEST_ROWS_RVA) + PROPERTIES_ROW * MANIFEST_ROW)
    return exe[blob_at + 4:blob_at + 4 + _u32(exe, blob_at)]


def built_in_names(exe: bytes) -> list[str]:
    """The editor's built-in item names, one per item ID (the editor splits the text at each new line)."""
    res = _properties_resources(exe, _Pe(exe))
    _, start, end = string_resource(res, "item_names")
    text = res[start:end].decode("utf-8")
    assert "\r" not in text
    return text.split("\n")


def add_names(exe: bytes) -> bytes:
    """Change 2: the pack names on IDs 831 to 833 and the S-Rank names on 834 to 854 of the built-in list (module docstring)."""
    pe = _Pe(exe)
    res_rva, res_size = struct.unpack_from("<II", exe, pe.cli + 24)
    assert (res_rva, res_size) == CLI_RESOURCES
    res_at, rows = pe.offset(res_rva), pe.offset(MANIFEST_ROWS_RVA)
    offsets = [_u32(exe, rows + MANIFEST_ROW * i) for i in range(len(MANIFEST_OFFSETS))]
    assert tuple(offsets) == MANIFEST_OFFSETS
    blob = exe[res_at:res_at + res_size]
    props_at, next_at = offsets[PROPERTIES_ROW], offsets[PROPERTIES_ROW + 1]
    props = blob[props_at + 4:next_at]
    assert len(props) == _u32(blob, props_at)

    code_at, start, end = string_resource(props, "item_names")
    assert props[code_at] == 1 and end == len(props), "item_names must be the last value of the resources"
    names = props[start:end].decode("utf-8").split("\n")
    assert len(names) == FIRST_PACK_ID + len(OLD_NAMES) and all(names[i] == old for i, old in OLD_NAMES.items())
    srank_names = [names[i] + " (S-Rank)" for i in SRANK_SOURCE_IDS]
    text = "\n".join(names[:FIRST_PACK_ID] + PACK_NAMES + srank_names).encode("utf-8")
    new_props = props[:code_at + 1] + _write7(len(text)) + text
    grow = len(new_props) - len(props)
    new_blob = blob[:props_at] + struct.pack("<I", len(new_props)) + new_props + blob[next_at:]

    section_align, file_align = struct.unpack_from("<II", exe, pe.opt + 32)
    header_size = _u32(exe, pe.opt + 60)
    new_header_at = pe.headers_at + 40 * pe.count
    assert header_size == 0x200 and new_header_at + 40 > header_size and not any(exe[new_header_at:header_size])
    _, last_vsize, last_va, last_rawsize, last_rawptr = pe.sections[-1]
    assert last_rawptr + last_rawsize == len(exe), "there must be nothing after the last section"
    va = _align(last_va + last_vsize, section_align)
    raw_size = _align(len(new_blob), file_align)
    raw_ptr = len(exe) + HEADER_GROWTH

    out = bytearray(exe)
    for i in range(PROPERTIES_ROW + 1, len(offsets)):
        struct.pack_into("<I", out, rows + MANIFEST_ROW * i, offsets[i] + grow)
    struct.pack_into("<II", out, pe.cli + 24, va, len(new_blob))
    for i, (_, _, _, _, rawptr) in enumerate(pe.sections):
        struct.pack_into("<I", out, pe.headers_at + 40 * i + 20, rawptr + HEADER_GROWTH)
    struct.pack_into("<H", out, pe.pe + 6, pe.count + 1)
    struct.pack_into("<I", out, pe.opt + 8, _u32(exe, pe.opt + 8) + raw_size)  # SizeOfInitializedData
    struct.pack_into("<I", out, pe.opt + 56, _align(va + len(new_blob), section_align))  # SizeOfImage
    struct.pack_into("<I", out, pe.opt + 60, header_size + HEADER_GROWTH)  # SizeOfHeaders
    section = struct.pack("<8sIIIIIIHHI", NEW_SECTION, len(new_blob), va, raw_size, raw_ptr, 0, 0, 0, 0, READ_ONLY_DATA)
    headers = bytes(out[:new_header_at]) + section
    headers += bytes(header_size + HEADER_GROWTH - len(headers))
    return headers + bytes(out[header_size:]) + new_blob + bytes(raw_size - len(new_blob))


def patch(exe: bytes) -> bytes:
    digest = hashlib.sha256(exe).hexdigest()
    if digest != ORIGINAL_SHA256:
        raise SystemExit(f"input SHA-256 is {digest}, expected {ORIGINAL_SHA256} (ItemPMT Editor 1.3.3.0). Stop.")
    il = exe[METHOD_AT:METHOD_AT + METHOD_LEN]
    out = bytearray(exe)
    out[METHOD_AT + BODY_START:METHOD_AT + INCREMENT] = patched_loop_body(il)
    out[METHOD_AT + WEAPON_BODY_START:METHOD_AT + WEAPON_INCREMENT] = patched_weapon_loop_body(il)
    return add_names(bytes(out))


def main(argv: list[str]) -> None:
    if len(argv) != 3:
        raise SystemExit(__doc__)
    src, dst = Path(argv[1]), Path(argv[2])
    if src.resolve() == dst.resolve():
        raise SystemExit("output must be a different file from the input")
    result = patch(src.read_bytes())
    dst.write_bytes(result)
    digest = hashlib.sha256(result).hexdigest()
    print(f"wrote {dst} ({len(result):,} bytes) SHA-256 {digest}" + ("" if digest == PATCHED_SHA256 else "  (differs from the committed RtR editor)"))


if __name__ == "__main__":
    main(sys.argv)
