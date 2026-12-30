"""The game data of a Return to Ragol release, read from its image, as one JSON file. RtR's wiki is made from it.

Every value comes from the image (by default releases/RtR-<config.RELEASE_LATEST>-Wide.iso); nothing is taken from GMK's sheet.
newserv decodes the files (ItemPMT.prs, TextEnglish.pr2, itemrt.gsl, itempt.gsl, ItemMagEdit.prs), the enemy stat files are read
as in ragol/battleparams.py, and the technique weapon levels are read back from PsoV3.dol at the words of data/tech_levels.json.
Three things are not in the data files and come from elsewhere, each named where it is used: which enemy sits in which rare table
index and stat slot (data/enemy_types.json, from newserv's source), the labels of a few code numbers (stat, weapon kind, special
type, mag trigger; the evidence is noted at each table), and the class bits of the usability flags.

The output is one JSON model in an ignored folder (build/gamedata/<release>/gamedata.json) plus the decoded files next to it;
nothing from the image is ever written into the repository.

CLI: python -m ragol.gamedata [--image PATH] [--out DIR]
"""
from __future__ import annotations

import argparse
import collections
import datetime
import json
import struct
from fractions import Fraction
from pathlib import Path

from ragol import srank, techlevels
from ragol.config import RELEASE_LATEST, ROOT, image_name, load_config, sha256_file
from ragol.dol import Dol
from ragol.iso import GcIso
from ragol.newserv import Newserv, loads

ENEMY_TYPES_FILE = ROOT / "data" / "enemy_types.json"
PACKS_FILE = ROOT / "data" / "packs.json"

IMAGE_FILES = ("ItemPMT.prs", "TextEnglish.pr2", "TextEnglish.pr3", "itemrt.gsl", "itempt.gsl", "ItemMagEdit.prs", "PsoV3.dol",
               "BattleParamEntry.dat", "BattleParamEntry_on.dat", "BattleParamEntry_lab.dat", "BattleParamEntry_lab_on.dat",
               "PlyLevelTbl.cpt", "gsl_set_enemy.gsl")
# A rare enemy replaces a normal one when it spawns; pair them by the game's enemy types (Episode 2's rare Rag Rappy is a seasonal
# Rappy: newserv EnemyType rare_type, Love Rappy or St/Egg/Hallo Rappy in events).
RARE_OF = {"AL_RAPPY": "RAG_RAPPY", "HILDEBLUE": "HILDEBEAR", "NAR_LILY": "POISON_LILY", "POUILLY_SLIME": "POFUILLY_SLIME",
           "MERICUS": "MERICAROL", "MERIKLE": "MERICAROL", "LOVE_RAPPY": "RAG_RAPPY", "SAINT_RAPPY": "RAG_RAPPY",
           "EGG_RAPPY": "RAG_RAPPY", "HALLO_RAPPY": "RAG_RAPPY"}
# Enemies found wherever another one is, though no map entry of their own names them (review fix, 2026-12-28): the Canadine ring
# spawns with Canane, Bulk and Death Gunner are Bulclaw and Dark Gunner kills (the hunt guide's COUNTED_AS), the boss-fight
# minions come with their boss, the random Mericarol is where Mericarol is.
FOUND_WITH = {"CANADINE_GROUP": "CANANE", "BULK": "BULCLAW", "DEATH_GUNNER": "DARK_GUNNER", "DARVANT": "DARK_FALZ_2",
              "PIG_RAY": "BARBA_RAY", "UL_RAY": "BARBA_RAY", "MERICARAND": "MERICAROL"}
# Free-play map (ragol.maps.enemies.AREAS prefix) -> the place the Sheet's Enemy DB names (the beta Sheet's Location column:
# areas without floor numbers, BOSS for the boss arenas).
FREE_PLAY_LOCATION = {
    "forest01": "Forest", "forest02": "Forest", "cave01": "Caves", "cave02": "Caves", "cave03": "Caves", "machine01": "Mines",
    "machine02": "Mines", "ancient01": "Ruins", "ancient02": "Ruins", "ancient03": "Ruins",
    "ruins01": "VR Temple", "ruins02": "VR Temple", "space01": "VR Spaceship", "space02": "VR Spaceship", "jungle01": "Jungle",
    "jungle02": "Jungle", "jungle03": "Jungle", "jungle04": "Mountain", "jungle05": "Seaside", "seabed01": "Seabed",
    "seabed02": "Seabed",
    **{f"boss0{i}": "BOSS" for i in range(1, 9)}}
ENEMY_AREAS_FILE = "enemy_areas.json"
# (offline file, online file) of the enemy stats per episode
STAT_FILES = {1: ("BattleParamEntry.dat", "BattleParamEntry_on.dat"), 2: ("BattleParamEntry_lab.dat", "BattleParamEntry_lab_on.dat")}

DIFFICULTIES = ("Normal", "Hard", "VeryHard", "Ultimate")  # newserv's keys, in game order
DIFFICULTY_LABELS = {"Normal": "Normal", "Hard": "Hard", "VeryHard": "Very Hard", "Ultimate": "Ultimate"}
# The game's section ID names in game order; newserv spells the second one "Greennill".
SECTION_IDS = ("Viridia", "Greenill", "Skyly", "Bluefull", "Purplenum", "Pinkal", "Redria", "Oran", "Yellowboze", "Whitill")
NEWSERV_SECTION_IDS = ("Viridia", "Greennill", "Skyly", "Bluefull", "Purplenum", "Pinkal", "Redria", "Oran", "Yellowboze", "Whitill")
RARE_MODE = "Normal"  # Battle and Solo are views of the Normal members; Challenge is not used by RtR (docs/research/game-program.md)

