"""Releases 1.2.0c5 and 1.2.1c5: the tech level of the technique series weapons (our work notes
and the dated note of 1.2.1c5, 2026-11-15-tech-levels-121-design.md).

The level a weapon casts is one instruction in PsoV3.dol (docs/research/game-program.md, "Technique-series weapons"): either a literal
`li` (SOUL BANISH, CADUCEUS, ...) or, for the weapons that roll a random level after every cast, the `mr` that copies the rolled
level into the tech call. data/tech_levels.json lists the rows; this module checks every word against the real executable and
overwrites it with `li rD,level-1`. A weapon whose level is rolled between two shown levels (TWIN BLAZE, 7 to 10, since 1.2.1c5)
has two words: the `mr` becomes `addi rD,r3,lowest-1` and the roll range `li r4,N` becomes N = highest - lowest + 1. The checks and
the write go through ragol.patcher, like every other word patch.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from pathlib import Path

from ragol import memmap
from ragol.config import ROOT
from ragol.dol import Dol
from ragol.drops import MODE, TEST_RATES
from ragol.patcher import PatchError, WordPatch, apply_patches
from ragol.text import NAME_COLLECTION

DATA_FILE = ROOT / "data" / "tech_levels.json"
GROUP = "tech"
KINDS = ("literal", "random", "random_range")
REGISTERS = (5, 6)  # the argument register of the tech factories that holds the level (Gifoie, Deband and Shifta: r5)
MAX_SHOWN_LEVEL = 30
LEVEL_REGISTER = 3  # the getter 0x80121CA8 returns the rolled level in r3; a "random_range" site is `mr rD,r3`
RANGE_REGISTER = 4  # the class constructor sets the roll range with `li r4,N` ...
RANGE_SETTER = 0x80121CB0  # ... and `bl 0x80121CB0` (`stw r4,0x1c4(r3)`); the roll is rand() * N / 32768, so 0 to N-1


class TechLevelError(Exception):
    """The table does not match the executable, or a word cannot be written."""


@dataclass(frozen=True)
class TechLevel:
    weapon: str
    tech: str
    level: int  # the shown level (1 to 30); the instruction gets level - 1
    kind: str  # "literal", "random" or "random_range"
    address: int
    register: int
    original: int  # the word now in the game
    factory: int  # the tech factory the next bl after the word calls
    # only for kind "random_range": `level` is the lowest shown level, `max_level` the highest, and the roll range word is the
    # `li r4,N` at `range_address` (now `range_original`) whose next call is RANGE_SETTER
    max_level: int | None = None
    range_address: int | None = None
    range_original: int | None = None


def load_levels(path: Path | None = None) -> list[TechLevel]:
    data = json.loads(Path(path or DATA_FILE).read_text(encoding="utf-8"))
    return [TechLevel(weapon=r["weapon"], tech=r["tech"], level=r["level"], kind=r["kind"], address=int(r["address"], 16),
                      register=r["register"], original=int(r["original"], 16), factory=int(r["factory"], 16),
                      max_level=r.get("max_level"),
                      range_address=int(r["range_address"], 16) if "range_address" in r else None,
                      range_original=int(r["range_original"], 16) if "range_original" in r else None)
            for r in data["rows"]]


def li_word(register: int, value: int) -> int:
    """The instruction `li rD,value` (addi rD,0,value)."""
    if not 0 <= value <= 0x7FFF:
        raise ValueError(f"li value {value} does not fit")
    return 0x38000000 | (register << 21) | value


def addi_word(register: int, source: int, value: int) -> int:
    """The instruction `addi rD,rA,value` (rA other than r0)."""
    if not 0 <= value <= 0x7FFF:
        raise ValueError(f"addi value {value} does not fit")
    return 0x38000000 | (register << 21) | (source << 16) | value


def new_words(row: TechLevel) -> list[tuple[int, int]]:
    """(address, new word) of every word the row writes: one `li rD,level-1`, or for "random_range" the site `addi rD,r3,level-1` and
    the roll range word `li r4,max_level-level+1` (the roll gives 0 to range-1, the site adds level-1)."""
    if row.kind != "random_range":
        return [(row.address, li_word(row.register, row.level - 1))]
    if row.max_level is None or row.range_address is None:
        raise ValueError(f"{row.weapon} {row.tech}: a random_range row needs max_level and range_address")
    return [(row.address, addi_word(row.register, LEVEL_REGISTER, row.level - 1)),
            (row.range_address, li_word(RANGE_REGISTER, row.max_level - row.level + 1))]


def new_word(row: TechLevel) -> int:
    """The word at the row's own address (the only one for a "literal" or "random" row)."""
    return new_words(row)[0][1]


