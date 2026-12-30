"""Where each enemy spawns, for the hunt guide: offline free play, the disc quests and RtR's download quests.

Each enemy set entry of the free-play layouts (gsl_set_enemy.gsl; the offline *_offe files where an area has them) and of the quest
maps is turned into enemy types with the rules of newserv's src/Map.cc (tag v2026-09-02, SuperMap::add_enemy_and_children):
variants by parameter, children, and fixed rare spawns. Quests that move floors to other areas (map_designate_ex) are followed.
"""
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from ragol.newserv import Newserv

from .inputs import Inputs, disassemble


AREAS = {
    "forest01": (1, "Forest 1", 0x01), "forest02": (1, "Forest 2", 0x02), "cave01": (1, "Cave 1", 0x03),
    "cave02": (1, "Cave 2", 0x04), "cave03": (1, "Cave 3", 0x05), "machine01": (1, "Mine 1", 0x06),
    "machine02": (1, "Mine 2", 0x07), "ancient01": (1, "Ruins 1", 0x08), "ancient02": (1, "Ruins 2", 0x09),
    "ancient03": (1, "Ruins 3", 0x0A), "boss01": (1, "Dragon", 0x0B), "boss02": (1, "De Rol Le", 0x0C),
    "boss03": (1, "Vol Opt", 0x0D), "boss04": (1, "Dark Falz", 0x0E),
    "ruins01": (2, "VR Temple Alpha", 0x13), "ruins02": (2, "VR Temple Beta", 0x14),
    "space01": (2, "VR Spaceship Alpha", 0x15), "space02": (2, "VR Spaceship Beta", 0x16),
    "jungle01": (2, "Central Control Area", 0x17), "jungle02": (2, "Jungle Area North", 0x18),
    "jungle03": (2, "Jungle Area East", 0x19), "jungle04": (2, "Mountain Area", 0x1A), "jungle05": (2, "Seaside Area", 0x1B),
    "seabed01": (2, "Seabed Upper Levels", 0x1C), "seabed02": (2, "Seabed Lower Levels", 0x1D),
    "boss05": (2, "Gal Gryphon", 0x1E), "boss06": (2, "Olga Flow", 0x1F), "boss07": (2, "Barba Ray", 0x20),
    "boss08": (2, "Gol Dragon", 0x21),
}

# area number -> name, for quest floors (newserv: Ep1 0x00-0x11, Ep2 0x12-0x23)
AREA_NAME = {num: name for _ep, name, num in AREAS.values()}
AREA_NAME.update({0x00: "Pioneer 2", 0x12: "Lab", 0x22: "Seaside Area at Night", 0x23: "Control Tower"})

ENTRY = re.compile(r"EnemySetEntry type=([0-9A-F]+) \"[^\"]*\" num_children=([0-9A-F]+) floor=[0-9A-F]+ .*params=\[([^\]]*)\]")
SECTION = re.compile(r"^\.enemy_sets (\d+)")


def entries(text):
    """(type, children, floor, params) per enemy entry. The floor is the .dat section the entry is in (newserv prints it in
    decimal), as in the game and newserv's Map.cc; the entry's own floor field is not used, quest editors leave it at 0 or
    any value (2026-12-25, Strange Sighting)."""
    floor = 0
    for line in text.splitlines():
        s = SECTION.match(line)
        if s:
            floor = int(s.group(1))
            continue
        m = ENTRY.search(line)
        if m:
            p = m.group(3).split()
            yield (int(m.group(1), 16), int(m.group(2), 16), floor,
                   [float(x) for x in p[:5]] + [int(x, 16) for x in p[5:7]])