# Text collections of TextEnglish (docs/research/game-program.md "Text"; 2 and 3 checked 2026-11-18: they are indexed by the rare table
# index, entry 6 is Al Rappy / Pal Rappy, entry 83 Del Lily).
NAMES, DESCRIPTIONS, ENEMY_NAMES, ENEMY_NAMES_ULT, TECH_NAMES, PHOTON_BLASTS = 0, 1, 2, 3, 4, 8
SPECIAL_NAME_BASE = 459  # collection 0 entry of special index 0 (459 + 3 is "Fill")

# Character classes and the bits of an item's usability flags: role (Hunter 0x01, Ranger 0x02, Force 0x04), race (Human 0x08,
# Android 0x10, Newman 0x20), gender (male 0x40, female 0x80). A class can equip an item when all three of its bits are set
# (FLOWEN'S SWORD has 0xF9: hunters only; the Sheet's comparison with GMK's class columns checks this rule on every row).
CLASSES = (("HUmar", 0x49), ("HUnewearl", 0xA1), ("HUcast", 0x51), ("HUcaseal", 0x91), ("RAmar", 0x4A), ("RAmarl", 0x8A),
           ("RAcast", 0x52), ("RAcaseal", 0x92), ("FOmar", 0x4C), ("FOmarl", 0x8C), ("FOnewm", 0x64), ("FOnewearl", 0xA4))
CLASS_NAMES = tuple(c for c, _ in CLASSES)
# The game's own class numbers (character file, level table offsets, combination class): docs/research/game-program.md, "Character
# file and level table", checked against real saves.
GAME_CLASS_ORDER = ("HUmar", "HUnewearl", "HUcast", "RAmar", "RAcast", "RAcaseal", "FOmarl", "FOnewm", "FOnewearl", "HUcaseal",
                    "FOmar", "RAmarl")
# The 12 common weapon types of the common table's BaseWeaponTypeProbTable, in the order of the weapon groups 0x01 to 0x0C. The
# Ultimate maxima match GMK's Section ID Rates tab (Viridia Shot, Greenill Rifle, Skyly Sword, Bluefull Partisan).
COMMON_WEAPON_TYPES = ("Saber", "Sword", "Dagger", "Partisan", "Slicer", "Handgun", "Rifle", "Mechgun", "Shot", "Cane", "Rod", "Wand")
LEVELS = 200

# ItemPMT WeaponKind (the attack animation): named after the common weapons of each kind (1 has Saber to Gladius, 2 Sword to
# Calibur, ..., 18 TALIS and the cards); 0 holds the knuckles, 15 MUSASHI and the twin swords, 16 the katanas, 17 the launchers.
WEAPON_KINDS = {0: "Fist", 1: "Saber", 2: "Sword", 3: "Dagger", 4: "Partisan", 5: "Slicer", 6: "Handgun", 7: "Rifle", 8: "Mechgun",
                9: "Shot", 10: "Cane", 11: "Rod", 12: "Wand", 13: "Claw", 14: "Double Saber", 15: "Twin Sword", 16: "Katana",
                17: "Launcher", 18: "Card"}
# ItemPMT Specials Type (docs/research/game-program.md, "Weapon descriptions"): the series of a weapon special.
SPECIAL_TYPES = {1: "HP drain", 2: "TP drain", 3: "EXP steal", 4: "Charge (costs Meseta)", 5: "Spirit (uses TP)",
                 6: "Berserk (sacrifices HP)", 7: "Freeze", 8: "Paralysis", 9: "Fire", 10: "Lightning", 11: "Instant kill",
                 12: "Confusion", 13: "HP cut"}
# ItemPMT StatBoosts stat codes: matched against GMK's Stat+ columns on 2026-11-18 (1 ATP 10 rows, 2 ATA 8, 3 EVP 9, 4 DFP 17,
# 5 MST 17, 6 HP 6, 7 LCK, 8 all stats 32). Codes 10, 11 and 16 are used too; what they boost was not established.
STAT_BOOST_STATS = {1: "ATP", 2: "ATA", 3: "EVP", 4: "DFP", 5: "MST", 6: "HP", 7: "LCK", 8: "All"}
# Unit Stat codes, named after the units that use them (0 Knight/Power to God/Power, 1 the /Mind units, ...).
UNIT_STATS = {0: "ATP", 1: "MST", 2: "ATA", 3: "EVP", 4: "HP", 5: "TP", 6: "DFP", 7: "LCK", 8: "All stats", 9: "EFR", 10: "EIC",
              11: "ETH", 12: "ELT", 13: "EDK", 14: "All resistances", 15: "HP regeneration", 16: "TP regeneration",
              17: "Photon Blast", 18: "Technique level", 19: "Battle", 22: "Cure Poison", 23: "Cure Paralysis", 24: "Cure Shock",
              25: "Cure Slow", 26: "Cure Confuse", 27: "Cure Freeze"}
# Mag trigger values: matched against GMK's Mag Activation tab (4 Shifta and Deband, 6 Resta, 7 Reverser, 8 Invincibility).
MAG_TRIGGERS = {0: "", 4: "Shifta & Deband", 6: "Resta", 7: "Reverser", 8: "Invincibility"}
# The mag feeding items in the order of each ItemPMT MagFeedResults table (GMK's Mag Feed tab has the same values in this order).
MAG_FEED_ITEMS = ("Monomate", "Dimate", "Trimate", "Monofluid", "Difluid", "Trifluid", "Antidote", "Antiparalysis", "Sol Atomizer",
                  "Moon Atomizer", "Star Atomizer")