def dest_register(word: int) -> int:
    """The register an `li`/`addi` (opcode 14) or a `mr` (`or rA,rS,rS`) writes."""
    if word >> 26 == 14:
        return (word >> 21) & 31
    if word >> 26 == 31 and (word >> 1) & 0x3FF == 444 and (word >> 21) & 31 == (word >> 11) & 31:
        return (word >> 16) & 31
    raise ValueError(f"{word:#010x} is not an li, addi or mr")


def source_register(word: int) -> int:
    """The register a `mr rA,rS` (`or rA,rS,rS`) copies from."""
    if word >> 26 == 31 and (word >> 1) & 0x3FF == 444 and (word >> 21) & 31 == (word >> 11) & 31:
        return (word >> 21) & 31
    raise ValueError(f"{word:#010x} is not an mr")


def next_call(dol: Dol, address: int, limit: int = 12) -> tuple[int, int]:
    """(address, target) of the first `bl` (branch with link, relative) within `limit` words after `address`."""
    for k in range(1, limit + 1):
        pc = address + 4 * k
        word = dol.read_word(pc)
        if word >> 26 == 18 and word & 3 == 1:
            offset = word & 0x03FFFFFC
            if offset & 0x02000000:
                offset -= 0x04000000
            return pc, (pc + offset) & 0xFFFFFFFF
    raise ValueError(f"no bl within {limit} words after {address:#010x}")


WEAPONS_FILE = ROOT / "data" / "tech_weapons.json"


def load_weapons(path: Path | None = None) -> list[dict]:
    """Every technique-series weapon and the word that gives the level of each technique it casts (data/tech_weapons.json)."""
    return json.loads(Path(path or WEAPONS_FILE).read_text(encoding="utf-8"))["weapons"]


def _is_mr(word: int) -> bool:
    return word >> 26 == 31 and (word >> 1) & 0x3FF == 444 and (word >> 21) & 31 == (word >> 11) & 31


def _imm(word: int) -> int:
    value = word & 0xFFFF
    return value - 0x10000 if value & 0x8000 else value


def _li_value(word: int, register: int) -> int | None:
    """N of the word `li rD,N` when rD is `register`, else None."""
    if word >> 26 == 14 and (word >> 16) & 31 == 0 and (word >> 21) & 31 == register:
        return _imm(word)
    return None


def read_cast_levels(dol: Dol, cast: dict) -> tuple[list[int], str]:
    """The shown levels one technique of a weapon is cast at, read from the executable, and how the level is set: "fixed",
    "rolled" (again after every cast, uniform) or "by attacker" (MASER BEAM and POWER MASER: one of a few fixed levels, chosen by a
    value of the attacker). A word of any other shape is refused, as is a next call that is not the row's tech factory."""
    address, register = int(cast["address"], 16), cast["register"]
    who = f"{cast['tech']} at {address:#010x}"
    _pc, target = next_call(dol, address)
    if target != int(cast["factory"], 16):
        raise TechLevelError(f"{who}: the next call goes to {target:#010x}, not to the factory {cast['factory']}")
    word = dol.read_word(address)
    fixed = _li_value(word, register)
    if fixed is not None:
        return [fixed + 1], "fixed"
    if word >> 26 == 14 and (word >> 21) & 31 == register and (word >> 16) & 31 == LEVEL_REGISTER:
        offset = _imm(word)  # addi rD,r3,K: the rolled level plus K
    elif _is_mr(word) and dest_register(word) == register and source_register(word) == LEVEL_REGISTER:
        offset = 0
    elif _is_mr(word) and dest_register(word) == register and cast.get("level_sources"):
        source = source_register(word)
        levels = []
        for a in cast["level_sources"]:
            value = _li_value(dol.read_word(int(a, 16)), source)
            if value is None:
                raise TechLevelError(f"{who}: the word at {a} is not li r{source},N")
            levels.append(value + 1)
        return sorted(set(levels)), "by attacker"
    else:
        raise TechLevelError(f"{who}: {word:#010x} is not a level word this table knows")
    if not cast.get("range_address"):
        raise TechLevelError(f"{who}: a rolled level needs range_address")
    range_address = int(cast["range_address"], 16)
    count = _li_value(dol.read_word(range_address), RANGE_REGISTER)
    _pc, setter = next_call(dol, range_address, limit=4)
    if count is None or count < 1 or setter != RANGE_SETTER:
        raise TechLevelError(f"{who}: the roll range at {range_address:#010x} is not li r4,N before bl {RANGE_SETTER:#010x}")
    return list(range(offset + 1, offset + count + 1)), "rolled"


