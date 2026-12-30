"""Build a release from the previous release's images plus a change list (tovox, 2026-11-23: the newest release image is the source of
truth; our work notes).

data/changes/<release>.json names its base release (whose two images in releases/ are pinned in config.RELEASE_BASES) and lists
the changes, each with the value the base must hold:
  - "drops": rare drop rates of enemies (itemrt.gsl), written with ragol.rareset.patch_archive (only the probability bytes change);
  - "renames": item names (English text), looked up by item code in ItemPMT so only that item's text entry changes;
  - "dol_words": one word patches of PsoV3.dol in the format of data/tech_levels.json (ragol.techlevels.patch_dol);
  - "code": our code (asm/lib.s and the release hooks of asm/hooks.toml) built now and swapped into PsoV3.dol in place of the
    base's build (ragol.patcher.replace_section). "base_section_sha256" pins the base's section, "section_sha256" the new one,
    so a later change of the code cannot slip into this release unseen;
  - "s_ranks": S-Rank weapon rows, requirements, special attack reach, stars and own text entries (ragol.srank; since 1.3.0c8);
  - "boxes": the event box tables of ItemPMT, written whole (ragol.boxes);
  - "dol_patches": one word patches of PsoV3.dol, each naming the word the base holds, and since 1.3.4c8 optionally the one disc
    it is for ("disc": "Wide" or "Native"; without it a patch is for both);
  - "classes": who can equip single items (ItemPMT UsabilityFlags; since 1.3.1c8);
  - "s_rank_rule": no class can equip an S-Rank that is neither named nor of an open type (srank.close_unnamed; since 1.3.2c8);
  - "stats": damage, ATA and maximum grind of single weapons, field by field with the old value (since 1.3.2c8);
  - "s_rank_balance": one line of stats per S-Rank type, single weapons, photon colors, RangedSpecials (ragol.balance; since 1.3.3c8);
  - "text_entries": an own name, description and star entry for an item that shares its text with another one (since 1.3.3c8);
  - "texts": descriptions, per language with the text the base must hold (since 1.3.3c8).
ItemPMT and the five text archives are decoded with newserv, changed as JSON and encoded again. Every change is checked before
anything is written, and every mismatch is listed. The image is written as <output>.partial, read back (rare table, ItemPMT, the five
text archives, executable, and every other file byte for byte against the base) and only then moved into place.

CLI: python -m ragol.release RELEASE [--native] [--out PATH] [--test-drops-file PATH] [--check]
  RELEASE      the change list data/changes/RELEASE.json (for example 1.2.3c7)
  --native     the Native (4:3) image, built from the base's Native image (default: Wide from Wide)
  --out PATH   where to write (default releases/RtR-RELEASE-Wide.iso; a test build goes to build/ with -TEST in its name)
  --test-drops-file PATH
               a test build (never a release): Episode 1 Normal boxes drop the items of PATH (format of
               data/test_drops/*.json: "test_drops", box area such as "Box-Forest1" or enemy such as "BOOMA" to at
               most three [item code, name] pairs, one for an enemy; optional "test_boxes", event box code to the
               [item code, name] pairs that replace that whole box, weights split evenly)
  --check      check every change against the base image and stop, writing nothing
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from ragol import balance, boxes, memmap, srank, techlevels
from ragol.build import check_groups
from ragol.config import RELEASE_BASES, ROOT, Config, image_path, load_config, remove_test_images, sha256_file
from ragol.dol import Dol
from ragol.patcher import DEBUG_GROUPS, PatchError, build_section, load_hooks, load_patches, replace_section, select_hooks
from ragol.gamedata import SECTION_IDS
from ragol.iso import GcIso, reset_working_copy
from ragol.newserv import Newserv, dumps_for_newserv, loads
from ragol.rareset import MONSTER_INDEX, SECTION_NAMES, fraction_to_prob_floor, patch_archive, prob_to_fraction
from ragol.text import DESC_COLLECTION, LANGUAGES, MAX_DESC_LINE, NAME_COLLECTION, add_item_text

CHANGES_DATA = ROOT / "data" / "changes"
DIFFICULTIES = ("Normal", "Hard", "VeryHard", "Ultimate")
MODE = "Normal"  # Battle, Solo and Challenge are views of the same archive members (docs/research/game-program.md)
TOUCHED = ("ItemPMT.prs", "itemrt.gsl", *(f"{lang}.{ext}" for lang in LANGUAGES for ext in ("pr2", "pr3")), "PsoV3.dol")
# The game decompresses ItemPMT.prs into a buffer of this size: the loader 0x8011CE40 calls 0x8010FE6C with r5 = 0x10000, which
# allocates the destination (0x80147AA8) and decompresses into it (0x800F7D30, 0x8036F5B0) without a size check of its own;
# 0x800F9C00 then relocates the table in place. 1.2.3c7 decompresses to 65,056 bytes (docs/research/game-program.md, 2026-12-04).
ITEMPMT_MAX_SIZE: int | None = 0x10000


class ReleaseError(Exception):
    """The change list does not match the base, or the built image is not what was intended. Nothing is moved into place."""


@dataclass(frozen=True)
class DropChange:
    episode: int
    difficulty: str
    enemy: str  # newserv's key (Ultimate names map to the base key: GILLCHIC is Gillchich)
    item: int
    item_name: str
    section_ids: tuple[str, ...]  # our spellings (Greenill), in SECTION_IDS order
    old_rate: str
    new_rate: str
    why: str = ""


@dataclass(frozen=True)
class Rename:
    code: str
    old_name: str
    new_name: str
    why: str = ""


@dataclass(frozen=True)
class ClassChange:
    """Who can equip one item: its ItemPMT UsabilityFlags (srank.CLASS_MASKS), the value the base must hold and the new one."""
    code: str
    name: str  # the English name of the item's text id in the base
    old: int
    new: int
    why: str = ""


STAT_LIMITS = {"ATPMin": 0xFFFF, "ATPMax": 0xFFFF, "ATA": 0xFF, "MaxGrind": 0xFF}  # what each field of a weapon row can hold


@dataclass(frozen=True)
class StatChange:
    """Damage, ATA or maximum grind of one weapon."""
    code: str
    name: str  # the English name of the item's text id in the base
    fields: tuple[tuple[str, int, int], ...]  # (a key of STAT_LIMITS, the value the base must hold, the new one)
    why: str = ""


@dataclass(frozen=True)
class TextChange:
    """The description of one item, in one or more languages (the bytes of the archive read as latin-1, as newserv decodes them)."""
    code: str
    name: str  # the English name of the item's text id in the base
    texts: tuple[tuple[str, str, str], ...]  # (a key of text.LANGUAGES, the text the base must hold, the new one)
    why: str = ""


@dataclass(frozen=True)
class TextEntry:
    """An own text entry for an item that shares its name and description with another item: the names, the other languages'
    descriptions and the star are copied from the shared entry, the English description is new."""
    code: str
    name: str  # the English name of the item's text id in the base
    text_id: int
    description: tuple[str, ...]  # English lines
    why: str = ""


@dataclass(frozen=True)
class CodeChange:
    base_section_sha256: str  # our section as the base release holds it
    section_sha256: str  # our section as asm/ builds it for this release
    why: str = ""


DISCS = ("Wide", "Native")


@dataclass(frozen=True)
class DolPatch:
    """One word of PsoV3.dol: the word the base must hold and the word written instead. `disc` names the one disc it is for
    ("Wide" or "Native", since 1.3.4c8: GMK made some changes on one disc only); None means both."""
    address: int
    old: int
    new: int
    why: str = ""
    disc: str | None = None


def disc_patches(patches, native: bool) -> list[DolPatch]:
    """The patches of `patches` that the Native (`native`) or the Widescreen disc takes: its own and those for both."""
    disc = "Native" if native else "Wide"
    return [p for p in patches if p.disc in (None, disc)]


@dataclass(frozen=True)
class ChangeList:
    release: str
    base: str
    drops: tuple[DropChange, ...]
    renames: tuple[Rename, ...]
    dol_words: tuple[techlevels.TechLevel, ...]
    code: CodeChange | None = None
    s_ranks: srank.SRankChanges | None = None
    boxes: tuple[boxes.BoxChange, ...] = ()
    dol_patches: tuple[DolPatch, ...] = ()
    classes: tuple[ClassChange, ...] = ()
    s_rank_rule: srank.SRankRule | None = None
    stats: tuple[StatChange, ...] = ()
    s_rank_balance: dict | None = None  # checked by balance.parse_balance
    text_entries: tuple[TextEntry, ...] = ()
    stars: tuple[int, int] | None = None  # StarValues entries in the base and in the release, when text_entries add some
    texts: tuple[TextChange, ...] = ()


def load_changes(release: str, path: Path | None = None) -> ChangeList:
    path = Path(path) if path else CHANGES_DATA / f"{release}.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw["release"] != release:
        raise ReleaseError(f"{path} is the change list of {raw['release']}, not {release}")
    drops = []
    for d in raw.get("drops", []):
        ids = SECTION_IDS if d["section_ids"] == "all" else d["section_ids"]
        unknown = [s for s in ids if s not in SECTION_IDS]
        if unknown:
            raise ReleaseError(f"{path}: unknown section IDs {unknown}")
        drops.append(DropChange(episode=d["episode"], difficulty=d["difficulty"], enemy=d["enemy"], item=int(d["item"], 16),
                                item_name=d.get("item_name", ""), section_ids=tuple(ids), old_rate=d["old_rate"],
                                new_rate=d["new_rate"], why=d.get("why", "")))
    renames = [Rename(code=r["code"], old_name=r["old_name"], new_name=r["new_name"], why=r.get("why", "")) for r in raw.get("renames", [])]
    words = [techlevels.TechLevel(weapon=r["weapon"], tech=r["tech"], level=r["level"], kind=r["kind"], address=int(r["address"], 16),
                                  register=r["register"], original=int(r["original"], 16), factory=int(r["factory"], 16),
                                  max_level=r.get("max_level"),
                                  range_address=int(r["range_address"], 16) if "range_address" in r else None,
                                  range_original=int(r["range_original"], 16) if "range_original" in r else None)
             for r in raw.get("dol_words", [])]
    c = raw.get("code")
    code = CodeChange(base_section_sha256=c["base_section_sha256"], section_sha256=c["section_sha256"], why=c.get("why", "")) if c else None
    try:
        s_ranks = srank.parse_s_ranks(raw["s_ranks"]) if "s_ranks" in raw else None
        s_rank_rule = srank.parse_rule(raw["s_rank_rule"]) if "s_rank_rule" in raw else None
        box_changes = boxes.parse_boxes(raw.get("boxes", []))
        s_rank_balance = balance.parse_balance(raw["s_rank_balance"]) if "s_rank_balance" in raw else None
    except (ValueError, KeyError) as e:
        raise ReleaseError(f"{path}: {e}") from e
    patches = tuple(DolPatch(address=int(p["address"], 16), old=int(p["old"], 16), new=int(p["new"], 16), why=p.get("why", ""),
                             disc=p.get("disc")) for p in raw.get("dol_patches", []))
    unknown_discs = sorted({p.disc for p in patches if p.disc is not None and p.disc not in DISCS})
    if unknown_discs:
        raise ReleaseError(f"{path}: dol_patches for unknown discs {unknown_discs} (use one of {list(DISCS)}, or no disc for both)")
    classes = tuple(ClassChange(code=c["code"], name=c["name"], old=int(c["old"], 16), new=int(c["new"], 16), why=c.get("why", ""))
                    for c in raw.get("classes", []))
    stats = tuple(StatChange(code=s["code"], name=s["name"], fields=tuple((f, old, new) for f, (old, new) in s["set"].items()), why=s.get("why", ""))
                  for s in raw.get("stats", []))
    for s in stats:
        for field, _, new in s.fields:
            if field not in STAT_LIMITS or not 0 <= new <= STAT_LIMITS[field]:
                raise ReleaseError(f"{path}: {s.code} {field} cannot be set to {new}")
    own = raw.get("text_entries", {})
    text_entries = tuple(TextEntry(code=e["code"], name=e["name"], text_id=e["text_id"], description=tuple(e["description"]), why=e.get("why", ""))
                         for e in own.get("entries", []))
    texts = tuple(TextChange(code=x["code"], name=x["name"], texts=tuple((lang, old, new) for lang, (old, new) in x["set"].items()),
                             why=x.get("why", "")) for x in raw.get("texts", []))
    lines = [(e.code, line) for e in text_entries for line in e.description] + [(x.code, line) for x in texts for lang, _, new in x.texts
                                                                                if lang == "TextEnglish" for line in new.split("\n")]
    long = [f"{code} {line!r}" for code, line in lines if len(line) > MAX_DESC_LINE]
    unknown_langs = [lang for x in texts for lang, _, _ in x.texts if lang not in LANGUAGES]
    if long or unknown_langs:
        raise ReleaseError(f"{path}: description lines over {MAX_DESC_LINE} characters {long}, unknown languages {unknown_langs}")
    return ChangeList(release=release, base=raw["base"], drops=tuple(drops), renames=tuple(renames), dol_words=tuple(words), code=code,
                      s_ranks=s_ranks, boxes=box_changes, dol_patches=patches, classes=classes, s_rank_rule=s_rank_rule,
                      stats=stats, s_rank_balance=s_rank_balance, text_entries=text_entries,
                      stars=tuple(own["stars"]) if own else None, texts=texts)


def _release_code():
    """Our code as a release carries it: the library and the hooks and word patches of every group but the debug ones."""
    path = ROOT / "asm" / "hooks.toml"
    hooks = select_hooks(load_hooks(path))
    check_groups(hooks)
    section, stubs = build_section((ROOT / "asm" / "lib.s").read_text(encoding="utf-8"), hooks, memmap.symbols())
    patches = [pt for pt in load_patches(path) if pt.group not in DEBUG_GROUPS]
    return hooks, section, stubs, patches


def code_sites() -> list[int]:
    """The addresses outside our region that a code change may write: the hook sites and the word patches."""
    hooks, _, _, patches = _release_code()
    return [h.address for h in hooks] + [pt.address for pt in patches]


def code_problems(dol_bytes: bytes, code: CodeChange) -> list[str]:
    """What stops `code` from going into this executable, one message each; empty when it fits."""
    hooks, section, stubs, patches = _release_code()
    out = []
    built = hashlib.sha256(section).hexdigest()
    if built != code.section_sha256:
        out.append(f"code: asm/ builds a section with SHA-256 {built}, the change list pins section_sha256 {code.section_sha256}. "
                   "The code changed since the change list was written: check that change, then update the pin")
    dol = Dol.parse(dol_bytes)
    try:
        replace_section(dol, hooks, section, stubs, base_sha256=code.base_section_sha256)
    except PatchError as e:
        out.append(f"code: {e}")
    for pt in patches:
        word = dol.read_word(pt.address)
        if word not in (pt.original, pt.new):
            out.append(f"code: word patch {pt.name} at {pt.address:#010x}: the base holds {word:#010x}, "
                       f"expected {pt.original:#010x} or {pt.new:#010x}")
    return out


def apply_code(dol_bytes: bytes, code: CodeChange) -> bytes:
    """`dol_bytes` with our section swapped for the one asm/ builds now (see code_problems). Raises ReleaseError on a mismatch."""
    problems = code_problems(dol_bytes, code)
    if problems:
        raise ReleaseError("\n  ".join(problems))
    hooks, section, stubs, patches = _release_code()
    dol = Dol.parse(dol_bytes)
    replace_section(dol, hooks, section, stubs, base_sha256=code.base_section_sha256)
    for pt in patches:
        dol.write(pt.address, pt.new.to_bytes(4, "big"))
    return dol.to_bytes()


def dol_patch_problems(dol_bytes: bytes, patches) -> list[str]:
    """One message per one word patch whose address does not hold the word the change list expects (or is not in the DOL)."""
    dol, out = Dol.parse(dol_bytes), []
    for p in patches:
        try:
            word = dol.read_word(p.address)
        except ValueError as e:
            out.append(f"PsoV3.dol {p.address:#010x}: {e}")
            continue
        if word != p.old:
            out.append(f"PsoV3.dol {p.address:#010x}: the base holds {word:#010x}, the change list expects {p.old:#010x}")
    return out


def apply_dol_patches(dol_bytes: bytes, patches) -> bytes:
    """`dol_bytes` with each patch's new word written (big endian). Raises ReleaseError when a patch does not match the base."""
    problems = dol_patch_problems(dol_bytes, patches)
    if problems:
        raise ReleaseError("\n  ".join(problems))
    dol = Dol.parse(dol_bytes)
    for p in patches:
        dol.write(p.address, p.new.to_bytes(4, "big"))
    return dol.to_bytes()