# Rare table box keys of newserv, Episode 1 and 2, with the game's area names (text collection 9, title case for Episode 1).
BOX_AREAS = {
    1: (("Box-Forest1", "Forest 1"), ("Box-Forest2", "Forest 2"), ("Box-Cave1", "Cave 1"), ("Box-Cave2", "Cave 2"),
        ("Box-Cave3", "Cave 3"), ("Box-Mine1", "Mine 1"), ("Box-Mine2", "Mine 2"), ("Box-Ruins1", "Ruins 1"),
        ("Box-Ruins2", "Ruins 2"), ("Box-Ruins3", "Ruins 3")),
    2: (("Box-VRTempleAlpha", "VR Temple Alpha"), ("Box-VRTempleBeta", "VR Temple Beta"), ("Box-VRSpaceshipAlpha", "VR Spaceship Alpha"),
        ("Box-VRSpaceshipBeta", "VR Spaceship Beta"), ("Box-JungleNorth", "Jungle Area North"), ("Box-JungleEast", "Jungle Area East"),
        ("Box-Mountain", "Mountain Area"), ("Box-Seaside", "Seaside Area"), ("Box-SeabedUpper", "Seabed Upper Levels"),
        ("Box-SeabedLower", "Seabed Lower Levels")),
}
# S-Rank weapon rows: obtainable from the event boxes since release 1.3.0c8 (GMK's list, 2026-12-04). The special attack comes from
# the last byte of the code (0x8012A884, docs/research/game-program.md); on HP Recovery and TP Recovery codes (3 and 4) the item table's
# special is the special attack and the regeneration keeps running.
S_RANK_GROUPS = tuple(range(0x70, 0x89)) + tuple(range(0xA5, 0xAA))
S_RANK_SPECIALS = ("", "Jellen", "Zalure", "HP Recovery", "TP Recovery", "Burning", "Tempest", "Blizzard", "Arrest", "Chaos", "Hell",
                   "Spirit", "Berserk", "Demon's", "Gush", "Geist", "King's")
EVENT_BOXES = ("031500", "031501", "031502")  # Christmas Present, Easter Egg, Jack-O'-Lantern: UnwrapTables 0, 1, 2
RESISTS = ("EFR", "EIC", "ETH", "ELT", "EDK")
STAT_NAMES = ("ATP", "MST", "EVP", "HP", "DFP", "ATA", "LCK", "ESP")  # the eight u16 of an enemy stat entry, in file order
# Weapon targets (docs/research/game-program.md, "Weapon targets"; read in PsoV3.dol 1.2.3c7 on 2026-12-02). 0x8011CB18 picks a weapon's
# entry of ItemPMT WeaponRanges: WeaponRanges[group] for groups below 0xAA, unless a RangedSpecials entry matches the group and the
# sub-ID (0xFF: any). Such an entry gives WeaponRanges[170 + WeaponRangeIndex]: always when its UnknownA1 is 1, and only for the
# special attack (attack kind 2, with an item check at vtable +0x8C) when it is 0. The entry's last field (UnknownA5) caps the
# hits of one attack: the hit loop 0x8013D4A0 stops when that many enemies were hit.
RANGED_SPECIAL_BASE = 170
RANGED_GROUP_LIMIT = 0xAA
# Launchers hit the enemy they aim at (the table's 1) and their shot goes on through the enemies in a line behind it. The class of
# the weapon sets the hits of a shot itself, the same for every attack: the word at these addresses (docs/research/game-program.md,
# "Launcher shots"). GMK, 2026-12-23: launchers are meant to go through 4, S-Ranks too.
LAUNCHER_HIT_WORDS = {0x8B: 0x802D63D4, 0xA6: 0x8036322C}


def s_rank_special(sub: int, table_special: str) -> str:
    """The special attack of an S-Rank row, from the last byte of its code and the item table's special (only used on 3 and 4)."""
    name = S_RANK_SPECIALS[sub] if sub < len(S_RANK_SPECIALS) else ""
    return f"{name} + {table_special}" if sub in (3, 4) and table_special else name


def launcher_hits(word: int) -> int:
    """How many enemies a launcher's shot hits, from the word that sets it (li r4, N). Raises ValueError on any other word."""
    if word >> 16 != 0x3880:
        raise ValueError(f"a launcher sets its hits with an unknown word {word:#010x}")
    return word & 0xFFFF


def weapon_targets(ranges: list[dict], ranged_specials: list[dict], group: int, sub: int) -> tuple[int | None, int | None]:
    """(targets of the normal and heavy attacks, targets of the special attack when they differ, else None), as the game picks
    them (see the note above; the first matching RangedSpecials entry wins, in table order)."""
    if group >= RANGED_GROUP_LIMIT or group >= len(ranges):
        return None, None
    normal = special = None
    for e in ranged_specials:
        if e["Data1_1"] != group or e["Data1_2"] not in (0xFF, sub) or e["UnknownA1"] not in (0, 1):
            continue
        cap = ranges[RANGED_SPECIAL_BASE + e["WeaponRangeIndex"]]["UnknownA5"]
        if special is None:
            special = cap
        if e["UnknownA1"] == 1 and normal is None:
            normal = cap
    base = ranges[group]["UnknownA5"]
    normal = base if normal is None else normal
    special = base if special is None else special
    return normal, (special if special != normal else None)


# ---------------------------------------------------------------------------------------------------------------- decoding