def levels_text(levels: list[int], how: str) -> str:
    """'25', '7 to 10' (rolled) or '4 or 9' (by attacker)."""
    if len(levels) == 1:
        return str(levels[0])
    if how == "rolled":
        return f"{levels[0]} to {levels[-1]}"
    return " or ".join(map(str, levels))


def _word_problems(dol: Dol, who: str, label: str, address: int, original: int, register: int, call: int, call_label: str) -> list[str]:
    """The checks every word shares: it holds `original`, that word writes `register`, and the next bl goes to `call`. `label` names
    the word in the messages: "word" (the site) or "range word"."""
    out: list[str] = []
    register_label = "register" if label == "word" else "range register"
    try:
        word = dol.read_word(address)
    except ValueError:
        return [f"{who}{label} {address:#010x} is not in the executable"]
    if word != original:
        out.append(f"{who}the {label} at {address:#010x} is {word:#010x}, the table expects {original:#010x}")
    try:
        if dest_register(original) != register:
            out.append(f"{who}the original {label} {original:#010x} writes r{dest_register(original)}, the table says {register_label} r{register}")
    except ValueError as e:
        out.append(f"{who}the original {label} is not usable: {e}")
    try:
        call_at, target = next_call(dol, address)
        if target != call:
            out.append(f"{who}the next call after the {label} (at {call_at:#010x}) goes to {target:#010x}, the table says the {call_label} is {call:#010x}")
    except ValueError:
        out.append(f"{who}no call (bl) after the {label} at {address:#010x}")
    return out


def verify(dol: Dol, rows: list[TechLevel]) -> list[str]:
    """Check the table and every row against the executable. One message per problem, an empty list when all is well."""
    out: list[str] = []
    first_use: dict[int, str] = {}

    def use(address: int, what: str, who: str) -> None:
        if address in first_use:
            out.append(f"{who}address {address:#010x} is used twice (also by {first_use[address]})")
        first_use.setdefault(address, what)

    for r in rows:
        who = f"{r.weapon} {r.tech}: "
        if not 1 <= r.level <= MAX_SHOWN_LEVEL:
            out.append(f"{who}level {r.level} is outside 1 to {MAX_SHOWN_LEVEL}")
        if r.kind not in KINDS:
            out.append(f"{who}kind {r.kind!r} is not one of {KINDS}")
        if r.register not in REGISTERS:
            out.append(f"{who}register r{r.register} is not one of {REGISTERS}")
        use(r.address, f"{r.weapon} {r.tech}", who)
        out += _word_problems(dol, who, "word", r.address, r.original, r.register, r.factory, "factory")
        has_range = (r.max_level, r.range_address, r.range_original) != (None, None, None)
        if r.kind != "random_range":
            if has_range:
                out.append(f"{who}max_level and the range word belong to kind random_range only, this row is {r.kind!r}")
            continue
        # a level rolled between two shown levels: the site copies the getter result, and the roll range word is `li r4,N`
        if r.max_level is None or not r.level <= r.max_level <= MAX_SHOWN_LEVEL:
            out.append(f"{who}max_level {r.max_level} must be between the level {r.level} and {MAX_SHOWN_LEVEL}")
        try:
            if source_register(r.original) != LEVEL_REGISTER:
                out.append(f"{who}the original word {r.original:#010x} copies r{source_register(r.original)}, not r{LEVEL_REGISTER}: "
                           f"the source must be the rolled level the getter returns")
        except ValueError:
            out.append(f"{who}the original word {r.original:#010x} is not an mr, the source of a rolled level is r{LEVEL_REGISTER}")
        if r.range_address is None or r.range_original is None:
            out.append(f"{who}a random_range row needs its range word (range_address and range_original)")
            continue
        use(r.range_address, f"{r.weapon} {r.tech} range word", who)
        out += _word_problems(dol, who, "range word", r.range_address, r.range_original, RANGE_REGISTER, RANGE_SETTER, "range setter")
    return out