def storable(rate: str) -> bool:
    """True when the rare probability byte can hold `rate` exactly (the format has steps; newserv would round down)."""
    value = Fraction(rate)
    return prob_to_fraction(fraction_to_prob_floor(value)) == value


def apply_drops(rare: dict, drops: tuple[DropChange, ...] | list[DropChange]) -> tuple[dict, list[str]]:
    """A copy of a decoded rare table (newserv JSON) with the new rates, and one message per change that does not match it."""
    out, problems = copy.deepcopy(rare), []
    for c in drops:
        who = f"Ep{c.episode} {c.difficulty} {c.enemy} {c.item_name or f'{c.item:06X}'}"
        if not storable(c.new_rate):
            problems.append(f"{who}: the rate {c.new_rate} cannot be stored exactly")
            continue
        if c.difficulty not in DIFFICULTIES or c.episode not in (1, 2):
            problems.append(f"{who}: unknown episode or difficulty")
            continue
        if c.enemy not in MONSTER_INDEX:
            problems.append(f"{who}: ragol.rareset.MONSTER_INDEX has no slot for {c.enemy} (add it, with its test)")
            continue
        for sid in c.section_ids:
            table = out[MODE][f"Episode{c.episode}"][c.difficulty][SECTION_NAMES[SECTION_IDS.index(sid)]]
            entries = table.get(c.enemy)
            if not entries or len(entries) != 1 or entries[0][1] != c.item or Fraction(entries[0][0]) != Fraction(c.old_rate):
                problems.append(f"{who} {sid}: the base holds {entries}, expected item {c.item:06X} at {c.old_rate}")
                continue
            entries[0][0] = c.new_rate
    return out, problems


