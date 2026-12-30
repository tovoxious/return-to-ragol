"""The item packs code in PsoV3.dol: our library and the hooks of asm/hooks.toml, applied to the original v1.1.0 BETA executable.

Until 2026-11-23 this module also built release 1.1.0c1 (the item packs on the v1.1.0 BETA discs: python -m ragol.build). That build
was retired when releases started to be built from the previous release image (ragol.release; tovox, 2026-11-23); its changes are in
every later release. The functions below stay because the tests check the hooks with them, and a change to the item packs code (such
as the split screen fix planned for 1.2.3c7) is built and checked with them before it goes into a release. The release build itself is
in git history.
"""
from __future__ import annotations

from ragol import memmap
from ragol.config import ROOT
from ragol.dol import Dol
from ragol.patcher import DEBUG_GROUPS, Hook, PatchError, apply, apply_patches, build_section, load_hooks, load_patches, select_hooks


def marker_dol(dol_bytes: bytes) -> bytes:
    """PsoV3.dol with our region filled and no hooks: boots exactly like the original (gate G1)."""
    dol = Dol.parse(dol_bytes)
    lib = (ROOT / "asm" / "lib.s").read_text(encoding="utf-8")
    section, stubs = build_section(lib, [], memmap.symbols())
    apply(dol, [], section, stubs)
    return dol.to_bytes()


def check_groups(hooks: list[Hook]) -> None:
    """Capacity hooks without the export cap, the import and the persistence lose or corrupt a save with more than 30 items (plan Global Constraints)."""
    groups = {h.group for h in hooks} | ({"import"} if any(h.replaces == "h5_import" for h in hooks) else set())
    if "capacity" in groups:
        missing = {"export_cap", "import", "persist"} - groups
        if missing:
            raise PatchError(f"capacity hooks need the groups {sorted(missing)} too: saving more than 30 items without them corrupts the character")


def code_dol(dol_bytes: bytes, groups: set[str] | None = None) -> bytes:
    """PsoV3.dol with our code: library, the hooks of asm/hooks.toml (only those in `groups` when given; group "debug" only when asked for), and the
    group rule enforced on what is built."""
    dol = Dol.parse(dol_bytes)
    hooks = select_hooks(load_hooks(ROOT / "asm" / "hooks.toml"), groups)
    check_groups(hooks)
    lib = (ROOT / "asm" / "lib.s").read_text(encoding="utf-8")
    section, stubs = build_section(lib, hooks, memmap.symbols())
    apply(dol, hooks, section, stubs)
    apply_patches(dol, [pt for pt in load_patches(ROOT / "asm" / "hooks.toml")
                        if (pt.group in groups if groups is not None else pt.group not in DEBUG_GROUPS)])
    return dol.to_bytes()
