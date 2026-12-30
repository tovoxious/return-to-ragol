"""Put the star table back into an ItemPMT.prs that lost it (saved by the stock ItemPMT Editor with the pack tools in it).

Usage: python tools/editor/restore_stars.py --broken <ItemPMT.prs> --reference <ItemPMT.prs with a full star table> --out <new file>

The reference can be the original Return to Ragol ItemPMT.prs or the one from our pack ISO. Every other table in the broken
file (weapon stats, prices, photon colors...) is kept exactly as it is. Stars the broken file lost cannot be recovered from
it, so any star values someone had changed on purpose must be entered again afterwards (with ItemPMT Editor (RtR).exe).
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ragol.config import load_config  # noqa: E402
from ragol.newserv import Newserv, dumps_for_newserv  # noqa: E402


class RestoreError(Exception):
    pass


def restore_stars(ns: Newserv, broken: Path, reference: Path, out: Path) -> int:
    """Writes `out`; returns the number of star entries restored."""
    if Path(out).resolve() in (Path(broken).resolve(), Path(reference).resolve()):
        raise RestoreError("the output must be a new file, not one of the inputs")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ns.decode_pmt(broken, tmp / "broken.json")
        ns.decode_pmt(reference, tmp / "reference.json")
        pmt = json.loads((tmp / "broken.json").read_text(encoding="utf-8"))
        ref = json.loads((tmp / "reference.json").read_text(encoding="utf-8"))
        if pmt["StarValueBaseIndex"] != ref["StarValueBaseIndex"]:
            raise RestoreError("the two files do not start their star tables at the same item ID")
        if len(pmt["StarValues"]) >= len(ref["StarValues"]):
            raise RestoreError("the broken file already has a full star table")
        pmt["StarValues"] = ref["StarValues"]
        (tmp / "fixed.json").write_text(dumps_for_newserv(pmt), encoding="utf-8")
        ns.encode_pmt(tmp / "fixed.json", out)
        ns.decode_pmt(out, tmp / "check.json")
        check = json.loads((tmp / "check.json").read_text(encoding="utf-8"))
        if check != pmt:
            raise RestoreError("the new file does not decode to what was written; nothing should be used from it")
    return len(ref["StarValues"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--broken", required=True, type=Path)
    ap.add_argument("--reference", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    try:
        count = restore_stars(Newserv(load_config().newserv), args.broken, args.reference, args.out)
    except RestoreError as e:
        raise SystemExit(f"stopped: {e}")
    print(f"wrote {args.out} with {count} star entries; all other tables are as in {args.broken}")


if __name__ == "__main__":
    main()