def apply_renames(pmt: dict, text: dict, renames: tuple[Rename, ...] | list[Rename]) -> tuple[dict, list[str]]:
    """A copy of the decoded English text with the new names, and one message per rename that does not match the base."""
    out, problems = copy.deepcopy(text), []
    names = out["collections"][NAME_COLLECTION]
    for r in renames:
        item = pmt["Items"].get(r.code)
        if item is None:
            problems.append(f"{r.code}: no such item in ItemPMT")
            continue
        text_id = item["ID"]
        if not 0 <= text_id < len(names) or names[text_id] != r.old_name:
            problems.append(f"{r.code}: text id {text_id} holds {names[text_id] if 0 <= text_id < len(names) else None!r}, "
                            f"expected {r.old_name!r}")
            continue
        names[text_id] = r.new_name
    return out, problems


def apply_classes(pmt: dict, names: list[str], changes: tuple[ClassChange, ...] | list[ClassChange]) -> tuple[dict, list[str]]:
    """A copy of the ItemPMT with the new UsabilityFlags, and one message per change that does not match the base (the item's English
    name or its current flags) or names a code twice."""
    out, problems, seen = copy.deepcopy(pmt), [], set()
    for c in changes:
        if c.code in seen:
            problems.append(f"{c.code}: listed twice in classes")
            continue
        seen.add(c.code)
        item = out["Items"].get(c.code)
        if item is None or "UsabilityFlags" not in item:
            problems.append(f"{c.code}: no such item with class flags in ItemPMT")
            continue
        text_id = item["ID"]
        name = names[text_id] if 0 <= text_id < len(names) else None
        if name != c.name:
            problems.append(f"{c.code}: named {name!r}, the change list says {c.name!r}")
        elif item["UsabilityFlags"] != c.old:
            problems.append(f"{c.code} {c.name}: UsabilityFlags {item['UsabilityFlags']:#04x}, the change list expects {c.old:#04x}")
        else:
            item["UsabilityFlags"] = c.new
    return out, problems


