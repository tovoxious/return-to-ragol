"""S-Rank weapons for release 1.3.0c8: GMK's list applied to the decoded ItemPMT and text archives (newserv JSON).

our work notes has the rules; data/changes/1.3.0c8.json "s_ranks" has the data. Each
entry names an S-Rank code (`00xxyy`: S-Rank type `xx`, S-Rank special `yy`) and what it becomes:
  - "new": a copy of a regular weapon (the original): its look, stats and name, with the S-Rank row's photon and attack fields;
  - "keep": a row GMK set by hand; only its classes, its "+" special and its text id may change;
  - "move": a row GMK set by hand, moved here from another code (`from`);
  - "plain": the old code of a moved row, which becomes a copy of a plain sibling (`plain_from`) again.
The functions work on dicts and never raise for a mismatch with the base: they return one message per problem, so a build can
list every problem at once (ragol.release).
"""
from __future__ import annotations

import copy
from dataclasses import dataclass

S_RANK_TYPES: dict[int, str] = {
    0x70: "SABER", 0x71: "SWORD", 0x72: "DAGGER", 0x73: "PARTISAN", 0x74: "SLICER", 0x75: "GUN", 0x76: "AUTO-RIFLE",
    0x77: "MECHGUN", 0x78: "SHOT", 0x79: "CANE", 0x7A: "ROD", 0x7B: "WAND", 0x7C: "TWIN", 0x7D: "CLAW", 0x7E: "BAZOOKA",
    0x7F: "NEEDLE", 0x80: "SCYTHE", 0x81: "HAMMER", 0x82: "MOON", 0x83: "PSYCHOGUN", 0x84: "PUNCH", 0x85: "WINDMILL",
    0x86: "HARISEN", 0x87: "KATANA", 0x88: "J-CUTTER", 0xA5: "SWORDS", 0xA6: "LAUNCHER", 0xA7: "CARDS", 0xA8: "KNUCKLE",
    0xA9: "AXE",
}
# UsabilityFlags: 01 HU, 02 RA, 04 FO, 08 human, 10 android, 20 newman, 40 male, 80 female (docs/research/game-program.md)
CLASS_MASKS: dict[str, int] = {
    "all": 0xFF, "HUmar": 0x49, "HUnewearl": 0xA1, "HUcast": 0x51, "HUcaseal": 0x91, "RAmar": 0x4A, "RAmarl": 0x8A,
    "RAcast": 0x52, "RAcaseal": 0x92, "FOmar": 0x4C, "FOmarl": 0x8C, "FOnewm": 0x64, "FOnewearl": 0xA4,
    "Casts": 0xD3, "Non-Casts": 0xEF, "HU": 0xF9, "RA/FO": 0xFE,
}
# Who can equip each S-Rank type in the original game (UsabilityFlags of its rows in PSO Ep I&II Plus USA Rev 2, read 2026-12-06):
# rangers only 0xFA, hunters only 0xF9, forces only 0xFC, hunters and rangers 0xFB (PSYCHOGUN 0xEB, no androids), everyone 0xFF.
# There the TP Recovery, Spirit and Geist rows also leave out androids. RtR 1.2.3c7 had cleared most SWORD, DAGGER, SHOT and NEEDLE rows
# to 0x00, so 1.3.0c8 gave new S-Ranks without a class note 0xFF; since 1.3.1c8 (tovox, 2026-12-06) they follow these limits.
ORIGINAL_TYPE_CLASSES: dict[str, int] = {
    "SABER": 0xFF, "SWORD": 0xF9, "DAGGER": 0xF9, "PARTISAN": 0xF9, "SLICER": 0xFF, "GUN": 0xFF, "AUTO-RIFLE": 0xFA,
    "MECHGUN": 0xFF, "SHOT": 0xFA, "CANE": 0xFC, "ROD": 0xFC, "WAND": 0xFC, "TWIN": 0xFF, "CLAW": 0xFF, "BAZOOKA": 0xFA,
    "NEEDLE": 0xFA, "SCYTHE": 0xFF, "HAMMER": 0xFF, "MOON": 0xFC, "PSYCHOGUN": 0xEB, "PUNCH": 0xFB, "WINDMILL": 0xFF,
    "HARISEN": 0xFF, "KATANA": 0xF9, "J-CUTTER": 0xFF, "SWORDS": 0xF9, "LAUNCHER": 0xFA, "CARDS": 0xFC, "KNUCKLE": 0xFF,
    "AXE": 0xFF,
}
SPECIALS: dict[str, int] = {  # the "+" specials of GMK's list, as indexes of ItemPMT Specials
    "Drain": 2, "Fill": 3, "Gush": 4, "Soul": 7, "Geist": 8, "King's": 11, "Charge": 12, "Spirit": 13, "Berserk": 14,
    "Arrest": 22, "Burning": 26, "Tempest": 30, "Demon's": 40,
}
TP_SUBS = (0x04, 0x0B, 0x0F)  # TP Recovery, Spirit, Geist: their plain rows leave out androids
PLUS_SUBS = ("03", "04")  # HP Recovery, TP Recovery: the only codes where the table's special is the special attack
MAKES = ("new", "keep", "move", "plain")
REQUIREMENT_STATS = ("ATP", "ATA", "MST")


