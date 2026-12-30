"""Builds our DOL section (library + hook stubs) and patches one-instruction hooks into the game."""
from __future__ import annotations

import hashlib
import tomllib
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path

from ragol import memmap
from ragol.asm import AsmError, assemble
from ragol.dol import Dol


class PatchError(Exception):
    """A hook or the section cannot be built or applied safely."""


@dataclass(frozen=True)
class Hook:
    name: str
    address: int
    original: int  # the instruction word the DOL must hold at `address`
    source: str  # stub assembly; {ORIG} becomes the original word
    returns: str  # "back": append `b address+4`; "self": the stub ends itself
    group: str
    replaces: str = ""  # name of a hook this one stands in for when both are selected (debug variants)


def load_hooks(path: Path) -> list[Hook]:
    """Read hooks.toml: [[hook]] tables with name, address, original, file, returns, group."""
    path = Path(path)
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    hooks = []
    for t in data.get("hook", []):
        missing = [k for k in ("name", "address", "original", "file", "returns", "group") if k not in t]
        if missing:
            raise PatchError(f"{path}: hook {t.get('name', '?')} lacks {missing}")
        source = (path.parent / "hooks" / t["file"]).read_text(encoding="utf-8")
        hooks.append(Hook(t["name"], t["address"], t["original"], source, t["returns"], t["group"], t.get("replaces", "")))
    return hooks


DEBUG_GROUPS = ("debug", "debugfill", "dbgflags")  # test builds only: never in the default selection


def select_hooks(hooks: list[Hook], groups: set[str] | None = None) -> list[Hook]:
    """The hooks of the given groups (default: every group except the DEBUG_GROUPS), minus those a selected hook replaces."""
    chosen = [h for h in hooks if (h.group in groups if groups is not None else h.group not in DEBUG_GROUPS)]
    replaced = {h.replaces for h in chosen if h.replaces}
    return [h for h in chosen if h.name not in replaced]


@dataclass(frozen=True)
class WordPatch:
    """A plain one word change of game code or data (a constant), checked against the word it replaces."""
    name: str
    address: int
    original: int
    new: int
    group: str


def load_patches(path: Path) -> list[WordPatch]:
    """Read the [[patch]] tables of hooks.toml: name, address, original, new, group."""
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for t in data.get("patch", []):
        missing = [k for k in ("name", "address", "original", "new", "group") if k not in t]
        if missing:
            raise PatchError(f"{path}: patch {t.get('name', '?')} lacks {missing}")
        out.append(WordPatch(t["name"], t["address"], t["original"], t["new"], t["group"]))
    return out


def apply_patches(dol: Dol, patches: list[WordPatch], *, superseded: Collection[int] = ()) -> None:
    """Check every patch site first, then write them all (nothing is written on error).

    `superseded` lists addresses that memmap reserves only because an Action Replay code writes a word there (memmap.AR_PATCHES) and
    that the caller means to replace on the disc (release 1.2.0c5, ragol.techlevels): the reserved check is skipped for them."""
    for pt in patches:
        if pt.address in memmap.FORBIDDEN_HOOKS and pt.address not in superseded:
            raise PatchError(f"patch {pt.name}: {pt.address:#010x} is reserved by other code (memmap.FORBIDDEN_HOOKS)")
        try:
            word = dol.read_word(pt.address)
        except ValueError as e:
            raise PatchError(f"patch {pt.name}: {pt.address:#010x} is not in the DOL") from e
        if word != pt.original:
            raise PatchError(f"patch {pt.name}: DOL holds {word:#010x} at {pt.address:#010x}, patch expects {pt.original:#010x}")
    for pt in patches:
        dol.write(pt.address, pt.new.to_bytes(4, "big"))


def _align_up(n: int, a: int) -> int:
    return (n + a - 1) // a * a


def _has_code(source: str) -> bool:
    return any(line.split("#", 1)[0].strip() for line in source.splitlines())


def _is_relative_branch(word: int) -> bool:
    return (word >> 26) in (16, 18) and not word & 2  # bc / b with AA clear