def apply_stats(pmt: dict, names: list[str], changes: tuple[StatChange, ...] | list[StatChange]) -> tuple[dict, list[str]]:
    """A copy of the ItemPMT with the new weapon stats, and one message per change that does not match the base (the item's English
    name or one of its old values) or names a code twice. With any problem the copy is unchanged."""
    out, problems, seen = copy.deepcopy(pmt), [], set()
    for c in changes:
        item = out["Items"].get(c.code)
        name = names[item["ID"]] if item is not None and 0 <= item["ID"] < len(names) else None
        wrong = [f"{f} {item.get(f)}, the change list expects {old}" for f, old, _ in c.fields if item.get(f) != old] if item is not None else []
        if c.code in seen:
            problems.append(f"{c.code}: listed twice in stats")
        elif name != c.name:
            problems.append(f"{c.code}: named {name!r}, the change list says {c.name!r}")
        elif wrong:
            problems.append(f"{c.code} {c.name}: {'; '.join(wrong)}")
        seen.add(c.code)
    if not problems:
        for c in changes:
            out["Items"][c.code].update({f: new for f, _, new in c.fields})
    return out, problems


def apply_text_entries(pmt: dict, texts: dict[str, dict], entries: tuple[TextEntry, ...] | list[TextEntry],
                       stars: tuple[int, int]) -> tuple[dict, dict[str, dict], list[str]]:
    """Copies of the ItemPMT and the text archives in which each entry's item has its own text id at the end of the tables, and one
    message per entry that does not match the base. StarValues grows from stars[0] to stars[1] entries."""
    out, first, problems = copy.deepcopy(pmt), pmt["StarValueBaseIndex"], []
    names = texts["TextEnglish"]["collections"][NAME_COLLECTION]
    if len(out["StarValues"]) != stars[0]:
        problems.append(f"text_entries: StarValues has {len(out['StarValues'])} entries, the change list expects {stars[0]}")
    if [e.text_id for e in entries] != list(range(len(names), len(names) + len(entries))):
        problems.append(f"text_entries: the new text ids must follow the last one, {len(names) - 1}")
    if len(names) + len(entries) > first + stars[1]:
        problems.append(f"text_entries: {stars[1]} stars do not cover text id {len(names) + len(entries) - 1}")
    for e in entries:
        item = pmt["Items"].get(e.code)
        name = names[item["ID"]] if item is not None and item["ID"] < len(names) else None
        if name != e.name:
            problems.append(f"{e.code}: named {name!r}, the change list says {e.name!r}")
        elif sum(1 for r in pmt["Items"].values() if r["ID"] == item["ID"]) < 2:
            problems.append(f"{e.code} {e.name}: text id {item['ID']} is already its own (use texts)")
    if problems:
        return copy.deepcopy(pmt), dict(texts), problems
    sources = {e.text_id: pmt["Items"][e.code]["ID"] for e in entries}
    out["StarValues"].extend([0] * (stars[1] - stars[0]))
    for e in entries:
        out["Items"][e.code]["ID"] = e.text_id
        out["StarValues"][e.text_id - first] = pmt["StarValues"][sources[e.text_id] - first]
    new = {}
    for lang, text in texts.items():
        lang_names, descs = text["collections"][NAME_COLLECTION], text["collections"][DESC_COLLECTION]
        new[lang] = add_item_text(text, [(e.text_id, lang_names[sources[e.text_id]],
                                          "\n".join(e.description) if lang == "TextEnglish" else descs[sources[e.text_id]]) for e in entries])
    return out, new, problems


