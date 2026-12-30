"""List what a release changes in the game program (PsoV3.dol): Native against the original, Widescreen against Native.

    python -m ragol.dolchanges --symbols <symbols.txt> --out <report.md>

`--symbols` is the public pso-decomp file config/GPOE8P/psov3/symbols.txt. The explanations are in
data/program_changes.json. The report holds addresses, names, counts and explanations only, never game code.
"""
from __future__ import annotations

import argparse
import json
import re
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ragol import memmap, techlevels
from ragol.config import RELEASE_LATEST, ROOT
from ragol.dol import Dol
from ragol.iso import GcIso
from ragol.release import code_sites

OWN_START = memmap.SECTION_BASE
OWN_END = memmap.SECTION_BASE + memmap.SECTION_SIZE
NOTES = ROOT / "data" / "program_changes.json"
ORIGINAL = ROOT / "build" / "orig-disc" / "PSO-Plus-USA-Rev2.iso"
_SYMBOL = re.compile(r"^(\S+) = \.\w+:0x([0-9A-Fa-f]+);.*?\bsize:0x([0-9A-Fa-f]+)")


@dataclass(frozen=True)
class Symbol:
    address: int
    size: int
    name: str


@dataclass(frozen=True)
class Change:
    address: int  # the first changed word
    words: int
    function: str
    category: str  # packs | release | unknown


def load_symbols(path: Path) -> list[Symbol]:
    found = (_SYMBOL.match(line) for line in Path(path).read_text(encoding="utf-8").splitlines())
    return sorted((Symbol(int(m[2], 16), int(m[3], 16), m[1]) for m in found if m), key=lambda s: s.address)


def _words(data: bytes) -> dict[int, bytes]:
    dol = Dol.parse(data)
    out = {}
    for s in dol.sections:
        body = dol.read(s.address, s.size)
        out.update((s.address + i, body[i:i + 4]) for i in range(0, s.size - 3, 4))
    return out


def in_own_region(c: Change) -> bool:
    return OWN_START <= c.address < OWN_END


@lru_cache(maxsize=1)
def _pack_sites() -> frozenset[int]:
    return frozenset(code_sites())