def is_s_rank(code: str) -> bool:
    """True for the six hex digit item code of an S-Rank weapon row (`00xxyy` with `xx` an S-Rank type)."""
    return len(code) == 6 and code.startswith("00") and int(code[2:4], 16) in S_RANK_TYPES


def plain_text_id(s_rank_type: int) -> int:
    """The text id of an S-Rank type's own name (SABER 357 to J-CUTTER 381, SWORDS 455 to AXE 459): what an S-Rank that RtR did not
    name uses. The game's name code asks the same question (asm/s_rank_names.s)."""
    if s_rank_type not in S_RANK_TYPES:
        raise ValueError(f"{s_rank_type:#04x} is not an S-Rank type")
    return 357 + s_rank_type - 0x70 if s_rank_type <= 0x88 else 455 + s_rank_type - 0xA5


PLAIN_TEXT_IDS = frozenset(plain_text_id(t) for t in S_RANK_TYPES)


@dataclass(frozen=True)
class SRank:
    code: str
    now: str  # the English name of the code's row in the base
    make: str  # "new", "keep", "move" or "plain"
    name: str | None = None  # expected English name of the source in the base (original, the row at from_code, or the row)
    original: str | None = None  # the regular weapon copied ("new"), or the regular weapon of a kept or moved row (reach)
    from_code: str | None = None  # "move": the code the row comes from
    plain_from: str | None = None  # "plain": the plain sibling it copies
    plus: str | None = None  # the "+" special (HP and TP Recovery codes only)
    classes: str | None = None  # a key of CLASS_MASKS; None (only "plain") leaves UsabilityFlags as the sibling's
    tech_boost: int | None = None
    bonus: tuple[tuple[str, int], ...] = ()  # the type bonus of the six class weapons, for example (("ATA", 20),)
    reach: bool = False  # special attack reach of the original
    text_id: int | None = None  # its own name and description entry
    description: tuple[str, ...] = ()  # English description lines for text_id


@dataclass(frozen=True)
class SRankChanges:
    entries: tuple[SRank, ...]
    requirement: dict[str, tuple[str, int]]  # S-Rank type name to (stat, value)
    exceptions: dict[str, tuple[str, int]]  # code to (stat, value)
    untouched: tuple[str, ...]  # codes with earlier stat changes that stay exactly as they are
    stars: tuple[int, int]  # StarValues entries in the base and in the release


def _requirement(value, where: str) -> tuple[str, int]:
    stat, amount = value
    if stat not in REQUIREMENT_STATS or not isinstance(amount, int) or amount < 0:
        raise ValueError(f"{where}: bad requirement {value!r}")
    return stat, amount