def apply_texts(pmt: dict, texts: dict[str, dict], changes: tuple[TextChange, ...] | list[TextChange]) -> tuple[dict[str, dict], list[str]]:
    """Copies of the text archives with the new descriptions, and one message per change that does not match the base (the item's
    English name or a language's current text) or whose text another item shares."""
    out, problems = {lang: copy.deepcopy(text) for lang, text in texts.items()}, []
    names = texts["TextEnglish"]["collections"][NAME_COLLECTION]
    for c in changes:
        item = pmt["Items"].get(c.code)
        name = names[item["ID"]] if item is not None and item["ID"] < len(names) else None
        if name != c.name:
            problems.append(f"{c.code}: named {name!r}, the change list says {c.name!r}")
            continue
        shared = [k for k, r in pmt["Items"].items() if r["ID"] == item["ID"] and k != c.code]
        if shared:
            problems.append(f"{c.code} {c.name}: shares its description with {shared} (use text_entries)")
        for lang, old, new in c.texts:
            descs = out[lang]["collections"][DESC_COLLECTION]
            if descs[item["ID"]] != old:
                problems.append(f"{c.code} {c.name} {lang}: the base holds {descs[item['ID']]!r}, the change list expects {old!r}")
            else:
                descs[item["ID"]] = new
    return (out, problems) if not problems else (dict(texts), problems)


def rates_and_codes(rare: dict) -> dict:
    """The Normal mode of a decoded rare table cut to [rate as a fraction, code] (the name in newserv's decode is its own label)."""
    return {ep: {diff: {sid: {key: [(Fraction(e[0]), e[1]) for e in slots] for key, slots in tbl.items()} for sid, tbl in sections.items()}
                 for diff, sections in diffs.items()} for ep, diffs in rare[MODE].items()}


def base_image(cfg: Config, base: str, native: bool) -> Path:
    if base not in RELEASE_BASES:
        raise ReleaseError(f"release {base} is not a known base (config.RELEASE_BASES)")
    path = image_path(cfg, base, native)
    if not path.is_file():
        raise ReleaseError(f"the base image {path} is missing")
    expected = RELEASE_BASES[base]["Native" if native else "Wide"]
    actual = sha256_file(path)
    if actual != expected:
        raise ReleaseError(f"{path} SHA-256 is {actual}, expected {expected}. Nothing was written.")
    return path


class _Decoder:
    def __init__(self, ns: Newserv, work: Path):
        self.ns, self.work = ns, work
        work.mkdir(parents=True, exist_ok=True)

    def rare(self, data: bytes, tag: str) -> dict:
        (self.work / f"{tag}.itemrt.gsl").write_bytes(data)
        self.ns.decode_rare(self.work / f"{tag}.itemrt.gsl", self.work / f"{tag}.rare.json")
        return loads((self.work / f"{tag}.rare.json").read_text(encoding="utf-8"))

    def pmt(self, data: bytes, tag: str) -> dict:
        (self.work / f"{tag}.ItemPMT.prs").write_bytes(data)
        self.ns.decode_pmt(self.work / f"{tag}.ItemPMT.prs", self.work / f"{tag}.pmt.json")
        return loads((self.work / f"{tag}.pmt.json").read_text(encoding="utf-8"))

    def encode_pmt(self, pmt: dict, tag: str) -> bytes:
        (self.work / f"{tag}.pmt.json").write_text(dumps_for_newserv(pmt), encoding="utf-8")
        self.ns.encode_pmt(self.work / f"{tag}.pmt.json", self.work / f"{tag}.ItemPMT.prs")
        return (self.work / f"{tag}.ItemPMT.prs").read_bytes()

    def pmt_size(self, tag: str) -> int:
        """Decompressed size of the ItemPMT last written or decoded under `tag`."""
        return self.ns.prs_size(self.work / f"{tag}.ItemPMT.prs")

    def text(self, pr2: bytes, pr3: bytes, tag: str, lang: str = "TextEnglish") -> dict:
        (self.work / f"{tag}.{lang}.pr2").write_bytes(pr2)
        (self.work / f"{tag}.{lang}.pr3").write_bytes(pr3)
        self.ns.decode_text(self.work / f"{tag}.{lang}.pr2", self.work / f"{tag}.{lang}.json")
        return loads((self.work / f"{tag}.{lang}.json").read_text(encoding="utf-8"))

    def encode_text(self, text: dict, tag: str, lang: str = "TextEnglish") -> tuple[bytes, bytes]:
        (self.work / f"{tag}.{lang}.json").write_text(dumps_for_newserv(text), encoding="utf-8")
        self.ns.encode_text(self.work / f"{tag}.{lang}.json", self.work / f"{tag}.{lang}.pr2")  # writes .pr3 next to it
        return (self.work / f"{tag}.{lang}.pr2").read_bytes(), (self.work / f"{tag}.{lang}.pr3").read_bytes()


