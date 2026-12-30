"""Disassemble every quest script on the disc with newserv and list all flag-related opcodes.

The disc's Quest/*.bin files are plain (not compressed); newserv wants PRS, so each file is wrapped with
`compress-prs --compression-level=-1` (stored data in PRS framing) first.

Usage (project venv, from ragol-romhack): python tools/re/questflags.py [OUTDIR]
Writes OUTDIR/<name>.txt per quest (default build/work/quests) and OUTDIR/flag_lines.txt with every line whose
mnemonic contains "flag".
"""
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ragol.config import load_config  # noqa: E402
from ragol.iso import GcIso  # noqa: E402


def main() -> None:
    cfg = load_config()
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else cfg.build / "work" / "quests"
    out.mkdir(parents=True, exist_ok=True)
    iso = GcIso(cfg.iso)
    exe = str(cfg.newserv)

    def run(*args) -> subprocess.CompletedProcess:
        return subprocess.run([exe, *map(str, args)], cwd=cfg.newserv.parent, capture_output=True, text=True)

    flag_lines, failed = [], []
    bins = [e for e in iso.files() if e.path.endswith(".bin")]
    for n, e in enumerate(bins):
        stem = e.path.replace("/", "_")
        raw, prs, txt = out / f"{stem}", out / f"{stem}.prs", out / f"{stem}.txt"
        raw.write_bytes(iso.read(e.path))
        if run("compress-prs", "--compression-level=-1", raw, prs).returncode or run("disassemble-quest-script", "--gc", prs, txt).returncode:
            failed.append(e.path)
            continue
        for line in txt.read_text(encoding="utf-8", errors="replace").splitlines():
            if re.search(r"\w*flag\w*", line.split("//")[0], re.I):
                flag_lines.append(f"{e.path}: {line.strip()}")
        raw.unlink()
        prs.unlink()
        if n % 100 == 0:
            print(n, "of", len(bins), flush=True)
    (out / "flag_lines.txt").write_text("\n".join(flag_lines), encoding="utf-8")
    print(f"done: {len(bins) - len(failed)} disassembled, {len(failed)} failed, {len(flag_lines)} flag lines")
    if failed:
        print("failed:", failed[:10])


if __name__ == "__main__":
    main()