def _entry(raw: dict) -> SRank:
    code = raw.get("code", "")
    if not is_s_rank(code):
        raise ValueError(f"{code!r} is not an S-Rank code")
    make = raw.get("make")
    if make not in MAKES:
        raise ValueError(f"{code}: unknown make {make!r}")
    classes = raw.get("classes")
    if classes is not None and classes not in CLASS_MASKS:
        raise ValueError(f"{code}: unknown classes {classes!r}")
    if classes is None and make != "plain":
        raise ValueError(f"{code}: a {make} entry needs classes")
    plus = raw.get("plus")
    if plus is not None:
        if plus not in SPECIALS:
            raise ValueError(f"{code}: unknown + special {plus!r}")
        if code[4:] not in PLUS_SUBS:
            raise ValueError(f"{code}: a + special works only on HP Recovery and TP Recovery codes (yy 03 and 04)")
    text_id, description = raw.get("text_id"), tuple(raw.get("description", ()))
    if (text_id is None) != (not description):
        raise ValueError(f"{code}: text_id and description go together")
    for key, needed in (("original", make == "new"), ("from", make == "move"), ("plain_from", make == "plain")):
        if needed and not raw.get(key):
            raise ValueError(f"{code}: a {make} entry needs {key}")
    for key in ("from", "plain_from"):
        if raw.get(key) and not is_s_rank(raw[key]):
            raise ValueError(f"{code}: {key} {raw[key]!r} is not an S-Rank code")
    reach = raw.get("reach")
    if reach not in (None, "original"):
        raise ValueError(f"{code}: unknown reach {reach!r}")
    bonus = tuple(raw.get("bonus", {}).items())
    if any(stat not in ("ATA", "MST") for stat, _ in bonus):
        raise ValueError(f"{code}: a bonus is ATA or MST")
    return SRank(code=code, now=raw["now"], make=make, name=raw.get("name"), original=raw.get("original"),
                 from_code=raw.get("from"), plain_from=raw.get("plain_from"), plus=plus, classes=classes,
                 tech_boost=raw.get("tech_boost"), bonus=bonus, reach=reach == "original", text_id=text_id,
                 description=description)


def parse_s_ranks(raw: dict) -> SRankChanges:
    """The "s_ranks" section of a change list. Raises ValueError on anything malformed (not on a mismatch with the base)."""
    entries = tuple(_entry(e) for e in raw["entries"])
    codes = [e.code for e in entries]
    if len(set(codes)) != len(codes):
        raise ValueError(f"duplicate codes: {sorted({c for c in codes if codes.count(c) > 1})}")
    ids = [e.text_id for e in entries if e.text_id is not None]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate text ids")
    requirement = {t: _requirement(v, t) for t, v in raw["requirement"].items()}
    if set(requirement) != set(S_RANK_TYPES.values()):
        raise ValueError(f"the requirement must name all 30 S-Rank types, missing {sorted(set(S_RANK_TYPES.values()) - set(requirement))}")
    exceptions = {c: _requirement(v, c) for c, v in raw.get("exceptions", {}).items()}
    untouched = tuple(raw.get("untouched", ()))
    if not all(is_s_rank(c) for c in (*exceptions, *untouched)):
        raise ValueError("exceptions and untouched must be S-Rank codes")
    stars = (raw["stars"]["base"], raw["stars"]["new"])
    return SRankChanges(entries=entries, requirement=requirement, exceptions=exceptions, untouched=untouched, stars=stars)


# ---------------------------------------------------------------------------------------------------------------- rows

LOOK_FIELDS = ("Type", "Skin", "Color", "Trail1X", "Trail1Y", "Trail2X", "Trail2Y", "UnknownA1")  # the model, as GMK copied it
STAT_FIELDS = ("ID", "ATPMin", "ATPMax", "ATA", "MST", "MaxGrind", "StatBoostEntryIndex", "TechBoostEntryIndex")
KEEP_FROM_TARGET = ("Photon", "WeaponKind")  # a moved row keeps the code's photon; newserv writes one WeaponKind per type


def _name(items: dict, names: list[str], code: str) -> str | None:
    it = items.get(code)
    if it is None or "ID" not in it:
        return None
    return names[it["ID"]] if 0 <= it["ID"] < len(names) else None