def build_section(lib_source: str, hooks: list[Hook], symbols: Mapping[str, int]) -> tuple[bytes, dict[str, int]]:
    """Assemble the library at SECTION_BASE and each stub from STUB_BASE up.

    Returns the SECTION_SIZE bytes and the address of every stub by hook name.
    """
    names = [h.name for h in hooks]
    addresses = [h.address for h in hooks]
    if len(set(names)) != len(names):
        raise PatchError(f"duplicate hook names: {sorted(n for n in names if names.count(n) > 1)}")
    if len(set(addresses)) != len(addresses):
        raise PatchError("two hooks share an address")

    section = bytearray(memmap.SECTION_SIZE)
    if _has_code(lib_source):
        try:
            lib = assemble(lib_source, memmap.SECTION_BASE, symbols)
        except AsmError as e:
            raise PatchError(f"library: {e}") from e
        room = memmap.OVERFLOW_TABLE_B - memmap.SECTION_BASE  # card B's overflow table lies between library and stubs
        if len(lib) > room:
            raise PatchError(f"library is {len(lib):#x} bytes, only {room:#x} fit")
        section[:len(lib)] = lib

    stubs: dict[str, int] = {}
    cursor = memmap.STUB_BASE
    for h in hooks:
        if h.returns not in ("back", "self"):
            raise PatchError(f"hook {h.name}: returns must be 'back' or 'self', not {h.returns!r}")
        source = h.source
        if "{ORIG}" in source:
            if _is_relative_branch(h.original):
                raise PatchError(f"hook {h.name}: original {h.original:#010x} is a relative branch and cannot be re-executed")
            source = source.replace("{ORIG}", f".long 0x{h.original:08X}")
        if h.returns == "back":
            source += f"\nb 0x{h.address + 4:x}\n"
        try:
            code = assemble(source, cursor, symbols)
        except AsmError as e:
            raise PatchError(f"hook {h.name}: {e}") from e
        if cursor + len(code) > memmap.STUB_END:
            raise PatchError(f"hook {h.name}: stubs would pass {memmap.STUB_END:#x}")
        section[cursor - memmap.SECTION_BASE: cursor - memmap.SECTION_BASE + len(code)] = code
        stubs[h.name] = cursor
        cursor = _align_up(cursor + len(code), 0x10)

    off = memmap.MARKER - memmap.SECTION_BASE
    section[off:off + 4] = memmap.MARKER_VALUE.to_bytes(4, "big")
    return bytes(section), stubs


def apply(dol: Dol, hooks: list[Hook], section: bytes, stubs: dict[str, int]) -> None:
    """Check every hook site and the target region, write `b stub` over each hook, then overwrite the region.

    Nothing is written on error. The region is existing game code that nothing can reach (see memmap).
    """
    if len(section) != memmap.SECTION_SIZE:
        raise PatchError(f"section is {len(section):#x} bytes, expected {memmap.SECTION_SIZE:#x}")
    if section[memmap.MARKER - memmap.SECTION_BASE:][:4] != memmap.MARKER_VALUE.to_bytes(4, "big"):
        raise PatchError("section lacks the marker word")
    branches: list[tuple[int, int]] = []
    for h in hooks:
        if h.address in memmap.FORBIDDEN_HOOKS:
            raise PatchError(f"hook {h.name}: {h.address:#010x} is reserved by other code (memmap.FORBIDDEN_HOOKS)")
        try:
            word = dol.read_word(h.address)
        except ValueError as e:
            raise PatchError(f"hook {h.name}: {h.address:#010x} is not in the DOL") from e
        if word != h.original:
            raise PatchError(f"hook {h.name}: DOL holds {word:#010x} at {h.address:#010x}, hook expects {h.original:#010x}")
        stub = stubs[h.name]
        delta = stub - h.address
        if not -0x2000000 <= delta < 0x2000000:
            raise PatchError(f"hook {h.name}: stub {stub:#010x} is out of branch range")
        branches.append((h.address, 0x48000000 | (delta & 0x03FFFFFC)))
    region = dol.read(memmap.SECTION_BASE, memmap.SECTION_SIZE)
    if hashlib.sha256(region).hexdigest() != memmap.SECTION_ORIGINAL_SHA256:
        raise PatchError(f"{memmap.SECTION_BASE:#010x}..+{memmap.SECTION_SIZE:#x} is not the known original game code "
                         "(already patched, or a different PsoV3.dol)")
    for address, word in branches:
        dol.write(address, word.to_bytes(4, "big"))
    dol.write(memmap.SECTION_BASE, section)


