"""Convert newserv's enemy type table (src/EnemyType.cc) into data/enemy_types.json.

The game data files do not say which enemy sits in which slot: the rare tables index enemies by a "rare table index" and the enemy
stat files by a stats slot and a resistance slot, which differ for some enemies (Booma: stats 0x4B, resistances 0x4A). newserv's
source keeps that table; this script reads it once so the generator (ragol/gamedata.py) can join the files. The names shown in
the Sheet and the wiki come from the game's own text (collections 2 and 3 are indexed by the rare table index); newserv's names
are only kept for enemies that have no rare table index.

Source used for the committed file: newserv tag v2026-09-02 (the release in tools/newserv), src/EnemyType.cc, read 2026-11-18.

Usage: python tools/re/newserv_enemy_types.py PATH/TO/EnemyType.cc [data/enemy_types.json]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROW = re.compile(
    r'\{EnemyType::(\w+),\s*([^,]*),\s*(\w+),\s*(\w+),\s*\{([^}]*)\},\s*\{([^}]*)\},\s*\{([^}]*)\},\s*\{([^}]*)\},\s*'
    r'"(\w+)",\s*"([^"]*)",\s*(nullptr|"[^"]*")\}')


def _num(s: str) -> int | None:
    s = s.strip()
    return None if s == "NONE" else int(s, 0)


def _list(s: str) -> list[int]:
    return [int(x, 0) for x in s.split(",") if x.strip()]


def parse(source: str) -> list[dict]:
    rows = []
    for m in ROW.finditer(source):
        (etype, flags, rt, _old_rt, stats, _attack, resist, _move, enum_name, name, ult) = m.groups()
        flag_set = {f.strip() for f in flags.split("|") if f.strip() and f.strip() != "0"}
        rows.append({
            "type": etype,
            "episodes": sorted(int(f[2:]) for f in flag_set if f.startswith("EP")),
            "rare": "RARE" in flag_set,
            "boss": "BOSS" in flag_set,
            "rt_index": _num(rt),
            "stats_slots": _list(stats),
            "resist_slots": _list(resist),
            "newserv_name": name,
            "newserv_ultimate_name": None if ult == "nullptr" else ult.strip('"'),
        })
        if enum_name != etype:
            raise ValueError(f"{etype}: enum name {enum_name} differs")
    return rows


def main(argv: list[str]) -> int:
    src = Path(argv[1])
    out = Path(argv[2]) if len(argv) > 2 else Path(__file__).resolve().parents[2] / "data" / "enemy_types.json"
    rows = [r for r in parse(src.read_text(encoding="utf-8")) if 1 in r["episodes"] or 2 in r["episodes"]]
    doc = {
        "note": "Enemy types of Episodes 1 and 2 with their rare table index and enemy stat file slots, converted from newserv's "
                "src/EnemyType.cc (tag v2026-09-02) by tools/re/newserv_enemy_types.py. No game data: the names shown in the "
                "Sheet and the wiki come from the game's text, the stats from the image.",
        "types": rows,
    }
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(rows)} enemy types written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