def _set_requirement(row: dict, stat: str, value: int) -> None:
    for s in REQUIREMENT_STATS:
        row[f"{s}Required"] = value if s == stat else 0


def requirement_of(code: str, ch: SRankChanges) -> tuple[str, int]:
    """The requirement an S-Rank code gets: its exception, else its type's."""
    return ch.exceptions.get(code) or ch.requirement[S_RANK_TYPES[int(code[2:4], 16)]]


def apply_rows(pmt: dict, names: list[str], ch: SRankChanges) -> tuple[dict, list[str]]:
    """A copy of the decoded ItemPMT with the S-Rank rows of `ch` made, and the requirement on every other S-Rank row that is not
    untouched, kept or moved; plus one message per entry that does not match the base. `names` is the base's English name
    collection (text collection 0). The input is not changed."""
    out = copy.deepcopy(pmt)
    base, items = pmt["Items"], out["Items"]
    problems: list[str] = []
    entry_codes = {e.code for e in ch.entries}
    no_rule = set(ch.untouched) | {e.code for e in ch.entries if e.make in ("keep", "move")}

    def check(code: str, expected: str | None, what: str) -> bool:
        if code not in base:
            problems.append(f"{code}: no such item in ItemPMT ({what})")
            return False
        actual = _name(base, names, code)
        if expected is not None and actual != expected:
            problems.append(f"{code}: {what} is named {actual!r} in the base, the change list says {expected!r}")
            return False
        return True

    for e in ch.entries:
        if not check(e.code, e.now, "the code"):
            continue
        row = items[e.code]
        if e.make == "new":
            if not check(e.original or "", e.name, "the original"):
                continue
            src = base[e.original]
            if "ATPMin" not in src:
                problems.append(f"{e.code}: the original {e.original} is not a weapon")
                continue
            for k in LOOK_FIELDS + STAT_FIELDS:
                row[k] = src[k]
        elif e.make == "keep":
            if e.name is not None and e.name != e.now:
                problems.append(f"{e.code}: a kept row keeps its name ({e.now!r}), the change list says {e.name!r}")
                continue
        elif e.make == "move":
            if not check(e.from_code or "", e.name, "the moved row"):
                continue
            items[e.code] = row = {k: (row[k] if k in KEEP_FROM_TARGET else v) for k, v in copy.deepcopy(base[e.from_code]).items()}
        elif e.make == "plain":
            sib = e.plain_from or ""
            if sib in entry_codes or sib in ch.untouched:
                problems.append(f"{e.code}: its sibling {sib} is changed itself, it is not a plain row")
                continue
            if sib[:4] != e.code[:4] or (int(sib[4:], 16) in TP_SUBS) != (int(e.code[4:], 16) in TP_SUBS):
                problems.append(f"{e.code}: its sibling {sib} is not of the same type and the same class group (TP subs {TP_SUBS})")
                continue
            if not check(sib, None, "the sibling"):
                continue
            items[e.code] = row = {k: (row[k] if k == "Photon" else v) for k, v in copy.deepcopy(base[sib]).items()}
        if e.classes is not None:
            row["UsabilityFlags"] = CLASS_MASKS[e.classes]
        if e.plus is not None:
            row["Special"] = SPECIALS[e.plus]
        if e.tech_boost is not None:
            row["TechBoostEntryIndex"] = e.tech_boost
        for stat, amount in e.bonus:
            row[stat] += amount
        if row["ATA"] > 255:
            problems.append(f"{e.code}: ATA {row['ATA']} does not fit in a byte")
        if e.text_id is not None:
            row["ID"] = e.text_id

    for code in items:
        if is_s_rank(code) and code not in no_rule:
            _set_requirement(items[code], *requirement_of(code, ch))
    return out, problems


# ---------------------------------------------------------------------------------------------------------------- reach, stars

def _matches(entry: dict, group: int, sub: int) -> bool:
    return entry["Data1_1"] == group and entry["Data1_2"] in (sub, 0xFF)