@dataclass
class Plan:
    """What a build writes: the new bytes of each file that changes, and what each must decode to."""
    files: dict[str, bytes]
    rare: dict
    pmt: dict
    texts: dict[str, dict]  # keyed by text.LANGUAGES
    dol: bytes
    summary: list[str]


S_RANK_SUBS = ("no special", "Jellen", "Zalure", "HP Recovery", "TP Recovery", "Burning", "Tempest", "Blizzard", "Arrest", "Chaos",
               "Hell", "Spirit", "Berserk", "Demon's", "Gush", "Geist", "King's")  # the special of an S-Rank code, by its last byte


def s_rank_summary(base_pmt: dict, new_pmt: dict, base_names: list[str], new_names: list[str], ch: srank.SRankChanges) -> list[str]:
    """One line per S-Rank entry, as the release builds it: code, old and new name, where it comes from, special attack, classes,
    requirement. For example `007104 SWORD to DRAGON SLAYER (from 000207): TP Recovery + Burning, all classes, ATP 500`."""
    special_names = {v: k for k, v in srank.SPECIALS.items()}
    class_names = {v: k for k, v in srank.CLASS_MASKS.items()}
    out = []
    for e in ch.entries:
        old, row = base_pmt["Items"][e.code], new_pmt["Items"][e.code]
        where = {"new": f"from {e.original}", "keep": "kept", "move": f"moved from {e.from_code}",
                 "plain": f"plain again, copies {e.plain_from}"}[e.make]
        sub = int(e.code[4:6], 16)
        special = S_RANK_SUBS[sub] if sub < len(S_RANK_SUBS) else f"sub {sub:02X}"
        if sub in (3, 4) and row["Special"]:
            special += " + " + special_names.get(row["Special"], f"special {row['Special']}")
        mask = row["UsabilityFlags"]
        classes = "all classes" if mask == 0xFF else class_names.get(mask, f"classes {mask:#04x}")
        reqs = [f"{s} {row[f'{s}Required']}" for s in srank.REQUIREMENT_STATS if row[f"{s}Required"]]
        extra = f", text id {row['ID']}" if e.text_id is not None else ""
        out.append(f"{e.code} {base_names[old['ID']]} to {new_names[row['ID']]} ({where}): {special}, {classes}, "
                   f"{', '.join(reqs) or 'no requirement'}{extra}")
    return out