def resolve(t, nc, area, p):
    """Enemy types (drop table keys) for one entry, and which of them are fixed rare spawns. newserv Map.cc rules."""
    p2, p6, p7 = p[1], p[5], p[6]
    out, fixed = [], []

    def kids(default, kind):
        return [kind] * (nc if nc else default)
    if t == 0x40:
        (fixed if p6 >= 1 else out).append("HILDEBLUE" if p6 >= 1 else "HILDEBEAR")
        out += kids(0, "HILDEBEAR")
    elif t == 0x41:
        if p6 != 0 and area < 0x12:
            fixed.append("AL_RAPPY")
        else:
            out.append("RAG_RAPPY")
        out += kids(0, "RAG_RAPPY")
    elif t == 0x42:
        out += ["MONEST"] + kids(30, "MOTHMANT")
    elif t == 0x43:
        k = "BARBAROUS_WOLF" if p2 >= 1 else "SAVAGE_WOLF"
        out += [k] + kids(0, k)
    elif t == 0x44:
        k = ("BOOMA", "GOBOOMA", "GIGOBOOMA")[min(max(p6, 0), 2)]
        out += [k] + kids(0, k)
    elif t == 0x60:
        out += ["GRASS_ASSASSIN"] + kids(0, "GRASS_ASSASSIN")
    elif t == 0x61:
        k = "DEL_LILY" if area == 0x23 else "POISON_LILY"
        out += [k] + kids(0, k)
    elif t == 0x62:
        out += ["NANO_DRAGON"] + kids(0, "NANO_DRAGON")
    elif t == 0x63:
        k = ("EVIL_SHARK", "PAL_SHARK", "GUIL_SHARK")[min(max(p6, 0), 2)]
        out += [k] + kids(0, k)
    elif t == 0x64:
        n = (nc if nc else 4) + 1
        (fixed if p7 & 1 else out).extend(["POUILLY_SLIME" if p7 & 1 else "POFUILLY_SLIME"] * n)
    elif t == 0x65:
        out += ["PAN_ARMS", "HIDOOM", "MIGIUM"]
    elif t == 0x80:
        k = "GILLCHIC" if p6 != 0 else "DUBCHIC"
        out += [k] + kids(0, k)
    elif t == 0x81:
        out += ["GARANZ"] + kids(0, "GARANZ")
    elif t == 0x82:
        k = "SINOW_GOLD" if p2 >= 1 else "SINOW_BEAT"
        out += [k] + kids(4, k)
    elif t == 0x83:
        out += ["CANADINE"] + kids(0, "CANADINE")
    elif t == 0x84:
        out += ["CANANE"] + kids(8, "CANADINE")
    elif t == 0xA0:
        out += ["DELSABER"] + kids(0, "DELSABER")
    elif t == 0xA1:
        out += ["CHAOS_SORCERER"]
    elif t == 0xA2:
        out += ["DARK_GUNNER"] + kids(0, "DARK_GUNNER")
    elif t == 0xA4:
        out += ["CHAOS_BRINGER"] + kids(0, "CHAOS_BRINGER")
    elif t == 0xA5:
        out += ["DARK_BELRA"] + kids(0, "DARK_BELRA")
    elif t == 0xA6:
        k = ("DIMENIAN", "LA_DIMENIAN", "SO_DIMENIAN")[min(max(p6, 0), 2)]
        out += [k] + kids(0, k)
    elif t == 0xA7:
        out += ["BULCLAW"] + kids(4, "CLAW")
    elif t == 0xA8:
        out += ["CLAW"] + kids(0, "CLAW")
    elif t == 0xC0:
        out.append("DRAGON" if area < 0x12 else "GAL_GRYPHON")
    elif t == 0xC1:
        out.append("DE_ROL_LE")
    elif t == 0xC5:
        out.append("VOL_OPT_2")
    elif t == 0xC8:
        out.append("DARK_FALZ_2")
    elif t == 0xCA:
        out.append("OLGA_FLOW_2")
    elif t == 0xCB:
        out.append("BARBA_RAY")
    elif t == 0xCC:
        out.append("GOL_DRAGON")
    elif t == 0xD4:
        k = "SINOW_SPIGELL" if p6 > 0 else "SINOW_BERILL"
        out += [k] + kids(4, k)
    elif t == 0xD5:
        k = "MERILTAS" if p6 > 0 else "MERILLIA"
        out += [k] + kids(0, k)
    elif t == 0xD6:
        if p6 == 1:
            fixed.append("MERIKLE")
        elif p6 == 2:
            fixed.append("MERICUS")
        else:
            out.append("MERICAROL" if p6 == 0 else "MERICARAND")
    elif t == 0xD7:
        k = "ZOL_GIBBON" if p6 > 0 else "UL_GIBBON"
        out += [k] + kids(0, k)
    elif t in (0xD8, 0xD9, 0xDA, 0xDB, 0xDC, 0xDE, 0xE1):
        k = {0xD8: "GIBBLES", 0xD9: "GEE", 0xDA: "GI_GUE", 0xDB: "DELDEPTH", 0xDC: "DELBITER", 0xDE: "MORFOS",
             0xE1: "ILL_GILL"}[t]
        out += [k] + kids(0, k)
    elif t == 0xDD:
        k = "DOLMDARL" if p6 > 0 else "DOLMOLM"
        out += [k] + kids(0, k)
    elif t == 0xDF:
        out += ["RECOBOX"] + kids(0, "RECON")
    elif t == 0xE0:
        if area in (0x22, 0x23):
            out.append("EPSILON")
        else:
            k = "SINOW_ZELE" if p6 > 0 else "SINOW_ZOA"
            out += [k] + kids(0, k)
    return out, fixed


def free_play(maps: Path, ns: Newserv) -> dict:
    """Per area: enemy counts of each offline layout (the *_offe files where an area has them, else the normal ones)."""
    files = defaultdict(lambda: {"off": [], "on": []})
    for f in sorted(maps.glob("map_*e.dat")):
        m = re.match(r"map_([a-z]+\d\d)(_\d\d){1,2}(_off)?e\.dat$", f.name) or re.match(r"map_(boss\d\d)e\.dat$", f.name)
        if not m or m.group(1) not in AREAS:
            continue
        files[m.group(1)]["off" if (m.lastindex and m.lastindex >= 3 and m.group(3)) else "on"].append(f)
    out = {}
    for prefix, fs in files.items():
        ep, name, area = AREAS[prefix]
        use = fs["off"] or fs["on"]
        per_file = []
        for f in use:
            c, rare = Counter(), Counter()
            for t, nc, floor, p in entries(disassemble(ns, ["disassemble-free-map", "--gc"], f)):
                normal, fixed = resolve(t, nc, area, p)
                c.update(normal)
                rare.update(fixed)
            per_file.append((c, rare))
        out[prefix] = {"ep": ep, "area": name, "offline_layouts": bool(fs["off"]), "files": [f.name for f in use],
                       "counts": per_file}
    return out