def decode_image(image: Path, out: Path, ns: Newserv) -> Path:
    """Copy the data files out of the image into out/raw and decode them with newserv into out/decoded. Returns out."""
    raw, dec = out / "raw", out / "decoded"
    raw.mkdir(parents=True, exist_ok=True)
    dec.mkdir(parents=True, exist_ok=True)
    iso = GcIso(image)
    for name in IMAGE_FILES:
        (raw / name).write_bytes(iso.read(name))
    ns.decode_pmt(raw / "ItemPMT.prs", dec / "ItemPMT.json")
    ns.decode_text(raw / "TextEnglish.pr2", dec / "TextEnglish.json")
    ns.decode_rare(raw / "itemrt.gsl", dec / "itemrt.json")
    gslb = raw / "itempt.gslb"
    gslb.write_bytes((raw / "itempt.gsl").read_bytes())
    ns.run("convert-common-item-set", ns._p(gslb), ns._p(dec / "itempt.json"))
    ns.run("decode-mag-metadata-table", "--gc", ns._p(raw / "ItemMagEdit.prs"), ns._p(dec / "ItemMagEdit.json"))
    ns.decompress_pr2_big_endian(raw / "PlyLevelTbl.cpt", dec / "PlyLevelTbl.bin")
    from ragol.maps.enemies import free_play  # the free-play map reader (imported here: no import cycle)
    maps = dec / "maps"
    maps.mkdir(exist_ok=True)
    ns.run("extract-gsl", "--big-endian", ns._p(raw / "gsl_set_enemy.gsl"), ns._p(maps))
    areas = enemy_locations(free_play(maps, ns))
    (dec / ENEMY_AREAS_FILE).write_text(json.dumps({str(ep): v for ep, v in areas.items()}, indent=1), encoding="utf-8")
    return out


def enemy_locations(free: dict) -> dict[int, dict[str, list[str]]]:
    """Episode -> enemy type -> the places (FREE_PLAY_LOCATION) where it spawns in free play, in map order, from the output of
    ragol.maps.enemies.free_play (normal and fixed rare spawns). A rare type is also found wherever its normal type is, and a
    FOUND_WITH type wherever the enemy it comes with is."""
    from ragol.maps.enemies import AREAS
    order = list(dict.fromkeys(FREE_PLAY_LOCATION[p] for p in AREAS))
    found: dict[int, dict[str, set[str]]] = {1: collections.defaultdict(set), 2: collections.defaultdict(set)}
    for prefix, area in free.items():
        place = FREE_PLAY_LOCATION[prefix]
        for normal, rare in area["counts"]:
            for t, n in (*normal.items(), *rare.items()):
                if n:
                    found[area["ep"]][t].add(place)
    for types in found.values():
        for other, base in (*FOUND_WITH.items(), *RARE_OF.items()):
            if base in types:
                types[other] |= types[base]
    return {ep: {t: sorted(places, key=order.index) for t, places in types.items()} for ep, types in found.items()}


def _load(path: Path):
    return loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------------------------------------------- helpers

def item_key(code: int) -> str:
    """ItemPMT key of a 3 byte item code: six hex digits, four for mags (newserv keys mags by class and type only)."""
    h = f"{code:06X}"
    return h[:4] if h.startswith("02") else h


def s16(value: int) -> int:
    """A u16 from newserv's JSON as the game reads it with lha (GRAVITON PLATE's EVP 0xFF38 is -200)."""
    return value - 0x10000 if value & 0x8000 else value


def s8(value: int) -> int:
    """A u8 from newserv's JSON as the game reads it with lbz plus extsb."""
    return value - 0x100 if value & 0x80 else value


def rate_text(rate: Fraction) -> str:
    """1/512 stays 1/512; 5/512 is written 5/512 (1/102.4) so it can be read like GMK's 1 in N rates; 7/8 stays 7/8 (no percents:
    PSO players read rates as fractions, tovox 2026-11-23)."""
    if rate == 0:
        return "0"
    if rate.numerator == 1 or rate >= Fraction(1, 10):
        return f"{rate.numerator}/{rate.denominator}"
    inv = rate.denominator / rate.numerator
    return f"{rate.numerator}/{rate.denominator} (1/{inv:.1f})".replace(".0)", ")")


def weapon_kinds(weapons: list[dict]) -> dict[str, str]:
    """Weapon name to its kind, for data that names weapons (data/tech_weapons.json). S-Ranks are left out: since 1.3.0c8 an S-Rank
    may share its name with the regular weapon it copies."""
    return {w["name"]: w["kind"] for w in weapons if not w["s_rank"]}


def one_line(text: str) -> str:
    """A game description joined into one line (the game wraps at about 19 characters with a single newline)."""
    return " ".join(part.strip() for part in text.replace("\r", "").split("\n") if part.strip())


def usable_by(flags: int) -> list[str]:
    return [name for name, bits in CLASSES if flags & bits == bits]


class Text:
    def __init__(self, text_json: dict):
        self.c = text_json["collections"]

    def name(self, item_id: int) -> str:
        names = self.c[NAMES]
        return names[item_id] if 0 <= item_id < len(names) else ""

    def description(self, item_id: int) -> str:
        descs = self.c[DESCRIPTIONS]
        return one_line(descs[item_id]) if 0 <= item_id < len(descs) else ""

    def special(self, index: int) -> str:
        return "" if index <= 0 else self.name(SPECIAL_NAME_BASE + index)


# ---------------------------------------------------------------------------------------------------------------- the model

