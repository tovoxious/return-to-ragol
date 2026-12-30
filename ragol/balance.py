"""The S-Rank balance patch (release 1.3.3c8, GMK and tovox): one line of stats per S-Rank type, single weapons that differ from their
type's line, photon colors, and the RangedSpecials of S-Ranks, on the decoded ItemPMT (newserv JSON).

data/changes/<release>.json "s_rank_balance":
  - "base_rows_sha256": rows_sha256 of the base's S-Rank rows and RangedSpecials, so the lines below cannot land on another base unseen;
  - "types": S-Rank type name to its line, written to all 17 codes of the type: "requirement" [stat, value] (the other two become 0),
    "atp" [min, max], "ata", "grind", "stat" [stat, amount] or null, "tech" (index of TechBoosts), "targets", and for some types "mst"
    (the built-in MST; types without it keep each row's own) and "range_like" (the weapon group whose WeaponRanges entry the type
    takes, when the base's own entry does not have "targets");
  - "weapons": code to {"name", ...}: single fields of WEAPON_KEYS on top of the type's line;
  - "photons": color to [[code, name, old color], ...];
  - "ranged_specials": "remove" [[code, name, range], ...] and "add" [{"code", "name", "range"}] (special attack only, flag 0);
  - "changed": how many item rows differ afterwards.
Like ragol.srank the functions never raise for a mismatch with the base: they return one message per problem.
"""
from __future__ import annotations

import copy
import hashlib
import json

from ragol import srank

STAT_TYPES = {"ATP": 1, "ATA": 2, "EVP": 3, "DFP": 4, "MST": 5, "HP": 6, "LCK": 7}  # StatBoosts Stat1 (8 is all stats)
TYPE_KEYS = {"requirement", "atp", "ata", "grind", "stat", "tech", "targets"}
TYPE_OPTIONAL = {"mst", "range_like"}
WEAPON_KEYS = {"atp", "grind", "stat", "tech", "special"}
S_RANK_SIZE = 17  # codes per type
RANGE_COUNT = 6  # WeaponRanges entries a RangedSpecials entry can point at (170 to 175)


def rows_sha256(pmt: dict) -> str:
    """One hash over everything this change reads or writes in the base: the S-Rank rows, their ranges and the RangedSpecials."""
    rows = {c: r for c, r in pmt["Items"].items() if srank.is_s_rank(c)}
    ranges = [pmt["WeaponRanges"][t] for t in srank.S_RANK_TYPES]
    return hashlib.sha256(json.dumps([rows, ranges, pmt["RangedSpecials"]], sort_keys=True).encode()).hexdigest()


