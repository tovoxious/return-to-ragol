"""Event boxes: the Christmas Present, Easter Egg and Jack-O'-Lantern tables of ItemPMT (UnwrapTables), written whole.

The box picker (0x803501BC, docs/research/game-program.md) rolls 0 to 99 and walks the list subtracting weights, so a table must add up
to exactly 100 or some rolls give nothing. The game reads each table's length from the file, so a table may grow. A change names
the SHA-256 of the base table (table_sha256) so it cannot be applied to a table someone changed in the meantime.

Test builds only: a test drops file (data/test_drops/*.json) may have a "test_boxes" part, box code to [[item code, name], ...],
that replaces whole boxes of the test image on top of the release's, with even weights (test_box_changes). Release builds never
read it.
"""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

EVENT_BOX_TABLES = {"031500": 0, "031501": 1, "031502": 2}  # Christmas Present, Easter Egg, Jack-O'-Lantern: UnwrapTables index


@dataclass(frozen=True)
class BoxChange:
    box: str  # the box's item code, a key of EVENT_BOX_TABLES
    name: str
    base_sha256: str  # table_sha256 of the base table
    entries: tuple[tuple[str, str, int], ...]  # (item code, English name, weight)


def table_sha256(table: list[dict]) -> str:
    """SHA-256 of a decoded UnwrapTables table as canonical JSON (sorted keys, no spaces)."""
    return hashlib.sha256(json.dumps(table, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def parse_boxes(raw: list[dict]) -> tuple[BoxChange, ...]:
    """The "boxes" section of a change list. Raises ValueError on an unknown box or a box listed twice."""
    out = []
    for b in raw:
        if b["box"] not in EVENT_BOX_TABLES:
            raise ValueError(f"{b['box']} is not an event box (one of {sorted(EVENT_BOX_TABLES)})")
        out.append(BoxChange(box=b["box"], name=b["name"], base_sha256=b["base_sha256"],
                             entries=tuple((code, name, weight) for code, name, weight in b["entries"])))
    if len({b.box for b in out}) != len(out):
        raise ValueError("a box is listed twice")
    return tuple(out)


def item_name(pmt: dict, names: list[str], code: str) -> str | None:
    """The English name of a six hex digit item code; newserv keys mags by their first four digits (gamedata.item_key)."""
    it = pmt["Items"].get(code[:4] if code.startswith("02") else code)
    if it is None or "ID" not in it or not 0 <= it["ID"] < len(names):
        return None
    return names[it["ID"]]


def apply_boxes(pmt: dict, names: list[str], changes: tuple[BoxChange, ...]) -> tuple[dict, list[str]]:
    """A copy of the ItemPMT with each changed box's table written whole, and one message per problem: a base table that is not
    the one the change was written for, weights that do not add up to 100 or do not fit a byte, an unknown item or a name that
    is not the item's (in `names`, the English names after the S-Rank changes)."""
    out = copy.deepcopy(pmt)
    problems: list[str] = []
    for b in changes:
        index = EVENT_BOX_TABLES[b.box]
        who = f"{b.name} ({b.box})"
        if table_sha256(pmt["UnwrapTables"][index]) != b.base_sha256:
            problems.append(f"{who}: the base table is not the one the change list was written for")
            continue
        total = sum(w for _, _, w in b.entries)
        if total != 100:
            problems.append(f"{who}: the weights add up to {total}, not 100 (the rest of the rolls would give nothing)")
        for code, name, weight in b.entries:
            if not 0 <= weight <= 255:
                problems.append(f"{who}: {code} weight {weight} does not fit a byte")
            actual = item_name(pmt, names, code)
            if actual is None:
                problems.append(f"{who}: {code} is not an item")
            elif actual != name:
                problems.append(f"{who}: {code} is named {actual!r}, the change list says {name!r}")
        out["UnwrapTables"][index] = [{"Item": int(code, 16), "Probability": weight} for code, _, weight in b.entries]
    return out, problems


def even_weights(n: int) -> list[int]:
    """n weights adding up to 100, as even as whole numbers allow (the first ones get the remainder)."""
    if not 1 <= n <= 100:
        raise ValueError(f"a box takes 1 to 100 entries with even weights, got {n}")
    base, extra = divmod(100, n)
    return [base + 1 if i < extra else base for i in range(n)]


def load_test_boxes(path: Path) -> dict[str, list[tuple[str, str]]]:
    """The "test_boxes" part of a test drops file, box code to [(item code, name)]; {} when the file has none."""
    raw = json.loads(Path(path).read_text(encoding="utf-8")).get("test_boxes", {})
    out = {box: [(code, name) for code, name in entries] for box, entries in raw.items() if not box.startswith("_")}
    for box, entries in out.items():
        if box not in EVENT_BOX_TABLES:
            raise ValueError(f"{path}: {box} is not an event box (one of {sorted(EVENT_BOX_TABLES)})")
        even_weights(len(entries))  # 1 to 100 entries
    return out


def test_box_changes(pmt: dict, names: list[str], test_boxes: dict[str, list[tuple[str, str]]]) -> tuple[BoxChange, ...]:
    """Test builds only: one BoxChange per box of `test_boxes`, written on the table as it stands in `pmt` (the release's), with
    even weights. apply_boxes then checks the items and names as it does for a release box."""
    return tuple(BoxChange(box=box, name=item_name(pmt, names, box) or box, base_sha256=table_sha256(pmt["UnwrapTables"][EVENT_BOX_TABLES[box]]),
                           entries=tuple((code, name, w) for (code, name), w in zip(entries, even_weights(len(entries)))))
                 for box, entries in test_boxes.items())