def _stub_branch_sites(dol: Dol) -> set[int]:
    """Every `b` outside our region whose target lies in the stub area: the hook sites of a build already in `dol`."""
    end = memmap.SECTION_BASE + memmap.SECTION_SIZE
    sites = set()
    for s in dol.sections:
        if s.kind != "text":
            continue
        data = dol.read(s.address, s.size)
        for k in range(0, s.size - 3, 4):
            address = s.address + k
            word = int.from_bytes(data[k:k + 4], "big")
            if memmap.SECTION_BASE <= address < end or (word >> 26) != 18 or word & 3:
                continue
            delta = word & 0x03FFFFFC
            if delta & 0x02000000:
                delta -= 0x04000000
            if memmap.STUB_BASE <= (address + delta) & 0xFFFFFFFF < memmap.STUB_END:
                sites.add(address)
    return sites


def replace_section(dol: Dol, hooks: list[Hook], section: bytes, stubs: dict[str, int], *, base_sha256: str) -> None:
    """Swap an earlier build of our section for `section` in an executable that already holds one (a release made from the
    previous release's image), and point every hook site at its new stub.

    The region must hash to `base_sha256` (the base's own section). Every site of the base that branches into the stub area
    must be one of `hooks` (a dropped hook would jump into whatever the new section has there); a hook that is new must
    still hold its original word. Nothing is written on error, and nothing outside the region and the hook sites changes.
    """
    if len(section) != memmap.SECTION_SIZE:
        raise PatchError(f"section is {len(section):#x} bytes, expected {memmap.SECTION_SIZE:#x}")
    if section[memmap.MARKER - memmap.SECTION_BASE:][:4] != memmap.MARKER_VALUE.to_bytes(4, "big"):
        raise PatchError("section lacks the marker word")
    region = dol.read(memmap.SECTION_BASE, memmap.SECTION_SIZE)
    actual = hashlib.sha256(region).hexdigest()
    if actual != base_sha256:
        raise PatchError(f"the base's section {memmap.SECTION_BASE:#010x}..+{memmap.SECTION_SIZE:#x} has SHA-256 {actual}, "
                         f"expected {base_sha256}")
    old_sites = _stub_branch_sites(dol)
    dropped = old_sites - {h.address for h in hooks}
    if dropped:
        raise PatchError("the base has hooks the new code drops, at " + ", ".join(f"{a:#010x}" for a in sorted(dropped)))
    branches: list[tuple[int, int]] = []
    for h in hooks:
        if h.address in memmap.FORBIDDEN_HOOKS:
            raise PatchError(f"hook {h.name}: {h.address:#010x} is reserved by other code (memmap.FORBIDDEN_HOOKS)")
        try:
            word = dol.read_word(h.address)
        except ValueError as e:
            raise PatchError(f"hook {h.name}: {h.address:#010x} is not in the DOL") from e
        if h.address not in old_sites and word != h.original:
            raise PatchError(f"hook {h.name}: DOL holds {word:#010x} at {h.address:#010x}, hook expects {h.original:#010x} "
                             "(or a branch of the base's build)")
        delta = stubs[h.name] - h.address
        if not -0x2000000 <= delta < 0x2000000:
            raise PatchError(f"hook {h.name}: stub {stubs[h.name]:#010x} is out of branch range")
        branches.append((h.address, 0x48000000 | (delta & 0x03FFFFFC)))
    for address, word in branches:
        dol.write(address, word.to_bytes(4, "big"))
    dol.write(memmap.SECTION_BASE, section)
