"""Rare drop table edits: each pack takes over one enemy's existing rare (data/pack_drops.json, tovox's table).

Only mode "Normal" is edited. In newserv's decode of itemrt.gsl the modes Battle and Solo are views of Normal
(editing them changes nothing in the output) and Challenge has its own members, which tovox's rules do not cover.
The tables are Return to Ragol's own (the itemrt.gsl on the RtR disc), not vanilla ones.
"""
from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field

from ragol.config import ROOT

MODE = "Normal"
DIFFICULTY_KEYS = {"Normal": "Normal", "Hard": "Hard", "Very Hard": "VeryHard", "Ultimate": "Ultimate"}
SECTION_IDS = {"Viridia": 0, "Greennill": 1, "Skyly": 2, "Bluefull": 3, "Purplenum": 4, "Pinkal": 5,
               "Redria": 6, "Oran": 7, "Yellowboze": 8, "Whitill": 9}
TEST_RATES = ("3/8", "1/2", "7/8")  # the format caps at 7/8; these give each pack about a third of the drops
_COUNT_SUFFIX = re.compile(r" x\d+$")  # newserv shows tool stacks as "Photon Sphere x0"


class DropConfigError(Exception):
    """One or more rules matched nothing in the rare tables."""


@dataclass(frozen=True)
class DropRule:
    pack: str  # "mono", "di" or "tri"
    episode: int
    difficulty: str
    enemy: str  # newserv's key for the enemy, for example "BOOMA" (the slot RtR calls Bartle on Ultimate)
    old_item: str  # the rare the pack replaces, by the name in the table
    rate: str  # the rate for every section ID that has no entry in section_rates
    section_rates: dict = field(default_factory=dict)  # section ID name to its own rate


@dataclass(frozen=True)
class Replacement:
    episode: int
    difficulty: str
    section_id: int
    enemy: str
    slot: int
    old_item: str
    new_item: str
    rate: str  # the rate now in the table
    old_rate: str = ""  # the rate the replaced entry had


def load_drop_config(path=None) -> list[DropRule]:
    path = path or ROOT / "data" / "pack_drops.json"
    return [DropRule(**r) for r in json.loads(open(path, encoding="utf-8").read())["rules"]]


def _pack_codes(packs: dict) -> dict[str, tuple[int, str]]:
    host, first = packs["host_class"], packs["first_subtype"]
    return {p["key"]: ((3 << 16) | (host << 8) | (first + i), p["name"]) for i, p in enumerate(packs["packs"])}


def apply_drops(rare: dict, rules: list[DropRule], packs: dict) -> tuple[dict, list[Replacement]]:
    """Return (new tables, replacements). Raises DropConfigError naming every rule that did not match in all ten
    section IDs.

    A rule matches the enemy's rare entry of its episode and difficulty whose item is `old_item`, in every section
    ID, and replaces it in the same slot with the pack at the rule's rate (or the section ID's own rate). Box
    entries are never touched.
    """
    out = copy.deepcopy(rare)
    codes = _pack_codes(packs)
    replacements: list[Replacement] = []
    unmatched: list[str] = []
    for rule in rules:
        code, name = codes[rule.pack]
        ep, diff = f"Episode{rule.episode}", DIFFICULTY_KEYS[rule.difficulty]
        sections = out.get(MODE, {}).get(ep, {}).get(diff, {})
        missing = []
        for sid_name in SECTION_IDS:
            tbl = sections.get(sid_name)
            slots = [k for k, e in enumerate(tbl.get(rule.enemy, []) if tbl else []) if _COUNT_SUFFIX.sub("", e[2]) == rule.old_item]
            if not slots:
                missing.append(sid_name)
                continue
            for slot in slots:
                old = tbl[rule.enemy][slot]
                rate = rule.section_rates.get(sid_name, rule.rate)
                tbl[rule.enemy][slot] = [rate, code, name]
                replacements.append(Replacement(rule.episode, rule.difficulty, SECTION_IDS[sid_name], rule.enemy,
                                                slot, rule.old_item, name, rate, old[0]))
        if missing:
            unmatched.append(f"{rule.pack}: Episode {rule.episode} {rule.difficulty} {rule.enemy} {rule.old_item}: "
                             f"not found in {', '.join(missing)}")
    if unmatched:
        raise DropConfigError(f"{len(unmatched)} rule(s) did not match everywhere:\n  " + "\n  ".join(unmatched))
    return out, replacements


def apply_test_drops(rare: dict, packs: dict) -> dict:
    """Test builds only: Episode 1 Forest boxes on Normal, every section ID, become Monopack, Dipack, Tripack in
    slot order (rates 3/8, 1/2, 7/8). Nothing else changes."""
    out = copy.deepcopy(rare)
    codes = [_pack_codes(packs)[p["key"]] for p in packs["packs"]]
    for tbl in out.get(MODE, {}).get("Episode1", {}).get("Normal", {}).values():
        for box in ("Box-Forest1", "Box-Forest2"):
            for slot in range(len(tbl.get(box, []))):
                code, name = codes[slot % len(codes)]
                tbl[box][slot] = [TEST_RATES[slot % len(TEST_RATES)], code, name]
    return out