def apply_reach(pmt: dict, ch: SRankChanges) -> tuple[dict, list[str]]:
    """A copy of the ItemPMT whose RangedSpecials follow the S-Ranks: a moved row's own entries (exact sub, never 0xFF) move with
    it, and an entry with `reach` gets a special attack only (flag 0) entry pointing at the range its original's first matching
    entry uses. The game takes the first match in table order (0x8011CB18), so a new entry goes in front of any entry that already
    matches its code."""
    out = copy.deepcopy(pmt)
    table, problems = out["RangedSpecials"], []
    for e in ch.entries:
        if e.make != "move":
            continue
        g, old_sub, new_sub = int(e.code[2:4], 16), int(e.from_code[4:6], 16), int(e.code[4:6], 16)
        for entry in table:
            if entry["Data1_1"] == g and entry["Data1_2"] == old_sub:
                entry["Data1_2"] = new_sub
    for e in ch.entries:
        if not e.reach:
            continue
        g, sub = int(e.code[2:4], 16), int(e.code[4:6], 16)
        og, osub = int(e.original[2:4], 16), int(e.original[4:6], 16)
        source = next((x for x in table if _matches(x, og, osub)), None)
        has_own = any(x["Data1_1"] == g and x["Data1_2"] == sub for x in table)
        if source is None:
            problems.append(f"{e.code}: its original {e.original} has no RangedSpecials entry to copy")
        if has_own:
            problems.append(f"{e.code}: already has a RangedSpecials entry of its own")
        if source is None or has_own:
            continue
        new = {"Data1_1": g, "Data1_2": sub, "UnknownA1": 0, "WeaponRangeIndex": source["WeaponRangeIndex"]}
        at = next((i for i, x in enumerate(table) if _matches(x, g, sub)), len(table))
        table.insert(at, new)
    return out, problems


def source_id(base_pmt: dict, e: SRank) -> int:
    """The base text id whose name, other-language description and star an entry's own text id copies."""
    items = base_pmt["Items"]
    code = {"new": e.original, "move": e.from_code}.get(e.make, e.code)
    return items[code]["ID"]


def apply_stars(pmt: dict, base_pmt: dict, ch: SRankChanges) -> tuple[dict, list[str]]:
    """A copy of the ItemPMT with StarValues grown from ch.stars[0] to ch.stars[1] entries (the new ones 0), and each entry's own
    text id given the star of its source id in the base."""
    out = copy.deepcopy(pmt)
    stars, first = out["StarValues"], out["StarValueBaseIndex"]
    if len(stars) != ch.stars[0]:
        return out, [f"StarValues has {len(stars)} entries, the change list expects {ch.stars[0]}"]
    stars.extend([0] * (ch.stars[1] - len(stars)))
    problems = []
    for e in ch.entries:
        if e.text_id is None:
            continue
        if not first <= e.text_id < first + len(stars):
            problems.append(f"{e.code}: text id {e.text_id} is outside the star table")
            continue
        stars[e.text_id - first] = base_pmt["StarValues"][source_id(base_pmt, e) - first]
    return out, problems


# ---------------------------------------------------------------------------------------------------------------- text

def apply_texts(texts: dict[str, dict], base_pmt: dict, ch: SRankChanges) -> tuple[dict[str, dict], list[str]]:
    """Copies of the decoded text archives (keyed TextJapanese ... TextSpanish) with each entry's own text id written: the name of
    its source id in that language; in TextEnglish the entry's description, elsewhere the source's description in that language."""
    from ragol.text import DESC_COLLECTION, NAME_COLLECTION, add_item_text

    entries = sorted((e for e in ch.entries if e.text_id is not None), key=lambda e: e.text_id)
    out, problems = dict(texts), []
    if not entries:
        return out, problems
    english = texts["TextEnglish"]["collections"][NAME_COLLECTION]
    for e in entries:
        sid = source_id(base_pmt, e)
        if e.name is not None and (sid >= len(english) or english[sid] != e.name):
            problems.append(f"{e.code}: source text id {sid} is named {english[sid] if sid < len(english) else None!r}, "
                            f"the change list says {e.name!r}")
    if problems:
        return out, problems
    for lang, text in texts.items():
        names, descs = text["collections"][NAME_COLLECTION], text["collections"][DESC_COLLECTION]
        rows = []
        for e in entries:
            sid = source_id(base_pmt, e)
            if sid >= len(names) or not names[sid]:
                problems.append(f"{e.code}: {lang} has no name for source text id {sid}")
                continue
            desc = "\n".join(e.description) if lang == "TextEnglish" else (descs[sid] if sid < len(descs) else "")
            rows.append((e.text_id, names[sid], desc))
        try:
            out[lang] = add_item_text(text, rows)
        except ValueError as err:
            problems.append(f"{lang}: {err}")
    return out, problems