def plan(changes: ChangeList, base: GcIso, dec: _Decoder, drops_file: Path | None = None, *, native: bool = False) -> Plan:
    """Check every change against the base image (the Native one when `native`, which picks the PsoV3.dol patches of that disc)
    and work out the new files. Raises ReleaseError listing every mismatch."""
    dol_patches = disc_patches(changes.dol_patches, native)
    dol_base, rare_bytes = base.read("PsoV3.dol"), base.read("itemrt.gsl")
    pmt, rare = dec.pmt(base.read("ItemPMT.prs"), "base"), dec.rare(rare_bytes, "base")
    texts = {lang: dec.text(base.read(f"{lang}.pr2"), base.read(f"{lang}.pr3"), "base", lang) for lang in LANGUAGES}
    base_names = texts["TextEnglish"]["collections"][NAME_COLLECTION]
    rare_new, problems = apply_drops(rare, changes.drops)
    pmt_new, texts_new = pmt, dict(texts)
    ch = changes.s_ranks
    if ch is not None:
        for step in (lambda p: srank.apply_rows(p, base_names, ch), lambda p: srank.apply_reach(p, ch),
                     lambda p: srank.apply_stars(p, pmt, ch)):
            pmt_new, more = step(pmt_new)
            problems += more
        texts_new, more = srank.apply_texts(texts, pmt, ch)
        problems += more
    if changes.boxes:
        pmt_new, more = boxes.apply_boxes(pmt_new, texts_new["TextEnglish"]["collections"][NAME_COLLECTION], changes.boxes)
        problems += more
    texts_new["TextEnglish"], more = apply_renames(pmt_new, texts_new["TextEnglish"], changes.renames)
    problems += more
    if changes.classes:
        pmt_new, more = apply_classes(pmt_new, texts_new["TextEnglish"]["collections"][NAME_COLLECTION], changes.classes)
        problems += more
    if changes.s_rank_rule:  # before a test build's own boxes: the rule reads the release's
        pmt_new, more = srank.close_unnamed(pmt_new, changes.s_rank_rule)
        problems += more
    if changes.stats:
        pmt_new, more = apply_stats(pmt_new, texts_new["TextEnglish"]["collections"][NAME_COLLECTION], changes.stats)
        problems += more
    if changes.s_rank_balance:
        pmt_new, more = balance.apply_balance(pmt_new, texts_new["TextEnglish"]["collections"][NAME_COLLECTION], changes.s_rank_balance)
        problems += more
    if changes.text_entries:
        pmt_new, texts_new, more = apply_text_entries(pmt_new, texts_new, changes.text_entries, changes.stars)
        problems += more
    if changes.texts:
        texts_new, more = apply_texts(pmt_new, texts_new, changes.texts)
        problems += more
    problems += techlevels.verify(Dol.parse(dol_base), list(changes.dol_words)) if changes.dol_words else []
    problems += code_problems(dol_base, changes.code) if changes.code else []
    problems += dol_patch_problems(dol_base, dol_patches)
    release_box_sizes = [len(t) for t in pmt_new["UnwrapTables"]]
    test_drops, test_boxes = None, {}
    if drops_file is not None:
        test_drops = techlevels.load_test_drops(drops_file)
        problems += techlevels.check_test_drop_names(pmt_new, texts_new["TextEnglish"], test_drops)
        test_boxes = boxes.load_test_boxes(drops_file)
        if test_boxes:  # test builds only: whole event boxes on top of the release's
            names = texts_new["TextEnglish"]["collections"][NAME_COLLECTION]
            pmt_new, more = boxes.apply_boxes(pmt_new, names, boxes.test_box_changes(pmt_new, names, test_boxes))
            problems += more
    if problems:
        raise ReleaseError(f"the base {changes.base} does not match data/changes/{changes.release}.json, nothing was written. "
                           "Nothing was written.\n  " + "\n  ".join(problems))
    if test_drops is not None:
        rare_new = techlevels.apply_test_drops(rare_new, test_drops)
    files: dict[str, bytes] = {}
    if rare_new != rare:
        files["itemrt.gsl"] = patch_archive(rare_bytes, rare, rare_new)
    pmt_size = None
    if pmt_new != pmt:
        files["ItemPMT.prs"] = dec.encode_pmt(pmt_new, "new")
        pmt_size = dec.pmt_size("new")
        if ITEMPMT_MAX_SIZE is not None and pmt_size > ITEMPMT_MAX_SIZE:
            raise ReleaseError(f"the new ItemPMT decompresses to {pmt_size:,} bytes; the game's buffer holds {ITEMPMT_MAX_SIZE:,}")
    for lang in LANGUAGES:
        if texts_new[lang] != texts[lang]:
            files[f"{lang}.pr2"], files[f"{lang}.pr3"] = dec.encode_text(texts_new[lang], "new", lang)
    dol_new = techlevels.patch_dol(dol_base, list(changes.dol_words)) if changes.dol_words else dol_base
    if changes.code:
        dol_new = apply_code(dol_new, changes.code)
    if dol_patches:
        dol_new = apply_dol_patches(dol_new, dol_patches)
    if dol_new != dol_base:
        files["PsoV3.dol"] = dol_new
    summary = [f"{len(changes.drops)} drop rate changes ({sum(len(c.section_ids) for c in changes.drops)} section ID entries)",
               f"{len(changes.renames)} renames: " + ", ".join(f"{r.old_name} ({r.code}) to {r.new_name}" for r in changes.renames),
               f"{len(changes.dol_words)} PsoV3.dol words: " + ", ".join(f"{w.weapon} {w.tech} {w.level}" for w in changes.dol_words)]
    if changes.classes:
        summary.append(f"{len(changes.classes)} class changes: " + ", ".join(f"{c.name} ({c.code}) {c.old:02X} to {c.new:02X}"
                                                                    for c in changes.classes))
    if changes.s_rank_rule:
        r = changes.s_rank_rule
        summary.append(f"S-Ranks no class can equip: {r.closed} ({r.changed} changed); open: {r.named} named and {', '.join(r.open_types)}")
    for s in changes.stats:
        summary.append(f"stats of {s.name} ({s.code}): " + ", ".join(f"{f} {old} to {new}" for f, old, new in s.fields))
    if changes.s_rank_balance:
        b = changes.s_rank_balance
        reach = b.get("ranged_specials", {})
        summary.append(f"S-Rank balance: {len(b['types'])} types, {len(b.get('weapons', {}))} single weapons, "
                       f"{sum(len(w) for w in b.get('photons', {}).values())} photon colors, {b['changed']} item rows; ranged specials: "
                       f"{', '.join(n for _, n, _ in reach.get('remove', [])) or 'none'} removed, "
                       f"{', '.join(e['name'] for e in reach.get('add', [])) or 'none'} added")
    for e in changes.text_entries:
        summary.append(f"own text entry {e.text_id} for {e.name} ({e.code}): {' '.join(e.description)}")
    for x in changes.texts:
        summary.append(f"description of {x.name} ({x.code}) in {len(x.texts)} languages: "
                       + next((new.replace("\n", " ") for lang, _, new in x.texts if lang == "TextEnglish"), "no English change"))
    if changes.code:
        summary.append(f"PsoV3.dol code: section {changes.code.base_section_sha256[:12]} replaced by {changes.code.section_sha256[:12]}"
                       + (f" ({changes.code.why})" if changes.code.why else ""))
    for p in dol_patches:
        summary.append(f"PsoV3.dol {p.address:#010x}: {p.old:08X} to {p.new:08X}" + (f" ({p.why})" if p.why else ""))
    if len(dol_patches) < len(changes.dol_patches):
        other = "Wide" if native else "Native"
        summary.append(f"{len(changes.dol_patches) - len(dol_patches)} PsoV3.dol words are for the {other} disc only, not this one")
    if ch is not None:
        makes = [e.make for e in ch.entries]
        handled = set(ch.untouched) | {e.code for e in ch.entries}
        rule = sum(1 for c in pmt["Items"] if srank.is_s_rank(c) and c not in handled)
        ids = sorted(e.text_id for e in ch.entries if e.text_id is not None)
        summary.append(f"S-Ranks: {makes.count('new')} new, {makes.count('keep')} kept, {makes.count('move')} moved, "
                       f"{makes.count('plain')} plain again; the requirement rule on {rule} more rows; "
                       + (f"text ids {ids[0]} to {ids[-1]} in {len(LANGUAGES)} languages; " if ids else "")
                       + f"StarValues {len(pmt['StarValues'])} to {len(pmt_new['StarValues'])}")
        summary += s_rank_summary(pmt, pmt_new, base_names, texts_new["TextEnglish"]["collections"][NAME_COLLECTION], ch)
    for b in changes.boxes:
        index = boxes.EVENT_BOX_TABLES[b.box]
        summary.append(f"event box {b.name} ({b.box}): {release_box_sizes[index]} entries "
                       f"(was {len(pmt['UnwrapTables'][index])}), weights {sum(w for _, _, w in b.entries)}")
    if pmt_size is not None:
        summary.append(f"ItemPMT decompresses to {pmt_size:,} bytes"
                       + (f" (the game's buffer: {ITEMPMT_MAX_SIZE:,})" if ITEMPMT_MAX_SIZE is not None else ""))
    if test_drops is not None:
        summary.append(f"TEST BUILD: Episode 1 Normal boxes drop the items of {drops_file}. Never a release image.")
    if test_boxes:
        summary.append("TEST BUILD: event boxes hold only the items of the test drops file: "
                       + ", ".join(f"{box} {len(entries)} entries" for box, entries in test_boxes.items()))
    return Plan(files=files, rare=rare_new, pmt=pmt_new, texts=texts_new, dol=dol_new, summary=summary)


