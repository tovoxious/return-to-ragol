"""Wrapper around newserv's command line tools (never the server).

Command lines were worked out against newserv v2026-09-02 (see docs/research/game-program.md, Tooling).
newserv reads system/config.json from its working directory, so every call runs with cwd = the exe's folder
and absolute file paths.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


class NewservError(Exception):
    """newserv exited with an error."""


# newserv's rare item tables use hex literals (0x207) outside strings, which is not standard JSON
_STRING_OR_HEX = re.compile(r'"(?:[^"\\]|\\.)*"|0[xX][0-9A-Fa-f]+')


def loads(text: str):
    """json.loads for newserv's JSON dialect: hex integer literals are accepted."""
    fixed = _STRING_OR_HEX.sub(lambda m: m.group(0) if m.group(0).startswith('"') else str(int(m.group(0), 16)), text)
    return json.loads(fixed)


def dumps_for_newserv(data) -> str:
    """Standard indented JSON; newserv parses plain decimal numbers where its own files use hex."""
    return json.dumps(data, indent=1, ensure_ascii=False)


class Newserv:
    def __init__(self, exe: Path):
        self.exe = Path(exe).resolve()

    def run(self, *args: str) -> str:
        proc = subprocess.run([str(self.exe), *args], cwd=self.exe.parent, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout).strip().splitlines()[-3:]
            raise NewservError(f"newserv {' '.join(args[:1])} failed ({proc.returncode}): " + " | ".join(tail))
        return proc.stdout or proc.stderr  # some actions (version) report on stderr

    @staticmethod
    def _p(path: Path) -> str:
        return str(Path(path).resolve())

    # --- ItemPMT (GC Episodes 1 and 2) ---
    def decode_pmt(self, prs: Path, out: Path) -> None:
        self.run("decode-item-parameter-table", "--gc", self._p(prs), self._p(out))

    def encode_pmt(self, json_path: Path, out_prs: Path) -> None:
        self.run("encode-item-parameter-table", "--gc", self._p(json_path), self._p(out_prs))

    def prs_size(self, prs: Path) -> int:
        """Decompressed size of a PRS file (newserv prs-size, nothing is written)."""
        out = self.run("prs-size", self._p(prs))
        m = re.search(r"=> (\d+) \(0x[0-9A-Fa-f]+\) bytes output", out)
        if not m:
            raise NewservError(f"newserv prs-size gave no size: {out.strip()[-200:]}")
        return int(m.group(1))

    # --- text archives (TextXxx.pr2 plus the TextXxx.pr3 REL footer, both big endian on GC) ---
    def decode_text(self, pr2: Path, out: Path) -> None:
        self.run("decode-text-archive", "--big-endian", "--has-pr3", self._p(pr2), self._p(out))

    def encode_text(self, json_path: Path, out_pr2: Path) -> None:
        """Writes out_pr2 and the sibling .pr3 (newserv derives its name from out_pr2)."""
        if Path(out_pr2).suffix != ".pr2":
            raise ValueError(f"output must end in .pr2, got {out_pr2}")
        self.run("encode-text-archive", "--big-endian", self._p(json_path), self._p(out_pr2))

    # --- rare drop tables (itemrt.gsl, a big endian GSL; newserv wants the .gslb extension) ---
    def decode_rare(self, src: Path, out: Path) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gslb = Path(tmp) / "in.gslb"
            shutil.copyfile(src, gslb)
            self.run("convert-rare-item-set", str(gslb), self._p(out))

    def encode_rare(self, json_path: Path, out: Path) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gslb = Path(tmp) / "out.gslb"
            self.run("convert-rare-item-set", self._p(json_path), str(gslb))
            shutil.copyfile(gslb, out)

    # --- memory card saves (PSO_CHARACTER and friends as .gci) and big endian PR2 files such as PlyLevelTbl.cpt ---
    def decrypt_gci_save(self, system_gci: Path, gci: Path, out: Path) -> None:
        """Decrypts a save; the key comes from the card's PSO_SYSTEM file."""
        self.run("decrypt-gci-save", f"--sys={self._p(system_gci)}", self._p(gci), self._p(out))

    def encrypt_gci_save(self, system_gci: Path, plain: Path, out_gci: Path) -> None:
        """Encrypts a decrypted save again. It stores a new checksum and a new random salt (the last 4 bytes of the data)."""
        self.run("encrypt-gci-save", f"--sys={self._p(system_gci)}", self._p(plain), self._p(out_gci))

    def decompress_pr2_big_endian(self, src: Path, out: Path) -> None:
        self.run("decompress-pr2", "--big-endian", self._p(src), self._p(out))
