"""ItemPMT edits: add the three pack tools to the host class (data/packs.json)."""
from __future__ import annotations

import copy
import json

from ragol.config import ROOT


def load_packs() -> dict:
    """data/packs.json with hex strings turned into ints."""
    raw = json.loads((ROOT / "data" / "packs.json").read_text(encoding="utf-8"))
    out = dict(raw)
    out["host_class"] = int(raw["host_class"], 16)
    out["item_flags"] = int(raw["item_flags"], 16)
    out["packs"] = [dict(p, id=int(p["id"], 16)) for p in raw["packs"]]
    return out


def add_pack_tools(pmt: dict, packs: dict) -> dict:
    """Return a copy of the decoded ItemPMT with the pack tools appended to the host class, in tier order.

    Raises ValueError unless the host class has exactly `first_subtype` entries (this catches applying twice).
    """
    prefix = f"03{packs['host_class']:02X}"
    items = pmt["Items"]
    host = [k for k in items if k.startswith(prefix)]
    if len(host) != packs["first_subtype"]:
        raise ValueError(f"class {prefix} has {len(host)} entries, expected {packs['first_subtype']} (applied twice?)")
    new = {}
    for tier, pack in enumerate(packs["packs"]):
        new[f"{prefix}{packs['first_subtype'] + tier:02X}"] = {
            "Amount": packs["amount"], "Cost": pack["cost"], "ID": pack["id"], "ItemFlags": packs["item_flags"],
            "Skin": packs["skin"], "TeamPoints": 0, "Tech": packs["tech"], "Type": packs["type"],
        }
    out = {k: copy.deepcopy(v) for k, v in pmt.items() if k != "Items"}
    rebuilt = {}
    for k, v in items.items():
        rebuilt[k] = copy.deepcopy(v)
        if k == host[-1]:  # keep the table in code order: the new entries follow the class's last one
            rebuilt.update(new)
    out["Items"] = rebuilt
    return out
