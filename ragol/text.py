"""Item names and descriptions written into the five language archives (the packs, the S-Ranks of 1.3.0c8)."""
from __future__ import annotations

import copy

NAME_COLLECTION = 0  # item names, indexed by the ItemPMT ID (index 0x0D is "Monogrinder")
DESC_COLLECTION = 1  # item descriptions, indexed by the same ID; shorter than the names (mags have none)
LANGUAGE_FILES = ("TextJapanese.pr2", "TextEnglish.pr2", "TextGerman.pr2", "TextFrench.pr2", "TextSpanish.pr2")
LANGUAGES = tuple(f.removesuffix(".pr2") for f in LANGUAGE_FILES)  # TextJapanese ... TextSpanish (each a .pr2 and a .pr3)
# Longest description line we write. Measured in game (M1): the window wraps after 20 characters; existing tool
# text also goes up to 20.
MAX_DESC_LINE = 20


def display_name(pack: dict, packs: dict) -> str:
    """The name as stored in the text archive. The packs use the plain name: the game colors an item yellow and draws its
    box red by itself when bit 0x80 of its ItemPMT flags is set (data/packs.json item_flags 0xBB has it), exactly as for
    Magic Water. The color escape is still supported with "name_color" in data/packs.json (a tab and C plus the digit: 6 is
    yellow, 7 is white; "name_reset": false leaves out the closing white escape), but it is not used any more: the item
    pickup popup sizes its box from the raw string, escapes included, so an escape leaves blank space after the name."""
    color = packs.get("name_color")
    if color is None:
        return pack["name"]
    return f"\tC{color}{pack['name']}" + ("\tC7" if packs.get("name_reset", True) else "")


def add_item_text(text: dict, entries: list[tuple[int, str, str]]) -> dict:
    """Return a copy of a decoded text archive with each (id, name, description) written at its id.

    Both collections are extended with empty strings so they end exactly at the highest id. Raises ValueError when a target slot
    already holds text (so applying twice fails).
    """
    out = copy.deepcopy(text)
    names, descs = out["collections"][NAME_COLLECTION], out["collections"][DESC_COLLECTION]
    last = max(i for i, _, _ in entries)
    for coll in (names, descs):
        coll.extend([""] * (last + 1 - len(coll)))
    for i, name, description in entries:
        if names[i] or descs[i]:
            raise ValueError(f"id {i}: text slot already holds text ({names[i]!r})")
        names[i], descs[i] = name, description
    return out


def add_pack_text(text: dict, packs: dict) -> dict:
    """Return a copy of a decoded text archive with each pack's name and description at its id (add_item_text)."""
    return add_item_text(text, [(p["id"], display_name(p, packs), "\n".join(p["description"])) for p in packs["packs"]])