# ---------------------------------------------------------------------------------------------------------------- who can equip

@dataclass(frozen=True)
class SRankRule:
    """Only the named S-Ranks and the open types can be equipped (release 1.3.2c8), with the counts the base must give."""
    open_types: tuple[str, ...]  # names of S_RANK_TYPES that every class may equip, with no named version
    named: int  # S-Ranks RtR named: the ones in the event boxes
    closed: int  # the others: no class can equip them afterwards
    changed: int  # how many of those had a class in the base
    why: str = ""


def parse_rule(raw: dict) -> SRankRule:
    """The "s_rank_rule" section of a change list. Raises ValueError on an unknown type."""
    unknown = [t for t in raw["open_types"] if t not in S_RANK_TYPES.values()]
    if unknown:
        raise ValueError(f"s_rank_rule: {unknown} are not S-Rank types")
    return SRankRule(open_types=tuple(raw["open_types"]), named=raw["named"], closed=raw["closed"], changed=raw["changed"],
                     why=raw.get("why", ""))


def event_box_s_ranks(pmt: dict) -> set[str]:
    """The S-Rank codes in the event box tables (UnwrapTables) of a decoded ItemPMT."""
    codes = {f"{e['Item']:06X}" for table in pmt["UnwrapTables"] for e in table}
    return {c for c in codes if is_s_rank(c)}


def close_unnamed(pmt: dict, rule: SRankRule) -> tuple[dict, list[str]]:
    """A copy of the decoded ItemPMT in which no class can equip an S-Rank (UsabilityFlags 0) that is neither named nor of an open
    type. Named means both that its text id is not a type's own name, which is what the game's name code looks at, and that an event
    box gives it; the two must agree. With any problem the copy is unchanged."""
    out = copy.deepcopy(pmt)
    rows = {c: r for c, r in out["Items"].items() if is_s_rank(c)}
    named, boxed = {c for c, r in rows.items() if r["ID"] not in PLAIN_TEXT_IDS}, event_box_s_ranks(pmt)
    open_rows = {c for c in rows if S_RANK_TYPES[int(c[2:4], 16)] in rule.open_types}
    closed = set(rows) - named - open_rows
    changed = {c for c in closed if rows[c]["UsabilityFlags"]}
    problems = [f"{c}: in an event box, but its name is its type's plain name" for c in sorted(boxed - named)]
    problems += [f"{c}: a named S-Rank (text id {rows[c]['ID']}) that no event box gives" for c in sorted(named - boxed)]
    for c in sorted(open_rows):
        kind = S_RANK_TYPES[int(c[2:4], 16)]
        if c in named:
            problems.append(f"{c}: a named S-Rank of the open type {kind}")
        elif rows[c]["UsabilityFlags"] != 0xFF:
            problems.append(f"{c}: {kind} is an open type, but its classes are {rows[c]['UsabilityFlags']:02X}, not FF")
    for what, got, want in (("named", len(named), rule.named), ("closed", len(closed), rule.closed), ("changed", len(changed), rule.changed)):
        if got != want:
            problems.append(f"s_rank_rule: the base gives {got} {what} S-Ranks, the change list expects {want}")
    if not problems:
        for c in changed:
            rows[c]["UsabilityFlags"] = 0
    return out, problems