class Builder:
    def __init__(self, dec: Path, raw: Path):
        self.pmt = _load(dec / "ItemPMT.json")
        self.text = Text(_load(dec / "TextEnglish.json"))
        self.rare = _load(dec / "itemrt.json")
        self.common = _load(dec / "itempt.json")
        self.mag_edit = _load(dec / "ItemMagEdit.json")
        self.raw = raw
        self.dec = dec
        self.items = self.pmt["Items"]
        self.enemy_types = json.loads(ENEMY_TYPES_FILE.read_text(encoding="utf-8"))["types"]
        self._common_cache: dict[tuple, dict] = {}
        areas = dec / ENEMY_AREAS_FILE  # written by decode_image; a folder decoded before 2026-12-28 has none
        self.areas = {int(ep): v for ep, v in _load(areas).items()} if areas.exists() else {}

    def common_table(self, episode: int, difficulty: str, section: int) -> dict:
        """The common item table of one episode, difficulty and section ID (index into SECTION_IDS), mode Normal.

        newserv writes each table with only the keys that differ from the one before it (common-table-v3-v4.json): a section ID
        other than Viridia inherits from the previous section ID, Viridia from the previous difficulty."""
        k = (episode, difficulty, section)
        if k not in self._common_cache:
            if section > 0:
                base = self.common_table(episode, difficulty, section - 1)
            elif difficulty != DIFFICULTIES[0]:
                base = self.common_table(episode, DIFFICULTIES[DIFFICULTIES.index(difficulty) - 1], 0)
            else:
                base = {}
            merged = dict(base)
            merged.update(self.common.get(f"Ep{episode}:Normal:{difficulty}:{NEWSERV_SECTION_IDS[section]}", {}))
            self._common_cache[k] = merged
        return self._common_cache[k]

    # -- items
    def item_name(self, code: int | str) -> str:
        key = code if isinstance(code, str) else item_key(code)
        it = self.items.get(key)
        return self.display_name(key, it["ID"]) if it else f"(unknown item {key})"

    def display_name(self, key: str, item_id: int) -> str:
        """The item's name as the game shows it. Technique disks (0302XX) are all named "Disk:" in the name table; the game adds
        the technique (XX indexes the technique names: 00 Foie ... 12 Megid), and the level, which each disk gets when it drops."""
        name = self.text.name(item_id)
        if key.startswith("0302") and len(key) == 6:
            techs = self.text.c[TECH_NAMES]
            tech = int(key[4:6], 16)
            if tech < len(techs):
                name += techs[tech]
        return name

    def rarity(self, item_id: int) -> int | None:
        i = item_id - self.pmt["StarValueBaseIndex"]
        stars = self.pmt["StarValues"]
        return stars[i] if 0 <= i < len(stars) else None

    def stat_boost(self, index: int) -> str:
        if not index:
            return ""
        sb = self.pmt["StatBoosts"][index]
        parts = []
        for s, a in ((sb["Stat1"], sb["Amount1"]), (sb["Stat2"], sb["Amount2"])):
            if s:
                parts.append(f"{STAT_BOOST_STATS.get(s, f'stat code {s}')} +{a}")
        return ", ".join(parts)

    def tech_boost(self, index: int) -> str:
        if not index:
            return ""
        tb = self.pmt["TechBoosts"][index]
        parts = []
        for n in (1, 2, 3):
            tech = tb[f"TechNum{n}"]
            if tech == 255:
                continue
            pct = round(tb[f"Amount{n}"] * 100)
            flag = tb[f"Flags{n}"]
            parts.append(f"{self.text.c[TECH_NAMES][tech]} +{pct}%" + (f" (flag {flag})" if flag else ""))
        return ", ".join(parts)

    def _common(self, it: dict, code: str) -> dict:
        # Mags (02) and tools (03) have no stars; since 1.3.0c8 the star table also covers the mag and pack tool IDs, with zeros.
        rarity = None if code.startswith(("02", "03")) else self.rarity(it["ID"])
        return {"code": code, "id": it["ID"], "name": self.display_name(code, it["ID"]), "description": self.text.description(it["ID"]),
                "rarity": rarity}

    def weapons(self) -> list[dict]:
        out = []
        ranges, ranged_specials = self.pmt["WeaponRanges"], self.pmt["RangedSpecials"]
        dol = Dol((self.raw / "PsoV3.dol").read_bytes())
        for code, it in sorted(self.items.items()):
            if len(code) != 6 or not code.startswith("00"):
                continue
            group = int(code[2:4], 16)
            reqs = [(s, it[f"{s}Required"]) for s in ("ATP", "ATA", "MST") if it.get(f"{s}Required")]
            grind = it["MaxGrind"]
            row = self._common(it, code)
            targets, special_targets = weapon_targets(ranges, ranged_specials, group, int(code[4:6], 16))
            if group in LAUNCHER_HIT_WORDS:
                targets, special_targets = launcher_hits(dol.read_word(LAUNCHER_HIT_WORDS[group])), None
            row.update({
                "group": group,
                "kind": WEAPON_KINDS.get(it["WeaponKind"], f"kind {it['WeaponKind']}"),
                "targets": targets,
                "special_targets": special_targets,
                "special_index": it["Special"],
                "special": self.text.special(it["Special"]),
                "atp_min": it["ATPMin"], "atp_max": it["ATPMax"], "ata": it["ATA"], "max_grind": grind,
                "atp_min_ground": it["ATPMin"] + 2 * grind, "atp_max_ground": it["ATPMax"] + 2 * grind,
                "requirement": ", ".join(f"{s} {v}" for s, v in reqs),
                "req_type": reqs[0][0] if reqs else "", "req": reqs[0][1] if reqs else 0,
                "mst": it["MST"],
                "stat_boost": self.stat_boost(it["StatBoostEntryIndex"]),
                "tech_boost_index": it["TechBoostEntryIndex"],
                "tech_boost": self.tech_boost(it["TechBoostEntryIndex"]),
                "usable_by": usable_by(it["UsabilityFlags"]),
                "s_rank": group in S_RANK_GROUPS,
                # the weapon's type in the game (SCYTHE), which "kind", its swing style (Partisan), does not tell
                "s_rank_type": self.text.name(srank.plain_text_id(group)) if group in S_RANK_GROUPS else "",
                "s_rank_special": s_rank_special(int(code[4:6], 16), self.text.special(it["Special"])) if group in S_RANK_GROUPS else "",
            })
            out.append(row)
        return out

    def armor(self, sub: str) -> list[dict]:
        out = []
        for code, it in sorted(self.items.items()):
            if len(code) != 6 or not code.startswith(sub):
                continue
            row = self._common(it, code)
            # newserv writes DFP and EVP as u16 and the resists as u8; the frame and barrier applies (0x8010C1E0, 0x8010C0A4) load
            # DFP and EVP with lha and the resists with lbz plus extsb, so all seven are signed (game-program.md, "Armor and barrier stats")
            row.update({
                "dfp": s16(it["DFP"]), "evp": s16(it["EVP"]), "dfp_range": it["DFPRange"], "evp_range": it["EVPRange"],
                **{r.lower(): s8(it[r]) for r in RESISTS},
                "level": it["RequiredLevel"] + 1,  # stored 0 based (GMK's Level Req is the stored value plus 1 in 49 rows)
                "stat_boost": self.stat_boost(it["StatBoostEntryIndex"]),
                "tech_boost": self.tech_boost(it["TechBoostEntryIndex"]),
                "usable_by": usable_by(it["UsabilityFlags"]),
            })
            out.append(row)
        return out

    def units(self) -> list[dict]:
        out = []
        for code, it in sorted(self.items.items()):
            if len(code) != 6 or not code.startswith("0103"):
                continue
            row = self._common(it, code)
            row.update({"stat": UNIT_STATS.get(it["Stat"], f"stat code {it['Stat']}"), "amount": it["StatAmount"],
                        "modifier": it["ModifierAmount"]})
            out.append(row)
        return out

    def mags(self) -> list[dict]:
        out = []
        pbs = self.text.c[PHOTON_BLASTS]
        for code, it in sorted(self.items.items()):
            if not code.startswith("02"):
                continue
            row = self._common(it, code)
            pb = it["PhotonBlast"]
            row.update({
                "feed_table": it["FeedTable"], "activation": it["Activation"],
                "photon_blast": pbs[pb] if pb < len(pbs) else "",
                **{t: MAG_TRIGGERS.get(it[t], f"effect {it[t]}") for t in ("OnPBFull", "OnLowHP", "OnDeath", "OnBoss")},
                **{f"{t}Flag": it[f"{t}Flag"] for t in ("OnPBFull", "OnLowHP", "OnDeath", "OnBoss")},
                "usable_by": usable_by(it["UsabilityFlags"]),
            })
            out.append(row)
        return out

    def tools(self) -> list[dict]:
        out = []
        for code, it in sorted(self.items.items()):
            if len(code) != 6 or not code.startswith("03"):
                continue
            row = self._common(it, code)
            row.update({"cost": it["Cost"], "amount": it["Amount"]})
            out.append(row)
        return out

    def specials(self, weapons: list[dict]) -> list[dict]:
        by_special = collections.defaultdict(list)
        for w in weapons:
            if w["special_index"] and not w["s_rank"]:
                by_special[w["special_index"]].append(w["name"])
        out = []
        for i, sp in enumerate(self.pmt["Specials"]):
            if i == 0:
                continue
            out.append({"index": i, "name": self.text.special(i), "type": SPECIAL_TYPES.get(sp["Type"], f"type {sp['Type']}"),
                        "amount": sp["Amount"], "weapons": by_special.get(i, [])})
        return out

    def tech_boosts(self) -> list[dict]:
        users = collections.defaultdict(list)
        for code, it in sorted(self.items.items()):
            if it.get("TechBoostEntryIndex") and not (code.startswith("00") and int(code[2:4], 16) in S_RANK_GROUPS):
                users[it["TechBoostEntryIndex"]].append({"code": code, "name": self.text.name(it["ID"])})
        return [{"index": i, "boost": self.tech_boost(i), "items": users.get(i, [])} for i in range(1, len(self.pmt["TechBoosts"]))]

    def combinations(self) -> list[dict]:
        out = []
        for c in self.pmt["ItemCombinations"]:
            out.append({
                "result": self.item_name(c["ResultItem"]), "result_code": item_key(c["ResultItem"]),
                "equipped": self.item_name(c["EquippedItem"]), "equipped_code": item_key(c["EquippedItem"]),
                "used": self.item_name(c["UsedItem"]), "used_code": item_key(c["UsedItem"]),
                "level": None if c["Level"] == 255 else c["Level"],  # as stored (GMK's Level Req. equals it in 87 rows)
                "grind": None if c["Grind"] == 255 else c["Grind"],
                "char_class": "All" if c["CharClass"] == 255 else (GAME_CLASS_ORDER[c["CharClass"]] if c["CharClass"] < 12 else str(c["CharClass"])),
                "mag_level": None if c["MagLevel"] == 255 else c["MagLevel"],
            })
        return out

    def event_boxes(self) -> list[dict]:
        """The three event boxes. An S-Rank shares its name with the weapon it copies (in the game its name is red), so its entry
        is named "<name> (S-Rank)" and cannot be read as the regular weapon."""
        def name(code: int) -> str:
            key = item_key(code)
            s_rank = len(key) == 6 and key.startswith("00") and int(key[2:4], 16) in S_RANK_GROUPS
            return self.item_name(code) + (" (S-Rank)" if s_rank else "")

        out = []
        for index, box in enumerate(EVENT_BOXES):
            entries = [{"code": item_key(e["Item"]), "name": name(e["Item"]), "percent": e["Probability"]}
                       for e in self.pmt["UnwrapTables"][index] if e["Probability"]]
            out.append({"code": box, "name": self.item_name(box), "table": index, "entries": entries})
        return out

    def mag_feed(self, mags: list[dict]) -> list[dict]:
        out = []
        for t, table in enumerate(self.pmt["MagFeedResults"]):
            rows = [{"item": MAG_FEED_ITEMS[i], **{k: e[k] for k in ("DEF", "POW", "DEX", "MIND", "IQ", "Synchro")}}
                    for i, e in enumerate(table)]
            out.append({"table": t, "rows": rows,
                        "mags": [m["name"] for m in mags if m["feed_table"] == t and m["name"] and m["name"] != "????"]})
        return out

    def max_tech_levels(self) -> list[dict]:
        out = []
        for tech, per_class in self.pmt["MaxTechLevels"].items():
            # stored 0 based: Anti is 6 for forces (shown 7), Barta 29 (shown 30); 255 means the class cannot learn it
            out.append({"tech": tech, **{c: (None if per_class[c] == 255 else per_class[c] + 1) for c in CLASS_NAMES}})
        order = {n: i for i, n in enumerate(self.text.c[TECH_NAMES])}
        return sorted(out, key=lambda r: order.get(r["tech"], 99))

    # -- enemies and drops
    def enemies_of(self, episode: int) -> list[dict]:
        return [t for t in self.enemy_types if episode in t["episodes"]]

    def enemy_names(self, t: dict) -> tuple[str, str]:
        rt = t["rt_index"]
        if rt is not None and rt < len(self.text.c[ENEMY_NAMES]):
            return self.text.c[ENEMY_NAMES][rt], self.text.c[ENEMY_NAMES_ULT][rt]
        return t["newserv_name"], t["newserv_ultimate_name"] or t["newserv_name"]

    def drops(self) -> list[dict]:
        out = []
        for episode in (1, 2):
            ep = self.rare[RARE_MODE][f"Episode{episode}"]
            types = {t["type"]: t for t in self.enemies_of(episode)}
            seen_rt: dict[tuple, str] = {}
            for diff in DIFFICULTIES:
                for s, (sid, nsid) in enumerate(zip(SECTION_IDS, NEWSERV_SECTION_IDS)):
                    table = ep[diff][nsid]
                    dar = self.common_table(episode, diff, s).get("EnemyTypeDropProbs", {})
                    for key, entries in table.items():
                        if key.startswith("Box-"):
                            area = dict(BOX_AREAS[episode]).get(key, key)
                            for i, (rate, code, _label) in enumerate(entries):
                                fr = Fraction(rate)
                                out.append({"episode": episode, "difficulty": diff, "section_id": sid, "source": "box",
                                            "key": key, "where": area, "slot": i, "code": item_key(code), "item": self.item_name(code),
                                            "rate": rate_text(fr), "rate_value": float(fr), "dar": None, "chance": float(fr)})
                            continue
                        t = types.get(key)
                        if t is None:
                            raise KeyError(f"rare table enemy {key} (Episode {episode}) is not in {ENEMY_TYPES_FILE.name}")
                        # several types share one rare table index (CANADINE and CANADINE_GROUP): keep the first
                        first = seen_rt.setdefault((diff, sid, t["rt_index"]), key)
                        if first != key:
                            continue
                        name, ult = self.enemy_names(t)
                        for i, (rate, code, _label) in enumerate(entries):
                            fr = Fraction(rate)
                            d = dar.get(key)
                            out.append({"episode": episode, "difficulty": diff, "section_id": sid, "source": "enemy", "key": key,
                                        "where": ult if diff == "Ultimate" else name, "rt_index": t["rt_index"], "slot": i,
                                        "code": item_key(code), "item": self.item_name(code), "rate": rate_text(fr),
                                        "rate_value": float(fr), "dar": d, "chance": float(fr) * (d or 0) / 100})
        return out

    def enemies(self) -> list[dict]:
        out = []
        for episode in (1, 2):
            off_name, on_name = STAT_FILES[episode]
            off = (self.raw / off_name).read_bytes()
            on = (self.raw / on_name).read_bytes()
            for t in self.enemies_of(episode):
                if not t["stats_slots"]:
                    continue
                name, ult = self.enemy_names(t)
                for d, diff in enumerate(DIFFICULTIES):
                    common = self.common_table(episode, diff, 0)  # Viridia; DAR and meseta of the other IDs are in the drop rows
                    meseta = common.get("EnemyMesetaRanges", {}).get(t["type"])
                    if isinstance(meseta, int):  # newserv writes one number when the lowest and the highest are equal
                        meseta = [meseta, meseta]
                    row = {"episode": episode, "difficulty": diff, "type": t["type"], "name": ult if diff == "Ultimate" else name,
                           "normal_name": name, "rt_index": t["rt_index"], "stats_slot": t["stats_slots"][0],
                           "resist_slot": t["resist_slots"][0] if t["resist_slots"] else None, "rare": t["rare"], "boss": t["boss"],
                           "dar": common.get("EnemyTypeDropProbs", {}).get(t["type"]),
                           "meseta": meseta, "areas": self.areas.get(episode, {}).get(t["type"], [])}
                    for label, data in (("offline", off), ("online", on)):
                        row[label] = _stats(data, d, t["stats_slots"][0])
                        row[f"{label}_resist"] = _resists(data, d, row["resist_slot"]) if row["resist_slot"] is not None else None
                    out.append(row)
        return out

    def section_weapon_types(self) -> list[dict]:
        """The common weapon types each section ID gets, per episode and difficulty: the 12 weights of BaseWeaponTypeProbTable (they
        add up to 100, so they are percentages)."""
        out = []
        for episode in (1, 2):
            for diff in DIFFICULTIES:
                for s, sid in enumerate(SECTION_IDS):
                    weights = self.common_table(episode, diff, s)["BaseWeaponTypeProbTable"]
                    out.append({"episode": episode, "difficulty": diff, "section_id": sid,
                                "weights": dict(zip(COMMON_WEAPON_TYPES, weights))})
        return out

    def level_table(self) -> list[dict]:
        """Per class and level: the stats gained on reaching the level and the EXP it needs (PlyLevelTbl.cpt, ragol/leveltable.py)."""
        from ragol.leveltable import STAT_NAMES as LEVEL_STATS, LevelTable

        table = LevelTable((self.dec / "PlyLevelTbl.bin").read_bytes())
        out = []
        for name in CLASS_NAMES:
            cls = GAME_CLASS_ORDER.index(name)
            for level in range(1, LEVELS):  # stored level 0 is level 1 and gains nothing
                e = table.entry(cls, level)
                out.append({"class": name, "level": level + 1, "exp": e.exp, **dict(zip(LEVEL_STATS, e.gains))})
        return out

    def classes(self, levels: list[dict]) -> list[dict]:
        out = []
        for name in CLASS_NAMES:
            rows = [r for r in levels if r["class"] == name]
            gains = {s: sum(r[s] for r in rows) for s in ("ATP", "MST", "EVP", "HP", "DFP", "ATA", "LCK")}
            out.append({"class": name, "gains_to_200": gains, "exp_to_200": max(r["exp"] for r in rows),
                        "exp_to_100": next(r["exp"] for r in rows if r["level"] == 100)})
        return out

    def tech_weapons(self, weapons: list[dict]) -> list[dict]:
        """Every technique-series weapon (data/tech_weapons.json, GMK's order) with the level of each technique it casts, read from
        the image's PsoV3.dol. One row per weapon; techs is one entry per technique."""
        dol = Dol((self.raw / "PsoV3.dol").read_bytes())
        kind = weapon_kinds(weapons)
        out = []
        for w in techlevels.load_weapons():
            techs = []
            for cast in w["casts"]:
                levels, how = techlevels.read_cast_levels(dol, cast)
                techs.append({"tech": cast["tech"], "levels": levels, "how": how, "level": techlevels.levels_text(levels, how)})
            same = len({(t["level"], t["how"]) for t in techs}) == 1
            out.append({"weapon": w["weapon"], "kind": kind.get(w["weapon"], ""), "techs": techs,
                        "tech": "/".join(t["tech"] for t in techs),
                        "level": techs[0]["level"] if same else ", ".join(f"{t['tech']} {t['level']}" for t in techs),
                        "how": techs[0]["how"] if same else "/".join(t["how"] for t in techs)})
        return out

    def item_packs(self, drops: list[dict]) -> list[dict]:
        packs = json.loads(PACKS_FILE.read_text(encoding="utf-8"))
        host, first = int(packs["host_class"], 16), packs["first_subtype"]
        out = []
        for i, p in enumerate(packs["packs"]):
            code = f"03{host:02X}{first + i:02X}"
            it = self.items[code]
            sources = sorted({(d["episode"], DIFFICULTY_LABELS[d["difficulty"]], d["where"]) for d in drops if d["code"] == code})
            out.append({"code": code, "name": self.text.name(it["ID"]), "tier": p["tier"], "cost": it["Cost"],
                        "description": self.text.description(it["ID"]),
                        "slots": 30 + 5 * p["tier"],
                        "drops": [f"Episode {e} {d}: {w}" for e, d, w in sources]})
        return out