@lru_cache(maxsize=1)
def _release_sites() -> frozenset[int]:
    """Every word of the change lists, plus the technique levels of the releases before them.

    Not the words for one disc ("disc"): they repeat or repair what Return to Ragol changed on the other disc, so they need an
    explanation in the notes like its other changes."""
    sites = {address for row in techlevels.load_levels() for address, _ in techlevels.new_words(row)}
    for path in sorted((ROOT / "data" / "changes").glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        for key in ("dol_words", "dol_patches"):
            sites.update(int(row["address"], 16) for row in raw.get(key, []) if not row.get("disc"))
    return frozenset(sites)


def classify(c: Change) -> str:
    if in_own_region(c) or c.address in _pack_sites():
        return "packs"
    return "release" if c.address in _release_sites() else "unknown"


def changes(orig: bytes, new: bytes, symbols: list[Symbol]) -> list[Change]:
    """One entry per named function or data item, split where it holds words of more than one category."""
    a, b, blank = _words(orig), _words(new), b"\0" * 4
    starts = [s.address for s in symbols]
    groups: dict[tuple, list[int]] = {}
    for address in sorted(a.keys() | b.keys()):
        if a.get(address, blank) == b.get(address, blank):
            continue
        i = bisect_right(starts, address) - 1
        covered = i >= 0 and address < symbols[i].address + max(symbols[i].size, 4)
        name, start = (symbols[i].name, symbols[i].address) if covered else (f"{address:#010x}", address)
        word = Change(address, 1, name, "")
        groups.setdefault((start, name, in_own_region(word), classify(word)), []).append(address)
    return sorted((Change(at[0], len(at), name, category) for (_, name, _, category), at in groups.items()),
                  key=lambda c: c.address)


def load_notes(path: Path = NOTES, key: str = "groups") -> list[dict]:
    """The explained groups: title, what, pc, addresses (first changed word of each Change).

    `groups` compares the Native disc with the original, `wide_groups` the Widescreen disc with the Native one."""
    return json.loads(path.read_text(encoding="utf-8"))[key]


def _addresses(group: dict) -> set[int]:
    return {int(x, 16) for x in group["addresses"]}


def unexplained(found: list[Change], notes: list[dict]) -> list[Change]:
    known = set().union(*(_addresses(g) for g in notes))
    return [c for c in found if c.category == "unknown" and c.address not in known]


def _rows(rows: list[Change]) -> list[str]:
    return ["| Address | Function or data | Words |", "|---|---|---|",
            *(f"| 0x{c.address:08X} | `{c.function}` | {c.words} |" for c in rows), ""]


def _explained(rows: list[Change], notes: list[dict]) -> list[str]:
    out = []
    for g in notes:
        mine = [c for c in rows if c.address in _addresses(g)]
        if mine:
            out += [f"### {g['title']}", "", g["what"], "", f"PC version: {g['pc']}", ""]
            if g.get("question"):
                out += [f"Question for GMK: {g['question']}", ""]
            out += _rows(mine)
    open_ = unexplained(rows, notes)
    return out + (["### Not explained yet", "", *_rows(open_)] if open_ else [])


def report(found: list[Change], notes: list[dict], wide: list[Change] = (), wide_notes: list[dict] = ()) -> str:
    own = [c for c in found if in_own_region(c)]
    outside = [c for c in found if not in_own_region(c)]
    unknown = [c for c in outside if c.category == "unknown"]
    open_ = unexplained(found, notes)

    def total(rows: list[Change]) -> str:
        return f"{sum(c.words for c in rows)} words in {len(rows)} places"

    out = ["# What Return to Ragol changes in the game program", "",
           "Generated by `python -m ragol.dolchanges` from the original disc and the newest release images. "
           "Change the explanations in `data/program_changes.json`, not here. They were read from the changed code "
           "and the public names of pso-decomp; nothing here was tested in the game for this list.", "",
           f"- All changes on the Native disc: {sum(c.words for c in found)} words",
           f"- Our own code region: {sum(c.words for c in own)} words",
           f"- Item pack hooks and patches outside it: {total([c for c in outside if c.category == 'packs'])}",
           f"- Words from our release change lists: {total([c for c in outside if c.category == 'release'])}",
           f"- Return to Ragol's other changes: {total(unknown)}, {len(open_)} of them not explained", "",
           "## Return to Ragol's other changes", ""]
    out += _explained(unknown, notes)
    out += ["## Item pack hooks and patches", "", "Explained in `docs/item-packs-technical.md`.", "",
            *_rows([c for c in outside if c.category == "packs"]),
            "## Words from our release change lists", "", "Explained in `data/changes/` and `data/tech_levels.json`.", "",
            *_rows([c for c in outside if c.category == "release"])]
    if wide:
        out += ["## Where the Widescreen disc differs from the Native disc", "",
                f"{total(wide)}, {len(unexplained(wide, wide_notes))} of them not explained. Everything above is on both "
                "discs unless this part says otherwise. Many of these are public fixes by Ralf and Aleron Ives, matched "
                "by address with newserv's `BugFixes`, `Decoction`, `Movement` and `ChatFeatures` patches.", "",
                *_explained(wide, wide_notes)]
    return "\n".join(out).rstrip() + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--symbols", type=Path, required=True)
    p.add_argument("--original", type=Path, default=ORIGINAL)
    p.add_argument("--release", type=Path, default=ROOT / "releases" / f"RtR-{RELEASE_LATEST}-Native.iso")
    p.add_argument("--wide", type=Path, default=ROOT / "releases" / f"RtR-{RELEASE_LATEST}-Wide.iso")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    notes, wide_notes, symbols = load_notes(), load_notes(key="wide_groups"), load_symbols(args.symbols)
    original, native, wide = (GcIso(p).read("PsoV3.dol") for p in (args.original, args.release, args.wide))
    found, extra = changes(original, native, symbols), changes(native, wide, symbols)
    args.out.write_text(report(found, notes, extra, wide_notes), encoding="utf-8", newline="\n")
    print(f"{args.out}: {len(found)} entries, {len(unexplained(found, notes))} not explained; "
          f"Widescreen {len(extra)}, {len(unexplained(extra, wide_notes))} not explained")


if __name__ == "__main__":
    main()