def as_patches(rows: list[TechLevel]) -> list[WordPatch]:
    out: list[WordPatch] = []
    for r in rows:
        (site, site_word), *rest = new_words(r)
        out.append(WordPatch(f"{r.weapon} {r.tech}", site, r.original, site_word, GROUP))
        for address, word in rest:
            out.append(WordPatch(f"{r.weapon} {r.tech} roll range", address, r.range_original, word, GROUP))
    return out


def patch_dol(dol_bytes: bytes, rows: list[TechLevel] | None = None) -> bytes:
    """A PsoV3.dol with the tech levels of `rows` (default: data/tech_levels.json). Nothing is written unless every row matches."""
    rows = load_levels() if rows is None else rows
    dol = Dol.parse(dol_bytes)
    problems = verify(dol, rows)
    if problems:
        raise TechLevelError("the executable does not match data/tech_levels.json, nothing was written:\n  " + "\n  ".join(problems))
    # Ralf's Action Replay codes ("Improved Hildeblue's Cane / Twin Blaze / Technical Crozier Special") write three of these words in
    # tovox's Dolphin; the release replaces them on the disc on purpose. A hook or the word in front of a hook stays refused.
    patches = as_patches(rows)
    superseded = {pt.address for pt in patches if pt.address in memmap.AR_PATCHES}
    try:
        apply_patches(dol, patches, superseded=superseded)
    except PatchError as e:
        raise TechLevelError(str(e)) from e
    return dol.to_bytes()


# --- test drops (test builds only, never a release) ---

def load_test_drops(path: Path | None = None) -> dict[str, list[tuple[str, str]]]:
    """Box area to [(item code, name)] in slot order, from data/tech_levels.json "test_drops", or from `path`: a file with a
    "test_drops" key of the same shape, or that mapping alone. At most len(TEST_RATES) items per area."""
    source = Path(path or DATA_FILE)
    data = json.loads(source.read_text(encoding="utf-8"))
    table = data.get("test_drops", data) if path else data["test_drops"]
    drops = {area: [(code, name) for code, name in entries] for area, entries in table.items() if not area.startswith("_")}
    for area, entries in drops.items():
        if not 1 <= len(entries) <= len(TEST_RATES):
            raise ValueError(f"{source}: {area} lists {len(entries)} items, a box area takes 1 to {len(TEST_RATES)}")
    return drops


def apply_test_drops(rare: dict, drops: dict[str, list[tuple[str, str]]]) -> dict:
    """A copy of a decoded rare table where, in Episode 1 Normal and every section ID, slot k of each area in `drops` is the k-th item
    of its list at rate drops.TEST_RATES[k]. Slots that are not listed, and everything else, stay as they are."""
    out = copy.deepcopy(rare)
    for tbl in out[MODE]["Episode1"]["Normal"].values():
        for area, entries in drops.items():
            if area not in tbl:
                raise ValueError(f"the rare table has no area {area!r} (box areas are named like 'Box-Forest1')")
            for k, (code, name) in enumerate(entries):
                tbl[area][k] = [TEST_RATES[k], int(code, 16), name]
    return out


def check_test_drop_names(pmt: dict, text: dict, drops: dict[str, list[tuple[str, str]]]) -> list[str]:
    """One message per listed item whose code is not in ItemPMT or whose text id does not name the item in text collection 0."""
    names = text["collections"][NAME_COLLECTION]
    out: list[str] = []
    for area, entries in drops.items():
        for code, name in entries:
            item = pmt["Items"].get(code)
            if item is None:
                out.append(f"{area} {code} ({name}): no item with this code in ItemPMT")
            elif not 0 <= item["ID"] < len(names) or names[item["ID"]] != name:
                actual = names[item["ID"]] if 0 <= item["ID"] < len(names) else None
                out.append(f"{area} {code}: the text id {item['ID']} is named {actual!r}, the table says {name!r}")
    return out