def check_image(out: Path, base_path: Path, p: Plan, dec: _Decoder) -> None:
    """Read the built image back: the changed files decode to the plan, every other file is the base's byte for byte."""
    done, base = GcIso(out), GcIso(base_path)
    if rates_and_codes(dec.rare(done.read("itemrt.gsl"), "out")) != rates_and_codes(p.rare):
        raise ReleaseError("round trip: the rare table in the image is not the intended one")
    if dec.pmt(done.read("ItemPMT.prs"), "out") != p.pmt:
        raise ReleaseError("round trip: ItemPMT in the image is not the intended table")
    for lang in LANGUAGES:
        if dec.text(done.read(f"{lang}.pr2"), done.read(f"{lang}.pr3"), "out", lang) != p.texts[lang]:
            raise ReleaseError(f"round trip: {lang} in the image is not the intended text")
    if done.read("PsoV3.dol") != p.dol:
        raise ReleaseError("round trip: PsoV3.dol in the image is not the intended executable")
    names = [e.path for e in base.files()]
    if names != [e.path for e in done.files()]:
        raise ReleaseError("round trip: the image does not hold the base's files")
    for name in names:
        if name not in p.files and done.read(name) != base.read(name):
            raise ReleaseError(f"round trip: {name} differs from the base, but no change touches it")


def build(cfg: Config, changes: ChangeList, out: Path, *, native: bool = False, drops_file: Path | None = None,
          check_only: bool = False) -> Path | None:
    """Check the change list against the base image and, unless `check_only`, write the image (see the module docstring)."""
    base_path = base_image(cfg, changes.base, native)
    # a work folder per screen format, so the Wide and the Native image can be built at the same time
    dec = _Decoder(Newserv(cfg.newserv), cfg.build / "work" / "release" / ("Native" if native else "Wide"))
    p = plan(changes, GcIso(base_path), dec, drops_file, native=native)
    for line in p.summary:
        print(line)
    if check_only:
        print(f"every change matches the base {base_path.name}; nothing written (--check)")
        return None
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_name(out.name + ".partial")
    partial.unlink(missing_ok=True)
    try:
        reset_working_copy(base_path, partial)
        writer = GcIso(partial, writable=True)
        for name, data in p.files.items():
            e = writer.replace(name, data)
            print(f"replaced {name}: FST entry {e.index}, offset {e.offset:#x}, size {e.size:,}")
        check_image(partial, base_path, p, dec)
        os.replace(partial, out)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    print(f"RELEASE {changes.release} from {changes.base}: output {out}\nSHA-256 {sha256_file(out)}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("release", help="the change list data/changes/RELEASE.json")
    ap.add_argument("--native", action="store_true", help="the Native (4:3) image")
    ap.add_argument("--out", type=Path, help="output image (default releases/RtR-RELEASE-Wide.iso, a test build in build/)")
    ap.add_argument("--test-drops-file", type=Path, metavar="PATH", help="test build: Episode 1 Normal boxes drop the items of PATH")
    ap.add_argument("--check", action="store_true", help="check the change list against the base image and write nothing")
    args = ap.parse_args()
    cfg = load_config()
    changes = load_changes(args.release)
    test = args.test_drops_file is not None
    out = args.out or image_path(cfg, changes.release, args.native, test=test)
    try:
        built = build(cfg, changes, out, native=args.native, drops_file=args.test_drops_file, check_only=args.check)
    except ReleaseError as e:
        raise SystemExit(str(e)) from e
    if built is not None and not test and args.out is None:
        for old in remove_test_images(cfg, changes.release):
            print(f"deleted the test image {old}")


if __name__ == "__main__":
    main()