def _stats(data: bytes, difficulty: int, slot: int) -> dict:
    o = (difficulty * 0x60 + slot) * 0x24
    vals = struct.unpack_from("<8H", data, o)
    out = dict(zip(STAT_NAMES, vals))
    out["EXP"] = struct.unpack_from("<I", data, o + 0x1C)[0]
    return out


def _resists(data: bytes, difficulty: int, slot: int) -> dict:
    o = 0x7E00 + (difficulty * 0x60 + slot) * 0x20
    return dict(zip(RESISTS, struct.unpack_from("<5H", data, o + 2)))


def build_model(out: Path, release: str, image: Path, sha256: str, newserv_version: str) -> dict:
    b = Builder(out / "decoded", out / "raw")
    weapons = b.weapons()
    mags = b.mags()
    drops = b.drops()
    levels = b.level_table()
    return {
        "meta": {"release": release, "image": image.name, "sha256": sha256, "newserv": newserv_version,
                 "generated": datetime.date.today().isoformat(),
                 "section_ids": list(SECTION_IDS), "difficulties": [DIFFICULTY_LABELS[d] for d in DIFFICULTIES],
                 "classes": list(CLASS_NAMES)},
        "weapons": weapons,
        "frames": b.armor("0101"),
        "barriers": b.armor("0102"),
        "units": b.units(),
        "mags": mags,
        "tools": b.tools(),
        "specials": b.specials(weapons),
        "tech_boosts": b.tech_boosts(),
        "combinations": b.combinations(),
        "event_boxes": b.event_boxes(),
        "mag_feed": b.mag_feed(mags),
        "max_tech_levels": b.max_tech_levels(),
        "classes": b.classes(levels),
        "level_table": levels,
        "section_weapon_types": b.section_weapon_types(),
        "drops": drops,
        "enemies": b.enemies(),
        "tech_weapons": b.tech_weapons(weapons),
        "item_packs": b.item_packs(drops),
    }


def default_out(cfg, release: str = RELEASE_LATEST) -> Path:
    return cfg.build / "gamedata" / release


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ragol.gamedata", description=__doc__.split("\n\n")[0])
    ap.add_argument("--image", type=Path, help=f"release image (default releases/{image_name(RELEASE_LATEST, native=False)})")
    ap.add_argument("--release", default=RELEASE_LATEST, help="release number written into the model")
    ap.add_argument("--out", type=Path, help="output folder (default build/gamedata/<release>)")
    args = ap.parse_args(argv)
    cfg = load_config()
    image = args.image or cfg.releases / image_name(args.release, native=False)
    out = args.out or default_out(cfg, args.release)
    ns = Newserv(cfg.newserv)
    print(f"reading {image}")
    sha = sha256_file(image)
    decode_image(image, out, ns)
    model = build_model(out, args.release, image, sha, ns.run("version").strip().splitlines()[0])
    path = out / "gamedata.json"
    path.write_text(json.dumps(model, indent=1, ensure_ascii=False), encoding="utf-8")
    counts = {k: len(v) for k, v in model.items() if isinstance(v, list)}
    print(f"SHA-256 {sha}")
    print(f"wrote {path}: {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
