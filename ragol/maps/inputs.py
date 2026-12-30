"""The hunt guide's quest and map inputs, decoded into the build cache: the free-play enemy layouts (gsl_set_enemy.gsl), the disc
quests (Quest/questNN_e.bin scripts, questNN_j.dat maps at the image root) and RtR's own download quests (the .gci files of the
release's quests zip, decoded with the key saved in each file)."""
import re
import struct
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from ragol.iso import GcIso
from ragol.newserv import Newserv

from .gcidl import decode_gci

QUESTS_ZIP = "RtR-Quests-and-AR-Codes.zip"


@dataclass
class Inputs:
    maps: Path
    disc_quests: Path
    dl_index: dict  # title -> {"bin": Path, "dat": Path, "name": str, "ep": int}
    problems: list = field(default_factory=list)


def quests_zip(releases: Path, release: str) -> Path:
    """The release's quests zip, next to its patches."""
    return Path(releases) / f"{release} downloads" / QUESTS_ZIP


def gci_title(d: bytes) -> str:
    """The quest title stored in a .gci's comment (without "PSO/" and the ":1-2" part number)."""
    co = struct.unpack_from(">I", d, 0x3C)[0]
    raw = d[0x40 + co + 32:0x40 + co + 64].split(b"\0")[0].decode("latin1").removeprefix("PSO/")
    return re.sub(r":\d-\d$", "", raw)


def disassemble(ns: Newserv, cmd: list[str], path: Path) -> str:
    """newserv's text form of a quest or map file, cached next to it."""
    out = path.with_suffix(path.suffix + ".txt")
    if not out.exists():
        ns.run(*cmd, ns._p(path), ns._p(out))
    return out.read_text(encoding="utf-8", errors="replace")


def script_name(ns: Newserv, path: Path) -> tuple[str | None, int | None]:
    """(in-game name, episode) of a decoded quest script, or (None, None) for a map file."""
    try:
        t = disassemble(ns, ["disassemble-quest-script", "--gc", "--decompressed"], path)
    except Exception:
        return None, None
    m = re.search(r'^\.name "([^"]*)"', t, re.M)
    return (m.group(1), 2 if re.search(r"^\.episode Episode2", t, re.M) else 1) if m else (None, None)


def extract(iso: GcIso, quests: Path, ns: Newserv, cache: Path) -> Inputs:
    cache.mkdir(parents=True, exist_ok=True)
    maps = cache / "maps"
    if not any(maps.glob("map_*e.dat")):
        gsl = cache / "gsl_set_enemy.gsl"
        gsl.write_bytes(iso.read("gsl_set_enemy.gsl"))
        maps.mkdir(exist_ok=True)
        ns.run("extract-gsl", "--big-endian", ns._p(gsl), ns._p(maps))
    disc = cache / "quests-disc"
    disc.mkdir(exist_ok=True)
    for e in iso._walk().values():
        name = e.path.split("/")[-1]
        if (e.path.startswith("Quest/") and re.fullmatch(r"quest\d\d_e\.bin", name)) or re.fullmatch(r"quest\d\d_j\.dat", e.path):
            if not (disc / name).exists():
                (disc / name).write_bytes(iso.read(e.path))
    dl = cache / "quests-dl"
    dl.mkdir(exist_ok=True)
    index, problems = {}, []
    with zipfile.ZipFile(quests) as z:
        for member in sorted(n for n in z.namelist() if n.lower().endswith(".gci")):
            d = z.read(member)
            stem = Path(member).stem
            try:
                info, _prs, out = decode_gci(d)
            except Exception as ex:
                problems.append((stem, repr(ex)))
                continue
            # Some files (plain ones and 074, 075) give a size 8 more than the decoded data, with both checksums right.
            if (not info["outer_ok"] or (not info.get("plain") and not info.get("inner_ok"))
                    or info["out_len"] not in (info["dsize"], info["dsize"] - 8)):
                problems.append((stem, {k: v for k, v in info.items() if k != "seed"}))
            f = dl / (stem + ".dec")
            if not f.exists() or f.read_bytes() != out:
                f.write_bytes(out)
                for old in (f.with_suffix(".dec.txt"),):
                    old.unlink(missing_ok=True)
            name, ep = script_name(ns, f)
            group = index.setdefault(gci_title(d), {})
            if name:
                group.update({"bin": f, "name": name, "ep": ep})
            else:
                group["dat"] = f
    return Inputs(maps=maps, disc_quests=disc, dl_index=index, problems=problems)