def _int(value, top: int, where: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= top:
        raise ValueError(f"{where}: {value!r} does not fit (0 to {top})")


def _check_fields(line: dict, where: str) -> None:
    if "atp" in line:
        for v in line["atp"]:
            _int(v, 0xFFFF, f"{where} atp")
        if len(line["atp"]) != 2 or line["atp"][0] > line["atp"][1]:
            raise ValueError(f"{where} atp: {line['atp']!r} is not [min, max]")
    for key, top in (("ata", 0xFF), ("grind", 0xFF), ("mst", 0xFF), ("tech", 0xFF), ("special", 0xFF), ("targets", 0xFF), ("range_like", 0xA9)):
        if key in line:
            _int(line[key], top, f"{where} {key}")
    if line.get("stat") is not None:
        stat, amount = line["stat"]
        if stat not in STAT_TYPES:
            raise ValueError(f"{where} stat: unknown stat {stat!r}")
        _int(amount, 0xFF, f"{where} stat")
    if "requirement" in line:
        stat, value = line["requirement"]
        if stat not in srank.REQUIREMENT_STATS:
            raise ValueError(f"{where} requirement: unknown stat {stat!r}")
        _int(value, 0xFFFF, f"{where} requirement")


def parse_balance(raw: dict) -> dict:
    """The "s_rank_balance" section, checked. Raises ValueError on an unknown type, key or code, or a value that does not fit."""
    names = set(srank.S_RANK_TYPES.values())
    for kind, line in raw["types"].items():
        if kind not in names:
            raise ValueError(f"s_rank_balance: {kind!r} is not an S-Rank type")
        if not TYPE_KEYS <= set(line) <= TYPE_KEYS | TYPE_OPTIONAL:
            raise ValueError(f"s_rank_balance {kind}: keys {sorted(set(line) ^ TYPE_KEYS)} missing or unknown")
        _check_fields(line, f"s_rank_balance {kind}")
    for code, w in raw.get("weapons", {}).items():
        extra = set(w) - WEAPON_KEYS - {"name", "why"}
        if not srank.is_s_rank(code) or extra or "name" not in w:
            raise ValueError(f"s_rank_balance {code}: not an S-Rank code, no name, or unknown keys {sorted(extra)}")
        _check_fields(w, f"s_rank_balance {code}")
    seen: set[str] = set()
    for color, weapons in raw.get("photons", {}).items():
        for code, _, _ in weapons:
            if not srank.is_s_rank(code) or code in seen:
                raise ValueError(f"s_rank_balance photons {color}: {code} is not an S-Rank code or is listed twice")
            seen.add(code)
    for e in raw.get("ranged_specials", {}).get("add", []):
        _int(e["range"], RANGE_COUNT - 1, f"s_rank_balance ranged_specials {e['code']}")
    return raw


def _stat_index(pmt: dict, stat: list | None) -> int:
    """The StatBoosts entry for [stat, amount], added at the end when the table has none; 0 (no boost) for None."""
    if stat is None:
        return 0
    want = {"Amount1": stat[1], "Amount2": 0, "Stat1": STAT_TYPES[stat[0]], "Stat2": 0}
    if want not in pmt["StatBoosts"]:
        pmt["StatBoosts"].append(want)
    return pmt["StatBoosts"].index(want)


def _set(pmt: dict, row: dict, line: dict) -> None:
    if "requirement" in line:
        row.update({f"{s}Required": 0 for s in srank.REQUIREMENT_STATS})
        row[f"{line['requirement'][0]}Required"] = line["requirement"][1]
    if "atp" in line:
        row["ATPMin"], row["ATPMax"] = line["atp"]
    if "stat" in line:
        row["StatBoostEntryIndex"] = _stat_index(pmt, line["stat"])
    for key, field in (("ata", "ATA"), ("grind", "MaxGrind"), ("mst", "MST"), ("tech", "TechBoostEntryIndex"), ("special", "Special")):
        if key in line:
            row[field] = line[key]


def apply_balance(pmt: dict, names: list[str], b: dict) -> tuple[dict, list[str]]:
    """A copy of the decoded ItemPMT with the patch, and one message per thing that does not fit the base. `names` are the base's
    English item names by text id. With any problem the copy is unchanged."""
    if rows_sha256(pmt) != b["base_rows_sha256"]:
        return copy.deepcopy(pmt), [f"s_rank_balance: the base's S-Rank rows hash to {rows_sha256(pmt)}, the change list expects {b['base_rows_sha256']}"]
    out, problems = copy.deepcopy(pmt), []
    items = out["Items"]

    def named(code: str, name: str) -> bool:
        have = names[items[code]["ID"]] if code in items else None
        if have != name:
            problems.append(f"s_rank_balance {code}: named {have!r}, the change list says {name!r}")
        return have == name

    numbers = {name: t for t, name in srank.S_RANK_TYPES.items()}
    for kind, line in b["types"].items():
        t = numbers[kind]
        for sub in range(S_RANK_SIZE):
            _set(out, items[f"00{t:02X}{sub:02X}"], line)
        if "range_like" in line:
            out["WeaponRanges"][t] = copy.deepcopy(pmt["WeaponRanges"][line["range_like"]])
        if out["WeaponRanges"][t]["UnknownA5"] != line["targets"]:
            problems.append(f"s_rank_balance {kind}: hits {out['WeaponRanges'][t]['UnknownA5']} targets, the change list says {line['targets']}")
        if line["tech"] >= len(out["TechBoosts"]):
            problems.append(f"s_rank_balance {kind}: no TechBoosts entry {line['tech']}")
    for code, w in b.get("weapons", {}).items():
        if named(code, w["name"]):
            _set(out, items[code], w)
    for color, weapons in b.get("photons", {}).items():
        if int(color) >= len(out["PhotonColors"]):
            problems.append(f"s_rank_balance photons: the game has no color {color}")
        for code, name, old in weapons:
            if named(code, name) and items[code]["Photon"] != old:
                problems.append(f"s_rank_balance photons {code} {name}: color {items[code]['Photon']}, the change list expects {old}")
            elif code in items:
                items[code]["Photon"] = int(color)
    table = out["RangedSpecials"]
    for code, name, at in b.get("ranged_specials", {}).get("remove", []):
        entry = {"Data1_1": int(code[2:4], 16), "Data1_2": int(code[4:6], 16), "UnknownA1": 0, "WeaponRangeIndex": at}
        if named(code, name) and table.count(entry) != 1:
            problems.append(f"s_rank_balance ranged_specials: {table.count(entry)} entries for {code} {name} with range {at}, expected 1")
        elif entry in table:
            table.remove(entry)
    for e in b.get("ranged_specials", {}).get("add", []):
        group, sub = int(e["code"][2:4], 16), int(e["code"][4:6], 16)
        if any(x["Data1_1"] == group and x["Data1_2"] in (sub, 0xFF) for x in table):
            problems.append(f"s_rank_balance ranged_specials: {e['code']} {e['name']} already has an entry")
        elif named(e["code"], e["name"]):
            table.append({"Data1_1": group, "Data1_2": sub, "UnknownA1": 0, "WeaponRangeIndex": e["range"]})
    changed = sum(1 for c in items if items[c] != pmt["Items"][c])
    if changed != b["changed"]:
        problems.append(f"s_rank_balance: {changed} item rows change, the change list expects {b['changed']}")
    return (out, problems) if not problems else (copy.deepcopy(pmt), problems)