def disc_quests(qdir: Path, ns: Newserv) -> list:
    out = []
    for b in sorted(qdir.glob("quest??_e.bin")):
        num = b.name[5:7]
        dat = qdir / f"quest{num}_j.dat"
        if not dat.exists():
            continue
        script = disassemble(ns, ["disassemble-quest-script", "--gc", "--decompressed"], b)
        name = re.search(r'^\.name "([^"]*)"', script, re.M).group(1)
        ep = 2 if re.search(r"^\.episode Episode2", script, re.M) else 1
        c, rare, by_area = Counter(), Counter(), defaultdict(Counter)
        for t, nc, floor, p in entries(disassemble(ns, ["disassemble-quest-map", "--gc", "--decompressed"], dat)):
            area = floor_areas(script).get(floor, floor + (0x12 if ep == 2 else 0))
            normal, fixed = resolve(t, nc, area, p)
            c.update(normal)
            rare.update(fixed)
            by_area[AREA_NAME.get(area, f"floor {floor}")].update(normal + fixed)
        out.append({"id": f"quest{num}", "name": name, "ep": ep, "counts": c, "fixed_rare": rare, "by_area": by_area})
    return out


def floor_areas(script):
    """floor -> area from the quest script's map_designate_ex (registers: floor, area, ...); other floors keep their default."""
    regs, out = {}, {}
    for line in script.splitlines():
        m = re.search(r"leti\s+r(\d+), 0x([0-9A-F]+)", line)
        if m:
            regs[int(m.group(1))] = int(m.group(2), 16)
            continue
        m = re.search(r"map_designate_ex\s+r(\d+)-r\d+", line)
        if m:
            a = int(m.group(1))
            if a in regs and a + 1 in regs:
                out[regs[a]] = regs[a + 1]
    return out


def download_quests(dl_index: dict, ns: Newserv) -> list:
    """RtR's own download quests (inputs.extract decodes them from the release's quests zip). Checked 2026-12-23: the enemy counts of the 41 that Ralf's packs also have are
    the same as Ralf's copies; Twilight Sanctuary and Aberrant Grove are only here."""
    out = []
    for title, r in dl_index.items():
        if "dat" not in r:
            continue
        script = disassemble(ns, ["disassemble-quest-script", "--gc", "--decompressed"], Path(r["bin"])) if "bin" in r else ""
        name = (r.get("name") or title).replace("\\'", "'")
        ep = r.get("ep") or SERIES_EP.get(title, 1)
        areas = floor_areas(script)
        c, rare, by_area = Counter(), Counter(), defaultdict(Counter)
        for typ, nc, floor, p in entries(disassemble(ns, ["disassemble-quest-map", "--gc", "--decompressed"], Path(r["dat"]))):
            area = areas.get(floor, floor + (0x12 if ep == 2 else 0))
            normal, fixed = resolve(typ, nc, area, p)
            c.update(normal)
            rare.update(fixed)
            by_area[AREA_NAME.get(area, f"floor {floor}")].update(normal + fixed)
        out.append({"id": Path(r["dat"]).stem, "name": name, "ep": ep, "counts": c, "fixed_rare": rare, "src": "dl",
                    "by_area": by_area})
    return out




def enemy_places(inputs: Inputs, ns: Newserv) -> dict:
    """Enemy counts per free-play area (average, lowest and highest over the offline layouts) and per quest, disc and download."""
    fp = free_play(inputs.maps, ns)
    qs = disc_quests(inputs.disc_quests, ns) + download_quests(inputs.dl_index, ns)
    result = {"areas": {}, "quests": []}
    for prefix, a in fp.items():
        types = set().union(*[set(c) | set(r) for c, r in a["counts"]])
        result["areas"][prefix] = {
            "ep": a["ep"], "area": a["area"], "offline_layouts": a["offline_layouts"], "layouts": len(a["counts"]),
            "avg": {t: round(statistics.mean(c[t] for c, _r in a["counts"]), 1) for t in types},
            "min": {t: min(c[t] for c, _r in a["counts"]) for t in types},
            "max": {t: max(c[t] for c, _r in a["counts"]) for t in types},
            "fixed_rare": {t: max(r[t] for _c, r in a["counts"]) for t in types if any(r[t] for _c, r in a["counts"])}}
    for q in qs:
        result["quests"].append({"id": q["id"], "name": q["name"], "ep": q["ep"], "counts": dict(q["counts"]),
                                 "fixed_rare": dict(q["fixed_rare"]), "src": q.get("src", "disc"),
                                 "by_area": {a: dict(cnt) for a, cnt in q["by_area"].items()}})
    return result
